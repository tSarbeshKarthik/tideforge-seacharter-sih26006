"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import { useOperator } from "./operator-provider";

import type { DemoEnvelope, JsonRecord, ShockEnvelope } from "@/lib/demo-types";

interface DemoContextValue {
  data: DemoEnvelope | null;
  status: "loading" | "ready" | "error";
  error: string | null;
  refresh: () => void;
  shockResult: JsonRecord | null;
  shockStatus: "idle" | "loading" | "ready" | "error";
  shockError: string | null;
  selectedShock: string | null;
  runShock: (shockType: string) => Promise<void>;
  resetShock: () => void;
}

const DemoContext = createContext<DemoContextValue | null>(null);

async function fetchWithTimeout(url: string, init?: RequestInit): Promise<Response> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 8_000);
  try {
    return await fetch(url, { ...init, signal: controller.signal, cache: "no-store" });
  } finally {
    window.clearTimeout(timer);
  }
}

export function DemoProvider({ children }: { children: React.ReactNode }) {
  const { mode } = useOperator();
  const enabled = mode === "REFERENCE DEMO";
  const [data, setData] = useState<DemoEnvelope | null>(null);
  const [status, setStatus] = useState<DemoContextValue["status"]>("loading");
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [shockResult, setShockResult] = useState<JsonRecord | null>(null);
  const [shockStatus, setShockStatus] =
    useState<DemoContextValue["shockStatus"]>("idle");
  const [shockError, setShockError] = useState<string | null>(null);
  const [selectedShock, setSelectedShock] = useState<string | null>(null);

  useEffect(() => {
    if (!enabled) return;
    let active = true;
    fetchWithTimeout("/api/tideforge/demo")
      .then(async (response) => {
        if (!response.ok) throw new Error(`Demo data returned ${response.status}`);
        return (await response.json()) as DemoEnvelope;
      })
      .then((payload) => {
        if (!active) return;
        setData(payload);
        setStatus("ready");
      })
      .catch((cause: unknown) => {
        if (!active) return;
        setStatus("error");
        setError(
          cause instanceof DOMException && cause.name === "AbortError"
            ? "The decision service timed out."
            : "Decision evidence could not be loaded.",
        );
      });
    return () => {
      active = false;
    };
  }, [reloadKey, enabled]);

  const refresh = useCallback(() => {
    setStatus("loading");
    setError(null);
    setReloadKey((value) => value + 1);
  }, []);

  const runShock = useCallback(async (shockType: string) => {
    setSelectedShock(shockType);
    setShockStatus("loading");
    setShockError(null);
    try {
      const response = await fetchWithTimeout("/api/tideforge/shock", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ shockType }),
      });
      const payload = (await response.json()) as ShockEnvelope & { error?: string };
      if (!response.ok) throw new Error(payload.error ?? `Shock returned ${response.status}`);
      setShockResult(payload.result);
      setShockStatus("ready");
    } catch (cause) {
      setShockResult(null);
      setShockStatus("error");
      setShockError(
        cause instanceof DOMException && cause.name === "AbortError"
          ? "Shock evaluation timed out. Base decision retained."
          : cause instanceof Error
            ? cause.message
            : "Shock evaluation unavailable.",
      );
    }
  }, []);

  const resetShock = useCallback(() => {
    setShockResult(null);
    setShockStatus("idle");
    setShockError(null);
    setSelectedShock(null);
  }, []);

  const value = useMemo<DemoContextValue>(
    () => ({
      data,
      status,
      error,
      refresh,
      shockResult,
      shockStatus,
      shockError,
      selectedShock,
      runShock,
      resetShock,
    }),
    [
      data,
      error,
      refresh,
      resetShock,
      runShock,
      selectedShock,
      shockError,
      shockResult,
      shockStatus,
      status,
    ],
  );

  return <DemoContext.Provider value={value}>{children}</DemoContext.Provider>;
}

export function useDemo(): DemoContextValue {
  const context = useContext(DemoContext);
  if (!context) throw new Error("useDemo must be used inside DemoProvider");
  return context;
}
