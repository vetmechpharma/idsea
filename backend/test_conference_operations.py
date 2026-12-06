"""Conference360 operations unit tests; mock database access, never use live data."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError
import server

class MoneyTests(unittest.TestCase):
    def test_money_rounding(self):
        self.assertEqual(server.reconciliation_minor("123.456"),12346)
        self.assertEqual(server.reconciliation_minor(0),0)
        self.assertEqual(server.reconciliation_minor("1.005"),101)

    def test_invalid_money(self):
        for value in (None,"bad","NaN","Infinity",-1):
            with self.subTest(value=value):
                self.assertIsNone(server.reconciliation_minor(value))

    def test_quota_queries(self):
        self.assertEqual(server.capacity_bucket_query("E","category_limits","student"),{"event_id":"E","registration_category":"student"})
        self.assertEqual(server.capacity_bucket_query("E","member_plan_limits","farmer"),{"event_id":"E","registration_category":"member","member_category":"farmer"})

class CapacityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.fake=SimpleNamespace(
            event_capacity=SimpleNamespace(find_one=AsyncMock(return_value={"limit":2})),
            event_registrations=SimpleNamespace(count_documents=AsyncMock(return_value=2),insert_one=AsyncMock()),
            event_capacity_locks=SimpleNamespace(insert_one=AsyncMock(),delete_one=AsyncMock()))
        self.p=patch.object(server,"db",self.fake)
        self.p.start()
        self.addCleanup(self.p.stop)

    async def test_full_blocks_insert_and_releases_lock(self):
        with self.assertRaises(HTTPException) as exc:
            await server.capacity_insert("E",{"registration_category":"student"})
        self.assertEqual(exc.exception.status_code,409)
        self.fake.event_registrations.insert_one.assert_not_awaited()
        self.fake.event_capacity_locks.delete_one.assert_awaited_once()

    async def test_unlimited_allows_insert(self):
        self.fake.event_capacity.find_one.return_value={}
        await server.capacity_insert("E",{"registration_category":"student"})
        self.fake.event_registrations.insert_one.assert_awaited_once()
        self.fake.event_capacity_locks.delete_one.assert_awaited_once()

    async def test_category_quota_blocks_insert(self):
        self.fake.event_capacity.find_one.return_value={"limit":100,"category_limits":{"student":2}}
        with self.assertRaises(HTTPException) as exc:
            await server.capacity_insert("E",{"registration_category":"student"})
        self.assertEqual(exc.exception.status_code,409)
        self.fake.event_registrations.insert_one.assert_not_awaited()

    async def test_member_quota_blocks_insert(self):
        self.fake.event_capacity.find_one.return_value={"limit":100,"member_plan_limits":{"farmer":2}}
        with self.assertRaises(HTTPException) as exc:
            await server.capacity_insert("E",{"registration_category":"member","member_category":"farmer"})
        self.assertEqual(exc.exception.status_code,409)
        self.fake.event_registrations.insert_one.assert_not_awaited()

    async def test_unchanged_quota_bucket_allows_edits(self):
        self.fake.event_capacity.find_one.return_value={"category_limits":{"student":1}}
        await server.enforce_capacity_buckets("E",{"registration_category":"student"},"R",{"registration_category":"student"})
        self.fake.event_registrations.count_documents.assert_not_awaited()

    async def test_lock_contention_fails_closed(self):
        self.fake.event_capacity_locks.insert_one.side_effect=DuplicateKeyError("held")
        with patch.object(server.asyncio,"sleep",new=AsyncMock()):
            with self.assertRaises(HTTPException) as exc:
                await server.capacity_insert("E",{"registration_category":"student"})
        self.assertEqual(exc.exception.status_code,503)
        self.fake.event_registrations.insert_one.assert_not_awaited()
        self.fake.event_capacity_locks.delete_one.assert_not_awaited()

if __name__=="__main__":
    unittest.main()
