"use client";

import Link from "next/link";
import Image from "next/image";
import localFont from "next/font/local";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { useDemo } from "@/components/demo-provider";
import { presentationMode } from "@/lib/demo-model.mjs";
import { record, records, textValue } from "@/lib/demo-ui";
import { useOperator } from "./operator-provider";
import { ModeBar, OperatorEvidence } from "./operator-views";
import productStyles from "./operator.module.css";
import styles from "./operations.module.css";

const operationsSans = localFont({
  src: "./landing/fonts/SourceSans3VF-Upright.woff2",
  variable: "--font-operations",
  weight: "200 900",
  style: "normal",
  display: "swap",
  preload: true,
});

const NAVIGATION = [
  { href: "/freight-forecast", label: "Freight Forecast", code: "01" },
  { href: "/mission-control", label: "Mission Control", code: "02" },
  { href: "/decision", label: "Charter Decision", code: "03" },
  { href: "/war-room", label: "War Room", code: "04" },
  { href: "/intelligence", label: "Intelligence", code: "05" },
  { href: "/impact", label: "India Impact", code: "06" },
];

function EvidenceDrawer({ close }: { close: () => void }) {
  const { data } = useDemo();
  const { mode: productMode } = useOperator();
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { dialog.current?.showModal(); }, []);
  const inputs = records(data?.referenceCase.classified_inputs);
  const observed = inputs.filter(
    (item) => item.classification === "AUTHORITATIVE_OBSERVED",
  );
  const assumptions = inputs.filter(
    (item) => item.classification === "SCENARIO_ASSUMPTION",
  );
  const unknown = inputs.filter((item) => item.classification === "UNKNOWN");

  return (
    <dialog ref={dialog} className={`drawer-scrim ${productStyles.dialog}`} aria-label="Evidence and provenance" onCancel={close} onClick={e => { if (e.target === e.currentTarget) close(); }}>
      <aside
        aria-label="Evidence and provenance"
        className="evidence-drawer"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <div className="drawer-head">
          <div>
            <span className="eyebrow">Evidence register</span>
            <h2>What is fact, assumption, or unknown?</h2>
          </div>
          <button className="icon-button" onClick={close} aria-label="Close evidence drawer">
            ×
          </button>
        </div>
        {productMode !== "REFERENCE DEMO" ? <OperatorEvidence /> : <>
        <div className="evidence-summary" aria-label="Evidence classification totals">
          <span><b>{observed.length}</b> observed</span>
          <span><b>{assumptions.length}</b> assumptions</span>
          <span><b>{unknown.length}</b> unknown</span>
        </div>
        <div className="drawer-list">
          {inputs.map((item) => {
            const provenance = record(item.provenance);
            const url = typeof provenance.source_url === "string" ? provenance.source_url : null;
            return (
              <article className="evidence-item" key={textValue(item.input_id)}>
                <div className="evidence-item-head">
                  <span className={`source-badge ${String(item.classification).toLowerCase()}`}>
                    {textValue(item.classification)}
                  </span>
                  <span>{textValue(provenance.quality_class)}</span>
                </div>
                <h3>{textValue(item.label)}</h3>
                <p>{textValue(item.value_description, "Explicitly unresolved")}</p>
                {url ? (
                  <a href={url} target="_blank" rel="noreferrer">
                    {textValue(provenance.publisher, "Open source")} ↗
                  </a>
                ) : (
                  <small>{textValue(provenance.notes, "No external source claimed")}</small>
                )}
              </article>
            );
          })}
        </div>
        </>}
      </aside>
    </dialog>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { mode: productMode, result: operatorResult } = useOperator();
  const { data, status } = useDemo();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const evidenceButton = useRef<HTMLButtonElement>(null);
  const closeDrawer = () => {
    setDrawerOpen(false);
    requestAnimationFrame(() => evidenceButton.current?.focus());
  };
  const mode = presentationMode(data?.dataMode ?? "REFERENCE_ARTIFACT_FALLBACK");

  return (
    <div className={`app-frame ${styles.interface} ${operationsSans.variable}`}>
      <a className="skip-link" href="#main-content">Skip to main content</a>
      <aside className={`sidebar ${productStyles.navigation}`}>
        <Link className="brand" href="/" aria-label="TideForge home">
          {/* The official LandFree-derived TideForge wordmark remains the visual anchor. */}
          <Image
            src="/landfree/images/tideforge-wordmark.svg"
            alt="TideForge"
            width={169}
            height={34}
            priority
          />
          <span>SIH26006</span>
        </Link>
        <nav aria-label="Primary navigation">
          {NAVIGATION.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                className={active ? "nav-link active" : "nav-link"}
                href={item.href}
                key={item.href}
                aria-current={active ? "page" : undefined}
              >
                <span>{item.code}</span><span className="nav-label">{item.label}</span>
              </Link>
            );
          })}
        </nav>
        <div className="sidebar-foot">
          <span>Ministry of Steel</span>
          <b>Freight forecasting prototype</b>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div className="topbar-context">
            <span className="pulse-dot" aria-hidden="true" />
            <span>{productMode === "REFERENCE DEMO" ? "TF-RC01" : productMode}</span>
            <span>{productMode === "REFERENCE DEMO" ? "DBCT / Hay Point → Paradip" : "Governed decision support"}</span>
          </div>
          <div className="topbar-actions">
            <span className={`connection-badge ${mode.tone}`}>
              {productMode === "REFERENCE DEMO" ? (status === "loading" ? "Connecting…" : mode.label) : "Default governed mode"}
            </span>
            <button ref={evidenceButton} className="evidence-button" aria-expanded={drawerOpen} onClick={() => setDrawerOpen(true)}>
              Evidence <span>{productMode === "REFERENCE DEMO" ? (data ? records(data.referenceCase.classified_inputs).length : "—") : (operatorResult?.evidence_references.length ?? "—")}</span>
            </button>
          </div>
        </header>
        <ModeBar /><main id="main-content" tabIndex={-1}>{children}</main>
      </div>
      {drawerOpen ? <EvidenceDrawer close={closeDrawer} /> : null}
    </div>
  );
}
