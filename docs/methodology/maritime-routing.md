# Maritime routing methodology

## Phase D2 boundary

Phase D2 calculates reproducible **analytical maritime-route approximations**
for procurement and voyage-economics modelling. It does not forecast freight,
optimize a charter portfolio, make a FIX/WAIT/PARTIAL_FIX decision, or provide
navigation guidance.

> TideForge route distances generated from the open-source routing graph are
> analytical approximations for procurement/voyage-economics modelling and are
> not certified navigational routes or passage plans.

That disclaimer is a permanent field on every result and cannot be overridden.
The output label is always `Open-source maritime-route approximation`, and its
distance basis is always `MARITIME_ROUTE_APPROXIMATION`.

## Provider and dependency decision

TideForge pins `scgraph==3.4.1`, the exact requested stable release. PyPI still
serves that non-yanked release for Python 3.11 and newer. SCGraph 3.5.0 was the
newest release during review, but its graph-reducer, lazy-geograph, and
bidirectional-Dijkstra changes were not required by this phase. TideForge does
not silently substitute it.

SCGraph was accepted because its MIT-licensed engine supports offline maritime
graph calculation, exposes distance and geometry, documents deterministic
Dijkstra behavior, publishes a research reference (Makowski et al., MIT CTL
Research Paper 2025-028), and installed reliably in pure-Python mode on the
project's Windows/Python 3.12 environment. The Marnet data lineage and its
separate attribution were reviewed rather than treating the engine licence as
the whole data-licensing answer.

The reviewed runtime closure is pinned in
`services/intelligence/requirements-routing.lock`; build dependencies needed
for the pure-Python Windows installation are in
`services/intelligence/requirements-routing-build.lock`. The runtime uses
SCGraph's pure-Python Dijkstra path and does not require its optional compiled
extension. Package and transitive-license details are recorded in
`docs/third-party/maritime-routing-notices.md`.

## Immutable graph provisioning and offline runtime

SCGraph 3.4.1 does not bundle Marnet in its source distribution. Its convenience
loader can download a graph from a mutable upstream branch, so TideForge does
not call that loader at runtime. Instead, an explicit provisioning command
downloads this immutable artifact:

```text
SCGraph tag commit: 04a46a3161d0c5cb57164a844c06df0589e11d5d
Marnet SHA-256: de1ee5c22a19e248219c6eb83a50e61709cdebb56f7cd7067ac368a89f61d515
Graph units: kilometres
Nodes: 11,062
```

```powershell
npm run py:provision:maritime
```

Provisioning uses an allow-listed immutable HTTPS URL, verifies SHA-256, and
installs atomically under the user's local application-data directory. Normal
API calculations make no network request. A missing or corrupted local graph,
missing package, or version mismatch produces an explicit unresolved result;
there is no geodesic or online fallback.

## Endpoint coordinates and graph snapping

The installed registry is `data/reference/routes/maritime-endpoints.json`.
Hay Point uses the Australian Government first-point-of-entry coordinate.
Paradip uses the Paradip Port Authority DMS location converted deterministically
to decimal degrees. Both are authoritative **port-level reference points**,
not berth coordinates, pilot stations, waypoints, or terminal-clearance facts.

SCGraph snaps each requested reference to the nearest Marnet node. Results
retain the requested coordinate, snapped coordinate, snap distance, and
configured warning threshold. The default threshold is 25 NM. Exceeding it is
a manual-review warning, not a hidden correction or automatic rejection.

Phase D2 supports only Dijkstra with nearest-node snapping. Passage exclusions
are rejected because this provider/version cannot apply them transparently.
No canal, strait, piracy-area, emissions-zone, draught, weather, traffic-
separation, or regulatory restriction is inferred.

## Calculation and validations

SCGraph reports route length in kilometres. TideForge converts it explicitly:

```text
nautical miles = kilometres / 1.852
1 SI nautical mile = exactly 1,852 metres
```

The result includes GeoJSON `LineString` geometry in longitude/latitude order,
provider and network identities, network checksum, calculation timestamp,
endpoint snap metadata, canonical result hash, and a fingerprint over provider
version, network version, endpoints, routing options, and result hash.

Independent deterministic checks verify:

- valid coordinate and GeoJSON ranges;
- a positive route with usable geometry;
- route distance is not below the great-circle lower bound, within 0.1 NM;
- maritime/geodesic ratio, with a configurable review warning above 2.0;
- antimeridian crossings, which are reported for dateline-aware rendering.

These checks identify structural anomalies; they do not certify navigational
correctness. A cross-provider validation contract can later record a licensed
or authoritative comparison. Until such a sourced value exists, that
validation remains `UNRESOLVED` and no comparison number is invented.

## TF-RC01 reference calculation

The original Phase D2 artifact remains at
`data/reference/routes/tf-rc01-dbct-paradip.json`. The installed Phase D3
artifact `data/reference/routes/tf-rc01-dbct-paradip-v2.json` supersedes it
without overwriting its history. Phase D3 uses official Hay Point Pilot Boarding
Area Bravo and retains the authoritative Paradip port-level reference:

| Field | Result |
|---|---:|
| Provider route length | 9,105.534451092259 km |
| Converted distance | 4,916.595275967742440604751620 NM |
| Great-circle lower bound | 4,441.774476500109611231101512 NM |
| Maritime/geodesic ratio | 1.106898898622553943178292000 |
| Hay Point graph snap | 38.58812233539595032397408207 NM — review warning |
| Paradip graph snap | 16.89059959316904967602591793 NM |
| Geometry | 35 coordinate pairs |

Bravo reduces the origin snap by 2.89446541336570194384449244 NM, but the
remaining approximately 38.59 NM snap still exceeds the default 25 NM threshold.
The reference remains a visibly qualified analytical approximation, not a
certified or berth-to-berth distance. The coordinate was not manipulated to
remove the warning.

## Voyage-economics handoff and future replacement

Only a resolved result can be adapted to `SeaDistance`. The adapter preserves
route provenance and fingerprint and supplies the matching economics-assumption
record. The economics timeline exposes
`MARITIME_ROUTE_APPROXIMATION` in its calculation method, so a consumer cannot
silently present it as a certified maritime route.

A future licensed routing provider can implement the same
`MaritimeDistanceProvider` boundary. It must preserve explicit provider/network
versions, endpoint provenance, snapping or endpoint treatment, geometry,
checks, failure semantics, fingerprinting, and the non-navigational boundary.
Replacement must be explicit and tested; an open-source result is never silently
upgraded to authoritative or licensed status.

## Representative performance

On the Phase D2 Windows development environment (CPython 3.12.10), one fresh
provider load plus TF-RC01 route calculation took approximately 0.158 seconds.
One hundred subsequent calculations over the in-process read-only graph averaged
approximately 2.02 milliseconds each, with stable fingerprints. These are
development measurements, not a service-level guarantee. They justify the
simple in-process graph reuse and no cache server, queue, or worker system.
