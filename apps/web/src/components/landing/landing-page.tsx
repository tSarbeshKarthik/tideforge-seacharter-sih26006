import Image from "next/image";
import Link from "next/link";
import localFont from "next/font/local";
import { HeroVisual } from "./hero-visual";
import { HeroMotion } from "./hero-motion";
import { PauseControl } from "./pause-control";
import styles from "./landing.module.css";

const editorialSans = localFont({
  src: "./fonts/SourceSans3VF-Upright.woff2",
  variable: "--font-landing",
  weight: "200 900",
  style: "normal",
  display: "swap",
  preload: true,
});

const capabilities = [
  { name: "Predict", title: "Read the freight signal.", description: "Put Panamax market signals in context with governed forecasting and an explicit baseline fallback.", detail: "Freight-market intelligence", icon: "signal" },
  { name: "Simulate", title: "Explore what could change.", description: "Compare exposure across common freight, vessel, fuel and delay scenarios before committing capacity.", detail: "Uncertainty made explicit", icon: "scenarios" },
  { name: "Decide", title: "See the trade-offs clearly.", description: "Evaluate FIX / WAIT / PARTIAL FIX using expected cost, CVaR95 and Cost of Waiting.", detail: "Evidence-led charter planning", icon: "decision" },
] as const;

const workflow = [
  ["01", "Frame the procurement decision", "Start with the cargo, voyage and timing constraints. Keep supplied facts separate from scenario assumptions."],
  ["02", "Compare the same possible futures", "Evaluate charter strategies against common scenarios, with cost and downside risk visible side by side."],
  ["03", "Review the decision and its evidence", "Inspect the recommendation, exposure and structured explanation in the command center."],
] as const;

function CapabilityIcon({ type }: { type: "signal" | "scenarios" | "decision" }) {
  return <svg viewBox="0 0 32 32" fill="none" aria-hidden="true">
    {type === "signal" ? <><path d="M4 24V8M4 24H28M8 19L14 13L19 16L27 7" /><path d="M22 7H27V12" /></> : type === "scenarios" ? <><path d="M5 16H12M12 16L21 7H27M12 16H27M12 16L21 25H27" /><circle cx="5" cy="16" r="2" /></> : <><rect x="6" y="5" width="20" height="23" rx="3" /><path d="M11 12L13 14L17 10M11 21H21M20 12H22" /></>}
  </svg>;
}

export function LandingPage() {
  return (
    <div className={`${styles.landing} ${editorialSans.variable}`} data-landing>
      <HeroMotion />
      <a className="skip-link" href="#landing-main">Skip to main content</a>
      <header className={styles.header}>
        <Link href="/" aria-label="TideForge home" className={styles.logo}>
          <Image src="/landfree/images/tideforge-wordmark.svg" alt="TideForge" width={169} height={34} priority />
        </Link>
        <nav aria-label="Landing navigation" className={styles.navigation}>
          <a href="#capabilities">The platform</a><a href="#how-it-works">How it works</a>
        </nav>
        <Link href="/mission-control" prefetch={false} className={styles.headerLink}>Open command center</Link>
      </header>
      <main id="landing-main" tabIndex={-1} className={styles.main}>
        <section className={styles.hero} aria-labelledby="hero-heading" data-hero>
          <HeroVisual />
          <div className={styles.copy}>
            <p className={styles.eyebrow}><span aria-hidden="true" /> Maritime decision intelligence</p>
            <h1 id="hero-heading"><span className={styles.headlineFirst}>Charter with</span><span>foresight,</span><span className={styles.headlineLast}>not guesswork.</span></h1>
            <p className={styles.description}>Evaluate charter timing and exposure before you commit. TideForge brings freight signals, scenario simulation and governed decision support together for bulk-import planning.</p>
            <div className={styles.actions}>
              <Link href="/mission-control" prefetch={false} className={styles.primary}>Enter Command Center</Link>
              <a href="#how-it-works" className={styles.secondary}>How TideForge Works</a>
            </div>
            <div className={styles.heroFootnote}><p>Built for the decisions behind<br /><strong>India&apos;s bulk-import supply chain.</strong></p></div>
          </div>
          <PauseControl />
        </section>
        <div className={styles.content}>
        <section id="capabilities" className={styles.capabilities} aria-label="Platform capabilities">
          {capabilities.map(item => <article key={item.name} className={styles.capability}>
            <div className={styles.capabilityTop}><span className={styles.capabilityIcon}><CapabilityIcon type={item.icon} /></span><span>{item.name}</span></div>
            <h2>{item.title}</h2><p>{item.description}</p><div className={styles.capabilityDetail}>{item.detail}</div>
          </article>)}
        </section>
        <section id="how-it-works" className={styles.workflow} aria-labelledby="workflow-heading">
          <div className={styles.workflowHeading}>
            <p className={styles.eyebrow}>How TideForge works</p>
            <h2 id="workflow-heading">One decision.<br />Every assumption <span>in view.</span></h2>
            <p>Forecasting informs the picture. Simulation explores the uncertainty. The decision engine makes the trade-offs explicit.</p>
          </div>
          <ol className={styles.steps}>
            {workflow.map(([number, title, description]) => <li key={number}><span>{number}</span><div><h3>{title}</h3><p>{description}</p></div></li>)}
          </ol>
        </section>
        <section className={styles.closing} aria-labelledby="closing-heading">
          <div><p className={styles.eyebrow}>From signals to commitment</p><h2 id="closing-heading">Make your next charter<br />a considered decision.</h2></div>
          <div className={styles.closingAction}><Link href="/mission-control" prefetch={false} className={styles.primary}>Enter Command Center</Link><p>Explore the TideForge decision workspace.</p></div>
        </section>
        </div>
      </main>
      <footer className={styles.footer}><span>TideForge <span className={styles.footerDivider}>/</span> Maritime decision intelligence</span><span>Smart India Hackathon 2026</span></footer>
    </div>
  );
}
