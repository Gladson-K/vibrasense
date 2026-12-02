# Model card — VibraSense advisory baseline

## Identity

- Repository: `vibrasense`
- Version: v07 physics-informed advisory models
- Released artefact: none checked in
- Runtime format: canonical JSON with SHA-256 sidecar, verified before load
- Models: statistical baseline, safe MLP autoencoder, operating-envelope RUL regressor, Weibull uncertainty prior

## Intended use

Advisory anomaly scoring, remaining-useful-life (RUL) estimation, and plain-language alert explanation for machine-health decision support. A human reviews alarms and decides whether to inspect equipment.

## Out of scope

Safety shutdown, protective relaying, medical use, certification evidence, autonomous control, and any claim of regulatory compliance.

## Metrics and limits

- Statistical baseline requires at least 100 windows before scoring.
- Autoencoder training requires at least 500 healthy windows.
- Seeded-fault replay acceptance target: at least 90% of injected fault windows in ALARM after escalation.
- RUL training requires at least 10 labelled degradation records; v07 synthetic acceptance target is MAE at most 15% of full life.
- RUL uncertainty intervals combine gradient-boosting residual spread with a Weibull prior; intervals are advisory, not calibrated safety bounds.
- Explanation output lists feature deviations from the operating-regime envelope; it does not establish causation.
- No field accuracy, false-alarm rate, RUL performance, or production detection performance is claimed without recorded evidence.

Known failure modes: loose mounting, changing load regime, sensor drift, network loss, unrepresentative healthy data, extrapolation beyond the labelled degradation envelope, and synthetic-only training data.

## Safety

- Human oversight: technician review required.
- Artefact verification: SHA-256 sidecar checked before load; tampered artefacts are rejected.
- Advisory/autonomous: advisory only.
- Independent control: plant protection remains outside VibraSense.

## Maintenance

Owner: named project owner to be assigned. Record every retrain, threshold change, dataset change, and artefact hash change in the change description and update this card in the same commit.
