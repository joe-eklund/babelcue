"""Root files of the built frontend, and the brand files staying untouched copies."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import _policy, create_app

REPO = Path(__file__).parent.parent
BRAND = REPO / "docs" / "babelcue-brand"


@pytest.fixture
def client(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<title>page</title>")
    (tmp_path / "site.webmanifest").write_text("{}")
    (tmp_path / "favicon.ico").write_bytes(b"icon")
    (tmp_path.parent / "secret.txt").write_text("secret")
    monkeypatch.setenv("STATIC_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield TestClient(create_app())  # not entered, so no database is needed
    get_settings.cache_clear()


def test_root_files_have_their_types(client):
    manifest = client.get("/site.webmanifest")
    assert (manifest.text, manifest.headers["content-type"]) == ("{}", "application/manifest+json")
    icon = client.get("/favicon.ico")
    assert (icon.content, icon.headers["content-type"]) == (b"icon", "image/x-icon")


@pytest.mark.parametrize("path", ["/", "/titles", "/files/1", "/%2e%2e/secret.txt"])
def test_everything_else_is_the_page(client, path):
    assert client.get(path).text == "<title>page</title>"


def test_pages_say_what_browsers_may_load(client):
    for path in ("/", "/favicon.ico", "/api/none"):
        headers = client.get(path).headers
        assert headers["x-content-type-options"] == "nosniff"
        assert "default-src 'none'; script-src 'self';" in headers["content-security-policy"]
    assert client.get("/docs").headers["content-security-policy"] == "frame-ancestors 'none'"
    digest = "ypeBEsobvcr6wjGzmiPcTaeG7/gUfE5yuYB3ha/uSLs="  # of the letter a
    assert f"'sha256-{digest}'" in _policy("<script>a</script><script src='b'></script>")


def test_brand_files_are_exact_copies():
    copies = [
        p for folder in ("frontend/public", "frontend/src/assets/brand")
        for p in (REPO / folder).iterdir() if p.name != "site.webmanifest"
    ]
    originals = {p.name for p in BRAND.iterdir() if p.name[0] != "."} - {"logo-on-navy.svg"}
    assert {p.name for p in copies} == originals
    for copy in copies:
        assert copy.read_bytes() == (BRAND / copy.name).read_bytes(), copy.name


def test_readme_logo_is_the_dark_logo_on_a_panel():
    original = (BRAND / "logo-on-dark.svg").read_text()
    shapes = original[original.index("<g ") : original.index("</svg>")]
    assert shapes in (BRAND / "logo-on-navy.svg").read_text()
