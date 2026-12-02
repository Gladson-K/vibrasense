# v05 industrial connectivity hardware note

## PoE splitter option

- Input: IEEE 802.3af, Class 1, 36-57 V DC.
- Output: isolated 5 V at 1.5 A for the gateway or node carrier.
- Isolation: 1.5 kV minimum, reinforced barrier between PoE and sensor ground.
- Protection: TVS on pairs, resettable fuse, reverse-polarity and inrush limiting.
- Thermal: verify splitter case temperature at 40 °C ambient before enclosure release.

## Wired Ethernet node variant

- PHY: LAN8720A or approved equivalent, RMII, 10/100 Mbit/s.
- Connector: shielded RJ45 with strain relief and locking boot.
- Magnetics: integrated or approved discrete module with ESD and surge protection.
- Cable: CAT5e or better, industrial jacket, maximum 90 m channel.
- Network: static address or DHCP reservation; gateway only on the plant management VLAN.
- Time: NTP client with drift monitor; do not expose the gateway to the public internet.

## Interface boundaries

- Modbus and OPC-UA adapters are read-only by default.
- Historian export uses local CSV or loopback InfluxDB unless a reviewed egress rule exists.
- PLC write-back is out of scope for v05 and requires a hazard review before implementation.
- No ATEX, PoE safety, EMC, or cybersecurity certification claim is made by this note.
