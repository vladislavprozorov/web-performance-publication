"""Extract public per-navigation LCP values from the local PR4 campaign."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--blocks", required=True, type=int)
    args = parser.parse_args()
    manifest = json.loads((args.campaign / "manifest.json").read_text())
    source = (args.campaign / "records.jsonl").read_bytes()
    rows = []
    for line in source.splitlines():
        row = json.loads(line)
        if row["phase"] == "main" and row["valid"] and row["block"] <= args.blocks:
            rows.append({"block": row["block"], "profile": row["profile"], "strategy": row["strategy"],
                         "lcp_ms": row["vitals"]["LCP"]["value"]})
    rows.sort(key=lambda row: (row["block"], row["profile"], row["strategy"]))
    if args.blocks < 1 or len(rows) != args.blocks * 4:
        parser.error("export requires four valid observations in every selected block")
    data = b"".join((json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n").encode() for row in rows)
    declaration = {"schema": 1, "version": args.version, "blocks": args.blocks, "count": len(rows),
                   "sha256": hashlib.sha256(data).hexdigest(), "pr4_campaign": args.campaign.name,
                   "pr4_commit": manifest["source"]["commit"], "pr4_records_sha256": hashlib.sha256(source).hexdigest()}
    Path("data/lcp.jsonl").write_bytes(data)
    Path("data/manifest.json").write_text(json.dumps(declaration, indent=2) + "\n")


if __name__ == "__main__":
    main()
