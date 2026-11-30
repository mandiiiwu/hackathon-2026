# control

Owner: TBD (see README).

Hardware: Arduino Nano → PCA9685 servo driver over I2C (SDA = A4, SCL = A5), up to 3 servos. See README "Hardware" and DECISIONS.md D-002.

PCA9685 channel map (fill in when decided):

| Channel | Servo / function | Min pulse | Max pulse | Safe range |
|---------|------------------|-----------|-----------|------------|
| TBD     | TBD              |           |           |            |

Input: throw command as defined in docs/INTERFACES.md §3.
