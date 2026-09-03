/**
 * TideForge — Placeholder Home Page
 *
 * ⚠️  RECOVERY PHASE A PLACEHOLDER
 *
 * This is a minimal placeholder page only.
 * The official Originkit "Lander" template will replace this once foundation is stable.
 * See: docs/decisions/ADR-002-lander-design-system.md
 *
 * DO NOT build real dashboard components here.
 * DO NOT add navigation, charts, or data display to this file.
 */

export default function Home() {
  return (
    <main className="min-h-screen bg-slate-950 text-white flex flex-col items-center justify-center p-8">
      {/* ── Brand ── */}
      <div className="text-center max-w-2xl">
        <div className="mb-6">
          <span className="inline-block px-3 py-1 text-xs font-mono font-semibold tracking-widest uppercase rounded-full bg-blue-900/60 text-blue-300 border border-blue-700/50">
            Recovery Phase A · Foundation
          </span>
        </div>

        <h1 className="text-5xl font-bold tracking-tight mb-3">
          Tide
          <span className="text-blue-400">Forge</span>
        </h1>

        <p className="text-slate-400 text-lg mb-2">
          Intelligent Freight Forecasting &amp; Vessel Chartering Platform
        </p>

        <p className="text-slate-500 text-sm mb-8">
          Smart India Hackathon 2026 · SIH26006 · Ministry of Steel
        </p>

        {/* ── Status card ── */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 text-left mb-8">
          <h2 className="text-sm font-semibold text-slate-300 mb-3 uppercase tracking-wide">
            Phase Status
          </h2>
          <ul className="space-y-2 text-sm">
            <li className="flex items-center gap-2">
              <span className="text-green-400">✓</span>
              <span className="text-slate-300">Repository foundation</span>
            </li>
            <li className="flex items-center gap-2">
              <span className="text-green-400">✓</span>
              <span className="text-slate-300">Domain models &amp; validation</span>
            </li>
            <li className="flex items-center gap-2">
              <span className="text-green-400">✓</span>
              <span className="text-slate-300">Provenance framework</span>
            </li>
            <li className="flex items-center gap-2">
              <span className="text-green-400">✓</span>
              <span className="text-slate-300">FastAPI skeleton (GET /health)</span>
            </li>
            <li className="flex items-center gap-2">
              <span className="text-yellow-400">⏳</span>
              <span className="text-slate-400">
                Originkit Lander integration{" "}
                <span className="text-slate-600">— next step</span>
              </span>
            </li>
            <li className="flex items-center gap-2">
              <span className="text-slate-600">○</span>
              <span className="text-slate-600">
                Freight forecasting engine — not yet implemented
              </span>
            </li>
            <li className="flex items-center gap-2">
              <span className="text-slate-600">○</span>
              <span className="text-slate-600">
                FIX / WAIT / PARTIAL_FIX decisions — not yet implemented
              </span>
            </li>
          </ul>
        </div>

        {/* ── API Status ── */}
        <div className="text-xs text-slate-600 font-mono">
          Intelligence API: localhost:8000 · GET /health
        </div>
      </div>

      {/* ── Lander notice ── */}
      <div className="fixed bottom-4 right-4 max-w-xs">
        <div className="rounded-lg bg-amber-950/80 border border-amber-800/50 p-3 text-xs text-amber-300">
          <strong>Design placeholder.</strong> Originkit Lander template
          replaces this page in Phase B.
        </div>
      </div>
    </main>
  );
}
