import test from "node:test";
import assert from "node:assert/strict";
import { planningReducer } from "../src/lib/planning-state.mjs";
const initial = { generation: 1, status: "ready", result: { plan_id: "old" }, readiness: {}, record: {}, stress: {}, error: null };
test("every input revision clears all dependent output", () => {
  const next = planningReducer(initial, { type: "invalidate", generation: 2 });
  for (const key of ["result", "readiness", "record", "stress"]) assert.equal(next[key], null);
  assert.equal(next.status, "idle");
});
test("late success cannot publish a result for another generation", () => {
  const next = planningReducer(initial, { type: "success", generation: 0, payload: { result: { plan_id: "wrong" } } });
  assert.equal(next, initial);
});
test("late failure cannot overwrite the current result", () => {
  assert.equal(planningReducer(initial, { type: "failure", generation: 0, error: "late" }), initial);
});
test("same-generation result and error states remain explicit", () => {
  const pending = planningReducer(initial, { type: "start", generation: 1 });
  assert.equal(pending.status, "loading");
  const failed = planningReducer(pending, { type: "failure", generation: 1, error: "TIMEOUT" });
  assert.equal(failed.error, "TIMEOUT");
  const ready = planningReducer(failed, { type: "success", generation: 1, payload: { result: { status: "BLOCKED", recommendation: null } } });
  assert.equal(ready.result.recommendation, null);
  assert.equal(ready.error, null);
});
