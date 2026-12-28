from datetime import datetime
from pathlib import Path

import pytest

from scripts.cve_badge import badge, exceptions, page, rules


def report(*severities, **changes):
    return {"runs": [{"tool": {"driver": {"rules": [
        {"id": f"CVE-{i}", "shortDescription": {"text": f"CVE-{i}: Bad thing"},
         "properties": {
             "tags": [s], "affected_version": ">=1,<2", "purls": ["pkg:pypi/a@1"],
         }} | changes
        for i, s in enumerate(severities)
    ]}}}]}


@pytest.mark.parametrize(("severities", "message", "color"), [
    ([], "none", "brightgreen"),
    (["LOW"], "1 low", "yellowgreen"),
    (["LOW", "HIGH", "LOW", "MEDIUM"], "1 high, 1 medium, 2 low", "red"),
    (["UNSPECIFIED"], "1 unrated", "lightgrey"),
])
def test_badge(severities, message, color):
    result = badge(rules(report(*severities)))
    assert (result["message"], result["color"]) == (message, color)


@pytest.mark.parametrize("broken", [{}, {"runs": []}])
def test_broken_report_is_not_clean(broken):
    with pytest.raises((KeyError, SystemExit)):
        rules(broken)


def test_page():
    def text(*args, **changes):
        found = rules(report(*args, **changes))
        return page(found, "a/b:edge", "https://run", datetime(2026, 1, 2))

    lines = text("LOW", "HIGH").splitlines()
    assert "on 2026-01-02 at 00:00 UTC and found: **1 high, 1 low**" in lines[2]
    assert lines[6] == ("| High | [CVE-1](https://scout.docker.com/v/CVE-1): Bad thing "
                        "| pypi/a@1 | &gt;=1,&lt;2 | No fix yet |")
    assert lines[7].startswith("| Low | [CVE-0]")
    assert "**none**" in text() and "| Severity" not in text()
    hostile = text("LOW", shortDescription={"text": "x | [a](http://b) <img>\n# c"}).splitlines()
    assert hostile[6].count("|") == 6 and "[a]" not in hostile[6] and "<img" not in hostile[6]


def test_page_says_what_was_left_out():
    excepted = exceptions(Path(".vex"))
    text = page([], "a/b:edge", "https://run", datetime(2026, 1, 2), excepted)
    assert "**none**" in text
    assert ("- [GHSA-xmj3-9gf7-h52w](https://scout.docker.com/v/GHSA-xmj3-9gf7-h52w) in "
            "pypi/setuptools@70.3.0: pip bundles only") in text
