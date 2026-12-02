import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
sys.path.insert(0, str(ROOT / "software"))

from rul import PhysicsInformedRUL


def main():
    parser = argparse.ArgumentParser(description="Train a verified VibraSense RUL artefact")
    parser.add_argument("--rows", required=True, help="JSON list of {features, rul_days} records")
    parser.add_argument("--out", required=True, help="output model path")
    args = parser.parse_args()
    records = json.loads(Path(args.rows).read_text(encoding="utf-8"))
    if not isinstance(records, list) or len(records) < 10:
        raise SystemExit("need at least 10 labelled records")
    rows = [record["features"] for record in records]
    targets = [float(record["rul_days"]) for record in records]
    model = PhysicsInformedRUL().fit(rows, targets)
    digest = model.save(args.out)
    print("saved %s sha256=%s samples=%d" % (args.out, digest, len(records)))


if __name__ == "__main__":
    main()
