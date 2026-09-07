// Adapted from the user-supplied teammate hero; see docs/frontend/landing-source-audit.md.
// SYNTHETIC decorative geometry in arbitrary scene units, not vessel specifications.
import * as THREE from "three";

export interface HullDimensions {
  length: number;
  beam: number;
  draft: number;
  freeboard: number;
}

function smoothstep01(edge0: number, edge1: number, x: number): number {
  const t = THREE.MathUtils.clamp((x - edge0) / (edge1 - edge0), 0, 1);
  return t * t * (3 - 2 * t);
}

/**
 * Half-beam along the hull for longitudinal param t in [-1 (stern), 1 (bow)].
 *
 * Panamax bulk carriers are boxy: a long, broad, near-full-beam parallel
 * midbody, a convex (not wedge-shaped) rounded bow entry that still carries
 * real width right up to the stem, and a fairly full, flat transom stern.
 * The cosine ease keeps the curve tangent to the parallel body (no visible
 * kink) while still reading as a curved, rounded plan-view shape.
 */
export function halfBeamAt(t: number, beam: number): number {
  const half = beam / 2;

  // broad parallel midbody — the hallmark of a bulk-carrier silhouette
  if (t >= -0.40 && t <= 0.30) return half;

  if (t > 0.30) {
    const local = (t - 0.30) / (1 - 0.30);
    const shape = Math.cos(local * (Math.PI / 2)); // 1 -> 0, convex, zero slope at the join
    const bowMinFrac = 0.07; // stem still has real plate width, not a knife point
    return half * (bowMinFrac + (1 - bowMinFrac) * shape);
  }

  const local = (-0.40 - t) / 0.60;
  const shape = Math.cos(local * (Math.PI / 2));
  const sternFullFrac = 0.6; // full, flat transom typical of a bulk carrier
  return half * (sternFullFrac + (1 - sternFullFrac) * shape);
}

/** Hull depth (keel to deck edge) at t, with a mild forward sheer rise near the bow. */
export function depthAt(t: number, depth: number): number {
  const sheer = smoothstep01(0.35, 1, t) * 0.1;
  return depth * (1 + sheer);
}

/**
 * Girth cross-section profile, h in [0 keel, 1 deck edge]: a wide, nearly
 * flat bottom (bulk carriers carry very little deadrise for cargo volume),
 * a short rounded bilge radius, vertical topsides, and a slight outward
 * flare in the last stretch below the deck edge.
 */
function sectionProfile(h: number): number {
  const flatBottom = 0.32;
  const bilgeTop = 0.16;
  const flareStart = 0.92;
  if (h <= bilgeTop) {
    return flatBottom + (1 - flatBottom) * smoothstep01(0, bilgeTop, h);
  }
  if (h < flareStart) return 1.0;
  const localFlare = (h - flareStart) / (1 - flareStart);
  return 1.0 + 0.045 * smoothstep01(0, 1, localFlare);
}

/**
 * Builds a smooth-shaded Panamax bulk-carrier hull as an indexed BufferGeometry.
 * Geometry-local Y runs from 0 (keel) to depthAt(t) (deck edge, with sheer) — the
 * consumer positions the mesh so the keel sits at -draft and deck at +freeboard.
 *
 * Vertices are shared across adjacent faces so computeVertexNormals produces a
 * curved, non-faceted appearance instead of the flat panels a boxy hull gets.
 * Both ends are capped (bow stem plate + stern transom) since neither end
 * closes to a mathematical point, keeping the hull a clean closed surface.
 */
export function buildHullGeometry(
  dims: HullDimensions,
  segsLength = 56,
  segsGirth = 14
): THREE.BufferGeometry {
  const { length, beam, draft, freeboard } = dims;
  const depth = draft + freeboard;

  const positions: number[] = [];
  const indices: number[] = [];
  const sides = [1, -1];
  const grid: number[][][] = [[], []];

  for (let s = 0; s < 2; s++) {
    const side = sides[s];
    for (let i = 0; i <= segsLength; i++) {
      const t = -1 + (2 * i) / segsLength;
      const hb = halfBeamAt(t, beam);
      const d = depthAt(t, depth);
      const x = t * (length / 2);
      grid[s][i] = [];
      for (let j = 0; j <= segsGirth; j++) {
        const h = j / segsGirth;
        const profile = sectionProfile(h);
        const z = side * hb * profile;
        const y = h * d;
        grid[s][i][j] = positions.length / 3;
        positions.push(x, y, z);
      }
    }
  }

  // Side plating
  for (let s = 0; s < 2; s++) {
    for (let i = 0; i < segsLength; i++) {
      for (let j = 0; j < segsGirth; j++) {
        const a = grid[s][i][j];
        const b = grid[s][i + 1][j];
        const c = grid[s][i + 1][j + 1];
        const d = grid[s][i][j + 1];
        if (sides[s] === 1) {
          indices.push(a, b, c, a, c, d);
        } else {
          indices.push(a, c, b, a, d, c);
        }
      }
    }
  }

  // Flat bottom plate, connecting port/starboard keel-line rows
  for (let i = 0; i < segsLength; i++) {
    const a = grid[0][i][0];
    const b = grid[0][i + 1][0];
    const c = grid[1][i + 1][0];
    const d = grid[1][i][0];
    indices.push(a, b, c, a, c, d);
  }

  // Stern transom cap (i = 0 is t = -1)
  for (let j = 0; j < segsGirth; j++) {
    const a = grid[0][0][j];
    const b = grid[1][0][j];
    const c = grid[1][0][j + 1];
    const d = grid[0][0][j + 1];
    indices.push(a, b, c, a, c, d);
  }

  // Bow stem cap (i = segsLength is t = 1) — reversed winding, faces forward
  for (let j = 0; j < segsGirth; j++) {
    const a = grid[0][segsLength][j];
    const b = grid[1][segsLength][j];
    const c = grid[1][segsLength][j + 1];
    const d = grid[0][segsLength][j + 1];
    indices.push(a, c, b, a, d, c);
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

/** Sample points along the sheer line (deck edge) for one side, used to loft deck railings. */
export function sheerLinePoints(
  dims: HullDimensions,
  side: 1 | -1,
  samples = 44
): THREE.Vector3[] {
  const { length, beam, draft, freeboard } = dims;
  const depth = draft + freeboard;
  const pts: THREE.Vector3[] = [];
  for (let k = 0; k <= samples; k++) {
    const t = -0.96 + (1.92 * k) / samples;
    const hb = halfBeamAt(t, beam);
    const d = depthAt(t, depth);
    pts.push(new THREE.Vector3(t * (length / 2), d - draft + 0.14, side * hb));
  }
  return pts;
}
