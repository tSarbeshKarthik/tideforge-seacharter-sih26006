import Image from "next/image";
import styles from "./landing.module.css";

/** Synthetic editorial artwork. CSS scenery with optional pointer/scroll enhancement. */
export function HeroVisual() {
  return (
    <figure className={styles.visual}>
      <div className={styles.imageFrame}>
        <Image src="/tideforge/cinematic-panamax-v2.webp"
          alt="Synthetic illustration of a full-scale bulk carrier crossing a calm blue sea"
          fill sizes="100vw"
          className={styles.vesselImage} priority />
      </div>
      <div className={styles.atmosphere} aria-hidden="true" />
        <svg className={styles.routeTrace} viewBox="0 0 1440 900" fill="none" aria-hidden="true">
          <path d="M660 900C690 770 810 730 920 650S1020 410 1150 350S1350 320 1500 200" />
          <path className={styles.routeGlow} pathLength="100" d="M660 900C690 770 810 730 920 650S1020 410 1150 350S1350 320 1500 200" />
          <path className={styles.routePulse} pathLength="100" d="M660 900C690 770 810 730 920 650S1020 410 1150 350S1350 320 1500 200" />
          <circle cx="1150" cy="350" r="5" /><circle cx="1150" cy="350" r="15" />
        </svg>
        <div className={styles.intelligenceCue}>
          <div><span>Decision framework</span><p>Fix. Wait. Partial fix.</p><small>Compare the options. Understand the exposure.</small></div>
        </div>
      <figcaption>Synthetic maritime illustration · Conceptual route</figcaption>
    </figure>
  );
}
