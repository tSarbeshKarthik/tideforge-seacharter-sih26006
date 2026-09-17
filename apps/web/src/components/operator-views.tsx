"use client";
import { useState } from "react";
import { usePathname } from "next/navigation";
import type {
  PlannerRiskMetrics,
  PlannerPlanAlternative,
  PlannerScenarioVariable,
} from "@tideforge/domain";
import {
  CLASSES,
  COMPONENTS,
  type Draft,
  type Receipt,
} from "@/lib/operator-types";
import { useOperator } from "./operator-provider";
import styles from "./operator.module.css";

const label = (s: string) => s.replaceAll("_", " ");
const num = (v: number | null | undefined, suffix = "") =>
  v == null
    ? "Unavailable"
    : `${v.toLocaleString(undefined, { maximumFractionDigits: 2 })}${suffix}`;
const pct = (v: number | undefined) =>
  v == null ? "Unavailable" : num(v * 100, "%");
function Status({ value }: { value: string }) {
  return (
    <span className={styles.status} data-state={value}>
      {label(value)}
    </span>
  );
}
function Panel({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className={styles.panel}>
      <h2>{title}</h2>
      {children}
    </section>
  );
}
function Details({ title, value }: { title: string; value: unknown }) {
  return (
    <details>
      <summary>{title}</summary>
      <pre>{JSON.stringify(value, null, 2)}</pre>
    </details>
  );
}
function Metric({ name, value }: { name: string; value: string }) {
  return (
    <div className={styles.metric}>
      <span>{name}</span>
      <strong>{value}</strong>
    </div>
  );
}

export function ModeBar() {
  const { mode, setMode } = useOperator();
  return (
    <div className={styles.modes} role="group" aria-label="Product mode">
      <button
        aria-pressed={mode === "OPERATOR PLANNING"}
        onClick={() => setMode("OPERATOR PLANNING")}
      >
        Operator planning
      </button>
      <button
        aria-pressed={mode === "REFERENCE DEMO"}
        onClick={() => setMode("REFERENCE DEMO")}
      >
        Load TF-RC01 Reference Demo
      </button>
      <button
        aria-pressed={mode === "RESEARCH / EVIDENCE"}
        onClick={() => setMode("RESEARCH / EVIDENCE")}
      >
        Research / evidence
      </button>
    </div>
  );
}

