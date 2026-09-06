# Decision policy configuration

These files are executable prototype configuration, not observed market facts:

- `policy-profiles-v1.json` exposes every objective weight for the three
  management risk profiles. Values are `POLICY_CONFIGURATION` and are not
  empirically calibrated to SAIL behavior.
- `shock-presets-v1.json` exposes every named shock magnitude. Values are
  `SCENARIO_ASSUMPTION` and make no claim about current conditions.

Changing either file is a governed policy change and requires tests, review,
and a new version/checksum. The reference decision input embeds its selected
policy so a run is self-contained and reproducible.
