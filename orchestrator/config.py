"""Settings for the game loop. Most of these are GUESSES until calibration (T-010).

Angles are in degrees, in the firmware's convention (control/turret.ino):
  pan  0..180, 90 = centre, higher = turn right ("R")
  tilt 45..135, 90 = level, higher = tilt up ("U")
If the turret turns the wrong way when the board is off to one side, flip PAN_SIGN / TILT_SIGN
here (or PAN_DIR / TILT_DIR in the firmware, but not both).
"""

# Serial port of the Nano. None = use the default in control/turret_control.py.
PORT = None

# Camera horizontal field of view. Used to turn "the target is 0.1 frame-widths to the right"
# into degrees. A wrong value just means more correction steps, because aiming re-checks
# the image after every move.
CAMERA_HFOV_DEG = 60.0

# Sign of pan/tilt vs the image: +1 means a target right of / above the aim point
# needs a higher pan / tilt angle.
PAN_SIGN = +1
TILT_SIGN = +1

# Where the dart lands in the UPRIGHT camera image, as a fraction of the frame
# (x: 0 = left, 1 = right; y: 0 = top, 1 = bottom). The camera sits just below the barrel,
# so the real point is probably a bit above the centre. Measure it by firing at the board
# and noting where the dart hits in the image (T-010). It can depend on distance.
AIM_POINT = (0.5, 0.5)

AIM_TOL = 0.015        # aim is "on" when the cell centre is within this fraction of the frame width
MAX_AIM_STEPS = 8
GAIN = 0.8             # move this fraction of the measured error each step (avoid overshoot)
MAX_STEP_DEG = 25      # largest single move
SETTLE_S = 0.6         # wait after a move before looking (servo travel + camera exposure)
STABLE_FRAMES = 5      # frames per read_stable() burst

# Mirrors control/turret.ino (it clamps anyway; this keeps our angle bookkeeping right).
# Tilt: firmware TILT_MIN/TILT_MAX = 45..80.
# Pan: the firmware now says 0..360, but writeAngle() still caps the servo at 180 and the
# EEPROM stores one byte (max 255), so above 180 doesn't work yet (T-013). Kept at 0..180 here.
PAN_LIMITS = (0, 180)
TILT_LIMITS = (45, 80)
TILT_MID = 62           # middle of the tilt range: where the sweep starts looking

# Where to look when there's no sign of the board at all (pan, tilt).
SWEEP = [(90, TILT_MID), (60, TILT_MID), (120, TILT_MID), (30, TILT_MID), (150, TILT_MID),
         (0, TILT_MID), (180, TILT_MID), (90, 50), (60, 50), (120, 50), (90, 75)]
