"use client";

import Link from "next/link";

import { useDemo } from "@/components/demo-provider";
import { InternalMlPanel } from "@/components/internal-ml-panel.mjs";
import { FreightForecastContent, MarketRateDistinction } from "@/components/freight-forecast-content.mjs";
import {
  BASELINE_GOVERNANCE_COPY,
  INDEX_UNIT_GUARD,
  compareDecisionPresentations,
  decisionPresentation,
  loadingPresentation,
} from "@/lib/demo-model.mjs";
import {
  dateLabel,
  money,
  number,
  numeric,
  percent,
  record,
  records,
  signedMoney,
  signedPercentPoints,
  textValue,
} from "@/lib/demo-ui";
import type { DemoEnvelope, JsonRecord } from "@/lib/demo-types";

const PROTOTYPE_WARNING =
  "Prototype decision support only — not an actual SAIL chartering recommendation or verified savings claim.";

function PageState({ children }: { children: (data: DemoEnvelope) => React.ReactNode }) {
  const { data, status, error, refresh } = useDemo();
  if (status === "loading") {
    return (
      <section className="state-screen" aria-live="polite">
        <span className="loader" aria-hidden="true" />
        <h1>{loadingPresentation("loading")}</h1>
        <p>Loading freight-market evidence and the downstream reference charter decision.</p>
      </section>
    );
  }
  if (status === "error" || !data) {
    return (
      <section className="state-screen error-state" role="alert">
        <span className="status-icon">!</span>
        <h1>{loadingPresentation("error")}</h1>
        <p>{error ?? "No reference evidence is available."}</p>
        <button className="primary-button" onClick={refresh}>Retry connection</button>
      </section>
    );
  }
  return <>{children(data)}</>;
}

function PageHeading({
  code,
  title,
  description,
}: {
  code: string;
  title: string;
  description: string;
}) {
  return (
    <div className="page-heading">
      <div>
        <span className="eyebrow">{code}</span>
        <h1>{title}</h1>
      </div>
      <p>{description}</p>
    </div>
  );
}

function PrototypeBanner({ compact = false }: { compact?: boolean }) {
  return (
    <div className={compact ? "prototype-banner compact" : "prototype-banner"} role="note">
      <span>Prototype boundary</span>
      <p>{PROTOTYPE_WARNING}</p>
    </div>
  );
}

