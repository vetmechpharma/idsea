"""Tests for Archive/Timeline module - backend endpoints."""
import os
import pytest
import requests

from dotenv import load_dotenv
load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{BASE}/api/auth/login",
                      json={"email": "admin@idsea.org", "password": "Admin@123"},
                      timeout=15)
    assert r.status_code == 200, r.text
    tok = r.json().get("token") or r.json().get("access_token")
    assert tok
    return tok


@pytest.fixture(scope="module")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"}


class TestArchivePublic:
    def test_public_list(self):
        r = requests.get(f"{BASE}/api/public/archives", timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        # Seed says 4 published entries
        for a in data:
            assert a.get("status") == "published"

    def test_public_years(self):
        r = requests.get(f"{BASE}/api/public/archives/years", timeout=15)
        assert r.status_code == 200
        years = r.json()
        assert isinstance(years, list)


class TestArchiveAdminCRUD:
    created_id = None
    dup_id = None

    def test_admin_list(self, admin_headers):
        r = requests.get(f"{BASE}/api/admin/archives", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_create_archive(self, admin_headers):
        payload = {
            "heading": "TEST_ArchiveEntry",
            "description": "Test description",
            "category": "event",
            "icon": "calendar",
            "year": 2026,
            "month": 1,
            "date": 15,
            "status": "published",
            "content": "<p>Rich content</p>",
        }
        r = requests.post(f"{BASE}/api/admin/archives", headers=admin_headers, json=payload, timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("id")
        assert data["heading"] == "TEST_ArchiveEntry"
        assert data["status"] == "published"
        assert "_id" not in data
        TestArchiveAdminCRUD.created_id = data["id"]

    def test_public_detail_by_id(self, admin_headers):
        aid = TestArchiveAdminCRUD.created_id
        assert aid
        r = requests.get(f"{BASE}/api/public/archives/{aid}", timeout=15)
        assert r.status_code == 200
        assert r.json()["id"] == aid

    def test_update_archive(self, admin_headers):
        aid = TestArchiveAdminCRUD.created_id
        r = requests.put(f"{BASE}/api/admin/archives/{aid}", headers=admin_headers,
                         json={"heading": "TEST_ArchiveEntry_Updated"}, timeout=15)
        assert r.status_code == 200
        # verify via admin GET
        g = requests.get(f"{BASE}/api/admin/archives/{aid}", headers=admin_headers, timeout=15)
        assert g.status_code == 200
        assert g.json()["heading"] == "TEST_ArchiveEntry_Updated"

    def test_duplicate_archive(self, admin_headers):
        aid = TestArchiveAdminCRUD.created_id
        r = requests.post(f"{BASE}/api/admin/archives/{aid}/duplicate", headers=admin_headers, timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("id") and data["id"] != aid
        assert "(Copy)" in data["heading"]
        assert data["status"] == "draft"
        TestArchiveAdminCRUD.dup_id = data["id"]

    def test_duplicate_not_in_public(self):
        dup_id = TestArchiveAdminCRUD.dup_id
        r = requests.get(f"{BASE}/api/public/archives/{dup_id}", timeout=15)
        assert r.status_code == 404  # draft shouldn't be public

    def test_delete_archives(self, admin_headers):
        for aid in [TestArchiveAdminCRUD.created_id, TestArchiveAdminCRUD.dup_id]:
            if aid:
                r = requests.delete(f"{BASE}/api/admin/archives/{aid}", headers=admin_headers, timeout=15)
                assert r.status_code == 200
        # verify deletion
        r = requests.get(f"{BASE}/api/admin/archives/{TestArchiveAdminCRUD.created_id}",
                         headers=admin_headers, timeout=15)
        assert r.status_code == 404
