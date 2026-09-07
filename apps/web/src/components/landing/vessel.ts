// Adapted from the teammate's procedural vessel; see landing-source-audit.md.
// SYNTHETIC art-direction dimensions, not an operational vessel or digital twin.
import * as THREE from "three";
import { buildHullGeometry, depthAt, halfBeamAt, sheerLinePoints } from "./hull-geometry";

export function buildVessel() {
  const ship = new THREE.Group();
  const dims = { length: 20, beam: 3, draft: 2, freeboard: 1.3 };
  const steel = new THREE.MeshStandardMaterial({ color: "#c5d6e4", roughness: .55, metalness: .25 });
  const white = new THREE.MeshStandardMaterial({ color: "#f7fbff", roughness: .55 });
  const blue = new THREE.MeshStandardMaterial({ color: "#3675b5", roughness: .6, metalness: .15 });
  const navy = new THREE.MeshStandardMaterial({ color: "#193650", roughness: .5 });
  const hullMaterial = new THREE.MeshStandardMaterial({ color: "#8aa8c2", roughness: .55, metalness: .2, side: THREE.DoubleSide });
  const hull = new THREE.Mesh(buildHullGeometry(dims, 40, 10), hullMaterial);
  hull.position.y = -dims.draft;
  ship.add(hull);
  const box = (size: [number, number, number], position: [number, number, number], material: THREE.Material) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(...size), material);
    mesh.position.set(...position);
    ship.add(mesh);
    return mesh;
  };
  // Match the weather deck to the curved hull instead of the package's rectangular
  // plate, whose corners protruded beyond the narrowing bow and stern.
  const deckPositions: number[] = [];
  const deckIndices: number[] = [];
  for (let i = 0; i <= 40; i++) {
    const t = -1 + i / 20;
    const width = halfBeamAt(t, dims.beam);
    const y = depthAt(t, dims.draft + dims.freeboard) - dims.draft + .03;
    deckPositions.push(t * 10, y, width, t * 10, y, -width);
    if (i < 40) { const a = i * 2; deckIndices.push(a, a + 2, a + 1, a + 1, a + 2, a + 3); }
  }
  const deck = new THREE.BufferGeometry();
  deck.setAttribute("position", new THREE.Float32BufferAttribute(deckPositions, 3));
  deck.setIndex(deckIndices);
  deck.computeVertexNormals();
  ship.add(new THREE.Mesh(deck, steel));
  const hatchWidth = 12.4 / 7;
  for (let i = 0; i < 7; i++) {
    const x = 6 - hatchWidth * (i + .5);
    box([hatchWidth * .8, .34, 2.16], [x, 1.58, 0], blue);
    box([hatchWidth * .8, .36, .035], [x, 1.59, 0], navy);
  }
  let tierY = 1.4;
  [.85, .7, .55, .42].forEach((height, i) => {
    const width = 2.58 * (1 - i * .06);
    const depth = 1.7 - i * .12;
    const y = tierY + height / 2;
    box([depth, height, width], [-6, y, 0], white);
    if (i < 3) box([depth * .62, height * .34, width + .02], [-6 + depth * .12, y + height * .12, 0], navy);
    tierY += height;
  });
  box([.6, .9, .6], [-6.7, tierY + .35, 0], blue);
  box([.06, 1.15, .06], [-5.6, tierY + .45, 0], steel);
  box([.08, .06, 1.4], [-5.6, tierY + .92, 0], navy);
  for (const side of [1, -1] as const) {
    const curve = new THREE.CatmullRomCurve3(sheerLinePoints(dims, side, 32));
    ship.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 40, .025, 4, false), white));
    for (let i = 0; i < 12; i++) box([.035, .32, .035], [-8.5 + i * 1.4, 1.48, side * 1.44], white);
  }
  // Keep the recognizable hatch/bridge silhouette; omit tiny cranes, radar spheres,
  // capsule lifeboats and the package's submerged rectangular glow wake.
  ship.rotation.y = -.25;
  return ship;
}
