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

# Mirrors the firmware's limits (it clamps anyway; this keeps our angle bookkeeping right).
PAN_LIMITS = (0, 180)
TILT_LIMITS = (45, 135)

# Where to look when there's no sign of the board at all (pan, tilt).
SWEEP = [(90, 90), (60, 90), (120, 90), (30, 90), (150, 90), (0, 90), (180, 90),
         (90, 75), (60, 75), (120, 75), (90, 105)]
