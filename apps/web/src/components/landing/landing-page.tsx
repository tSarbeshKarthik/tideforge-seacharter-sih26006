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
  { name: "FORECAST", title: "Estimate freight-market direction and route-rate exposure", description: "Start with governed Panamax market forecasting and an explicit baseline fallback. Route-rate forecasting awaits historical fixture targets.", detail: "Freight forecasting first", icon: "signal" },
  { name: "SIMULATE", title: "Stress-test freight, fuel, vessel and delay uncertainty", description: "Compare exposure across common freight, vessel, fuel and delay scenarios. Keep hypothetical conditions separate from forecasts.", detail: "Uncertainty made explicit", icon: "scenarios" },
  { name: "OPTIMIZE", title: "Compare FIX / WAIT / PARTIAL FIX charter strategies", description: "Apply the freight outlook to charter timing using expected cost, CVaR95 and Cost of Waiting.", detail: "Charter optimization second", icon: "decision" },
] as const;

const workflow = [
  ["01", "Start with the freight forecast", "Identify the market signal, horizon and evidence. A route-specific USD/MT forecast requires historical fixture-rate targets."],
  ["02", "Explore freight uncertainty", "Keep forecast uncertainty distinct from hypothetical freight, fuel, vessel and delay scenarios."],
  ["03", "Optimize the charter strategy", "Compare FIX / WAIT / PARTIAL FIX on common futures, then review downstream procurement impact."],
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
        <Link href="/freight-forecast" prefetch={false} className={styles.headerLink}>Open command center</Link>
      </header>
      <main id="landing-main" tabIndex={-1} className={styles.main}>
        <section className={styles.hero} aria-labelledby="hero-heading" data-hero>
          <HeroVisual />
          <div className={styles.copy}>
            <p className={styles.eyebrow}><span aria-hidden="true" /> Maritime freight intelligence</p>
            <h1 id="hero-heading"><span className={styles.headlineFirst}>Forecast freight</span><span>before you</span><span className={styles.headlineLast}>charter.</span></h1>
            <p className={styles.description}>TideForge combines governed freight forecasting, uncertainty simulation and charter optimization for overseas bulk cargo movement to India&apos;s East Coast.</p>
            <div className={styles.actions}>
              <Link href="/freight-forecast" prefetch={false} className={styles.primary}>Enter Command Center</Link>
              <a href="#how-it-works" className={styles.secondary}>How TideForge Works</a>
            </div>
            <div className={styles.heroFootnote}><p>Freight forecasting first.<br /><strong>Charter optimization second.</strong></p></div>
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
            <h2 id="workflow-heading">Forecast first.<br />Every assumption <span>in view.</span></h2>
            <p>Freight forecasting frames the outlook. Simulation explores uncertainty. Charter optimization turns that outlook into a decision.</p>
          </div>
          <ol className={styles.steps}>
            {workflow.map(([number, title, description]) => <li key={number}><span>{number}</span><div><h3>{title}</h3><p>{description}</p></div></li>)}
          </ol>
        </section>
        <section className={styles.closing} aria-labelledby="closing-heading">
          <div><p className={styles.eyebrow}>From freight outlook to commitment</p><h2 id="closing-heading">Start with the forecast.<br />Then consider the charter.</h2></div>
          <div className={styles.closingAction}><Link href="/freight-forecast" prefetch={false} className={styles.primary}>Enter Command Center</Link><p>Explore the TideForge freight forecasting workspace.</p></div>
        </section>
        </div>
      </main>
      <footer className={styles.footer}><span>TideForge <span className={styles.footerDivider}>/</span> Maritime freight intelligence</span><span>Smart India Hackathon 2026</span></footer>
    </div>
  );
}
