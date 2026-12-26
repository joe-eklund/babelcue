import pytest

from scripts.cve_badge import badge


def report(*severities):
    rules = [{"properties": {"tags": [s]} | ({"cvssV3_severity": s} if s != "LOW" else {})}
             for s in severities]
    return {"runs": [{"tool": {"driver": {"rules": rules}}}]}


@pytest.mark.parametrize(("severities", "message", "color"), [
    ([], "none", "brightgreen"),
    (["LOW"], "1 low", "yellowgreen"),
    (["LOW", "HIGH", "LOW", "MEDIUM"], "1 high, 1 medium, 2 low", "red"),
    (["UNSPECIFIED"], "1 unrated", "lightgrey"),
])
def test_badge(severities, message, color):
    result = badge(report(*severities))
    assert (result["message"], result["color"]) == (message, color)


@pytest.mark.parametrize("broken", [{}, {"runs": []}])
def test_broken_report_is_not_clean(broken):
    with pytest.raises((KeyError, SystemExit)):
        badge(broken)
