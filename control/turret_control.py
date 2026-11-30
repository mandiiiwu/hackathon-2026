"""Aim and fire the Arduino turret from Python.

Install:  pip install pyserial
Run:      python turret_control.py
Close the Arduino IDE's Serial Monitor first, or the port will be busy.

Nothing moves when the script starts; the turret only moves for the steps below.
Angles: 90 = center. Pan 0..180, tilt limited to 45..135 by the Arduino.
"""

import time

import serial
from serial.tools import list_ports

PORT = "/dev/cu.usbserial-210"
BAUD = 115200

# Fake values for now. Steps run in order:
#   ("pan", 120)        pan to 120 degrees (tilt stays where it is)
#   ("tilt", 100)       tilt to 100 degrees (pan stays where it is)
#   ("move", 120, 100)  pan and tilt together
#   ("right", 10) / ("left", 10) / ("up", 10) / ("down", 10)   relative nudge
#   ("fire",)           pull the trigger
#   ("wait", 1.0)       pause in seconds
# SEQUENCE = [
#     ("pan", 180),
#     ("wait", 1.0),
#     ("fire",),
#     ("wait", 1.0),
# ]

SEQUENCE = [
    ("tilt", 30),
    ("fire",),
]


class Turret:
    def __init__(self, port=PORT, baud=BAUD):
        self.ser = serial.Serial(port, baud, timeout=1)
        self._wait_until_ready()
        self.ser.timeout = 3

    def _wait_until_ready(self):
        """Opening the port resets the Nano; wait for it, asking if it stays quiet."""
        deadline = time.time() + 6
        asked = False
        received = []
        while time.time() < deadline:
            if not asked and time.time() > deadline - 3:
                self.ser.write(b"?\n")
                asked = True
            line = self.ser.readline().decode(errors="replace").strip()
            if line:
                received.append(line)
            if line.startswith("WARNING"):
                print(line)
            if line.startswith("READY"):
                print(line)
                return
        ports = [p.device for p in list_ports.comports()]
        raise RuntimeError(
            "No READY from the Arduino. Is turret_arduino.ino uploaded?\n"
            f"  Received: {received or 'nothing'}\n"
            f"  Serial ports on this computer: {ports}"
        )

    def send(self, command):
        self.ser.write((command + "\n").encode())
        reply = self.ser.readline().decode(errors="replace").strip()
        print(f"> {command:<10} < {reply or '(no reply)'}")
        if not reply.startswith("OK"):
            raise RuntimeError(f"Arduino said: {reply or 'nothing'}")
        return reply

    def pan(self, angle):        self.send(f"P {int(angle)}")
    def tilt(self, angle):       self.send(f"T {int(angle)}")
    def move(self, pan, tilt):   self.send(f"M {int(pan)} {int(tilt)}")
    def right(self, deg=5):      self.send(f"R {int(deg)}")
    def left(self, deg=5):       self.send(f"L {int(deg)}")
    def up(self, deg=5):         self.send(f"U {int(deg)}")
    def down(self, deg=5):       self.send(f"D {int(deg)}")
    def fire(self):              self.send("F")

    def close(self):
        self.ser.close()


def main():
    turret = Turret()
    try:
        for step in SEQUENCE:
            action, args = step[0], step[1:]
            if action == "wait":
                time.sleep(args[0])
            else:
                getattr(turret, action)(*args)
    finally:
        turret.close()


if __name__ == "__main__":
    main()
