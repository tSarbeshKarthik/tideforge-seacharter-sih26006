"use client";

import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import styles from "./landing.module.css";

type SceneHandle = { dispose: () => void; setPaused: (value: boolean) => void };

export function HeroVisual() {
  const host = useRef<HTMLDivElement>(null);
  const scene = useRef<SceneHandle | null>(null);
  const [ready, setReady] = useState(false);
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    const element = host.current;
    if (!element) return;
    let cancelled = false;
    let started = false;
    let timer: ReturnType<typeof setTimeout>;
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const load = () => {
      // Reduced motion uses the bundled still without loading any Three.js code.
      if (cancelled || started || motion.matches || document.hidden) return;
      started = true;
      timer = setTimeout(() => {
        import("./hero-scene").then(({ mountHeroScene }) => {
          if (cancelled || motion.matches) { started = false; return; }
          scene.current = mountHeroScene(element, () => { if (!cancelled) setReady(false); });
          setReady(true);
        }).catch(() => { if (!cancelled) setReady(false); });
      }, 150);
    };
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) load();
    }, { rootMargin: "100px" });
    observer.observe(element);
    motion.addEventListener("change", load);
    document.addEventListener("visibilitychange", load);
    return () => {
      cancelled = true;
      clearTimeout(timer);
      observer.disconnect();
      motion.removeEventListener("change", load);
      document.removeEventListener("visibilitychange", load);
      scene.current?.dispose();
      scene.current = null;
    };
  }, []);

  return (
    <figure className={styles.visual} aria-label="Decorative synthetic Panamax vessel on a pale blue ocean">
      {!ready && <Image className={styles.fallback} src="/tideforge/panamax-still.svg" alt="Synthetic illustration of a bulk carrier; not a live vessel or computed route" fill sizes="(max-width: 780px) 100vw, 50vw" priority />}
      <div ref={host} className={styles.scene} aria-hidden="true" data-scene-ready={ready} />
      <div className={styles.visualHeader}><span>PANAMAX / BULK CARRIER</span><span>ILLUSTRATIVE STUDY</span></div>
      {ready && <button className={styles.motionControl} aria-pressed={paused} onClick={() => {
        scene.current?.setPaused(!paused);
        setPaused(!paused);
      }}>{paused ? "Resume motion" : "Pause motion"}</button>}
      <figcaption>SYNTHETIC ILLUSTRATION · NOT A LIVE VESSEL OR FORECAST</figcaption>
    </figure>
  );
}
