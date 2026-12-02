import struct

from validation import valid_node_id

PLC_PROFILES = {
    "siemens_s7_1200": {
        "vendor": "Siemens",
        "model": "S7-1200",
        "transport": "tcp",
        "word_order": "big",
        "base_register": 40001,
        "poll_interval_ms": 2000,
    },
    "automationdirect": {
        "vendor": "AutomationDirect",
        "model": "Click PLC",
        "transport": "rtu",
        "word_order": "big",
        "base_register": 40001,
        "poll_interval_ms": 1500,
    },
}

REGISTER_FIELDS = ("rms_vel", "peak", "crest", "kurt", "cur_rms", "temp", "b1", "b2", "b3")


def encode_float(value):
    words = struct.unpack(">HH", struct.pack(">f", float(value or 0.0)))
    return list(words)


def decode_float(words):
    if len(words) != 2:
        raise ValueError("float requires two registers")
    return float(struct.unpack(">f", struct.pack(">HH", *words))[0])


def snapshot_registers(snapshot, node_id="node"):
    if not valid_node_id(node_id):
        raise ValueError("invalid node id")
    registers = []
    for field in REGISTER_FIELDS:
        registers.extend(encode_float(snapshot.get(field)))
    registers.append(1 if snapshot.get("status") == "ALARM" else 0)
    timestamp = int(float(snapshot.get("ts", 0)))
    registers.extend(((timestamp >> 16) & 0xFFFF, timestamp & 0xFFFF))
    return registers


def plc_profiles():
    return {key: dict(value) for key, value in PLC_PROFILES.items()}


def read_holding(node_id, snapshot, start, count, profile="siemens_s7_1200"):
    if profile not in PLC_PROFILES:
        raise ValueError("unknown PLC profile")
    if not valid_node_id(node_id):
        raise ValueError("invalid node id")
    start = int(start)
    count = int(count)
    registers = snapshot_registers(snapshot, node_id)
    if start < 0 or count < 1 or start + count > len(registers):
        raise ValueError("register range out of bounds")
    return list(registers[start:start + count])


def tcp_adu(transaction_id, unit_id, pdu):
    if not 0 <= transaction_id <= 0xFFFF or not 0 <= unit_id <= 0xFF:
        raise ValueError("modbus id out of range")
    return struct.pack(">HHHB", transaction_id, 0, len(pdu) + 1, unit_id) + pdu


def read_request_pdu(start, count):
    if start < 0 or start > 0xFFFF or count < 1 or count > 0x7D:
        raise ValueError("modbus request out of range")
    return struct.pack(">BHH", 3, start, count)


def read_response_pdu(registers):
    if not registers or len(registers) > 0x7D:
        raise ValueError("modbus response out of range")
    payload = bytes([len(registers) * 2])
    for word in registers:
        payload += struct.pack(">H", word & 0xFFFF)
    return struct.pack(">B", 3) + payload


def crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc & 0xFFFF


def rtu_frame(unit_id, pdu):
    if not 0 <= unit_id <= 0xFF:
        raise ValueError("modbus unit id out of range")
    body = bytes([unit_id]) + bytes(pdu)
    crc = crc16(body)
    return body + struct.pack("<H", crc)


def read_response(node_id, snapshot, start, count, profile="siemens_s7_1200"):
    registers = read_holding(node_id, snapshot, start, count, profile)
    pdu = read_response_pdu(registers)
    return {
        "node_id": node_id,
        "profile": profile,
        "start": int(start),
        "count": int(count),
        "registers": registers,
        "tcp_adu": tcp_adu(1, 1, pdu).hex(),
        "rtu_frame": rtu_frame(1, pdu).hex(),
    }
