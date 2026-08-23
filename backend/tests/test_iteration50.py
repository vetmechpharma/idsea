"""
Iteration 50 tests:
- CMS youtube_url / instagram_url persistence
- Public advisory-board endpoint
"""
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://registration-manager.preview.emergentagent.com").rstrip("/")
ADMIN_EMAIL = "admin@idsea.org"
ADMIN_PASS = "Admin@123"


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASS}, timeout=30)
    assert r.status_code == 200, f"admin login failed: {r.status_code} {r.text}"
    tok = r.json().get("token") or r.json().get("access_token")
    assert tok
    return tok


@pytest.fixture(scope="module")
def auth_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"}


# ---------- CMS: youtube_url / instagram_url ----------

def test_public_cms_returns_social_fields():
    r = requests.get(f"{BASE_URL}/api/public/cms", timeout=30)
    assert r.status_code == 200, r.text
    data = r.json()
    # fields must exist in response (possibly empty string)
    assert "youtube_url" in data, f"youtube_url missing from public/cms: keys={list(data.keys())}"
    assert "instagram_url" in data, f"instagram_url missing from public/cms: keys={list(data.keys())}"


def test_cms_update_persists_youtube_instagram(auth_headers):
    # get current cms
    r = requests.get(f"{BASE_URL}/api/admin/cms", headers=auth_headers, timeout=30)
    assert r.status_code == 200, r.text
    current = r.json()

    yt = "https://youtube.com/@idsea-test"
    ig = "https://instagram.com/idsea_test"
    payload = {**current, "youtube_url": yt, "instagram_url": ig}
    # remove non-writable fields
    for k in ("id", "_id", "created_at", "updated_at"):
        payload.pop(k, None)

    up = requests.put(f"{BASE_URL}/api/admin/cms", headers=auth_headers, json=payload, timeout=30)
    assert up.status_code in (200, 201), f"PUT admin/cms failed: {up.status_code} {up.text}"

    # verify via public endpoint
    g = requests.get(f"{BASE_URL}/api/public/cms", timeout=30)
    assert g.status_code == 200
    got = g.json()
    assert got.get("youtube_url") == yt, f"youtube_url not persisted: {got.get('youtube_url')}"
    assert got.get("instagram_url") == ig, f"instagram_url not persisted: {got.get('instagram_url')}"


# ---------- Advisory Board ----------

def test_public_advisory_board_endpoint():
    r = requests.get(f"{BASE_URL}/api/public/advisory-board", timeout=30)
    assert r.status_code == 200, r.text
    data = r.json()
    assert isinstance(data, list), f"expected list, got {type(data)}"
    # empty allowed. If has items, ensure category=advisory or at least name field
    for m in data:
        assert isinstance(m, dict)
        assert "_id" not in m


def test_admin_can_create_advisory_member(auth_headers):
    payload = {
        "name": "TEST Advisory Member",
        "designation": "Advisor",
        "category": "advisory",
        "order": 999,
    }
    # try common endpoint
    r = requests.post(f"{BASE_URL}/api/admin/executive", headers=auth_headers, json=payload, timeout=30)
    assert r.status_code in (200, 201), f"{r.status_code} {r.text}"
    created = r.json()
    mid = created.get("id") or created.get("_id")

    # verify public endpoint returns advisory member
    g = requests.get(f"{BASE_URL}/api/public/advisory-board", timeout=30)
    assert g.status_code == 200
    names = [m.get("name") for m in g.json()]
    assert "TEST Advisory Member" in names

    # cleanup
    if mid:
        requests.delete(f"{BASE_URL}/api/admin/executive/{mid}", headers=auth_headers, timeout=30)
