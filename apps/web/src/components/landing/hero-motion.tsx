"use client";

import { useEffect, useRef } from "react";
import { installHeroMotion } from "./motion-controller";

/** Progressive enhancement only: the hero and its pause control work without JS. */
export function HeroMotion() {
  const marker = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const root = marker.current?.closest<HTMLElement>("[data-landing]");
    if (root) return installHeroMotion(root);
  }, []);

  return <span ref={marker} hidden aria-hidden="true" />;
}
