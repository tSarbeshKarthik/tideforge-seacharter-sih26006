// Adapted procedural ocean from the supplied teammate hero. Decorative, not sea-state data.
import * as THREE from "three";

export function buildOcean() {
  // A bounded 80 × 80 grid, versus up to 180 × 180 in the supplied package.
  const geometry = new THREE.PlaneGeometry(180, 180, 80, 80);
  geometry.rotateX(-Math.PI / 2);
  const uniforms = {
    uTime: { value: 0 },
    uShallow: { value: new THREE.Color("#c9e9f8") },
    uDeep: { value: new THREE.Color("#7fb8d9") },
    uSun: { value: new THREE.Vector3(-22, 30, 18).normalize() },
  };
  const material = new THREE.ShaderMaterial({
    uniforms,
    vertexShader: `
  uniform float uTime;
  varying vec3 vNormal;
  varying float vHeight;
  varying vec3 vWorldPos;

  float waveHeight(vec2 p, float t) {
    float h = 0.0;
    h += sin(p.x * 0.055 + t * 0.9) * 0.34;
    h += sin(p.y * 0.08  - t * 0.7) * 0.26;
    h += sin((p.x + p.y) * 0.11 + t * 1.3) * 0.16;
    h += sin((p.x - p.y) * 0.16 + t * 1.8) * 0.09;
    return h;
  }

  void main() {
    vec3 pos = position;
    float h = waveHeight(pos.xz, uTime);
    pos.y += h;

    float eps = 0.6;
    float hx = waveHeight(pos.xz + vec2(eps, 0.0), uTime);
    float hz = waveHeight(pos.xz + vec2(0.0, eps), uTime);
    vec3 tangentX = normalize(vec3(eps, hx - h, 0.0));
    vec3 tangentZ = normalize(vec3(0.0, hz - h, eps));
    vNormal = normalize(cross(tangentZ, tangentX));

    vHeight = h;
    vec4 worldPos = modelMatrix * vec4(pos, 1.0);
    vWorldPos = worldPos.xyz;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(pos, 1.0);
  }
`,
    fragmentShader: `
  uniform vec3 uShallow;
  uniform vec3 uDeep;
  uniform vec3 uSun;
  varying vec3 vNormal;
  varying float vHeight;
  varying vec3 vWorldPos;

  void main() {
    vec3 n = normalize(vNormal);
    vec3 viewDir = normalize(cameraPosition - vWorldPos);
    vec3 baseColor = mix(uDeep, uShallow, clamp(vHeight * 0.9 + 0.55, 0.0, 1.0));

    float diff = clamp(dot(n, uSun) * 0.5 + 0.5, 0.0, 1.0);
    vec3 halfDir = normalize(uSun + viewDir);
    float spec = pow(max(dot(n, halfDir), 0.0), 90.0) * 0.9;
    float fres = pow(1.0 - clamp(dot(n, viewDir), 0.0, 1.0), 3.0) * 0.4;

    vec3 color = baseColor * (0.75 + diff * 0.35) + vec3(1.0) * spec + vec3(0.85, 0.93, 1.0) * fres;
    gl_FragColor = vec4(color, 1.0);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`,
  });
  return { mesh: new THREE.Mesh(geometry, material), uniforms };
}
