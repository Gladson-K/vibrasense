# v06 validation record

## Scope

Thermal suite: MLX90640 hotspot mapping, ambient-compensated hotspot thresholds, thermal rate-of-rise projection, PT100/MAX31865 terminal-box conversion, and weekly PDF thermal reports.

## Automated evidence

| Check | Command | Coverage |
| --- | --- | --- |
| Syntax | `make syntax-check` | Python sources |
| Unit tests | `make test` | MLX frame validation, hotspot mapping, trend projection, alarm state, PT100, MAX31865, PDF report |
| API tests | `make test` | When Flask is installed: thermal POST/GET, trend, PT100, PDF response |
| Lint | `make lint` | Ruff checks |

## Synthetic acceptance evidence

- The trend test creates an 8-day synthetic temperature ramp and requires a projected threshold crossing at least 7 days ahead.
- This is software evidence only. It does not prove detection of real winding insulation degradation.

## Physical and human evidence still required

- Simulated winding insulation degradation rig run demonstrating detection at least 1 week before threshold trip.
- MLX90640 emissivity, distance, FOV, and reflected-temperature calibration per machine class.
- PT100/MAX31865 accuracy and fault-injection test at -40, 25, 100, and 150 °C.
- Enclosure thermal soak, EMC, and sensor-window contamination checks.
- Technician review of weekly PDF report content and alarm wording.

No thermal safety, fire-prevention, or predictive-maintenance performance claim is made without signed rig and plant records.
