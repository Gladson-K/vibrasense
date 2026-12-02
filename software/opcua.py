from validation import valid_node_id

SERVER = {
    "endpoint": "opc.tcp://127.0.0.1:4840",
    "security_policy": "None",
    "binding": "loopback",
    "role": "read-only",
}

TAG_DEFINITIONS = (
    ("rms_vel", "RmsVelocity", "Double"),
    ("peak", "PeakAcceleration", "Double"),
    ("crest", "CrestFactor", "Double"),
    ("kurt", "Kurtosis", "Double"),
    ("cur_rms", "MotorCurrentRms", "Double"),
    ("temp", "BearingTemperature", "Double"),
    ("b1", "Band1Energy", "Double"),
    ("b2", "Band2Energy", "Double"),
    ("b3", "Band3Energy", "Double"),
)


def server_config():
    return dict(SERVER)


def tag_tree(node_id, snapshot):
    if not valid_node_id(node_id):
        raise ValueError("invalid node id")
    tags = []
    for field, browse_name, data_type in TAG_DEFINITIONS:
        value = snapshot.get(field)
        tags.append({
            "node_id": "ns=2;s=%s.%s" % (node_id, browse_name),
            "browse_name": browse_name,
            "data_type": data_type,
            "value": None if value is None else round(float(value), 6),
            "access": "read-only",
        })
    tags.append({
        "node_id": "ns=2;s=%s.Status" % node_id,
        "browse_name": "Status",
        "data_type": "String",
        "value": snapshot.get("status", "OK"),
        "access": "read-only",
    })
    return {"node": node_id, "endpoint": SERVER["endpoint"], "tags": tags}
