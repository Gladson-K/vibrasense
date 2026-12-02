# v05 validation record

## Scope

Industrial connectivity: Modbus TCP/RTU register maps for Siemens S7-1200 and AutomationDirect reference profiles, OPC-UA read-only tag provider, CSV and InfluxDB historian export, Grafana datasource manifest, and NTP offset/drift monitoring.

## Automated evidence

| Check | Command | Coverage |
| --- | --- | --- |
| Syntax | `make syntax-check` | Python sources |
| Unit tests | `make test` | Register map, float encoding, TCP/RTU frames, OPC-UA tags, historian export, NTP offset, drift status |
| API tests | `make test` | When Flask is installed: profiles, Modbus response, OPC-UA tags, historian export, time drift, loopback-only link |
| Lint | `make lint` | Ruff checks |

## Physical and integration evidence still required

- Bench interop with Siemens S7-1200 and AutomationDirect reference PLCs using the shipped register map and no custom PLC code.
- Approved OPC-UA stack validation against the read-only tag provider.
- InfluxDB/Grafana deployment validation on the target historian.
- PoE splitter and wired Ethernet node EMC, isolation, brownout, and thermal testing.
- Plant NTP source validation and drift thresholds signed off by the site owner.

No PLC interoperability, OPC-UA compliance, PoE safety, or production readiness claim is made without signed bench and plant records.
