"""Read the opt-in PostModelRequest journal. Never infer subscription usage."""
from collections import Counter, defaultdict
import json
import re


def report(root, trial):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", trial):
        raise ValueError("Invalid trial ID")
    path = root / "art/build/head-v250/harness-trials/telemetry" / f"trial-{trial}.jsonl"
    if path.resolve() != path or not path.is_file():
        raise ValueError("No local journal. Set CIV6_HARNESS_TRIAL_ID before starting Codex with the telemetry hook.")
    with path.open("rb") as stream:
        raw = stream.read(1024**2 + 1)
    if not raw or len(raw) > 1024**2:
        raise ValueError("Empty or oversized journal")
    groups = defaultdict(list)
    for line in raw.splitlines():
        row = json.loads(line)
        if (not isinstance(row, dict) or row.get("schema_version") != 1 or row.get("trial") != trial
                or row.get("status") not in ("completed", "failed", "cancelled")):
            raise ValueError("Unexpected trial record")
        model = row.get("model")
        if model is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}", model):
            raise ValueError("Invalid model")
        groups[model or "unknown"].append(row)
    print("Recorded attempts only. ? = incomplete. No subscription quota estimate.")
    for model, rows in sorted(groups.items()):
        status = Counter(row["status"] for row in rows)
        print(model, len(rows), "requests", dict(status))
        for field in ("input_tokens", "cached_input_tokens", "output_tokens", "total_tokens"):
            values = [r["token_usage"].get(field) for r in rows if isinstance(r.get("token_usage"), dict)]
            known = [n for n in values if type(n) is int and n >= 0]
            print(" ", field, sum(known) if len(known) == len(rows) else f"? ({len(known)}/{len(rows)} recorded)")
