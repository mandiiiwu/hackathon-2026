// Toy turret: Arduino Nano + PCA9685
//   Channel 0 = trigger, Channel 1 = pan (left/right), Channel 2 = tilt (up/down)
//
// Nothing moves at startup. Servos only move when a command arrives.
//
// Serial commands (115200 baud, one per line):
//   P 120      pan to 120 degrees           T 100   tilt to 100 degrees
//   M 120 100  pan and tilt together
//   R 10 / L 10   turn right / left 10 degrees (number left out = 5)
//   U 10 / D 10   tilt up / down 10 degrees
//   F          fire (pull trigger, release)
//   S 0 140    test: set channel 0 straight to 140 degrees
//   ?          report current angles
// Replies "OK pan=.. tilt=..", or "ERR ..." (including when the PCA9685
// doesn't answer, so a loose wire can't fail silently).

// Talks to the PCA9685 directly over I2C (no Adafruit library) so that a Nano
// reset doesn't re-initialise the PCA9685 and switch the servos off.

#include <Wire.h>
#include <EEPROM.h>

const uint8_t PCA_ADDR = 0x40;

const uint8_t CH_TRIGGER = 0;
const uint8_t CH_PAN     = 1;
const uint8_t CH_TILT    = 2;

const int SERVO_MIN_US = 500;    // 0 degrees
const int SERVO_MAX_US = 2500;   // 180 degrees

const int PAN_MIN  = 0,  PAN_MAX  = 360;
const int TILT_MIN = 45, TILT_MAX = 80;

// If "R" turns left on your build, change this to -1 (same for tilt).
const int PAN_DIR  = 1;
const int TILT_DIR = 1;

// Fire: turn the trigger servo 50 degrees counter-clockwise, hold 1 s, return.
const int TRIGGER_REST     = 80;   // original position
const int TRIGGER_TURN     = 25;   // degrees to turn when firing
const int TRIGGER_CCW_SIGN = 1;    // if it turns clockwise, change to -1
const int TRIGGER_HOLD_MS  = 1000; // wait before returning

const uint8_t PRESCALE_50HZ = 131;                          // ~50 Hz
const float   PERIOD_US = 1e6 * 4096.0 * (PRESCALE_50HZ + 1) / 27e6;  // ~20 ms

int panAngle  = 90;
int tiltAngle = 90;

char buf[24];
uint8_t bufLen = 0;

void pcaWrite(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(PCA_ADDR);
  Wire.write(reg);
  Wire.write(value);
  Wire.endTransmission();
}

uint8_t pcaRead(uint8_t reg) {
  Wire.beginTransmission(PCA_ADDR);
  Wire.write(reg);
  Wire.endTransmission();
  Wire.requestFrom(PCA_ADDR, (uint8_t)1);
  return Wire.available() ? Wire.read() : 0;
}

// Set up 50 Hz only if the PCA9685 isn't already running at 50 Hz
// (it keeps its settings while the Nano resets, as long as it has power).
void pcaInitIfNeeded() {
  if (pcaRead(0xFE) == PRESCALE_50HZ && !(pcaRead(0x00) & 0x10)) return;
  pcaWrite(0x00, 0x10);           // sleep (required to change prescale)
  pcaWrite(0xFE, PRESCALE_50HZ);  // set ~50 Hz
  pcaWrite(0x00, 0x00);           // wake
  delay(5);
}

bool pcaOK() {
  Wire.beginTransmission(PCA_ADDR);
  return Wire.endTransmission() == 0;
}

void writeAngle(uint8_t channel, int angle) {
  angle = constrain(angle, 0, 180);
  long us = map(angle, 0, 180, SERVO_MIN_US, SERVO_MAX_US);
  uint16_t off = (uint16_t)(us * 4096.0 / PERIOD_US);
  uint8_t base = 0x06 + 4 * channel;   // LEDn_ON_L
  pcaWrite(base,     0);
  pcaWrite(base + 1, 0);
  pcaWrite(base + 2, off & 0xFF);
  pcaWrite(base + 3, off >> 8);
}

