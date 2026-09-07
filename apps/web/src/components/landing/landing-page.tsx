import Image from "next/image";
import Link from "next/link";
import { HeroVisual } from "./hero-visual";
import styles from "./landing.module.css";

const capabilities = [
  ["PANAMAX INTELLIGENCE", "H10 forecast horizon"],
  ["RISK ENGINE", "5,000 scenarios"],
  ["DECISION SPACE", "FIX · WAIT · PARTIAL FIX"],
] as const;

const workflow = [
  ["01", "PREDICT", "Governed Panamax freight-market forecasting"],
  ["02", "SIMULATE", "5,000 common scenarios across freight, vessel, fuel and delay uncertainty"],
  ["03", "DECIDE", "Rank FIX / WAIT / PARTIAL FIX using expected cost, CVaR95 and Cost of Waiting"],
] as const;

export function LandingPage() {
  return (
    <div className={styles.landing}>
      <a className="skip-link" href="#landing-main">Skip to main content</a>
      <header className={styles.header}>
        <Link href="/" aria-label="TideForge home" className={styles.logo}>
          <Image src="/landfree/images/tideforge-wordmark.svg" alt="TideForge" width={169} height={34} priority />
        </Link>
        <span className={styles.identity}>SMART INDIA HACKATHON 2026 <span> / SIH26006</span></span>
        <Link href="/mission-control" prefetch={false} className={styles.headerLink}>Command center <span aria-hidden="true">↗</span></Link>
      </header>
      <main id="landing-main" tabIndex={-1} className={styles.main}>
        <section className={styles.hero} aria-labelledby="hero-heading">
          <div className={styles.copy}>
            <p className={styles.eyebrow}><span aria-hidden="true" /> INTELLIGENCE BEFORE COMMITMENT</p>
            <h1 id="hero-heading">See the freight market <span>before you charter.</span></h1>
            <p className={styles.description}>ML-powered Panamax freight intelligence, uncertainty simulation and vessel-chartering decision support for India&apos;s bulk-import supply chain.</p>
            <div className={styles.actions}>
              <Link href="/mission-control" prefetch={false} className={styles.primary}>ENTER COMMAND CENTER <span aria-hidden="true">↗</span></Link>
              <a href="#how-it-works" className={styles.secondary}>HOW TIDEFORGE WORKS <span aria-hidden="true">↓</span></a>
            </div>
            <p className={styles.microcopy}>Governed Panamax ML <span aria-hidden="true">/</span> Frozen ensemble + fallback</p>
          </div>
          <HeroVisual />
        </section>
        <dl className={styles.capabilities} aria-label="Product capabilities, not live market readings">
          {capabilities.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
        </dl>
        <section id="how-it-works" className={styles.workflow} aria-labelledby="workflow-heading">
          <div className={styles.workflowHeading}>
            <p className={styles.eyebrow}>THE DECISION CHAIN</p>
            <h2 id="workflow-heading">From uncertainty to a stated decision.</h2>
          </div>
          <div className={styles.steps}>
            {workflow.map(([number, title, description]) => <article key={title}><span>{number}</span><h3>{title}</h3><p>{description}</p></article>)}
          </div>
          <div className={styles.closing}>
            <p>Built for India&apos;s bulk-import supply chain.</p>
            <Link href="/mission-control" prefetch={false} className={styles.primary}>OPEN TIDEFORGE <span aria-hidden="true">↗</span></Link>
          </div>
        </section>
      </main>
      <footer className={styles.footer}><span>TideForge / SIH 2026</span><span>Freight intelligence. Explicit risk. Informed chartering.</span></footer>
    </div>
  );
}
