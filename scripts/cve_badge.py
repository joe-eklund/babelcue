"""Turn a Docker Scout SARIF report into a shields.io badge and a page to link it to:
cve_badge.py report.sarif image run-url folder"""

import json
import re
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

COLORS = {"critical": "red", "high": "red", "medium": "orange", "low": "yellowgreen"}
SEVERITIES = [*COLORS, "unrated"]


def severity(rule: dict) -> str:
    properties = rule["properties"]
    names = [properties.get("cvssV3_severity", ""), *properties.get("tags", [])]
    return next((n.lower() for n in names if n.lower() in COLORS), "unrated")


def rules(report: dict) -> list[dict]:
    """The vulnerabilities, worst first. A broken report must fail, not look clean."""
    if not report["runs"]:
        raise SystemExit("The report has no results section.")
    found = [r for run in report["runs"] for r in run["tool"]["driver"].get("rules") or []]
    return sorted(found, key=lambda r: SEVERITIES.index(severity(r)))


def badge(found: list[dict]) -> dict:
    counts = Counter(map(severity, found))
    return {
        "schemaVersion": 1,
        "label": "vulnerabilities",
        "message": ", ".join(f"{counts[s]} {s}" for s in SEVERITIES if counts[s]) or "none",
        "color": COLORS.get(severity(found[0]), "lightgrey") if found else "brightgreen",
    }


def _cell(value: str) -> str:
    """Descriptions come from public databases, so keep them from changing the page."""
    value = re.sub(r"[^\w .,:;/@()'+<>=-]", " ", value)
    return value.replace("<", "&lt;").replace(">", "&gt;").strip()


def page(found: list[dict], image: str, run_url: str, now: datetime) -> str:
    lines = [
        "# Known vulnerabilities", "",
        f"Docker Scout checked `{image}` on {now:%Y-%m-%d at %H:%M} UTC and found: "
        f"**{badge(found)['message']}**. [Scan run]({run_url})", "",
    ]
    if found:
        lines += ["| Severity | Vulnerability | Package | Affected | Fixed in |",
                  "| --- | --- | --- | --- | --- |"]
    for rule in found:
        properties = rule["properties"]
        name = _cell(rule["id"])
        title = _cell(rule["shortDescription"]["text"].removeprefix(f"{rule['id']}: "))
        packages = ", ".join(_cell(p.removeprefix("pkg:")) for p in properties.get("purls", []))
        lines.append(
            f"| {severity(rule).capitalize()} "
            f"| [{name}](https://scout.docker.com/v/{name}): {title} | {packages} "
            f"| {_cell(properties.get('affected_version') or '')} "
            f"| {_cell(properties.get('fixed_version') or 'No fix yet')} |"
        )
    lines += [
        "", "Vulnerabilities that Docker has examined in its base images and found not to be a "
        "problem there are left out. This page is replaced by every scan.", "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    source, image, run_url, folder = sys.argv[1:]
    found = rules(json.loads(Path(source).read_text("utf-8")))
    Path(folder, "vulnerabilities.json").write_text(json.dumps(badge(found)) + "\n", "utf-8")
    Path(folder, "README.md").write_text(page(found, image, run_url, datetime.now(UTC)), "utf-8")
