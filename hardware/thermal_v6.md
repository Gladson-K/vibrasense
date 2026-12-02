# v06 thermal hardware note

## Contactless IR array option

- Sensor: MLX90640, 32 x 24 pixels, 55 degree or 110 degree FOV selected per machine access distance.
- Mounting: fixed bracket outside guarded area; target motor body and terminal box; avoid reflective tape unless emissivity is characterized.
- Ambient reference: separate board sensor or gateway ambient channel; do not use the IR array average as the only ambient reference.
- Calibration: record emissivity, distance, reflected temperature, and field of view for each machine class.
- Data: transmit ambient, max pixel temperature, hotspot count, and hotspot coordinates; never transmit raw plant images to external services.

## Contact PT100 terminal-box variant

- Sensor: Class A PT100, 3-wire or 4-wire, potted or spring-loaded probe.
- Interface: MAX31865 with 430 ohm reference; enable bias, fault detection, and 50/60 Hz rejection.
- Wiring: shielded twisted pair, separate from motor cables, shield bonded at gateway end only.
- Range: verify -40 to 150 °C at the probe and MAX31865 fault flags before enclosure release.
- Isolation: functional isolation is not a safety barrier; use an approved barrier where hazardous voltage is present.

## Thresholds and alarms

- Hotspot threshold: ambient-compensated delta, default 15 °C.
- Trend alarm: rate-of-rise projection to absolute threshold, default 80 °C.
- Alarms remain advisory; a thermal alarm must not replace a certified protection relay or maintenance procedure.
- No ATEX, electrical safety, or fire-protection certification claim is made by this note.
