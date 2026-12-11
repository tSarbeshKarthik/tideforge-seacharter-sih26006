# SeaCharter AI — Port-data provenance and confidence rules

Port geometry and operational approval are separate concepts.

## Confidence levels
- `VERIFIED`: current first-party/berth-specific source with explicit numeric limits.
- `PRIMARY_REVIEW`: first-party guidance exists but vessel/UKC/tidal confirmation is still required.
- `PRIMARY_CONDITIONAL`: terminal publishes technical/berth information but not a universal hard limit suitable for automatic approval.
- `PUBLIC`: public secondary/reference information; verify before booking.
- `INDICATIVE`: legacy project value; never presented as a booking approval.

## Paradip
The project now supports berth-specific data rather than treating the whole port as one universal constraint. Current Paradip Port Authority berth specifications publish admissible LOA/beam/draft by berth and operational remarks, including high-tide and weather/daylight conditions.

The implementation may still retain legacy `Paradip` as indicative until a specific berth is selected. A production recommendation should use a named berth profile where available.

## DBCT / Hay Point
DBCT is intentionally kept conditional where its public technical material does not provide a single universal vessel maximum that can replace terminal/vessel vetting. The engine therefore does not silently turn a design-depth figure into a maximum permitted draft.

## Other ports
Legacy project-port values remain explicitly classified by confidence until replaced with current terminal/port-authority records. The engine exposes the source and confidence in its output rather than hiding this uncertainty.
