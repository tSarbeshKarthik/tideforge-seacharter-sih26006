// One generation owns all results. Input edits and mode switches revoke it.
export function planningReducer(state, event) {
  if (event.type === "invalidate") return { generation: event.generation, status: "idle", result: null, readiness: null, record: null, stress: null, error: null };
  if (event.generation !== state.generation) return state;
  if (event.type === "start") return { ...state, status: "loading", error: null };
  if (event.type === "failure") return { ...state, status: "error", error: event.error };
  if (event.type === "success") return { ...state, ...event.payload, status: "ready", error: null };
  return state;
}