function Metric({
  label,
  value,
  detail,
  tone,
}: {
  label: string;
  value: string;
  detail?: string;
  tone?: "lime" | "amber" | "red";
}) {
  return (
    <div className={`metric ${tone ?? ""}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      {detail ? <small>{detail}</small> : null}
    </div>
  );
}

function DecisionHero({ data }: { data: DemoEnvelope }) {
  const { decision, decisionInput, referenceCase } = data;
  const view = decisionPresentation(decision);
  const selected = record(decision.selected_strategy);
  const inputCandidate = records(decisionInput.candidates)[0] ?? {};
  const vessel = record(referenceCase.vessel);
  const destinationReference = record(
    record(record(referenceCase.route).destination).reference,
  );
  const destination = textValue(
    destinationReference.name,
    textValue(selected.destination_location_id ?? inputCandidate.destination_location_id),
  );
  const berth = textValue(
    selected.destination_berth_id ?? inputCandidate.destination_berth_id,
  );
  return (
    <section className="decision-hero" aria-label="Recommended charter action">
      <div className="decision-command">
        <span>Recommendation</span>
        <h2>{view.recommendation ?? "NO DECISION"}</h2>
        <div className="fixation-readout">
          <strong>{percent(view.fixationFraction, 0)}</strong>
          <span>capacity fixation</span>
        </div>
      </div>
      <div className="decision-spec">
        <div><span>Contract</span><b>{view.contractStructure ?? textValue(inputCandidate.contract_structure)}</b></div>
        <div><span>Vessel class</span><b>{textValue(vessel.size_class)}</b></div>
        <div><span>Destination</span><b>{destination} · {berth}</b></div>
        <div><span>Strategy ID</span><b className="machine-id">{view.strategyId ?? "Unavailable"}</b></div>
      </div>
      <div className="decision-seal">
        <span>{view.status}</span>
        <b>{view.scenarioCount == null ? "—" : number(view.scenarioCount, 0)}</b>
        <small>seeded scenarios</small>
      </div>
    </section>
  );
}

function RouteMap({ referenceCase }: { referenceCase: JsonRecord }) {
  const route = record(referenceCase.route);
  const geometry = record(route.geometry);
  const coordinates = Array.isArray(geometry.coordinates)
    ? geometry.coordinates.filter(
        (point): point is [number, number] =>
          Array.isArray(point) &&
          point.length === 2 &&
          typeof point[0] === "number" &&
          typeof point[1] === "number",
      )
    : [];
  const longitudes = coordinates.map((point) => point[0]);
  const latitudes = coordinates.map((point) => point[1]);
  const minX = Math.min(...longitudes);
  const maxX = Math.max(...longitudes);
  const minY = Math.min(...latitudes);
  const maxY = Math.max(...latitudes);
  const project = ([longitude, latitude]: [number, number]) => {
    const x = 36 + ((longitude - minX) / Math.max(maxX - minX, 1)) * 648;
    const y = 220 - ((latitude - minY) / Math.max(maxY - minY, 1)) * 180;
    return [x, y] as const;
  };
  const path = coordinates
    .map((point, index) => {
      const [x, y] = project(point);
      return `${index === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
    })
    .join(" ");
  const origin = coordinates.length ? project(coordinates[0]) : [36, 220];
  const destination = coordinates.length
    ? project(coordinates[coordinates.length - 1])
    : [684, 40];
  const distance = record(route.distance);
  const originReference = record(record(route.origin).reference);
  const destinationReference = record(record(route.destination).reference);
  const originLabel = textValue(originReference.terminal_id, textValue(originReference.name));
  const destinationLabel = textValue(destinationReference.name);

  return (
    <section className="route-panel panel">
      <div className="panel-heading">
        <div><span className="eyebrow">Route intelligence</span><h2>{originLabel} → {destinationLabel}</h2></div>
        <span className="source-badge public">PUBLIC THIRD PARTY</span>
      </div>
      <svg className="route-map" viewBox="0 0 720 260" role="img" aria-label="GeoJSON trace from Hay Point to Paradip">
        <defs>
          <linearGradient id="route-glow" x1="0" x2="1">
            <stop stopColor="var(--accent-strong)" />
            <stop offset="1" stopColor="var(--text)" />
          </linearGradient>
          <filter id="glow"><feGaussianBlur stdDeviation="3" result="blur" /><feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
        </defs>
        <g className="map-grid">
          {[50, 100, 150, 200].map((y) => <line key={y} x1="20" y1={y} x2="700" y2={y} />)}
          {[100, 220, 340, 460, 580].map((x) => <line key={x} x1={x} y1="24" x2={x} y2="235" />)}
        </g>
        {path ? <path className="route-shadow" d={path} /> : null}
        {path ? <path className="route-line" d={path} filter="url(#glow)" /> : null}
        <circle className="port-node" cx={origin[0]} cy={origin[1]} r="6" />
        <circle className="port-node destination" cx={destination[0]} cy={destination[1]} r="6" />
        <text x={origin[0] + 11} y={origin[1] + 5}>DBCT / HAY POINT</text>
        <text textAnchor="end" x={destination[0] - 11} y={destination[1] - 10}>PARADIP</text>
        <text className="map-caption" x="24" y="252">GEOJSON · ANALYTICAL TRACE · NOT FOR NAVIGATION</text>
      </svg>
      <div className="route-stats">
        <div><span>Approx. distance</span><b>{number(distance.nautical_miles, 0)} NM</b></div>
        <div><span>Provider</span><b>{textValue(route.provider_id)} {textValue(route.provider_version, "")}</b></div>
        <div><span>Classification</span><b>{textValue(route.route_classification)}</b></div>
      </div>
      <p className="integrity-note">Open-source maritime-route approximation. Not AIS, a certified passage plan, or a berth-to-berth navigational route.</p>
    </section>
  );
}

function ForecastStrip({ data }: { data: DemoEnvelope }) {
  const forecast = record(data.forecast);
  const distribution = record(forecast.distribution);
  const request = record(forecast.request);
  if (!data.forecast) {
    return (
      <section className="panel unavailable-panel">
        <span className="eyebrow">Historical market signal</span>
        <h2>Forecast endpoint unavailable</h2>
        <p>The UI does not synthesize quantiles. Start the intelligence API to restore the governed historical signal.</p>
      </section>
    );
  }
  return (
    <section className="panel forecast-strip">
      <div className="panel-heading">
        <div><span className="eyebrow">Historical market signal</span><h2>Panamax Index · {number(request.horizon_observations, 0)} observations</h2></div>
        <span className="source-badge research">RESEARCH EVALUATION ONLY</span>
      </div>
      <div className="forecast-values">
        <div><span>Current</span><b>{number(forecast.current_index_points, 0)}</b></div>
        {(["p10", "p25", "p50", "p75", "p90"] as const).map((key) => (
          <div className={key === "p50" ? "median" : ""} key={key}>
            <span>{key.toUpperCase()}</span><b>{number(distribution[key], 0)}</b>
          </div>
        ))}
      </div>
      <div className="forecast-meta">
        <span>As of {dateLabel(request.as_of)}</span>
        <span>Target {dateLabel(forecast.target_timestamp)}</span>
        <span>{textValue(forecast.promotion_status)}</span>
        <span>Unit: INDEX POINTS</span>
      </div>
    </section>
  );
}

function FeasibilityPanel({ referenceCase }: { referenceCase: JsonRecord }) {
  const origin = record(referenceCase.origin_feasibility);
  const destination = record(referenceCase.destination_feasibility);
  const gate = record(referenceCase.feasibility_gate);
  return (
    <section className="panel feasibility-panel">
      <div className="panel-heading">
        <div><span className="eyebrow">Port feasibility</span><h2>Gate before economics</h2></div>
        <span className="status-pill unknown">{textValue(gate.aggregate_status)}</span>
      </div>
      <div className="feasibility-lanes">
        <div><span>Origin · DBCT Berth 1</span><b className="unknown-text">{textValue(origin.overall_status)}</b><small>Commodity matches; admissible vessel limits remain unresolved.</small></div>
        <div className="lane-arrow" aria-hidden="true">→</div>
        <div><span>Destination · PPA Berth 03</span><b className="positive-text">{textValue(destination.overall_status)}</b><small>Installed authoritative berth checks pass for the supplied vessel.</small></div>
      </div>
      <p className="integrity-note">Analytical economics permitted; operational clearance remains false.</p>
    </section>
  );
}

function EconomicsPanel({ referenceCase }: { referenceCase: JsonRecord }) {
  const economics = record(referenceCase.economics_result);
  const timeline = record(economics.timeline);
  return (
    <section className="panel economics-panel">
      <div className="panel-heading">
        <div><span className="eyebrow">Voyage economics</span><h2>IMPLIED VOYAGE ECONOMIC COST</h2></div>
        <span className="source-badge synthetic">SYNTHETIC ASSUMPTIONS</span>
      </div>
      <div className="economics-grid">
        <Metric label="Complete scenario total" value={money(economics.total_voyage_cost)} detail="Implied economic cost" />
        <Metric label="Per delivered tonne" value={`${money(economics.implied_voyage_economic_cost_per_delivered_tonne, false)} / MT`} detail={`${number(economics.delivered_tonnage_mt, 0)} MT denominator`} />
        <Metric label="Voyage duration" value={`${number(timeline.total_voyage_days, 1)} days`} detail="Explicit timeline" />
        <Metric label="Market freight rate" value={textValue(economics.market_freight_rate, "Unknown / not supplied")} detail="No quote inferred" />
      </div>
      <p className="integrity-note">Calculated implied voyage economic cost is not a quoted or forecast market freight rate. IMPLIED VOYAGE ECONOMIC COST is not FORECAST FREIGHT RATE.</p>
    </section>
  );
}

export function FreightForecast() {
  return (
    <PageState>
      {(data) => (
        <div className="page intelligence-page">
          <PageHeading code="01 / Freight Forecast" title="Freight forecasting first. Charter optimization second." description="Understand the forecast quantity, horizon and uncertainty before considering a charter strategy." />
          <PrototypeBanner />
          <FreightForecastContent data={data} />
          <Link className="primary-button" href="/mission-control">Continue to Mission Control →</Link>
        </div>
      )}
    </PageState>
  );
}

export function MissionControl() {
  return (
    <PageState>
      {(data) => {
        const view = decisionPresentation(data.decision);
        return (
          <div className="page mission-page">
            <PageHeading code="02 / Mission Control" title="From freight outlook to charter action" description="Freight outlook → Physical feasibility → Voyage economics → Risk simulation → Charter recommendation." />
            <PrototypeBanner />
            <section className="panel replay-panel" aria-label="Freight outlook before charter recommendation">
              <span className="eyebrow">Start with the predictive problem</span>
              <h2>Freight outlook</h2>
              <p>Review the selected market signal and its uncertainty before the physical and economic constraints. Route-specific USD/MT forecasting awaits historical fixture-rate targets.</p>
              <Link className="text-link" href="/freight-forecast">Review Freight Forecast →</Link>
            </section>
            <DecisionHero data={data} />
            <div className="mission-grid">
              <RouteMap referenceCase={data.referenceCase} />
              <section className="panel risk-panel">
                <div className="panel-heading"><div><span className="eyebrow">Risk posture</span><h2>Why fixation leads</h2></div><span className="status-pill decided">DECIDED</span></div>
                <div className="metric-stack">
                  <Metric label="Expected economic cost" value={money(view.expectedCost)} />
                  <Metric label="CVaR95 total cost" value={money(view.cvar95)} detail="Mean cost in the worst 5% of simulated outcomes" tone="amber" />
                  <Metric label="Supply shortfall probability" value={percent(view.shortfallProbability)} />
                  <Metric label="Late-delivery probability" value={percent(view.lateProbability)} tone="lime" />
                </div>
                <Link className="text-link" href="/decision">Open full decision anatomy →</Link>
              </section>
            </div>
            <div className="mission-lower-grid">
              <ForecastStrip data={data} />
              <FeasibilityPanel referenceCase={data.referenceCase} />
            </div>
            <div className="mission-economics">
              <EconomicsPanel referenceCase={data.referenceCase} />
            </div>
          </div>
        );
      }}
    </PageState>
  );
}

function StrategyTable({ decision }: { decision: JsonRecord }) {
  const selected = record(decision.selected_strategy);
  const strategies = Object.keys(selected).length
    ? [selected, ...records(decision.alternatives)]
    : [];
  if (!strategies.length) {
    return <p className="integrity-note">Full strategy detail requires the live decision API; the fallback contains only the verified result summary.</p>;
  }
  return (
    <div className="table-wrap" role="region" aria-label="Ranked strategies — scroll horizontally for all columns" tabIndex={0}>
      <table aria-label="Ranked charter strategies">
        <thead><tr><th scope="col">Rank / strategy</th><th scope="col">Fix</th><th scope="col">Contract</th><th scope="col">Expected cost</th><th scope="col">CVaR95</th><th scope="col">Shortfall</th><th scope="col">Objective</th></tr></thead>
        <tbody>
          {strategies.slice(0, 8).map((strategy, index) => {
            const score = record(strategy.score);
            return (
              <tr className={index === 0 ? "selected-row" : ""} key={textValue(strategy.strategy_id)}>
                <td><span className="rank">{String(index + 1).padStart(2, "0")}</span><b>{textValue(strategy.strategy_id)}</b>{index === 0 ? <em>SELECTED</em> : null}</td>
                <td>{percent(strategy.fixation_fraction, 0)}</td>
                <td>{textValue(strategy.contract_structure)}</td>
                <td>{money(strategy.expected_total_cost_usd)}</td>
                <td>{money(strategy.cvar95_total_cost_usd)}</td>
                <td>{percent(strategy.supply_shortfall_probability)}</td>
                <td>{money(score.total_objective_usd)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function CharterDecision() {
  return (
    <PageState>
      {(data) => {
        const view = decisionPresentation(data.decision);
        const costOfWaiting = record(data.decision.cost_of_waiting);
        const explanation = records(data.decision.explanation);
        return (
          <div className="page">
            <PageHeading code="03 / Charter Decision" title="The freight outlook, applied to charter strategy" description="The charter optimizer consumes the governed freight outlook rather than replacing the forecasting problem." />
            <PrototypeBanner compact />
            <DecisionHero data={data} />
            <div className="decision-metrics metric-grid-6">
              <Metric label="Expected cost" value={money(view.expectedCost)} />
              <Metric label="CVaR95" value={money(view.cvar95)} detail="Worst 5% tail mean" tone="amber" />
              <Metric label="Cost of waiting" value={money(costOfWaiting.risk_adjusted_value_of_waiting_usd)} detail="Negative favours FIX" tone="lime" />
              <Metric label="Late-delivery risk" value={percent(view.lateProbability)} />
              <Metric label="Shortfall risk" value={percent(view.shortfallProbability)} />
              <Metric label="Expected waiting" value={`${number(view.expectedWaitingDays, 2)} days`} />
            </div>
            <section className="panel strategy-panel">
              <div className="panel-heading"><div><span className="eyebrow">Optimizer result</span><h2>Strategy comparison</h2></div><span className="mono-note">{number(data.decision.evaluated_strategy_count, 0)} evaluated</span></div>
              <p>TideForge evaluates when repeated spot chartering should remain optimal and when short- or medium-term multi-voyage coverage becomes preferable.</p>
              <p className="integrity-note">Freight forecast → market-entry timing / uncertainty → SPOT vs multi-voyage contract comparison → fixation exposure → FIX / WAIT / PARTIAL FIX</p>
              <div className="source-grid">
                <article><h3>SPOT</h3><p>Single-voyage exposure at prevailing market terms. Flexible, but exposed to repeated short-term freight volatility.</p></article>
                <article><h3>Contract of Affreightment (COA) / multi-voyage contract</h3><p>An agreed cargo quantity carried across multiple voyages or over a defined period, improving capacity and cost predictability when economically justified.</p></article>
              </div>
              <p className="integrity-note">For the TF-RC01 base reference case, the optimizer currently prefers SPOT with 100% fixation under the modeled assumptions. TideForge does not force multi-voyage contracting; it recommends it only when its risk-adjusted economics outperform repeated spot exposure. The prototype compares assumed SPOT and COA-style capacity; it does not model a full multi-voyage inventory schedule.</p>
              <StrategyTable decision={data.decision} />
            </section>
            <div className="two-column">
              <section className="panel why-panel">
                <div className="panel-heading"><div><span className="eyebrow">Deterministic explanation</span><h2>Why this decision?</h2></div><span className="source-badge engine">ENGINE OUTPUT</span></div>
                <ol className="explanation-list">
                  {explanation.map((factor, index) => <li key={textValue(factor.factor_id)}><span>{String(index + 1).padStart(2, "0")}</span><p>{textValue(factor.message)}</p></li>)}
                </ol>
              </section>
              <section className="panel governance-panel">
                <span className="eyebrow">Reproducibility</span><h2>Decision ledger seal</h2>
                <dl>
                  <div><dt>Seed</dt><dd>{number(view.randomSeed, 0)}</dd></div>
                  <div><dt>Scenarios</dt><dd>{number(view.scenarioCount, 0)}</dd></div>
                  <div><dt>Optimizer</dt><dd className="machine-id">{textValue(data.decision.optimizer_version)}</dd></div>
                  <div><dt>Fingerprint</dt><dd className="fingerprint">{view.fingerprint ?? "Unavailable"}</dd></div>
                  <div><dt>Operationally executable</dt><dd>{view.operationallyExecutable ? "TRUE" : "FALSE"}</dd></div>
                </dl>
              </section>
            </div>
          </div>
        );
      }}
    </PageState>
  );
}

const SHOCK_LABELS: Record<string, string> = {
  FUEL_SURGE: "Fuel surge",
  PORT_CONGESTION: "Port congestion",
  FREIGHT_SURGE: "Freight surge",
  FREIGHT_DROP: "Freight opportunity transition",
  SUPPLY_TIGHTNESS: "Supply tightness",
  CYCLONE_DISRUPTION: "Severe weather disruption",
};

const WEATHER_SCENARIO_NOTE = "Hypothetical stress scenario — not a weather forecast.";
const WEATHER_SCENARIO_DESCRIPTION =
  "TideForge does not forecast weather or cyclones. Selecting this scenario manually applies a hypothetical operational shock to stress-test the existing charter recommendation under severe-weather-related delay, waiting and productivity assumptions. A future production system could ingest an authoritative external weather forecast as an input; no such live feed exists in the current prototype.";

const ASSUMPTION_LABELS: Record<string, string> = {
  freight_rate_change_addition: "Open freight movement",
  bunker_price_change_addition: "Bunker-price movement",
  origin_wait_days_addition: "Origin wait",
  destination_wait_days_addition: "Destination wait",
  loading_productivity_factor: "Loading productivity",
  discharge_productivity_factor: "Discharge productivity",
  vessel_availability_probability_addition: "Open-vessel availability",
  schedule_delay_days_addition: "Schedule delay",
};

function assumptionMagnitude(key: string, value: unknown): string {
  if (key.endsWith("_probability_addition") || key.endsWith("_change_addition")) {
    return signedPercentPoints(value);
  }
  if (key.endsWith("_days_addition")) {
    const amount = numeric(value);
    return amount == null ? "Unknown" : `${amount >= 0 ? "+" : "−"}${number(Math.abs(amount), 1)} days`;
  }
  const amount = numeric(value);
  return amount == null ? "Unknown" : `×${number(amount, 2)}`;
}

function ShockComparison({ base, shock }: { base: JsonRecord; shock: JsonRecord }) {
  const shockedResult = record(shock.shocked_result);
  const comparison = compareDecisionPresentations(base, shockedResult);
  const objectiveReason = records(shockedResult.explanation).find(
    (factor) => textValue(factor.factor_id, "") === "OBJECTIVE_ADVANTAGE",
  );
  const rows = [
    ["Expected cost", money(comparison.base.expectedCost), money(comparison.shocked.expectedCost), signedMoney(comparison.expectedCostDelta)],
    ["CVaR95", money(comparison.base.cvar95), money(comparison.shocked.cvar95), signedMoney(comparison.cvar95Delta)],
    ["Objective", money(comparison.base.objective), money(comparison.shocked.objective), signedMoney(comparison.objectiveDelta)],
    ["Late-delivery risk", percent(comparison.base.lateProbability), percent(comparison.shocked.lateProbability), signedPercentPoints(comparison.lateProbabilityDelta)],
    ["Shortfall risk", percent(comparison.base.shortfallProbability), percent(comparison.shocked.shortfallProbability), signedPercentPoints(comparison.shortfallProbabilityDelta)],
  ];
  return (
    <>
      <div className={comparison.decisionChanged ? "decision-change changed" : "decision-change retained"}>
        <span>{comparison.decisionChanged ? "DECISION CHANGED" : "DECISION RETAINED"}</span>
        <strong>{comparison.base.recommendation} {percent(comparison.base.fixationFraction, 0)} <i>→</i> {comparison.shocked.recommendation} {percent(comparison.shocked.fixationFraction, 0)}</strong>
        <p>{comparison.decisionChanged ? "The selected action or fixation changed under this governed overlay." : "The recommendation remained optimal, but the risk and cost profile moved."}</p>
      </div>
      <div className="comparison-table" role="table" aria-label="Base and scenario decision comparison">
        <div className="comparison-row header" role="row"><span role="columnheader">Metric</span><span role="columnheader">Base</span><span role="columnheader">Scenario</span><span role="columnheader">Delta</span></div>
        {rows.map(([label, before, after, delta]) => <div className="comparison-row" role="row" key={label}><span role="rowheader">{label}</span><b role="cell">{before}</b><b role="cell">{after}</b><em role="cell">{delta}</em></div>)}
      </div>
      {objectiveReason ? <div className="quantitative-reason"><span>Quantitative reason for transition</span><p>{textValue(objectiveReason.message)}</p></div> : null}
      <div className="changed-inputs"><span>Changed inputs</span>{Array.isArray(shock.changed_variables) ? shock.changed_variables.map((item) => <code key={String(item)}>{String(item)}</code>) : null}</div>
    </>
  );
}

export function ScenarioWarRoom() {
  const {
    shockResult,
    shockStatus,
    shockError,
    selectedShock,
    runShock,
    resetShock,
  } = useDemo();
  return (
    <PageState>
      {(data) => {
        const presets = record(data.shockPresets.shocks);
        const activePreset = selectedShock ? record(presets[selectedShock]) : {};
        const activeChanges = record(activePreset.changes);
        return (
          <div className="page war-page">
            <PageHeading code="04 / Scenario War Room" title="Stress the freight outlook and charter decision" description="Stress-testing the freight forecast and charter decision under alternative market and operational conditions. Hypothetical shocks are assumptions, not forecasts." />
            <PrototypeBanner compact />
            <div className="war-layout">
              <aside className="shock-console panel">
                <div className="panel-heading"><div><span className="eyebrow">Shock library v1</span><h2>Select a scenario</h2></div><span className="source-badge synthetic">ASSUMPTION</span></div>
                <div className="shock-buttons">
                  {Object.keys(presets).map((shockType) => <button key={shockType} className={selectedShock === shockType ? "shock-button active" : "shock-button"} aria-pressed={selectedShock === shockType} onClick={() => runShock(shockType)} disabled={shockStatus === "loading"}><span>{SHOCK_LABELS[shockType] ?? shockType}</span><small>{shockType === "CYCLONE_DISRUPTION" ? WEATHER_SCENARIO_NOTE : textValue(record(presets[shockType]).description)}</small></button>)}
                </div>
                <button className="reset-button" onClick={resetShock} disabled={!selectedShock}>Reset to base case</button>
                <p className="integrity-note">No preset claims current port, weather, fuel, vessel, or freight conditions.</p>
              </aside>
              <section className="shock-output panel" aria-live="polite">
                <div className="panel-heading"><div><span className="eyebrow">Live recomputation</span><h2>{selectedShock ? SHOCK_LABELS[selectedShock] : "Base decision ready"}</h2></div><span className={`status-pill ${shockStatus}`}>{shockStatus.toUpperCase()}</span></div>
                {selectedShock === "FREIGHT_DROP" ? <div className="opportunity-banner" role="note"><strong>HYPOTHETICAL STRESS/OPPORTUNITY SCENARIO</strong><span>SCENARIO_ASSUMPTION · NOT A FORECAST OR CURRENT MARKET CONDITION</span></div> : null}
                {selectedShock ? <p className="shock-description">{selectedShock === "CYCLONE_DISRUPTION" ? `${WEATHER_SCENARIO_NOTE} ${WEATHER_SCENARIO_DESCRIPTION}` : textValue(activePreset.description)}</p> : null}
                {selectedShock ? <div className="assumption-magnitudes"><span>Assumption overlay</span>{Object.entries(activeChanges).map(([key, value]) => <div key={key}><small>{ASSUMPTION_LABELS[key] ?? key}</small><b>{assumptionMagnitude(key, value)}</b></div>)}</div> : null}
                {shockStatus === "loading" ? <div className="shock-loading"><span className="loader" /><b>Running {number(decisionPresentation(data.decision).scenarioCount, 0)} common-random-number scenarios…</b></div> : null}
                {shockStatus === "error" ? <div className="inline-error" role="alert"><b>Shock unavailable</b><p>{shockError}</p><small>Base decision is unchanged. No fallback shock result is fabricated.</small></div> : null}
                {shockResult && shockStatus === "ready" ? <ShockComparison base={data.decision} shock={shockResult} /> : null}
                {shockStatus === "idle" ? <div className="war-empty"><span>06</span><h3>Governed scenarios armed</h3><p>Choose a scenario to compare base and scenario recommendation, economics, tail risk and service exposure.</p></div> : null}
              </section>
            </div>
          </div>
        );
      }}
    </PageState>
  );
}

function QuantileChart({ forecast }: { forecast: JsonRecord }) {
  const distribution = record(forecast.distribution);
  const values = (["p10", "p25", "p50", "p75", "p90"] as const)
    .map((key) => ({ key, value: numeric(distribution[key]) }))
    .filter((item): item is { key: "p10" | "p25" | "p50" | "p75" | "p90"; value: number } => item.value !== null);
  if (!values.length) return <p className="integrity-note">No distribution returned by the forecast API.</p>;
  const minimum = Math.min(...values.map((item) => item.value));
  const maximum = Math.max(...values.map((item) => item.value));
  return (
    <div className="quantile-chart" role="img" aria-label="Panamax Index forecast quantiles in index points">
      <div className="quantile-band" />
      {values.map((item) => {
        const position = 6 + ((item.value - minimum) / Math.max(maximum - minimum, 1)) * 88;
        return <div className={`quantile-marker ${item.key}`} style={{ left: `${position}%` }} key={item.key}><b>{number(item.value, 0)}</b><span>{item.key.toUpperCase()}</span></div>;
      })}
    </div>
  );
}

export function IntelligenceEvidence() {
  return (
    <PageState>
      {(data) => {
        const forecast = record(data.forecast);
        const forecastRequest = record(forecast.request);
        const replay = record(data.replay);
        const signal = record(replay.market_regime_signal);
        const metrics = record(data.forecastEvaluation.model_metrics);
        const baselines = record(data.forecastEvaluation.baseline_metrics);
        const persistence = record(baselines.persistence);
        const sources = records(data.referenceCase.classified_inputs).filter((item) => item.classification === "AUTHORITATIVE_OBSERVED");
        return (
          <div className="page intelligence-page">
            <PageHeading code="05 / Intelligence + Evidence" title="Forecast evidence, with its governed boundary" description="Historical market-index research informs freight-market context. A commercial route-rate target requires historical fixture data." />
            <MarketRateDistinction />
            <InternalMlPanel decision={data.decision} />
            <div className="intelligence-grid">
              <section className="panel forecast-panel">
                <div className="panel-heading"><div><span className="eyebrow">Historical forecast surface</span><h2>Panamax Index distribution</h2></div><span className="source-badge research">RESEARCH EVALUATION ONLY</span></div>
                {data.forecast ? <><div className="forecast-headline"><div><span>As-of observation</span><b>{number(forecast.current_index_points, 0)}</b><small>{textValue(record(forecast.distribution).unit)}</small></div><div><span>Forecast target</span><b>{dateLabel(forecast.target_timestamp)}</b><small>{number(forecastRequest.horizon_observations, 0)} observations ahead</small></div></div><QuantileChart forecast={forecast} /></> : <div className="inline-error"><b>Forecast endpoint unavailable</b><p>Quantiles remain absent; the UI does not estimate them.</p></div>}
                <p className="integrity-note">{INDEX_UNIT_GUARD}</p>
              </section>
              <section className="panel baseline-panel">
                <span className="eyebrow">Model governance</span><div className="baseline-winner">BASELINE WINNER</div>
                <p>{BASELINE_GOVERNANCE_COPY}</p>
                <div className="baseline-stats"><div><span>ML MAE</span><b>{number(metrics.mae, 1)}</b></div><div><span>Persistence MAE</span><b>{number(persistence.mae, 1)}</b></div><div><span>Final test</span><b>{number(metrics.observations, 0)} obs.</b></div></div>
                <small>No “accuracy percentage” is claimed for continuous freight-index regression.</small>
              </section>
            </div>
            <section className="panel replay-panel">
              <div className="panel-heading"><div><span className="eyebrow">Historical replay · point-in-time safe</span><h2>What was knowable on {dateLabel(signal.as_of)}</h2></div><span className="status-pill decided">{textValue(data.endpointState.historicalReplay?.status)}</span></div>
              {data.replay ? <div className="replay-grid"><div><span>Decision</span><b>{textValue(replay.recommendation)} {percent(replay.fixation_fraction, 0)}</b></div><div><span>Current PI</span><b>{number(signal.current_index_points, 0)} points</b></div><div><span>Median signal</span><b>{number(signal.p50_index_points, 0)} points</b></div><div><span>Target date</span><b>{dateLabel(signal.target_date)}</b></div><div><span>Promotion</span><b>{textValue(signal.promotion_status)}</b></div><div><span>Route conversion</span><b>{signal.route_rate_conversion_permitted === false ? "PROHIBITED" : "UNKNOWN"}</b></div></div> : <p className="integrity-note">Historical replay requires the live API. No replay decision is inferred from the archived evaluation file.</p>}
            </section>
            <section className="panel source-panel">
              <div className="panel-heading"><div><span className="eyebrow">Authoritative + public evidence</span><h2>Source lineage at a glance</h2></div><span className="mono-note">DOI 10.17632/t76ckh2ygg.1</span></div>
              <div className="source-grid">
                {sources.map((item) => {
                  const provenance = record(item.provenance);
                  const url = textValue(provenance.source_url, "");
                  return <article key={textValue(item.input_id)}><span className="source-badge authoritative">{textValue(provenance.quality_class)}</span><h3>{textValue(item.label)}</h3><p>{textValue(item.value_description)}</p>{url ? <a href={url} target="_blank" rel="noreferrer">{textValue(provenance.publisher)} ↗</a> : null}</article>;
                })}
                <article><span className="source-badge research">CC BY 4.0</span><h3>Historical Panamax PI research dataset</h3><p>Mendeley Data version 1; research-only use and source limitations propagate into output.</p><a href="https://doi.org/10.17632/t76ckh2ygg.1" target="_blank" rel="noreferrer">Open DOI ↗</a></article>
              </div>
            </section>
          </div>
        );
      }}
    </PageState>
  );
}

export function IndiaImpact() {
  return (
    <PageState>
      {(data) => {
        const impact = record(data.decision.impact);
        const decision = decisionPresentation(data.decision);
        return (
          <div className="page impact-page">
            <PageHeading code="06 / India Impact" title="Freight foresight for steel supply resilience" description="Better freight forecast → better charter timing → reduced freight exposure → stronger procurement continuity → steel supply-chain resilience. This is the intended value pathway, not a measured improvement claim." />
            <PrototypeBanner />
            <section className="impact-hero panel">
              <div><span className="eyebrow">Scenario-estimated comparison</span><h2>{money(impact.expected_cost_difference_usd)}</h2><p>expected economic-cost difference versus <b>{textValue(impact.comparison_strategy_id)}</b></p></div>
              <div className="impact-verification"><span>Verified realized savings</span><strong>{impact.verified_realized_savings === false ? "NO" : "UNKNOWN"}</strong><small>Never presented as realized enterprise evidence</small></div>
            </section>
            <div className="impact-grid">
              <article><span>01</span><h2>Procurement continuity</h2><p>Quantifies late-delivery and capacity-shortfall exposure before a charter posture is selected.</p><b>{percent(decision.shortfallProbability)} scenario shortfall risk</b></article>
              <article><span>02</span><h2>Foreign-exchange discipline</h2><p>Separates USD-denominated scenario exposure from any unsupported INR conversion or savings claim.</p><b>{money(impact.fixed_usd_exposure_difference)} fixed-exposure difference</b></article>
              <article><span>03</span><h2>Transparent governance</h2><p>Preserves authoritative facts, assumptions and unknowns from source through decision ledger.</p><b>{number(decision.scenarioCount, 0)} reproducible futures</b></article>
              <article><span>04</span><h2>Industrial competitiveness</h2><p>Compares cost, tail risk and service outcomes on common simulated futures rather than narrative intuition.</p><b>{number(impact.expected_waiting_days_difference, 1)} days waiting difference</b></article>
            </div>
            <div className="impact-footer">
              <div><span>System boundary</span><b>Forecast distribution → optimizer → FIX / WAIT / PARTIAL FIX</b></div>
              <Link className="primary-button" href="/war-room">Stress the recommendation →</Link>
            </div>
          </div>
        );
      }}
    </PageState>
  );
}
