"""Tests verifying relative CSS/HTML/JS paths and subfolder hosting (/supermarket/)."""

import re
from urllib.parse import urljoin

from fastapi.testclient import TestClient
import pytest
from starlette.applications import Starlette
from starlette.routing import Mount

from app.main import app
from init_db import init_database


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    """Create a fresh seeded temporary SQLite DB for path verification."""
    db_file = tmp_path / "test_paths.db"
    monkeypatch.setenv("INVENTORY_DB_PATH", str(db_file))
    init_database(db_path=db_file, seed=True, fresh=True)
    return db_file


def _extract_css_hrefs(html: str) -> list[str]:
    return re.findall(r'<link[^>]+rel="stylesheet"[^>]+href="([^"]+)"', html)


def test_all_rendered_pages_avoid_leading_slash_and_load_css_locally(isolated_db):
    """Rendered HTML pages use relative asset/nav URLs and CSS loads at root."""
    with TestClient(app) as client:
        for path in ("/", "/login", "/signup"):
            res = client.get(path)
            assert res.status_code == 200
            assert 'href="/' not in res.text
            assert 'action="/' not in res.text
            css_links = _extract_css_hrefs(res.text)
            assert css_links == ["static/style.css"]
            css_res = client.get(urljoin(f"http://testserver{path}", css_links[0]))
            assert css_res.status_code == 200
            assert "--bg:" in css_res.text

        # Sign in as ADMIN and test all protected pages across depths 0, 1, and 2
        login_res = client.post(
            "/login",
            data={"role": "ADMIN", "username": "admin", "password": "admin123"},
            follow_redirects=False,
        )
        assert login_res.status_code == 303

        expected_css = {
            "/dashboard": "static/style.css",
            "/ui/products": "../static/style.css",
            "/ui/orders": "../static/style.css",
            "/ui/reports": "../static/style.css",
            "/ui/users": "../static/style.css",
            "/ui/products/delete": "../../static/style.css",
        }
        for page_path, expected_href in expected_css.items():
            page_res = client.get(page_path)
            assert page_res.status_code == 200
            assert 'href="/' not in page_res.text
            assert 'action="/' not in page_res.text
            assert "fetch('/" not in page_res.text
            assert 'fetch("/' not in page_res.text
            css_links = _extract_css_hrefs(page_res.text)
            assert css_links == [expected_href]

            resolved_css_url = urljoin(f"http://testserver{page_path}", css_links[0])
            css_res = client.get(resolved_css_url)
            assert css_res.status_code == 200
            assert "--bg:" in css_res.text


def test_subfolder_mount_serves_css_links_and_redirects_cleanly(isolated_db):
    """Mounting the app under /supermarket/ preserves CSS loading, links, and auth redirects."""
    mounted_app = Starlette(routes=[Mount("/supermarket", app=app)])

    with TestClient(mounted_app) as client:
        # Unauthenticated /supermarket/ -> loads home with static/style.css -> /supermarket/static/style.css
        home = client.get("/supermarket/")
        assert home.status_code == 200
        assert 'href="static/style.css"' in home.text
        assert 'href="login"' in home.text
        assert 'href="signup"' in home.text

        css_home = client.get(urljoin("http://testserver/supermarket/", "static/style.css"))
        assert css_home.status_code == 200
        assert "--bg:" in css_home.text

        # Unauthenticated /supermarket/ui/products/delete redirects inside /supermarket/login
        anon_del = client.get("/supermarket/ui/products/delete", follow_redirects=False)
        assert anon_del.status_code == 303
        assert urljoin("http://testserver/supermarket/ui/products/delete", anon_del.headers["location"]) == (
            "http://testserver/supermarket/login"
        )

        # Log in inside /supermarket/subfolder and open depth-1 and depth-2 pages
        login_res = client.post(
            "/supermarket/login",
            data={"role": "ADMIN", "username": "admin", "password": "admin123"},
            follow_redirects=False,
        )
        assert login_res.status_code == 303
        assert urljoin("http://testserver/supermarket/login", login_res.headers["location"]) == (
            "http://testserver/supermarket/dashboard"
        )

        del_page = client.get("/supermarket/ui/products/delete")
        assert del_page.status_code == 200
        assert 'href="../../static/style.css"' in del_page.text
        css_del = client.get(urljoin("http://testserver/supermarket/ui/products/delete", "../../static/style.css"))
        assert css_del.status_code == 200
        assert "--bg:" in css_del.text
