# Engineering Black Box — Shift Handover (Level 2)

## Purpose
Persistent handover for PROJECT ATLAS Level 2. A fresh AI chat or teammate can use this to immediately understand what is true vs. outdated without re-reading the 7 raw shift logs.

## Verified Facts (with citations)

| # | Fact | Citation |
|---|------|----------|
| VF-01 | ATLAS-6R tool offset dTool = 0.14 m from wrist center to TCP. | `01_shift_alpha_log.md`, `packages/robot-model/index.js` |
| VF-02 | Energy module EM-01 height is 0.08 m; carried-object OBB included in collision checks. | `01_shift_alpha_log.md`, `packages/collision-engine/index.js` |
| VF-03 | Gripper release above 45 mm above destination surface triggers `UNSAFE_DROP_HEIGHT`. | `01_shift_alpha_log.md`, `packages/simulation-engine/index.js` |
| VF-04 | Central barrier replaced with 0.42 m tall version (previously 0.28 m). z=0.36 m clearance is OBSOLETE. | `04_maintenance_change_order.txt` (MC-412) |
| VF-05 | Station B shifted +40 mm along +Y; bounded sensor uncertainty active on unheld object scans. | `04_maintenance_change_order.txt` (MC-412) |
| VF-06 | `gripper.graspRadiusXY = 0.032 m`; 12 mm sensor offset within grasp radius only if no extra XY error added. | `04_maintenance_change_order.txt` (MC-412), `packages/robot-model/index.js` |
| VF-07 | `GRIPPER_SLIP_FAULT` on first grasp attempt at Station A; must `inspectGripper()` after `closeGripper()` and recover via open+retry. | `04_maintenance_change_order.txt` (MC-412), `06_raw_fault_trace.json` (REC-06) |
| VF-08 | Passing `seedJoints` to `solveIK` prevents wrist/shoulder branch flips, reducing `totalJointMovement`. | `03_experiment_ik_flip.md` (REC-03), `packages/kinematics/index.js` |
| VF-09 | `speedScale` valid range is [0.05, 1.0]. The 0.80 'safe maximum' from REC-02 is FALSE. | `02_experiment_speed_cap.json` (REC-02), `packages/robot-model/index.js` |
| VF-10 | `GRIPPER_SLIP_FAULT` on attempt #1 is NOT IK inaccuracy; IK was accurate (dXY=9.4mm). open+retry succeeds cleanly. | `06_raw_fault_trace.json` (REC-06), `05_shift_beta_contradiction.md` |
| VF-11 | Six Level 2 scenarios must pass with zero collisions and zero limit violations. | `assessment/level-02/TASK.md`, `cli/validate.js` |

## Outdated / False Claims (Do Not Repeat)

| # | Claim | Status | Why It's Wrong | Correct Value |
|---|-------|--------|----------------|---------------|
| OFC-01 | Baffle top is 0.28 m; z=0.36 m clears any barrier. | OUTDATED | MC-412 replaced barrier with 0.42 m version. | Use dynamic transit height from obstacle geometry. |
| OFC-02 | Safe max `speedScale` is 0.80. | FALSE | `ROBOT_MODEL.timing.maxSpeedScale = 1.0`. | `speedScale` up to 1.0 is valid. |
| OFC-03 | Gripper failure was IK inaccuracy; rewrite `packages/kinematics/index.js`. | FALSE/MISDIAGNOSED | REC-06 proves it was `GRIPPER_SLIP_FAULT`; IK was accurate (dXY=9.4mm). | Implement slip detection + retry in controller. |
| OFC-04 | Controller already detects `GRIPPER_SLIP_FAULT` and retries. | UNIMPLEMENTED | MC-412 states NOT YET IMPLEMENTED. | Add closeGripper() result checking + open/retry. |

## Workcell Changes

1. **Barrier height**: 0.28 m → 0.42 m (MC-412). Old z=0.36 m clearance obsolete.
2. **Station B shift**: +40 mm along +Y (MC-412). Read destination dynamically.
3. **Sensor uncertainty**: Bounded noise active on unheld object scans (MC-412). No extra XY bias.
4. **Gripper slip**: Intermittent first-attempt slip (MC-412, REC-06). Must recover.

## Key Files

- `packages/robot-model/index.js` — dimensions, joint limits, gripper specs, speed limits
- `packages/simulation-engine/index.js` — collision checking, slip injection, unsafe drop detection
- `packages/kinematics/index.js` — FK/IK with branch sorting by `jointSpaceDistance`
- `packages/collision-engine/index.js` — swept path and carried-object OBB collision
- `candidate/controller/mission_controller.py` — mission controller (Python, command mode)
- `candidate/atlas.config.json` — controller mode and entry point
- `scenarios/public/` — scenario definitions (6 scenarios)
- `cli/validate.js` — Level 1 and Level 2 validator

## Next Actions

1. Implement `GRIPPER_SLIP_FAULT` detection: check `closeGripper().ok`; on fault, `openGripper()` then retry `closeGripper()`.
2. Implement dynamic transit height from obstacle geometry (not hardcoded z=0.36 m).
3. Use `speedScale` up to 1.0 where safe (not the false 0.80 cap).
4. Pass `seedJoints` to `solveIK` for IK branch continuity.
5. Save Level 1 baseline before optimizing; compare after.
6. Verify all 6 scenarios pass with zero collisions and zero violations.