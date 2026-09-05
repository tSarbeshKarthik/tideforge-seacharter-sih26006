# Maritime routing third-party notices

This inventory records the Phase D2 routing dependency closure resolved on
Windows with CPython 3.12 on 5 September 2026. It is a due-diligence record,
not legal advice. Exact package versions are in the two routing lock files.

| Component | Version | Role | Licence |
|---|---:|---|---|
| SCGraph | 3.4.1 | Route engine | MIT |
| GeoKDTree | 1.2.4 | SCGraph nearest-node lookup | MIT |
| bmsspy | 2.2.2 | SCGraph graph algorithm dependency | MIT |
| Requests | 2.34.2 | SCGraph first-use downloader; TideForge runtime does not use it | Apache-2.0 |
| charset-normalizer | 3.5.1 | Requests dependency | MIT |
| idna | 3.19 | Requests dependency | BSD-3-Clause |
| urllib3 | 2.7.0 | Requests dependency | MIT |
| certifi | 2026.7.22 | Requests/TideForge CA bundle | MPL-2.0 |
| scikit-build-core | 1.0.3 | sdist build only | Apache-2.0 |
| nanobind | 3.0.1 | upstream-declared build requirement only | BSD-3-Clause |
| packaging | 26.3 | scikit-build-core build dependency | Apache-2.0 OR BSD-2-Clause |
| pathspec | 1.1.1 | scikit-build-core build dependency | MPL-2.0 |

The selected `marnet.graphjson` is distributed in the SCGraph 3.4.1 source
repository under its MIT licence. SCGraph attributes its modified source data
to `searoute-py`; that project distributes the originating Marnet data under
Apache-2.0. TideForge preserves both attributions and the exact graph source
commit and SHA-256.

`services/intelligence/tests/fixtures/marnet_tf_rc01_subset.graphjson` is a
33-node route-specific subset extracted from that same immutable graph for
offline tests. It is real open-source graph data, not synthetic route data; its
SHA-256 is
`c2360219e94fa15d43dc411d6749606b14a1f185bb4c939383be1ce6b42a0601`.

No copyleft or commercial runtime dependency was identified in this closure.
Licence notices supplied with installed distributions remain controlling.
