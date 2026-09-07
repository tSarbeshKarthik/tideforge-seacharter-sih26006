/** Landing-only presentation effects. No product state, data access or dependencies. */
export const clamp = (value: number, min: number, max: number) =>
  Math.min(max, Math.max(min, Number.isFinite(value) ? value : 0));

export function easeMotion(current: number, target: number, elapsed: number) {
  const next = current + (target - current) * (1 - Math.exp(-clamp(elapsed, 0, 64) / 120));
  return Math.abs(target - next) < 0.001 ? target : next;
}

export function installHeroMotion(root: HTMLElement) {
  const hero = root.querySelector<HTMLElement>("[data-hero]");
  const toggle = root.querySelector<HTMLInputElement>("[data-motion-toggle]");
  if (!hero || !toggle) return;

  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)");
  let visible = true;
  let disposed = false;
  let frame = 0;
  let previous = 0;
  let bounds = hero.getBoundingClientRect();
  const current = { x: 0, y: 0, scroll: 0 };
  const target = { ...current };
  const allowed = () => !disposed && !reduced.matches && !toggle.checked && visible && !document.hidden;

  function paint() {
    root.style.setProperty("--hero-x", current.x.toFixed(4));
    root.style.setProperty("--hero-y", current.y.toFixed(4));
    root.style.setProperty("--hero-scroll", `${current.scroll.toFixed(3)}px`);
  }

  function stop() {
    cancelAnimationFrame(frame);
    frame = 0;
    previous = 0;
  }

  function tick(now: number) {
    frame = 0;
    if (!allowed()) return;
    const elapsed = previous ? now - previous : 1000 / 60;
    // Cap JS updates at 60 fps for fine pointers and 30 fps for touch devices.
    if (previous && elapsed < 1000 / (finePointer.matches ? 60 : 30) - 1) {
      frame = requestAnimationFrame(tick);
      return;
    }
    previous = now;
    current.x = easeMotion(current.x, target.x, elapsed);
    current.y = easeMotion(current.y, target.y, elapsed);
    current.scroll = easeMotion(current.scroll, target.scroll, elapsed);
    paint();
    if (current.x !== target.x || current.y !== target.y || current.scroll !== target.scroll) {
      frame = requestAnimationFrame(tick);
    } else {
      previous = 0; // No perpetual JS animation loop once input settles.
    }
  }

  function schedule() {
    if (allowed() && !frame) frame = requestAnimationFrame(tick);
  }

  function measure() {
    bounds = hero!.getBoundingClientRect();
    target.scroll = clamp(-bounds.top / Math.max(bounds.height, 1), 0, 1) * 24;
  }

  function sync() {
    if (disposed) return;
    root.dataset.motionState = allowed() ? "running" : "paused";
    if (reduced.matches) {
      current.x = current.y = current.scroll = target.x = target.y = target.scroll = 0;
      paint();
    }
    if (!allowed()) stop();
    else { measure(); schedule(); }
  }

  function move(event: PointerEvent) {
    if (!allowed() || !finePointer.matches || event.pointerType === "touch") return;
    target.x = clamp((event.clientX - bounds.left) / Math.max(bounds.width, 1) * 2 - 1, -1, 1);
    target.y = clamp((event.clientY - bounds.top) / Math.max(bounds.height, 1) * 2 - 1, -1, 1);
    schedule();
  }

  function leave() { target.x = target.y = 0; schedule(); }
  function scroll() { if (allowed()) { measure(); schedule(); } }
  function resize() { measure(); leave(); sync(); }

  const observer = typeof IntersectionObserver === "undefined" ? null : new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    sync();
  });
  observer?.observe(hero);
  hero.addEventListener("pointermove", move, { passive: true });
  hero.addEventListener("pointerleave", leave);
  toggle.addEventListener("change", sync);
  window.addEventListener("scroll", scroll, { passive: true });
  window.addEventListener("resize", resize, { passive: true });
  document.addEventListener("visibilitychange", sync);
  reduced.addEventListener("change", sync);
  finePointer.addEventListener("change", resize);
  sync();

  return () => {
    disposed = true;
    stop();
    observer?.disconnect();
    hero.removeEventListener("pointermove", move);
    hero.removeEventListener("pointerleave", leave);
    toggle.removeEventListener("change", sync);
    window.removeEventListener("scroll", scroll);
    window.removeEventListener("resize", resize);
    document.removeEventListener("visibilitychange", sync);
    reduced.removeEventListener("change", sync);
    finePointer.removeEventListener("change", resize);
    for (const property of ["--hero-x", "--hero-y", "--hero-scroll"]) root.style.removeProperty(property);
    delete root.dataset.motionState;
  };
}
