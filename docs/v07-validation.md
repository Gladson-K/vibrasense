# v07 validation record

## Scope

Physics-informed ML: operating-envelope conditioning, Weibull plus gradient-boosting RUL regression with uncertainty intervals, plain-language alert explanations, and monthly model-review reporting.

## Automated evidence

| Check | Command | Coverage |
| --- | --- | --- |
| Syntax | `make syntax-check` | Python sources |
| Unit tests | `make test` | Regime normalization, RUL fit/predict, uncertainty bounds, explanation drivers, verified artefact roundtrip, drift/accuracy report |
| API tests | `make test` | When Flask is installed: model-review endpoint and missing-RUL-model handling |
| Lint | `make lint` | Ruff checks |

## Synthetic acceptance evidence

- The RUL test trains on a synthetic degradation series and requires MAE at most 15% of full life.
- The explanation test requires ranked plain-language drivers with standard-deviation statements.
- The artefact test requires SHA-256 verification and rejection after tampering.
- This is software evidence only. It does not prove RUL accuracy on real machines.

## Physical and human evidence still required

- Rig degradation runs with labelled end-of-life and holdout MAE at most 15% of true life.
- Uncertainty-interval calibration on field or rig data.
- Technician comprehension test for the explanation panel, with named participants and recorded answers.
- Monthly review report accepted by the maintenance owner.
- Dataset provenance, retraining records, and model hash changes recorded in the model card.

No RUL accuracy, maintenance-scheduling, or production-readiness claim is made without signed rig and plant records.
