# TF-RC01 — Prototype reference case

> **Reference:** TF-RC01
>
> **Demand type:** Synthetic procurement requirement
>
> **Status:** Development and testing reference only
>
> **Updated:** Recovery Phase D2 — 2026-09-05

## Synthetic demand warning

The procurement requirement and prototype planning assumptions are
**SYNTHETIC**. They do not represent SAIL, Ministry of Steel, a tender, a
contract, or any other real enterprise requirement. The installed port and
terminal facts are separate authoritative references and do not change the
demand's synthetic provenance.

| Field | Prototype value |
|---|---|
| Commodity | Coking coal (`COKING_COAL`) |
| Required volume | Approximately 450,000 MT — **SYNTHETIC** |
| Tolerance | ±5% — **SYNTHETIC** |
| Planning horizon | 90 days — **SYNTHETIC** |
| Risk profile | `BALANCED` — **SYNTHETIC** |
| Freight rate | Unknown (`null`) |
| Optimization result | Unknown; no decision engine exists |

## Authoritative origin reference

The origin is **Dalrymple Bay Coal Terminal (DBCT), within Port of Hay Point,
Queensland, Australia**. Port and terminal are deliberately separate identities.

| Field | Installed reference | Provenance/limitation |
|---|---|---|
| Port ID | `PORT-HAY-POINT` | Queensland Government and DBCT official sources |
| Terminal ID | `DBCT` | DBCT official sources |
| Commodity normalization | `COKING_COAL` | Direct DBCT coking-coal statement |
| Berths | DBCT Berths 1–4 | Official DBCT requirements table |
| Berth design depths | 19.6 m LAT (1–2); 19.0 m LAT (3–4) | Design depth, not admissible draft |
| Shared depth references | min. 14.9 m LAT channel; min. 13.1 m LAT non-channel manoeuvring | Separate reference semantics, not draft limits |
| Design vessel reference | 220,000 tonnes | Basis unspecified; not a legal DWT limit |
| B2 terminal coordinate | Unknown (`null`) | No coordinate ingested into the terminal snapshot |
| D2 routing reference | -21.266667, 149.316667 | Australian Government Port of Hay Point coordinate; port-level only |
| Annual throughput | Unknown (`null`) | Not ingested |

The repository artifact is `data/reference/terminals/dbct.json`. Its operational
facts carry `AUTHORITATIVE`, non-synthetic provenance; TF-RC01's quantity,
horizon, tolerance, and dates continue to carry `SYNTHETIC` provenance.

## India-first purpose

DBCT/Hay Point is modeled because it is a plausible overseas coking-coal origin
supporting Indian steel-sector bulk procurement, East Coast India import
planning, and later freight/vessel/port decisions. TideForge is not an
Australian port-analytics product.

## Destination alternatives

- **Paradip, Odisha:** an authoritative PPA berth snapshot and conservative
  vessel/berth feasibility engine are installed.
- **Visakhapatnam, Andhra Pradesh:** the installed authoritative VPA snapshot
  contains 26 static berth entries plus a current Marine restriction overlay.
  VGCB has direct official programme evidence for coking-coal handling;
  feasibility remains contextual on tide, pilotage, and OB-I state.

Phase D2 installs one deterministic route input from DBCT / Port of Hay Point to
Paradip. It does not choose between destinations. No vessel consumption, bunker
price, port tariff, freight rate, or completed TF-RC01 economics is installed or
invented.

## Physical route input

The reference artifact is
`data/reference/routes/tf-rc01-dbct-paradip.json`.

| Field | Installed value |
|---|---|
| Label | `Open-source maritime-route approximation` |
| Provider | SCGraph 3.4.1, Dijkstra |
| Network | Checksum-pinned Marnet from SCGraph tag commit |
| Distance | 4,919.489737383106911447084233 NM |
| Distance basis | `MARITIME_ROUTE_APPROXIMATION` |
| Hay Point graph snap | 41.48258774876165226781857451 NM; exceeds 25 NM review threshold |
| Paradip graph snap | 16.89059959316904967602591793 NM |
| Route fingerprint | `a63ede0bdf547eee1478e53cfc56ba7b97a679c986b98fa2a548f82a98fc17f2` |

The route uses authoritative port-level endpoint coordinates and a public
third-party graph. It is not a berth-to-berth distance. The relatively large
Hay Point snap remains visible rather than being hidden or corrected with an
invented waypoint. See `docs/methodology/maritime-routing.md`.

> TideForge route distances generated from the open-source routing graph are
> analytical approximations for procurement/voyage-economics modelling and are
> not certified navigational routes or passage plans.

## Synthetic procurement object

```python
# SYNTHETIC — development and testing only
ProcurementRequirement(
    reference="TF-RC01",
    commodity=CommodityType.COKING_COAL,
    required_volume_mt=450_000.0,       # SYNTHETIC
    tolerance_pct=0.05,                 # SYNTHETIC
    requirement_date=date(2026, 9, 4),  # SYNTHETIC
    laycan_start=date(2026, 10, 15),    # SYNTHETIC
    laycan_end=date(2026, 10, 25),      # SYNTHETIC
    required_delivery_by=date(2026, 12, 4),  # SYNTHETIC
    risk_profile=RiskProfile.BALANCED,
    budget_ceiling_usd_per_mt=None,
    provenance=SYNTHETIC_PROVENANCE,
)
```

## Remaining operational unknowns

| Unknown | Why it matters |
|---|---|
| DBCT admissible LOA, beam, DWT, and draft rules | Definitive vessel acceptance |
| Applicable tide and under-keel-clearance rules | Definitive draft assessment |
| Shiploader-to-berth assignment and expected productivity | Later handling economics |
| Current VPA confirmation of tide, pilotage, and adjacent OB-I state | Final operational acceptance at VGCB |
| Licensed/authorized freight-market data | Future probabilistic forecasting |

## Decision-support disclaimer

This system provides procurement/logistics decision support. It is not navigation
software, pilotage guidance, terminal clearance, vessel acceptance authority, or
safety-of-navigation advice. Current terminal and maritime authorities remain
responsible for operational approval.