function OperatorForm() {
  const { draft: d, edit, sources, run, status } = useOperator();
  function input(
    key: keyof Draft,
    name: string,
    type = "text",
    required = false,
  ) {
    return (
      <label key={key}>
        {name}
        <input
          type={type}
          required={required}
          value={String(d[key])}
          onChange={(e) => edit({ [key]: e.target.value })}
          {...(type === "number" ? { min: "0", step: "any" } : {})}
        />
      </label>
    );
  }
  return (
    <Panel title="Your procurement requirement">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void run("readiness");
        }}
      >
        <div className={styles.grid}>
          <label>
            Cargo type
            <select
              value={d.commodity}
              onChange={(e) => edit({ commodity: e.target.value })}
            >
              {[
                "COKING_COAL",
                "PCI_COAL",
                "THERMAL_COAL",
                "IRON_ORE_FINES",
                "IRON_ORE_PELLETS",
                "LIMESTONE",
                "DOLOMITE",
              ].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          {input("quantity", "Total cargo (wet metric tonnes)", "number", true)}
          <label>
            Origin
            <select
              value={d.origin}
              onChange={(e) => edit({ origin: e.target.value })}
            >
              {sources?.locations
                .filter((x) => x.roles.includes("ORIGIN"))
                .map((x) => (
                  <option key={x.location_id} value={x.location_id}>
                    {x.name}
                  </option>
                ))}
            </select>
          </label>
          <label>
            Destination
            <select
              value={d.destination}
              onChange={(e) => edit({ destination: e.target.value })}
            >
              {sources?.locations
                .filter((x) => x.roles.includes("DESTINATION"))
                .map((x) => (
                  <option key={x.location_id} value={x.location_id}>
                    {x.name}
                    {x.kind === "UNRESOLVED_AREA"
                      ? " — unresolved maritime area"
                      : ""}
                  </option>
                ))}
            </select>
          </label>
        </div>
        <div className={styles.grid}>
          {[d.origin, d.destination].map((id) => {
            const loc = sources?.locations.find((x) => x.location_id === id);
            return loc ? (
              <p key={id}>
                <b>{loc.name}</b> · <Status value={loc.readiness_status} />
                <br />
                {label(loc.evidence_status)}. {loc.notes}
              </p>
            ) : (
              <p key={id}>
                Location registry unavailable. Retry the source service.
              </p>
            );
          })}
        </div>
        <fieldset>
          <legend>Timing</legend>
          <div className={styles.grid}>
            {input("asOf", "As-of / fixing date", "date", true)}
            {input("horizonStart", "Contract horizon start", "date", true)}
            {input("horizonEnd", "Contract horizon end", "date", true)}
            {input("shipmentStart", "Shipment window start", "date", true)}
            {input("shipmentEnd", "Shipment window end", "date", true)}
            {input("reviewDates", "Review dates (comma separated YYYY-MM-DD)")}
          </div>
        </fieldset>
        <fieldset>
          <legend>Permitted vessel classes</legend>
          <div className={styles.checks}>
            {CLASSES.map((c) => (
              <label key={c}>
                <input
                  type="checkbox"
                  checked={d.classes.includes(c)}
                  onChange={(e) =>
                    edit({
                      classes: e.target.checked
                        ? [...d.classes, c]
                        : d.classes.filter((x) => x !== c),
                    })
                  }
                />
                {label(c)}
              </label>
            ))}
          </div>
        </fieldset>
        <div className={styles.grid}>
          <label>
            Risk preference
            <select
              value={d.risk}
              onChange={(e) => edit({ risk: e.target.value })}
            >
              {["COST_FOCUSED", "BALANCED", "SUPPLY_SECURITY"].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          {input(
            "tailWeight",
            "Economic tail-risk weight (declared preference)",
            "number",
            true,
          )}
          {input("quantityStep", "Quantity grid step (MT)", "number", true)}
          {input("maxVoyages", "Maximum voyages (1–12)", "number", true)}
        </div>
        <p>
          Risk preference is a stated objective. The explicit weight controls
          the economic-tail penalty; no hidden risk-profile mapping is applied.
          Missing evidence remains unknown.
        </p>
        <details>
          <summary>Commercial scope & parcel constraints</summary>
          <div className={styles.grid}>
            {input("minParcel", "Minimum parcel (MT)", "number")}
            {input("maxParcel", "Maximum parcel (MT)", "number")}
            {input(
              "loadingDates",
              "Loading dates (comma separated YYYY-MM-DD)",
            )}
            <label>
              Commercial perspective
              <select
                value={d.perspective}
                onChange={(e) => edit({ perspective: e.target.value })}
              >
                {["CHARTERER", "OWNER_OPERATOR", "WHOLE_SYSTEM_ANALYTICAL"].map(
                  (x) => (
                    <option key={x}>{x}</option>
                  ),
                )}
              </select>
            </label>
            {COMPONENTS.map((c) => (
              <label key={c}>
                {label(c)}
                <select
                  value={d.treatments[c]}
                  onChange={(e) =>
                    edit({
                      treatments: { ...d.treatments, [c]: e.target.value },
                    })
                  }
                >
                  {[
                    "UNKNOWN",
                    "SEPARATE",
                    "INCLUDED_IN_FREIGHT",
                    "EXCLUDED",
                  ].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
            ))}
          </div>
          <p>
            Cost treatment requires supporting evidence before operational use.
            Supply an exact parcel (equal minimum/maximum), or a one-voyage
            constraint, for a scoped pre-plan rate assessment. Repeated SPOT is
            compared with the short-/medium-term COA offers you supply.
          </p>
        </details>
        <details>
          <summary>
            Advanced evidence, vessels, inventory & contract offers
          </summary>
          <p>
            Optional typed JSON: vessels (including particulars and starting
            positions), alternative_routes, offers, costs, cargo_schedule,
            inventory_requirements, delivery_requirements, number_of_voyages,
            operator_evidence, commercial_basis, policy, scenarios,
            spot_fixation_fractions. Supply source references and availability
            dates; never substitute invented operational facts. Offers define
            the contract alternatives to evaluate.
          </p>
          <label>
            Advanced planning inputs (JSON)
            <textarea
              spellCheck={false}
              value={d.advanced}
              onChange={(e) => edit({ advanced: e.target.value })}
            />
          </label>
          <a
            href="/api/tideforge/planning-schema"
            target="_blank"
            rel="noreferrer"
          >
            Open typed input schema and field constraints ↗
          </a>
        </details>
        <div className={styles.actions}>
          <button
            className={styles.primary}
            type="submit"
            disabled={status === "loading" || !sources}
          >
            Check readiness
          </button>
        </div>
      </form>
    </Panel>
  );
}

function ReadinessPanel() {
  const { readiness, result, run, status } = useOperator();
  const checks = readiness?.readiness;
  const names: Record<string, string> = {
    operator_request_validity: "Request",
    route_rate_data: "Freight data",
    route_rate_model: "Freight model",
    origin_operational_evidence: "Origin evidence",
    destination_operational_evidence: "Destination evidence",
    vessel_class_evidence: "Vessel evidence",
    voyage_economic_inputs: "Economics",
    contract_inputs: "Contract",
    optimization_readiness: "Optimization",
    execution_readiness: "Execution",
  };
  return (
    <Panel title="Readiness, before a decision">
      {!checks && !result ? (
        <p>
          Check readiness to inspect the actual backend evidence for this
          requirement. No result has been computed.
        </p>
      ) : null}
      <div className={styles.grid}>
        {checks &&
          Object.entries(names).map(([key, name]) => {
            const c = checks[key] as {
              status?: string;
              detail?: string;
              reason?: string;
            };
            return (
              <article key={key}>
                <h3>{name}</h3>
                <Status value={c?.status ?? "UNKNOWN"} />
                <p>{c?.detail ?? c?.reason}</p>
              </article>
            );
          })}
        <article>
          <h3>Route evidence</h3>
          <Status
            value={
              result?.candidates.length &&
              result.candidates.every((c) => c.route_distance_nm != null)
                ? "AVAILABLE_EVIDENCE"
                : "UNKNOWN"
            }
          />
          <p>
            Source-backed maritime distance is required; country and unresolved
            area identities do not imply a route.
          </p>
        </article>
      </div>
      {readiness?.errors.map((e) => (
        <p role="alert" key={e}>
          {e}
        </p>
      ))}
      {checks ? (
        <div className={styles.actions}>
          <button
            className={styles.primary}
            disabled={status === "loading"}
            onClick={() => void run("plan")}
          >
            Evaluate plan
          </button>
          <button
            disabled={status === "loading"}
            onClick={() => void run("commit")}
          >
            Evaluate & save decision record
          </button>
        </div>
      ) : null}
      <p>
        Saving records the outcome, including a blocked outcome. It never grants
        booking or operational clearance.
      </p>
    </Panel>
  );
}

function ForecastPanel() {
  const { readiness, result } = useOperator();
  const forecasts =
    readiness?.forecasts ??
    result?.candidates.flatMap((c) => [...(c.forecasts ?? [])]) ??
    [];
  return (
    <Panel title="Commercial route rate">
      <span className="eyebrow">USD / MT · governed fixture evidence</span>
      {!forecasts.length ? (
        <>
          <h3>Approved model & scoped parcel required</h3>
          <p>
            Route-specific commercial freight forecast requires an approved
            historical fixture-rate model for this scope. Check readiness; no
            index-to-rate conversion is performed.
          </p>
        </>
      ) : (
        forecasts.map((f, i) => (
          <article key={`${f.forecast_id}-${i}`}>
            <h3>
              {label(f.request.vessel_class)} · {f.request.origin_location_id} →{" "}
              {f.request.destination_location_id}
            </h3>
            <Status value={f.status} />
            <div className={styles.grid}>
              <Metric
                name="Point estimate USD/MT"
                value={num(f.point_estimate_usd_per_mt)}
              />
              <Metric
                name="P10 / P50 / P90 (calibrated only)"
                value={
                  f.interval_status === "CALIBRATED"
                    ? [f.p10_usd_per_mt, f.p50_usd_per_mt, f.p90_usd_per_mt]
                        .map((x) => num(x))
                        .join(" / ")
                    : "Unavailable"
                }
              />
            </div>
            <p>
              {f.interval_reason} {f.ood_warnings.join(" · ")}
            </p>
            <dl>
              <dt>Fixing window</dt>
              <dd>
                {f.request.fixing_horizon_start} →{" "}
                {f.request.fixing_horizon_end}
              </dd>
              <dt>Laycan</dt>
              <dd>
                {f.request.shipment_window_start} →{" "}
                {f.request.shipment_window_end}
              </dd>
              <dt>Model / version</dt>
              <dd>
                {f.model_id ?? "MODEL REQUIRED"} /{" "}
                {f.model_version ?? "Unavailable"}
              </dd>
              <dt>Data cutoff</dt>
              <dd>{f.training_cutoff ?? "Unavailable"}</dd>
              <dt>Segment support</dt>
              <dd>
                {f.segment_support_status} · {f.observation_support}{" "}
                observations
              </dd>
              <dt>Rights</dt>
              <dd>{f.rights_status}</dd>
            </dl>
            <Details
              title="Forecast provenance & blocked reasons"
              value={{
                evidence: f.evidence,
                feature_version: f.feature_set_version,
                reasons: f.blocked_reasons,
              }}
            />
          </article>
        ))
      )}
      <details>
        <summary>Market freight signal — separate research evidence</summary>
        <p>
          H14 historical market-index evidence is available in Research /
          evidence. HSI, SI, PI and CI are index points, never route-specific
          USD/MT. No commercial model accuracy is claimed without real
          out-of-sample fixture validation.
        </p>
      </details>
    </Panel>
  );
}
function Risk({ risk }: { risk: PlannerRiskMetrics }) {
  return (
    <>
      <div className={styles.grid}>
        <Metric
          name="Expected economic cost (USD)"
          value={num(risk.expected_economic_cost_usd)}
        />
        <Metric
          name="Cost / delivered tonne (USD/MT)"
          value={num(risk.expected_cost_per_delivered_tonne)}
        />
        <Metric
          name="Economic cost CVaR95 (USD)"
          value={num(risk.economic_cost_cvar95_usd)}
        />
        <Metric
          name="Monetized loss CVaR95 (USD)"
          value={num(risk.monetized_loss_cvar95_usd)}
        />
        <Metric
          name="Shortfall frequency"
          value={pct(risk.shortfall_probability)}
        />
        <Metric
          name="Late delivery frequency"
          value={pct(risk.late_delivery_probability)}
        />
        <Metric
          name="Expected waiting / idle (days)"
          value={`${num(risk.expected_waiting_days)} / ${num(risk.expected_idle_days)}`}
        />
      </div>
      <p>
        CVaR95: average outcome in the worst 5% of simulated cases. Frequencies:{" "}
        {label(risk.frequency_interpretation)}. Monetized consequences require
        explicit penalty assumptions.
      </p>
    </>
  );
}
function Recommendation() {
  const { result, draft } = useOperator();
  const r = result?.recommendation;
  return (
    <Panel title="Procurement outcome">
      <p>
        {draft.quantity || "Quantity required"} MT · {label(draft.commodity)} ·{" "}
        {draft.origin} → {draft.destination}
        <br />
        Shipment {draft.shipmentStart || "—"} → {draft.shipmentEnd || "—"}
      </p>
      <Status value={result?.status ?? "NOT_EVALUATED"} />
      {r ? (
        <>
          <h3>
            {label(r.action)} · {label(r.contract_structure)}
          </h3>
          <div className={styles.grid}>
            <Metric name="Price fixed" value={pct(r.price_fixation_fraction)} />
            <Metric
              name="Capacity secured"
              value={pct(r.capacity_coverage_fraction)}
            />
            <Metric
              name="Residual SPOT exposure"
              value={pct(r.residual_spot_exposure_fraction)}
            />
          </div>
          <p>
            Vessel classes:{" "}
            {[...new Set(r.voyages.map((v) => v.vessel_class))].join(", ")}.
            Review dates:{" "}
            {[...new Set(r.voyages.map((v) => v.spot_review_date))].join(", ")}
          </p>
          <Risk risk={r.risk} />
        </>
      ) : (
        <>
          <h3>
            No recommendation {result ? "— see blockers below" : "computed"}
          </h3>
          <p>
            A missing model, vessel or commercial input cannot become a charter
            instruction.
          </p>
        </>
      )}
      <ul>
        {result?.blocked_reasons.map((x) => (
          <li key={x}>{label(x)}</li>
        ))}
      </ul>
      {result && (
        <p>
          Solver: {label(result.solver.status)}. Booking clearance: not granted.
        </p>
      )}
    </Panel>
  );
}
function Candidates() {
  const { result, draft } = useOperator();
  return (
    <Panel title="Vessel & port comparison">
      <p>
        Analytical feasibility ≠ terminal booking/operational clearance.
        Maritime distances are analytical approximations, not certified
        navigational passage plans.
      </p>
      {!result?.candidates.length ? (
        <div className={styles.grid}>
          {draft.classes.map((c) => (
            <article key={c}>
              <h3>{label(c)}</h3>
              <Status value="INPUT_REQUIRED" />
              <p>
                Supply vessel particulars and evaluate the plan to see
                constraint-level results.
              </p>
            </article>
          ))}
        </div>
      ) : (
        result.candidates.map((c) => (
          <article
            key={c.candidate_id}
            className={
              result.recommendation?.voyages.some(
                (v) => v.candidate_id === c.candidate_id,
              )
                ? styles.recommended
                : undefined
            }
          >
            <h3>
              {label(c.vessel_class)} · {c.vessel_id ?? "Vessel input required"}
            </h3>
            <Status value={c.feasibility.status} />
            <p>
              {c.route.origin_location_id} → {c.route.destination_location_id} ·{" "}
              {c.profile_kind}
            </p>
            {result.recommendation?.voyages.some(
              (v) => v.candidate_id === c.candidate_id,
            ) ? (
              <p>
                <b>Included in recommended analytical plan</b>
              </p>
            ) : null}
            <div className={styles.grid}>
              <Metric
                name="Parcel (MT)"
                value={num(c.parcel.cargo_carried_mt)}
              />
              <Metric
                name="Voyages required"
                value={num(c.parcel.number_of_voyages)}
              />
              <Metric
                name="Residual cargo / unused capacity (MT)"
                value={`${num(c.parcel.residual_requirement_mt)} / ${num(c.parcel.unused_capacity_mt)}`}
              />
              <Metric
                name="Route distance (NM)"
                value={num(c.route_distance_nm)}
              />
            </div>
            <p>
              Economics {c.economics_status} · Forecast{" "}
              {label(c.forecast_status ?? "NOT_ASSESSED")} · Risk{" "}
              {c.risk_ready ? "ASSESSED" : "INPUT REQUIRED"}. Comparable cost
              and risk are evaluated at the plan level below, including all
              selected voyages.
            </p>
            <ul>
              {c.blocked_reasons.map((x) => (
                <li key={x}>{label(x)}</li>
              ))}
            </ul>
            <details>
              <summary>Port constraints, particulars & positioning</summary>
              <div className={styles.table}>
                <table>
                  <caption>Constraint evidence</caption>
                  <thead>
                    <tr>
                      <th scope="col">Constraint</th>
                      <th scope="col">Status</th>
                      <th scope="col">Reason / evidence</th>
                    </tr>
                  </thead>
                  <tbody>
                    {c.feasibility.constraints.map((x, i) => (
                      <tr key={i}>
                        <td>{x.name}</td>
                        <td>
                          <Status value={x.status} />
                        </td>
                        <td>
                          {x.reason}
                          <br />
                          {x.evidence_reference}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <h3>Positioning · {label(c.positioning.status)}</h3>
              <p>
                AIS/location does not imply commercial vessel availability.
                Alternative employment is not inferred.
              </p>
              <dl>
                <dt>Starting location</dt>
                <dd>{c.positioning.starting_location ?? "Unknown"}</dd>
                <dt>Position observed at</dt>
                <dd>{c.positioning.position_observed_at ?? "Unknown"}</dd>
                <dt>Ballast distance / duration</dt>
                <dd>
                  {num(c.positioning.distance_nm, " NM")} /{" "}
                  {num(c.positioning.ballast_days, " days")}
                </dd>
                <dt>Ballast cost</dt>
                <dd>{num(c.positioning.ballast_cost_usd, " USD")}</dd>
                <dt>Available at loading</dt>
                <dd>{c.positioning.available_at_loading ?? "Unknown"}</dd>
                <dt>Idle days / cost</dt>
                <dd>
                  {num(c.positioning.idle_days)} /{" "}
                  {num(c.positioning.idle_cost_usd, " USD")}
                </dd>
              </dl>
              <Details
                title="Particulars, conditions & source evidence"
                value={{
                  particulars: c.vessel_particulars,
                  conditions: c.feasibility.conditions,
                  evidence: c.evidence,
                  route_evidence: c.route_evidence,
                  route_label: c.route_label,
                  positioning: c.positioning,
                }}
              />
            </details>
          </article>
        ))
      )}
    </Panel>
  );
}
function Schedule({ alternative }: { alternative: PlannerPlanAlternative }) {
  const { request } = useOperator();
  return (
    <>
      <h3>Multi-voyage schedule</h3>
      <div className={styles.table}>
        <table>
          <caption>
            {label(alternative.contract_structure)} · expected modeled timing
          </caption>
          <thead>
            <tr>
              {[
                "Voyage / vessel",
                "Parcel MT",
                "Route",
                "Loading → arrival",
                "Cycle end",
                "Review date",
                "Contract",
              ].map((x) => (
                <th scope="col" key={x}>
                  {x}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {alternative.voyages.map((v, i) => (
              <tr key={v.voyage_id}>
                <td>
                  {i + 1} · {v.vessel_class}
                  <br />
                  {v.vessel_id}
                </td>
                <td>{num(v.cargo_mt)}</td>
                <td>
                  {v.route.origin_location_id} →{" "}
                  {v.route.destination_location_id}
                </td>
                <td>
                  {v.loading_date} → {v.arrival_date}
                </td>
                <td>{v.cycle_end}</td>
                <td>{v.spot_review_date}</td>
                <td>
                  {v.contract_offer_id ?? "Repeated SPOT"}
                  <br />
                  {num(v.contract_quantity_mt, " MT")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {request?.cargo_schedule ||
      request?.procurement.inventory_requirements ? (
        <>
          <p>
            Expected shortfall{" "}
            {num(alternative.risk.expected_shortfall_mt, " MT")} · storage
            violation frequency{" "}
            {pct(alternative.risk.storage_violation_probability)}. These are
            scenario aggregates, not an invented daily inventory series.
          </p>
          <Details
            title="Supplied inventory / delivery obligations"
            value={{
              schedule: request.cargo_schedule,
              inventory: request.procurement.inventory_requirements,
              deliveries: request.procurement.delivery_requirements,
            }}
          />
        </>
      ) : (
        <p>Inventory profile unavailable — no inventory inputs supplied.</p>
      )}
    </>
  );
}
function Contracts() {
  const { result, draft } = useOperator();
  return (
    <Panel title="Contract structure & fixation">
      <p>
        Freight forecast → market-entry timing / uncertainty → SPOT vs
        multi-voyage comparison → fixation exposure → FIX / WAIT / PARTIAL FIX.
      </p>
      <h3>Price fixed ≠ capacity secured</h3>
      <p>
        A floating-price Contract of Affreightment (COA) / multi-voyage contract
        can secure capacity without fixing freight price.
      </p>
      <p>
        <b>SPOT:</b> Single-voyage exposure at prevailing market terms.
        Flexible, but exposed to repeated short-term freight volatility.
      </p>
      <p>
        <b>COA / multi-voyage:</b> An agreed cargo quantity carried across
        multiple voyages or over a defined period, improving capacity and cost
        predictability when economically justified.
      </p>
      <p>
        TideForge evaluates when repeated spot chartering should remain optimal
        and when short- or medium-term multi-voyage coverage becomes preferable.
        Contract horizon: {draft.horizonStart || "Input required"} →{" "}
        {draft.horizonEnd || "Input required"}.
      </p>
      <div className={styles.grid}>
        {[
          "REPEATED_SPOT",
          "SHORT_TERM_COA",
          "MEDIUM_TERM_COA",
          "PARTIAL_COVERAGE",
        ].map((kind) => (
          <article key={kind}>
            <h3>{label(kind)}</h3>
            <Status
              value={
                result?.alternatives.some((a) => a.contract_structure === kind)
                  ? "EVALUATED"
                  : "INPUT_REQUIRED"
              }
            />
          </article>
        ))}
      </div>
      {result?.alternatives.map((a) => (
        <details
          key={a.alternative_id}
          className={
            result.recommendation?.alternative_id === a.alternative_id
              ? styles.recommended
              : undefined
          }
        >
          <summary>
            {result.recommendation?.alternative_id === a.alternative_id
              ? "Recommended · "
              : ""}
            {label(a.action)} · {label(a.contract_structure)} ·{" "}
            {num(a.risk.expected_economic_cost_usd, " USD")}
          </summary>
          <p>
            Price fixed {pct(a.price_fixation_fraction)} · capacity secured{" "}
            {pct(a.capacity_coverage_fraction)} · residual SPOT{" "}
            {pct(a.residual_spot_exposure_fraction)}. {a.voyages.length}{" "}
            voyages.
          </p>
          <Risk risk={a.risk} />
          <Schedule alternative={a} />
          <Details
            title="Cost components & unresolved terms"
            value={{ economics: a.economics, unresolved: a.unresolved_reasons }}
          />
        </details>
      ))}
      {!result?.alternatives.length && (
        <p>
          No comparable alternatives yet. Approved rates, vessel evidence and
          complete contract terms are required; COA is never forced to win.
        </p>
      )}
      {result?.recommendation && (
        <Schedule alternative={result.recommendation} />
      )}
    </Panel>
  );
}

function WarRoom() {
  const { request, result, stress, run, status, clearStress } = useOperator();
  const [dimension, setDimension] =
    useState<PlannerScenarioVariable["dimension"]>("FREIGHT_MULTIPLIER");
  const [values, setValues] = useState("");
  const [probabilities, setProbabilities] = useState("");
  const [error, setError] = useState<string | null>(null);
  async function evaluate() {
    setError(null);
    const config = request?.scenarios;
    if (!request || !config || !result) {
      setError(
        "Evaluate a base plan with an explicitly evidenced scenario configuration first (advanced inputs). Its seed, count and existing evidence are preserved.",
      );
      return;
    }
    const parse = (s: string) =>
      s.split(",").map((x) => (x.trim() ? Number(x) : NaN));
    const v = parse(values),
      p = parse(probabilities);
    if (
      !v.length ||
      v.some((x) => !Number.isFinite(x)) ||
      p.some((x) => !Number.isFinite(x) || x < 0) ||
      v.length !== p.length ||
      Math.abs(p.reduce((a, b) => a + b, 0) - 1) > 1e-8
    ) {
      setError(
        "Supply finite values and matching nonnegative probabilities that sum to 1.",
      );
      return;
    }
    const existing = config.variables?.find((x) => x.dimension === dimension);
    const evidence = existing?.evidence ?? config.deterministic_assumption;
    if (!evidence) {
      setError(
        "Provide evidence for this stress dimension in the advanced scenario configuration.",
      );
      return;
    }
    await run("scenarios", {
      ...config,
      dependence_calibration: "ASSUMPTION",
      variables: [
        ...(config.variables ?? []).filter((x) => x.dimension !== dimension),
        {
          variable_id: existing?.variable_id ?? `stress-${dimension}`,
          dimension,
          date_from: request.procurement.as_of.slice(0, 10),
          date_to: request.procurement.contract_horizon_end,
          values: v,
          probabilities: p,
          dependence_group: existing?.dependence_group ?? "operator-stress",
          calibration: "STRESS",
          evidence: { ...evidence, assumption: true },
        },
      ],
    });
  }
  return (
    <Panel title="War Room V2">
      <p>
        Manual stress probabilities are assumptions, never forecast confidence.
        Unconfigured dimensions retain their declared baseline. Comparisons use
        the backend’s common scenario draws.
      </p>
      <div className={styles.grid}>
        <label>
          Stress dimension
          <select
            value={dimension}
            onChange={(e) => {
              clearStress();
              setDimension(e.target.value as typeof dimension);
            }}
          >
            {[
              "FREIGHT_MULTIPLIER",
              "BUNKER_MULTIPLIER",
              "WAITING_DAYS",
              "PRODUCTIVITY_MULTIPLIER",
              "AVAILABILITY_FRACTION",
              "DELAY_DAYS",
              "DEMAND_MULTIPLIER",
              "DISRUPTION_DAYS",
            ].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </label>
        <label>
          Ordered outcomes (comma separated)
          <input
            value={values}
            onChange={(e) => {
              clearStress();
              setValues(e.target.value);
            }}
          />
        </label>
        <label>
          Probabilities (sum to 1)
          <input
            value={probabilities}
            onChange={(e) => {
              clearStress();
              setProbabilities(e.target.value);
            }}
          />
        </label>
      </div>
      <div className={styles.actions}>
        <button disabled={status === "loading"} onClick={() => void evaluate()}>
          Evaluate declared stress
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
      {result && (
        <Details
          title="Base scenarios, dependence & convergence"
          value={result.scenarios}
        />
      )}
      {stress && (
        <>
          <h3>Stress outcome · {label(stress.status)}</h3>
          <p>
            Base:{" "}
            {result?.recommendation
              ? label(result.recommendation.action)
              : "No recommendation"}{" "}
            → Stress:{" "}
            {stress.recommendation
              ? label(stress.recommendation.action)
              : "No recommendation"}
          </p>
          <p>
            Seed {stress.scenarios.seed ?? "Unavailable"} ·{" "}
            {stress.scenarios.scenario_count} scenarios ·{" "}
            {label(stress.scenarios.calibration_status)}
          </p>
          {stress.recommendation && <Risk risk={stress.recommendation.risk} />}
          <ul>
            {stress.blocked_reasons.map((x) => (
              <li key={x}>{label(x)}</li>
            ))}
          </ul>
          <Details
            title="Stress evidence & deterministic explanation"
            value={{
              scenarios: stress.scenarios,
              explanation: stress.explanation,
              fingerprint: stress.input_fingerprint,
            }}
          />
        </>
      )}
    </Panel>
  );
}
export function OperatorEvidence() {
  const { result, sources, sourceError, loadSources, record } = useOperator();
  return (
    <div className={styles.product}>
      <Panel title="Sources & evidence readiness">
        {sourceError && (
          <p role="alert">
            {sourceError}{" "}
            <button onClick={loadSources}>Retry source service</button>
          </p>
        )}
        <div className={styles.grid}>
          {sources?.sources.map((s) => (
            <article key={s.group}>
              <h3>{label(s.group)}</h3>
              <Status value={s.status} />
              <p>{s.note}</p>
            </article>
          ))}
        </div>
        <p>
          No live fixtures, AIS, weather or congestion connection is claimed.
          Reference sources and historical research are distinct from
          operational evidence.
        </p>
        {sources && (
          <Details
            title="All planning locations & evidence status"
            value={sources.locations}
          />
        )}
      </Panel>
      {result && (
        <Panel title="Why this outcome?">
          <ul>
            {result.explanation.map((x, i) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
          <h3>What could change the recommendation?</h3>
          {result.break_even.length ? (
            result.break_even.map((b) => (
              <article key={b.alternative_id}>
                <p>
                  {b.alternative_id}: uniform cost reduction{" "}
                  {num(b.uniform_economic_cost_reduction_usd, " USD")} (
                  {num(b.reduction_per_tonne_usd, " USD/MT")}); fixed COA
                  premium to tie{" "}
                  {num(b.winner_fixed_coa_premium_to_tie_usd_per_mt, " USD/MT")}
                  . {b.interpretation}
                </p>
              </article>
            ))
          ) : (
            <p>
              No calculated break-even is available. Supply the missing
              evidence; no threshold is inferred in the browser.
            </p>
          )}
          <Details
            title="Rejected alternatives & missing evidence"
            value={{
              rejected: result.rejected_alternatives,
              blockers: result.blocked_reasons,
            }}
          />
          <Details
            title="Policy, provenance, versions & fingerprints"
            value={{
              plan_id: result.plan_id,
              input_fingerprint: result.input_fingerprint,
              scenario_fingerprint: result.scenarios.fingerprint,
              methodology: result.methodology,
              policy: result.policy,
              evidence: result.evidence_references,
              assumptions: result.assumptions,
              solver: result.solver,
            }}
          />
        </Panel>
      )}
      <DecisionRecords current={record} />
    </div>
  );
}
function DecisionRecords({ current }: { current: Receipt | null }) {
  const [records, setRecords] = useState<Receipt[]>([]);
  const [id, setId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  async function load(specific: boolean) {
    setLoading(true);
    setError(null);
    setRecords([]);
    try {
      if (specific && !/^[a-zA-Z0-9_-]{1,128}$/.test(id))
        throw new Error("Enter a valid plan or ledger ID.");
      const r = await fetch(
        `/api/tideforge/planning/records${specific ? `/${encodeURIComponent(id)}` : ""}`,
        { signal: AbortSignal.timeout(10000), cache: "no-store" },
      );
      if (!r.ok)
        throw new Error(
          "Decision record unavailable. No durability claim can be made.",
        );
      const data = await r.json();
      setRecords(specific ? [data] : data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Record unavailable");
    } finally {
      setLoading(false);
    }
  }
  return (
    <Panel title="Decision record">
      <p>
        Append-only receipts retain the recorded outcome and verification
        fingerprints. Recomputing requires the original governed inputs; a
        record does not grant operational clearance.
      </p>
      {current && (
        <Details title={`Saved · ${current.plan_id}`} value={current} />
      )}
      <label>
        Plan or ledger ID
        <input value={id} onChange={(e) => setId(e.target.value)} />
      </label>
      <div className={styles.actions}>
        <button disabled={loading} onClick={() => void load(true)}>
          Retrieve decision record
        </button>
        <button disabled={loading} onClick={() => void load(false)}>
          Recent records (10)
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
      {records.map((r) => (
        <article key={r.ledger_id}>
          <h3>{r.plan_id}</h3>
          <p>
            {r.created_at} · {label(r.mode)} ·{" "}
            {r.durable ? "Persisted" : "Not durable"}
          </p>
          <Details
            title="Receipt, model/data versions & output fingerprint"
            value={r}
          />
        </article>
      ))}
    </Panel>
  );
}
function ResearchEvidence() {
  const [evidence, setEvidence] = useState<unknown>(null);
  const [error, setError] = useState<string | null>(null);
  async function load() {
    try {
      const r = await fetch("/api/tideforge/research", {
        signal: AbortSignal.timeout(10000),
      });
      if (!r.ok) throw new Error();
      setEvidence(await r.json());
      setError(null);
    } catch {
      setError(
        "Archived research evidence unavailable. No model result substituted.",
      );
    }
  }
  return (
    <>
      <Panel title="Market freight signal · research evidence">
        <p>
          H14 uses chronological evaluation of historical Panamax index points.
          Its frozen candidates lost to the strongest baseline. This research is
          not a route-rate forecast, SAIL evidence or commercial accuracy claim.
        </p>
        <p>
          v6.4 remains an optional internal research path. v8 governance is
          unchanged; no recovered canonical artifact is claimed. Internal modes
          require explicit server configuration and private evidence.
        </p>
        <button onClick={() => void load()}>
          Inspect archived H14 evaluation
        </button>
        {error && <p role="alert">{error}</p>}
        {evidence !== null && (
          <Details
            title="Archived evaluation and provenance"
            value={evidence}
          />
        )}
      </Panel>
      <OperatorEvidence />
    </>
  );
}
export function ProductView({ children }: { children: React.ReactNode }) {
  const { mode, status, error, sourceError, loadSources, result, draft } =
    useOperator();
  const path = usePathname();
  if (mode === "REFERENCE DEMO") return <>{children}</>;
  const names: Record<string, string> = {
    "/freight-forecast": "Freight Forecast",
    "/mission-control": "Mission Control",
    "/decision": "Charter Decision",
    "/war-room": "War Room",
    "/intelligence": "Intelligence",
    "/impact": "India Impact",
  };
  return (
    <div className={`page ${styles.product}`}>
      <span className="eyebrow">{mode} · SIH26006</span>
      <h1>
        {mode === "RESEARCH / EVIDENCE"
          ? "Research & governance"
          : (names[path] ?? "Operator planning")}
      </h1>
      <p>
        Freight outlook, vessel feasibility and risk-aware procurement for
        India’s bulk imports. Decision support for human review; not an actual
        SAIL charter instruction.
      </p>
      {mode === "RESEARCH / EVIDENCE" ? (
        <ResearchEvidence />
      ) : (
        <>
          {sourceError && (
            <p className={styles.error} role="alert">
              {sourceError} <button onClick={loadSources}>Retry sources</button>
            </p>
          )}
          <div aria-live="polite" aria-atomic="true">
            {status === "loading" ? (
              <p>
                Evaluating this requirement… bounded planning may take up to 120
                seconds.
              </p>
            ) : null}
          </div>
          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}
          {(path === "/freight-forecast" || path === "/mission-control") && (
            <>
              <OperatorForm />
              <ReadinessPanel />
            </>
          )}
          {path === "/freight-forecast" && <ForecastPanel />}
          {path === "/mission-control" && (
            <>
              <Recommendation />
              <Candidates />
              {result?.recommendation && (
                <Panel title="Delivery plan">
                  <Schedule alternative={result.recommendation} />
                </Panel>
              )}
            </>
          )}
          {path === "/decision" && (
            <>
              <Recommendation />
              <Contracts />
              <OperatorEvidence />
            </>
          )}
          {path === "/war-room" && <WarRoom />}
          {path === "/intelligence" && (
            <>
              <Candidates />
              <OperatorEvidence />
            </>
          )}
          {path === "/impact" && (
            <Panel title="India impact · modeled procurement outcomes">
              <p>
                Procurement scope: {draft.quantity || "Not supplied"} MT.
                Custom-plan values below are backend scenario estimates, never
                realized or verified savings. No FX conversion or national
                extrapolation is inferred.
              </p>
              {result?.recommendation ? (
                <Risk risk={result.recommendation.risk} />
              ) : (
                <p>
                  No supported custom-plan impact metrics are available. An
                  approved model and complete operational evidence are required.
                </p>
              )}
            </Panel>
          )}
          {path !== "/freight-forecast" &&
            path !== "/mission-control" &&
            !result && (
              <p>
                Enter a requirement and check readiness on Freight Forecast or
                Mission Control. Use the explicit reference-demo action for the
                frozen synthetic demonstration.
              </p>
            )}
        </>
      )}
    </div>
  );
}
