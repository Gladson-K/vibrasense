import struct

NTP_EPOCH_OFFSET = 2208988800.0


def ntp_to_unix(timestamp):
    return float(timestamp) - NTP_EPOCH_OFFSET


def unix_to_ntp(timestamp):
    return float(timestamp) + NTP_EPOCH_OFFSET


def parse_ntp_packet(packet, client_receive_ts):
    data = bytes(packet)
    if len(data) < 48:
        raise ValueError("short NTP packet")
    server_receive_ts = ntp_to_unix(struct.unpack(">Q", data[32:40])[0])
    server_transmit_ts = ntp_to_unix(struct.unpack(">Q", data[40:48])[0])
    return {
        "client_transmit_ts": ntp_to_unix(struct.unpack(">Q", data[24:32])[0]),
        "server_receive_ts": server_receive_ts,
        "server_transmit_ts": server_transmit_ts,
        "client_receive_ts": float(client_receive_ts),
    }


def ntp_offset(client_transmit_ts, server_receive_ts, server_transmit_ts, client_receive_ts):
    offset = ((server_receive_ts - client_transmit_ts) + (server_transmit_ts - client_receive_ts)) / 2.0
    delay = (client_receive_ts - client_transmit_ts) - (server_transmit_ts - server_receive_ts)
    return {"offset_s": offset, "offset_ms": offset * 1000.0, "delay_ms": max(delay, 0.0) * 1000.0}


class DriftMonitor:
    def __init__(self, max_offset_ms=250.0, max_delay_ms=1000.0):
        self.max_offset_ms = float(max_offset_ms)
        self.max_delay_ms = float(max_delay_ms)
        self.samples = []

    def observe(self, node_id, measurement):
        offset_ms = float(measurement["offset_ms"])
        delay_ms = float(measurement["delay_ms"])
        ok = abs(offset_ms) <= self.max_offset_ms and delay_ms <= self.max_delay_ms
        sample = {
            "node_id": node_id,
            "offset_ms": offset_ms,
            "delay_ms": delay_ms,
            "status": "OK" if ok else "DRIFT",
        }
        self.samples.append(sample)
        if len(self.samples) > 1000:
            self.samples.pop(0)
        return sample

    def latest(self, node_id=None):
        for sample in reversed(self.samples):
            if node_id is None or sample["node_id"] == node_id:
                return sample
        return None
