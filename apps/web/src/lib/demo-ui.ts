import type { JsonRecord } from "@/lib/demo-types";

export function record(value: unknown): JsonRecord {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as JsonRecord)
    : {};
}

export function records(value: unknown): JsonRecord[] {
  return Array.isArray(value) ? value.map(record) : [];
}

export function textValue(value: unknown, fallback = "Unknown"): string {
  return typeof value === "string" && value.length > 0 ? value : fallback;
}

export function numeric(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

export function money(value: unknown, compact = true): string {
  const amount = numeric(value);
  if (amount == null) return "Unknown";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    notation: compact ? "compact" : "standard",
    minimumFractionDigits: compact ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(amount);
}

export function number(value: unknown, digits = 1): string {
  const amount = numeric(value);
  if (amount == null) return "Unknown";
  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: digits,
  }).format(amount);
}

export function percent(value: unknown, digits = 1): string {
  const amount = numeric(value);
  if (amount == null) return "Unknown";
  return new Intl.NumberFormat("en-IN", {
    style: "percent",
    maximumFractionDigits: digits,
  }).format(amount);
}

export function signedMoney(value: unknown): string {
  const amount = numeric(value);
  if (amount == null) return "Unknown";
  return `${amount >= 0 ? "+" : "−"}${money(Math.abs(amount))}`;
}

export function signedPercentPoints(value: unknown): string {
  const amount = numeric(value);
  if (amount == null) return "Unknown";
  return `${amount >= 0 ? "+" : "−"}${number(Math.abs(amount) * 100, 2)} pp`;
}

export function dateLabel(value: unknown): string {
  if (typeof value !== "string") return "Unknown";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.valueOf())) return "Unknown";
  return new Intl.DateTimeFormat("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(parsed);
}
