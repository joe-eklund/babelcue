"""Turn a Docker Scout SARIF report into a shields.io badge and a page to link it to:
cve_badge.py report.sarif image run-url folder [folder-with-vex-files]"""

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


def exceptions(folder: Path) -> list[tuple[str, str, str]]:
    """What the project itself says is not a problem: (vulnerability, packages, reason)."""
    found = []
    for path in sorted(folder.glob("*.json")):
        for s in json.loads(path.read_text("utf-8"))["statements"]:
            packages = {c["@id"] for p in s["products"] for c in p.get("subcomponents", [])}
            found.append((s["vulnerability"]["name"], ", ".join(sorted(packages)),
                          s["impact_statement"]))
    return found


def page(
    found: list[dict], image: str, run_url: str, now: datetime,
    excepted: list[tuple[str, str, str]] = (),
) -> str:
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
    if excepted:
        lines += [
            "", "Left out, because this project has checked that they are no problem here:", "",
        ]
        lines += [
            f"- [{_cell(name)}](https://scout.docker.com/v/{_cell(name)}) in "
            f"{_cell(packages.replace('pkg:', ''))}: {_cell(reason)}"
            for name, packages, reason in excepted
        ]
    lines += [
        "", "Vulnerabilities that Docker has examined in its base images and found not to be a "
        "problem there are left out. This page is replaced by every scan.", "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    source, image, run_url, folder, *vex = sys.argv[1:]
    excepted = [e for v in vex for e in exceptions(Path(v))]
    found = rules(json.loads(Path(source).read_text("utf-8")))
    Path(folder, "vulnerabilities.json").write_text(json.dumps(badge(found)) + "\n", "utf-8")
    Path(folder, "README.md").write_text(
        page(found, image, run_url, datetime.now(UTC), excepted), "utf-8")
