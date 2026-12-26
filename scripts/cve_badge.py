"""Turn a Docker Scout SARIF report into a shields.io badge: cve_badge.py report.sarif"""

import json
import sys
from collections import Counter

COLORS = {"critical": "red", "high": "red", "medium": "orange", "low": "yellowgreen"}


def badge(report: dict) -> dict:
    counts = Counter()
    for run in report["runs"]:  # a broken report must fail, not look clean
        for rule in run["tool"]["driver"].get("rules") or []:
            severity = str(rule["properties"].get("cvssV3_severity", "")).lower()
            if severity not in COLORS:
                tags = [t.lower() for t in rule["properties"].get("tags", [])]
                severity = next((t for t in tags if t in COLORS), "unrated")
            counts[severity] += 1
    if not report["runs"]:
        raise SystemExit("The report has no results section.")
    found = [s for s in (*COLORS, "unrated") if counts[s]]
    return {
        "schemaVersion": 1,
        "label": "vulnerabilities",
        "message": ", ".join(f"{counts[s]} {s}" for s in found) or "none",
        "color": COLORS.get(found[0], "lightgrey") if found else "brightgreen",
    }


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as file:
        print(json.dumps(badge(json.load(file))))
