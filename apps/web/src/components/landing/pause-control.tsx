"use client";

import { useRef, useState, useSyncExternalStore } from "react";
import styles from "./landing.module.css";

const subscribe = () => () => {};
const clientSnapshot = () => true;
const serverSnapshot = () => false;

function MotionLabel() {
  return <>
    <span className={styles.pauseLabel}><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5 3v10M11 3v10" fill="none" stroke="currentColor" strokeWidth="1.6" /></svg>Pause motion</span>
    <span className={styles.resumeLabel}><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5 3l8 5-8 5Z" fill="currentColor" /></svg>Resume motion</span>
  </>;
}

/** Button enhancement keeps the existing checkbox contract and no-JS fallback. */
export function PauseControl() {
  const hydrated = useSyncExternalStore(subscribe, clientSnapshot, serverSnapshot);
  const [paused, setPaused] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  function toggleMotion() {
    if (!input.current) return;
    const next = !input.current.checked;
    input.current.checked = next;
    setPaused(next);
    // Notify the existing motion controller without changing any motion behavior.
    input.current.dispatchEvent(new Event("change", { bubbles: true }));
  }

  return <div className={styles.motionControl}>
    <input ref={input} id="landing-motion-toggle" type="checkbox" className={styles.motionToggle} data-motion-toggle hidden={hydrated} />
    <label htmlFor="landing-motion-toggle" hidden={hydrated}><MotionLabel /></label>
    <button type="button" hidden={!hydrated} aria-pressed={paused} onClick={toggleMotion}><MotionLabel /></button>
  </div>;
}
