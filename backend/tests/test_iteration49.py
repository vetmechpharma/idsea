"""Iteration 49 tests: map_embed_url in CMS, Sponsors CRUD, Popup CRUD, public sponsors filter."""
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN_EMAIL = "admin@idsea.org"
ADMIN_PASSWORD = "Admin@123"


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=30)
    if r.status_code != 200:
        pytest.skip(f"admin login failed: {r.status_code} {r.text[:200]}")
    return r.json().get("token") or r.json().get("access_token")


@pytest.fixture(scope="module")
def h(admin_token):
    return {"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"}


# ---------- CMS map_embed_url ----------
class TestCMSMapEmbed:
    def test_public_cms_has_map_embed_url(self):
        r = requests.get(f"{BASE_URL}/api/public/cms", timeout=20)
        assert r.status_code == 200
        assert "map_embed_url" in r.json()

    def test_put_cms_persists_map_embed_url(self, h):
        val = "https://www.google.com/maps/embed?pb=TEST_ITER49"
        r = requests.put(f"{BASE_URL}/api/admin/cms", json={"map_embed_url": val}, headers=h, timeout=20)
        assert r.status_code == 200, r.text
        g = requests.get(f"{BASE_URL}/api/public/cms", timeout=20)
        assert g.status_code == 200
        assert g.json().get("map_embed_url") == val


# ---------- Sponsors CRUD ----------
class TestSponsors:
    created_ids = []

    def test_admin_list_sponsors(self, h):
        r = requests.get(f"{BASE_URL}/api/admin/sponsors", headers=h, timeout=20)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_create_sponsor(self, h):
        payload = {
            "name": "TEST_Iter49 Corp",
            "logo_url": "https://via.placeholder.com/200x100.png",
            "website_url": "https://example.com",
            "tier": "corporate",
            "order": 1,
        }
        r = requests.post(f"{BASE_URL}/api/admin/sponsors", json=payload, headers=h, timeout=20)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "_id" not in data  # ObjectId must be stripped
        assert data["name"] == payload["name"]
        assert "id" in data
        TestSponsors.created_ids.append(data["id"])

    def test_public_sponsors_returns_enabled(self):
        r = requests.get(f"{BASE_URL}/api/public/sponsors", timeout=20)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        # Newly created sponsor with no event_id should appear in global list
        names = [s.get("name") for s in data]
        assert any("TEST_Iter49" in n for n in names if n)

    def test_public_sponsors_filter_by_event(self, h):
        # Create sponsor with event_id
        payload = {"name": "TEST_Iter49 Event Sponsor", "logo_url": "x", "tier": "gold", "event_id": "evt_test_iter49"}
        r = requests.post(f"{BASE_URL}/api/admin/sponsors", json=payload, headers=h, timeout=20)
        assert r.status_code == 200
        sid = r.json()["id"]
        TestSponsors.created_ids.append(sid)

        # Query filtered
        r2 = requests.get(f"{BASE_URL}/api/public/sponsors?event_id=evt_test_iter49", timeout=20)
        assert r2.status_code == 200
        names = [s.get("name") for s in r2.json()]
        assert "TEST_Iter49 Event Sponsor" in names

        # Global list should NOT include the event-tied sponsor
        r3 = requests.get(f"{BASE_URL}/api/public/sponsors", timeout=20)
        global_names = [s.get("name") for s in r3.json()]
        assert "TEST_Iter49 Event Sponsor" not in global_names

    def test_delete_sponsor(self, h):
        # Clean up all created
        for sid in TestSponsors.created_ids:
            r = requests.delete(f"{BASE_URL}/api/admin/sponsors/{sid}", headers=h, timeout=20)
            assert r.status_code == 200


# ---------- Popup ----------
class TestPopup:
    def test_get_admin_popup(self, h):
        r = requests.get(f"{BASE_URL}/api/admin/popup", headers=h, timeout=20)
        assert r.status_code == 200
        assert isinstance(r.json(), dict)

    def test_put_popup_disabled_returns_null_public(self, h):
        payload = {"enabled": False, "title": "TEST_Iter49 Popup", "description": "hidden"}
        r = requests.put(f"{BASE_URL}/api/admin/popup", json=payload, headers=h, timeout=20)
        assert r.status_code == 200
        r2 = requests.get(f"{BASE_URL}/api/public/popup", timeout=20)
        assert r2.status_code == 200
        assert r2.json() is None

    def test_put_popup_enabled_returns_data_public(self, h):
        payload = {
            "enabled": True,
            "title": "TEST_Iter49 Popup Enabled",
            "description": "hello",
            "image_url": "https://via.placeholder.com/400x300.png",
            "button_text": "Learn More",
            "button_url": "https://example.com",
        }
        r = requests.put(f"{BASE_URL}/api/admin/popup", json=payload, headers=h, timeout=20)
        assert r.status_code == 200
        r2 = requests.get(f"{BASE_URL}/api/public/popup", timeout=20)
        assert r2.status_code == 200
        data = r2.json()
        assert data is not None
        assert data["title"] == payload["title"]
        assert data["enabled"] is True
        assert "_id" not in data

    def test_cleanup_disable_popup(self, h):
        r = requests.put(f"{BASE_URL}/api/admin/popup", json={"enabled": False}, headers=h, timeout=20)
        assert r.status_code == 200