// Remember angles so a Nano reset (which happens whenever the USB port is
// opened) knows where the servos are without moving them.
void saveAngles() {
  EEPROM.update(0, 0xA5);
  EEPROM.update(1, panAngle);
  EEPROM.update(2, tiltAngle);
}

void loadAngles() {
  if (EEPROM.read(0) != 0xA5) return;
  panAngle  = constrain(EEPROM.read(1), PAN_MIN, PAN_MAX);
  tiltAngle = constrain(EEPROM.read(2), TILT_MIN, TILT_MAX);
}

void report(const char *prefix) {
  Serial.print(prefix);
  Serial.print(" pan=");
  Serial.print(panAngle);
  Serial.print(" tilt=");
  Serial.println(tiltAngle);
}

void handleCommand(char *cmd) {
  char c = toupper(cmd[0]);

  if (c == '?') {
    report("READY");
    return;
  }
  if (!pcaOK()) {
    Serial.println("ERR PCA9685 not responding - check SDA/SCL/VCC/GND wires");
    return;
  }

  int a = 5, b = 0;
  int n = sscanf(cmd + 1, "%d %d", &a, &b);

  switch (c) {
    case 'S':   // test any channel directly: "S <channel> <angle>"
      if (n < 2 || a < 0 || a > 15) { Serial.println("ERR usage: S <channel 0-15> <angle>"); return; }
      writeAngle(a, b);
      Serial.print("OK channel ");
      Serial.print(a);
      Serial.print(" -> ");
      Serial.println(b);
      return;
    case 'P':
      if (n < 1) { Serial.println("ERR usage: P <angle>"); return; }
      panAngle = constrain(a, PAN_MIN, PAN_MAX);
      break;
    case 'T':
      if (n < 1) { Serial.println("ERR usage: T <angle>"); return; }
      tiltAngle = constrain(a, TILT_MIN, TILT_MAX);
      break;
    case 'M':
      if (n < 2) { Serial.println("ERR usage: M <pan> <tilt>"); return; }
      panAngle  = constrain(a, PAN_MIN,  PAN_MAX);
      tiltAngle = constrain(b, TILT_MIN, TILT_MAX);
      break;
    case 'R': panAngle  = constrain(panAngle  + PAN_DIR  * a, PAN_MIN,  PAN_MAX);  break;
    case 'L': panAngle  = constrain(panAngle  - PAN_DIR  * a, PAN_MIN,  PAN_MAX);  break;
    case 'U': tiltAngle = constrain(tiltAngle + TILT_DIR * a, TILT_MIN, TILT_MAX); break;
    case 'D': tiltAngle = constrain(tiltAngle - TILT_DIR * a, TILT_MIN, TILT_MAX); break;
    case 'F':
      writeAngle(CH_TRIGGER, TRIGGER_REST + TRIGGER_CCW_SIGN * TRIGGER_TURN);
      delay(TRIGGER_HOLD_MS);
      writeAngle(CH_TRIGGER, TRIGGER_REST);
      Serial.println("OK fired");
      return;
    default:
      Serial.print("ERR unknown: ");
      Serial.println(cmd);
      return;
  }

  if (c == 'P' || c == 'R' || c == 'L' || c == 'M') writeAngle(CH_PAN, panAngle);
  if (c == 'T' || c == 'U' || c == 'D' || c == 'M') writeAngle(CH_TILT, tiltAngle);
  saveAngles();
  report("OK");
}

void setup() {
  Serial.begin(115200);
  Serial.println("BOOT");   // before any I2C, so a stuck PCA9685 can't hide it
  Wire.begin();
  Wire.setWireTimeout(3000, true);   // don't hang forever if I2C is stuck
  pcaInitIfNeeded();   // never moves a servo

  loadAngles();
  if (!pcaOK()) Serial.println("WARNING PCA9685 not found - check SDA/SCL/VCC/GND wires");
  report("READY");
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (bufLen > 0) {
        buf[bufLen] = '\0';
        handleCommand(buf);
        bufLen = 0;
      }
    } else if (bufLen < sizeof(buf) - 1) {
      buf[bufLen++] = c;
    }
  }
}
