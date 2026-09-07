import * as THREE from "three";
import { buildOcean } from "./ocean";
import { buildVessel } from "./vessel";

/** Decorative scene only. No intelligence, data feeds, route or forecast inputs. */
export function mountHeroScene(host: HTMLDivElement, onFailure: () => void) {
  const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: "low-power" });
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, 1, .1, 250);
  const geometries = new Set<THREE.BufferGeometry>();
  const materials = new Set<THREE.Material>();
  let disposed = false;
  let frame = 0;
  let lastFrame = 0;
  let time = 0;
  let visible = true;
  let paused = false;
  const pointer = { x: 0, y: 0 };
  const smooth = { x: 0, y: 0 };
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const canvas = renderer.domElement;
  canvas.setAttribute("aria-hidden", "true");
  const ocean = buildOcean();
  const vessel = buildVessel();
  scene.add(ocean.mesh, vessel);
  scene.add(new THREE.HemisphereLight("#ffffff", "#779bb7", 2.4));
  const sun = new THREE.DirectionalLight("#fff9ed", 3);
  sun.position.set(-12, 25, 18);
  scene.add(sun);
  // This is an explicitly decorative path, never a computed route or forecast.
  const curve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(-19, .4, 7), new THREE.Vector3(-9, .4, 6),
    new THREE.Vector3(4, .4, 6), new THREE.Vector3(17, .4, 0),
  ]);
  const pathGeometry = new THREE.BufferGeometry().setFromPoints(curve.getPoints(60));
  const pathMaterial = new THREE.LineDashedMaterial({ color: "#1d4ed8", dashSize: .5, gapSize: .3 });
  const path = new THREE.Line(pathGeometry, pathMaterial);
  path.computeLineDistances();
  scene.add(path);
  scene.traverse(object => {
    if (object instanceof THREE.Mesh || object instanceof THREE.Line) {
      geometries.add(object.geometry);
      for (const material of Array.isArray(object.material) ? object.material : [object.material]) materials.add(material);
    }
  });
  host.appendChild(canvas);

  function draw() {
    ocean.uniforms.uTime.value = time;
    vessel.position.y = Math.sin(time * .65) * .08;
    vessel.rotation.x = Math.sin(time * .5) * .008 + smooth.y * .015;
    vessel.rotation.y = -.25 + smooth.x * .1;
    renderer.render(scene, camera);
  }
  function tick(now: number) {
    if (disposed) return;
    // Cap animation work to 30 fps, independent of the display refresh rate.
    if (now - lastFrame >= 1000 / 30) {
      time += Math.min((now - lastFrame) / 1000, .05);
      lastFrame = now;
      smooth.x += (pointer.x - smooth.x) * .08;
      smooth.y += (pointer.y - smooth.y) * .08;
      draw();
    }
    frame = requestAnimationFrame(tick);
  }
  function syncAnimation() {
    cancelAnimationFrame(frame);
    if (disposed) return;
    if (!document.hidden && visible && !paused && !motion.matches) {
      lastFrame = performance.now();
      frame = requestAnimationFrame(tick);
    }
    draw();
  }
  function resize() {
    if (disposed) return;
    const { width, height } = host.getBoundingClientRect();
    if (!width || !height) return;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, width < 480 ? 1.25 : 1.5));
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    // Explicit PerspectiveCamera; projection updates on resize, not every frame.
    const distance = Math.max(28, 24 / camera.aspect);
    camera.position.set(12, 15, distance);
    camera.lookAt(0, 1, 0);
    camera.updateProjectionMatrix();
    draw();
  }
  function move(event: PointerEvent) {
    if (motion.matches || paused) return;
    const rect = host.getBoundingClientRect();
    pointer.x = THREE.MathUtils.clamp((event.clientX - rect.left) / rect.width * 2 - 1, -1, 1);
    pointer.y = THREE.MathUtils.clamp((event.clientY - rect.top) / rect.height * 2 - 1, -1, 1);
  }
  function resetPointer() { pointer.x = 0; pointer.y = 0; }
  function loseContext(event: Event) {
    event.preventDefault();
    dispose();
    onFailure();
  }
  const observer = new ResizeObserver(resize);
  const intersection = new IntersectionObserver(entries => {
    visible = entries[0]?.isIntersecting ?? false;
    syncAnimation();
  });
  function dispose() {
    if (disposed) return;
    disposed = true;
    cancelAnimationFrame(frame);
    observer.disconnect();
    intersection.disconnect();
    document.removeEventListener("visibilitychange", syncAnimation);
    motion.removeEventListener("change", syncAnimation);
    host.removeEventListener("pointermove", move);
    host.removeEventListener("pointerleave", resetPointer);
    host.removeEventListener("pointerup", resetPointer);
    host.removeEventListener("pointercancel", resetPointer);
    canvas.removeEventListener("webglcontextlost", loseContext);
    geometries.forEach(geometry => geometry.dispose());
    materials.forEach(material => material.dispose());
    renderer.dispose();
    renderer.forceContextLoss();
    canvas.remove();
  }
  try {
    observer.observe(host);
    intersection.observe(host);
    document.addEventListener("visibilitychange", syncAnimation);
    motion.addEventListener("change", syncAnimation);
    host.addEventListener("pointermove", move, { passive: true });
    host.addEventListener("pointerleave", resetPointer);
    host.addEventListener("pointerup", resetPointer);
    host.addEventListener("pointercancel", resetPointer);
    canvas.addEventListener("webglcontextlost", loseContext);
    resize();
    syncAnimation();
  } catch (error) {
    dispose();
    throw error;
  }
  return { dispose, setPaused(value: boolean) { paused = value; syncAnimation(); } };
}
