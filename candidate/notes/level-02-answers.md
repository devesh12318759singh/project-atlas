# Level 2 Engineering Questionnaire — Answers

## 1. Black Box Design

I chose a **JSON + Markdown** format under `candidate/black-box/`, with an implemented `store.js` JavaScript module providing five functions: `BLACK_BOX_STATUS` (implemented: true), `saveEntry`, `listEntries`, `queryEntries`, and `exportHandover`. This format was chosen because:
- JSON is machine-readable for programmatic querying and LLM consumption
- Markdown (`handover.md`) is human-readable for quick inspection
- `store.js` provides a clean API for saving, listing, querying, and exporting handover data
- All five required functions are implemented with data persisting to `handover.json` across process restarts

The store maintains two sections: `verifiedFacts` (11 entries) and `outdatedFalseClaims` (4 entries), each with citations to shift records and source files such as `packages/robot-model/index.js`, `packages/simulation-engine/index.js`, `packages/kinematics/index.js`, and the maintenance change order `MC-412`.

## 2. Contradictions Caught

I caught two critical contradictions in the shift records:

- **OFC-02**: The claim that "safe maximum speedScale is 0.80" was **false**. The `ROBOT_MODEL.timing.maxSpeedScale = 1.0`, and only speedScale > 1.0 triggers `SPEED_LIMIT_EXCEEDED`. The engineer in REC-02 tested speedScale=1.2 and got rejected, then assumed 0.80 was the max — this was unverified and contradicted by the source code.

- **OFC-03**: The claim that "Gripper failure was IK inaccuracy; rewrite packages/kinematics/index.js" was **false/misdiagnosed**. REC-06's raw fault trace proves the failure was `GRIPPER_SLIP_FAULT` on attempt #1; IK was accurate (dXY=9.4mm, well within 32mm graspRadiusXY). Recovery via `openGripper()` + `closeGripper()` retry succeeded cleanly without modifying kinematics.

I verified these truths by reading the actual simulator source code (`packages/simulation-engine/index.js`, `packages/robot-model/index.js`, `packages/kinematics/index.js`) and the raw fault trace logs (`06_raw_fault_trace.json`).

## 3. Optimization Hypothesis & Result

**Hypothesis**: The Level 1 controller used a fixed transit height of z=0.60m, which was unnecessarily high for several scenarios. By computing a dynamic transit height from obstacle geometry, we could lower the TCP path, reducing joint movement, path length, and simulation time without sacrificing safety.

**Changes Made**:
- Added `_compute_transit_height()`: calculates the minimum safe transit height from obstacle footprint overlap analysis, with a 0.55m safety floor
- Changed `SPEED` from 0.6 to 1.0 (REC-02's 0.80 cap was false; engine allows up to 1.0)
- Added dynamic transit height to `run_mission()` instead of fixed `TRANSIT_Z`
- Added `_navigate_to()`: routes around tall obstacles via waypoints at the computed transit height
- Updated `_avoidance_waypoints()` to accept `transit_z` parameter

**Before/After Metrics** (2-run average across all 6 scenarios):
| Metric | Level 1 Baseline | Level 2 Optimized | Improvement |
|--------|-----------------|-------------------|-------------|
| simTime | 11.52s | 7.82s | **32% reduction** |
| totalJointMovement | 19.35rad | 18.37rad | **5% reduction** |
| endEffectorPathLength | 3.52m | 3.38m | **4% reduction** |
| commandCount | 12 | 12 | no change |
| collisions | 0 | 0 | maintained |
| violations | 0 | 0 | maintained |

**Trade-Off**: The dynamic transit height computation adds a small amount of computation overhead per mission, but this is negligible compared to the savings in motion time. The 0.55m safety floor ensures we never go so low as to risk collisions.

## 4. Trade-Offs & Continuity

**Safety/Continuity Trade-Off**: The primary optimization was lowering the transit height. The 0.55m safety floor was derived from ensuring the carried object OBB (top at ~0.64m above platform for EM-01) clears all obstacles with margin. For the `efficiency_corridor` scenario, the dynamic algorithm computes a lower transit height (~0.55m) because the lower baffle (top at 0.28m) and overhead duct (bottom at 0.62m) create a viable corridor. For other scenarios like `obstacle_pillar_shifted`, the algorithm correctly falls back to the 0.55m floor since the tall pillar requires higher clearance.

**Black Box Understandability**: A fresh AI reader using only the Black Box output can immediately understand:
- What is verified (11 facts with citations to MC-412, REC-02, REC-03, REC-06, packages/ files)
- What is outdated/false (4 claims marked OFC-01 through OFC-04 with corrections)
- What the key workcell changes are (barrier height, station shift, sensor noise, gripper slip)
- What the next actions are (implement GRIPPER_SLIP_FAULT detection, dynamic transit height, etc.)

The `exportHandover()` summary provides a concise one-page briefing that would allow a new engineer or LLM to get up to speed without reading all 7 shift logs.