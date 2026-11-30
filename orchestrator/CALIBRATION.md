# Dart aim calibration: step by step

**Goal:** teach the robot where its darts land in the camera image at any distance from 1 to 3 m.

- The work is split into **rounds**. A round is one distance, about 5 shots, around 2 minutes.
- Do rounds whenever a station is free, in any order, at either station, by anyone.
- Every shot is saved as soon as you confirm it, so you can stop at any point.

## Before your first round (once)

1. **Mount:** the gun and camera must not move relative to each other. If someone moves either one later, redo the rounds.
2. **Darts:** use the same darts every time. For a battery-powered (flywheel) blaster, use fresh batteries.
3. **Marking hits:** a Nerf dart bounces off. To see where it hit, use one of these:
   - rub chalk or a whiteboard marker on the dart tip;
   - watch closely;
   - film the shot in slow motion on a phone.

## A round

```bash
python3 -m orchestrator.calibrate           # you pull the trigger by hand
python3 -m orchestrator.calibrate --fire    # the robot pulls the trigger (type ARM; press F per shot)
```

1. In the menu, choose **1**.
2. Put the turret at a distance, **measure it** with a tape (turret to board), and type it in. The status screen says which distance to do next.
3. Point the turret so the **whole board** is in view. **Don't move it again** during the round. The script never moves the turret.
4. Wait until the window draws the grid on the board. Then, for each shot:
   1. **Fire.** Either pull the trigger by hand and press **SPACE**, or press **F** to have the robot fire.
   2. **Click** where the dart hit. Click again to move the mark.
   3. Press **ENTER** to save the shot.
   - **M**: the dart missed the board. That's still useful, so press it rather than skipping.
   - **R**: the dart didn't fire. Lets you try that shot again.
   - **Q**: end the round early. Shots you already saved are kept.
5. At the end of the round, read the **spread** (how far darts land from each other):

| Spread | Meaning |
|---|---|
| ≤ 0.25 cell | Good. |
| ≤ 0.4 cell | OK, but borderline. |
| > 0.4 cell | Calibration can't fix this. Fix the mechanics first: a wobbly mount, a mix of darts, weak batteries, or the trigger servo pressing differently each time. |

## Order

1. One round at each of **1.0, 1.5, 2.0, 2.5 and 3.0 m**. `python3 -m orchestrator.calibrate status` shows what's left.
2. **Fit:** choose menu **2**, or run `python3 -m orchestrator.calibrate fit`. This needs no station. Look at **"error at a distance it wasn't fitted on"**: that's the honest number, and below 0.3 cell is good.
3. **Check:** shoot a round at an in-between distance, like 1.3 or 2.7 m. A yellow **X** now shows where the model expects the dart. After the round, **"Model error"** says how far off it was.
4. **Commit the round files** in `orchestrator/calibration/rounds/` plus `aim_model.json`. Each round is its own file, so two people calibrating at once won't get merge conflicts.

`python3 -m orchestrator.play` picks up `aim_model.json` automatically. You don't need to type the distance at the demo: the robot works it out from how big the board looks.

## Undo

- Menu **3** deletes the most recent round.
- To remove an older round, delete its file in `orchestrator/calibration/rounds/`.
- Re-fit (menu **2**) after deleting anything.
