"use client";
import {
  createContext,
  useContext,
  useEffect,
  useReducer,
  useRef,
  useState,
} from "react";
import {
  buildRequest,
  initialDraft,
  type Draft,
  type Mode,
  type ProcurementPlanRequest,
  type ProcurementPlanResult,
  type Readiness,
  type Receipt,
  type Sources,
} from "@/lib/operator-types";
import { planningReducer } from "@/lib/planning-state.mjs";

type State = {
  generation: number;
  status: string;
  result: ProcurementPlanResult | null;
  readiness: Readiness | null;
  record: Receipt | null;
  stress: ProcurementPlanResult | null;
  error: string | null;
};
type Context = State & {
  mode: Mode;
  setMode: (m: Mode) => void;
  draft: Draft;
  edit: (d: Partial<Draft>) => void;
  sources: Sources | null;
  sourceError: string | null;
  loadSources: () => void;
  run: (
    operation: "readiness" | "plan" | "commit" | "scenarios",
    scenarios?: ProcurementPlanRequest["scenarios"],
  ) => Promise<void>;
  request: ProcurementPlanRequest | null;
  clearStress: () => void;
};
const OperatorContext = createContext<Context | null>(null);
const initial: State = {
  generation: 0,
  status: "idle",
  result: null,
  readiness: null,
  record: null,
  stress: null,
  error: null,
};
export function OperatorProvider({ children }: { children: React.ReactNode }) {
  const [mode, updateMode] = useState<Mode>("OPERATOR PLANNING");
  const [draft, setDraft] = useState(initialDraft);
  const [state, dispatch] = useReducer(planningReducer<State>, initial);
  const [sources, setSources] = useState<Sources | null>(null);
  const [sourceError, setSourceError] = useState<string | null>(null);
  const [sourceKey, setSourceKey] = useState(0);
  const current = useRef(0);
  const controller = useRef<AbortController | null>(null);
  const [request, setRequest] = useState<ProcurementPlanRequest | null>(null);
  const invalidate = () => {
    controller.current?.abort();
    current.current++;
    setRequest(null);
    dispatch({ type: "invalidate", generation: current.current });
  };
  const clearStress = () => {
    controller.current?.abort();
    const generation = ++current.current;
    dispatch({ type: "invalidate", generation });
    dispatch({
      type: "success",
      generation,
      payload: {
        result: state.result,
        readiness: state.readiness,
        record: state.record,
      },
    });
  };
  const edit = (changes: Partial<Draft>) => {
    invalidate();
    setDraft((d) => ({ ...d, ...changes }));
  };
  const setMode = (next: Mode) => {
    invalidate();
    updateMode(next);
  };
  useEffect(() => {
    const abort = new AbortController();
    fetch("/api/tideforge/planning/sources", {
      signal: abort.signal,
      cache: "no-store",
    })
      .then(async (r) => {
        if (!r.ok) throw new Error();
        return r.json();
      })
      .then((data) => {
        if (!abort.signal.aborted) {
          setSources(data);
          setSourceError(null);
        }
      })
      .catch(() => {
        if (!abort.signal.aborted)
          setSourceError(
            "Source service unavailable. Retry; no live source is implied.",
          );
      });
    return () => abort.abort();
  }, [sourceKey]);
  useEffect(() => () => controller.current?.abort(), []);
  async function run(
    operation: "readiness" | "plan" | "commit" | "scenarios",
    scenarios?: ProcurementPlanRequest["scenarios"],
  ) {
    controller.current?.abort();
    current.current++;
    const generation = current.current;
    // A replacement evaluation clears its old recommendation immediately.
    dispatch({ type: "invalidate", generation });
    dispatch({
      type: "success",
      generation,
      payload: {
        readiness: state.readiness,
        ...(operation === "scenarios"
          ? { result: state.result, record: state.record }
          : {}),
      },
    });
    const baseline = operation === "scenarios" ? state.result : null;
    dispatch({ type: "start", generation });
    const abort = new AbortController();
    controller.current = abort;
    const timer = setTimeout(() => abort.abort(), 135_000);
    try {
      const input =
        operation === "scenarios" && request
          ? { ...request, scenarios }
          : (request ?? buildRequest(draft));
      if (operation !== "scenarios") setRequest(input);
      const response = await fetch(`/api/tideforge/planning/${operation}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(
          operation === "readiness" ? input.procurement : input,
        ),
        signal: abort.signal,
      });
      const payload = await response.json();
      if (!response.ok)
        throw new Error(
          `${payload.reason ?? "SERVICE_UNAVAILABLE"}${payload.fields?.length ? `: ${payload.fields.join(", ")}` : ""}. Check inputs or retry. No reference result substituted.`,
        );
      const responseScope =
        operation === "readiness"
          ? payload.readiness?.request
          : operation === "commit"
            ? payload.plan
            : payload;
      if (
        responseScope?.request_id !== input.procurement.request_id ||
        responseScope?.mode !== input.procurement.mode
      ) {
        throw new Error(
          "Response identity mismatch. No result displayed; retry this requirement.",
        );
      }
      dispatch({
        type: "success",
        generation,
        payload:
          operation === "readiness"
            ? { readiness: payload }
            : operation === "commit"
              ? { result: payload.plan, record: payload.record }
              : operation === "scenarios"
                ? { result: baseline, stress: payload }
                : { result: payload },
      });
    } catch (e) {
      dispatch({
        type: "failure",
        generation,
        error: abort.signal.aborted
          ? "Request timed out or was cancelled. Retry when the service is ready."
          : e instanceof Error
            ? e.message
            : "Planning service unavailable.",
      });
    } finally {
      clearTimeout(timer);
    }
  }
  return (
    <OperatorContext.Provider
      value={{
        ...state,
        mode,
        setMode,
        draft,
        edit,
        sources,
        sourceError,
        loadSources: () => setSourceKey((k) => k + 1),
        run,
        request,
        clearStress,
      }}
    >
      {children}
    </OperatorContext.Provider>
  );
}
export function useOperator() {
  const c = useContext(OperatorContext);
  if (!c) throw new Error("OperatorProvider required");
  return c;
}
