"""Read-only membership alias regression checks; database methods are mocked."""
import unittest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace
import server

PLANS=[
    {"key":"Academic","label":"Academic","enabled":True},
    {"key":"Entrepreneur","label":"Entrepreneur","enabled":True},
    {"key":"Corporate","label":"Corporate","enabled":True},
    {"key":"International","label":"International","enabled":True},
    {"key":"UG Students","label":"UG Students","enabled":True},
    {"key":"Farmers","label":"Farmers","enabled":True},
]
COUNTS=[{"_id":"academic","count":114},{"_id":"entrepreneur","count":44},{"_id":"corporate","count":7},{"_id":"international","count":2},{"_id":"students_membership","count":19}]
PREFIXES=[{"type":k,"prefix":p} for k,p in [("academic","ACAD"),("entrepreneur","ENTR"),("corporate","CORP"),("international","INTR"),("students_membership","STUD"),("farmer","FARM")]]

class MembershipAliases(unittest.IsolatedAsyncioTestCase):
    def test_exact_and_legacy_keys(self):
        for old,new in [("academic","Academic"),(" ENTREPRENEUR ","Entrepreneur"),("students membership","UG Students"),("student","UG Students"),("farmer","Farmers")]:
            self.assertEqual(server.resolve_membership_plan(old,PLANS)["key"],new)

    def test_ambiguous_plan_not_guessed(self):
        plans=PLANS+[{"key":"student","label":"Student"}]
        self.assertEqual(server.resolve_membership_plan("student",plans)["key"],"student")
        self.assertIsNone(server.resolve_membership_plan("students_membership",plans))

    async def test_six_cards_total_186(self):
        agg=SimpleNamespace(to_list=AsyncMock(return_value=COUNTS))
        fake=SimpleNamespace(members=SimpleNamespace(aggregate=lambda pipeline:agg))
        with patch.object(server,"db",fake),patch.object(server,"membership_catalogue_all",new=AsyncMock(return_value=PLANS)):
            stats=await server.get_public_member_stats(True)
        self.assertEqual(stats["total"],186)
        self.assertEqual(list(stats["categories"].values()),[114,44,7,2,19,0])
        self.assertEqual(stats["unmatched"],0)

    async def test_prefixes_reuse_legacy_configuration(self):
        for plan,old in zip(PLANS,PREFIXES):
            row=await server.membership_prefix_resolution(plan["key"],PLANS,PREFIXES)
            self.assertEqual(row["prefix"],old["prefix"])
            self.assertEqual(row["source_type"],old["type"])
            self.assertFalse(row["conflict"])
            self.assertEqual(row["student_format"],plan["key"]=="UG Students")

    async def test_prefix_conflict_is_explicit(self):
        row=await server.membership_prefix_resolution("Academic",PLANS,PREFIXES+[{"type":"Academic","prefix":"MEM"}])
        self.assertTrue(row["conflict"])
        self.assertEqual(row["conflicting_prefixes"],["ACAD","MEM"])

    async def test_filter_contains_legacy_and_current(self):
        fake=SimpleNamespace(members=SimpleNamespace(distinct=AsyncMock(return_value=["students_membership","student","UG Students","academic"])))
        with patch.object(server,"db",fake),patch.object(server,"membership_catalogue_all",new=AsyncMock(return_value=PLANS)):
            query=await server.membership_filter_value("UG Students")
        self.assertEqual(set(query["$in"]),{"UG Students","student","students_membership"})

if __name__=="__main__":
    unittest.main()
