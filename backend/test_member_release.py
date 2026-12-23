"""Offline IDSEA membership regression tests. No application startup or live database."""
import asyncio
from types import SimpleNamespace
import io
import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from PIL import Image
from fastapi import BackgroundTasks, HTTPException, UploadFile
import server as api

ADMIN = {"role":"admin", "id":"tester"}
STUDENT = dict(key="Student", label="UG Students", validity_months=60, fee_inr=1000)
ACADEMIC = dict(key="Academic", label="Academic", validity_months=0, fee_inr=3100)
INTL = dict(key="International", label="International", fee_inr=10000, fee_usd=125)
PLANS = [STUDENT, ACADEMIC, INTL, dict(key="Farmer", label="Farmers"), dict(key="Corporate"), dict(key="Entrepreneur")]
MEMBER = dict(id="m1",membership_id="STUD/IDSEA/2026/000001", name="Test",email="test@example.invalid",
              membership_type="Student",status="approved",validity_end="2031-01-01T00:00:00+00:00")


class Membership(unittest.IsolatedAsyncioTestCase):
    async def test_empty_reminder_selection(self):
        with self.assertRaises(HTTPException) as error:
            await api.send_payment_reminders({"target":"specific","member_ids":[]},BackgroundTasks(),ADMIN)
        self.assertEqual(error.exception.status_code,400)
        self.db.members.find.assert_not_called()

    def setUp(self):
        self.db = MagicMock()
        for c in ("events","members","payments","membership_identity_docs","upgrade_requests","membership_audit",
                  "membership_serials","event_registrations","member_links","certificate_templates"):
            table=getattr(self.db,c)
            for method in ("find_one","update_one","insert_one","find_one_and_update","create_index","count_documents","distinct"):
                setattr(table,method,AsyncMock(return_value=None))
            table.find.return_value.to_list=AsyncMock(return_value=[])
            table.aggregate.return_value.to_list=AsyncMock(return_value=[])
            table.update_one.return_value=SimpleNamespace(matched_count=1,modified_count=1)
        self.db.members.find_one.return_value=MEMBER.copy()
        for key,value in dict(db=self.db,public_get_membership_plans=AsyncMock(return_value=PLANS),
                              membership_catalogue_all=AsyncMock(return_value=PLANS)).items():
            stub=patch.object(api,key,value)
            stub.start()
            self.addCleanup(stub.stop)

    async def test_aliases_and_plans(self):
        for key in ("students_membership","UG Students","student","Student","ug_students"):
            self.assertTrue(await api.is_student_membership(key))
        self.assertEqual((await api.enabled_plan("academic"))["key"],"Academic")
        self.assertTrue(api.international_plan(INTL))
        self.assertEqual(api.membership_form_profile(PLANS[3]),"farmer")
        self.assertIsNone(api.resolve_membership_plan("students_membership",[STUDENT,dict(key="ug_students")]))

    async def test_eligibility_and_validity(self):
        self.assertTrue(api.upgrade_available(MEMBER,STUDENT))
        self.assertFalse(api.renewal_available(MEMBER,ACADEMIC))
        self.assertTrue(api.renewal_available(MEMBER,STUDENT))
        period=await api.membership_validity_fields("ug_students",datetime(2026,1,1,tzinfo=timezone.utc))
        self.assertTrue(period["validity_end"].startswith("2031-01-01"))

    async def test_concurrent_ids(self):
        self.db.membership_serials.find_one_and_update.side_effect=[{"last":i} for i in range(5,25)]
        with patch.object(api,"get_membership_prefix",AsyncMock(return_value="STUD")):
            ids=await asyncio.gather(*(api.generate_membership_id("Student") for _ in range(20)))
        self.assertEqual(len(set(ids)),20)
        self.assertEqual(self.db.membership_serials.find_one_and_update.call_args.args[1],{"$inc":{"last":1}})

    async def test_admin_cannot_skip_documents(self):
        self.db.members.find_one.return_value=None
        for plan in [STUDENT, INTL]:
            data=api.MemberCreate(name="Test",email=MEMBER["email"],membership_type=plan["key"])
            await api.admin_create_member(data,ADMIN)
            self.assertEqual(self.db.members.insert_one.call_args.args[0]["status"],"pending")
        self.db.members.find_one.return_value=MEMBER
        with self.assertRaises(HTTPException):
            await api.approve_member("m1",BackgroundTasks(),ADMIN)

    async def test_private_card(self):
        image=io.BytesIO()
        Image.new("RGB",(12,10)).save(image,"PNG")
        image.seek(0)
        ref=(await api.public_upload_college_id(UploadFile(file=image,filename="card.png")))["file_url"]
        self.assertTrue(ref.startswith("card:"))
        self.db.members.find_one.return_value=None
        data=api.MemberCreate(name="Test",email=MEMBER["email"],membership_type="Student",year_of_study="2",graduation_year="2028",enrollment_number="X",college_id_url=ref)
        await api.apply_membership(data,BackgroundTasks())
        self.assertEqual(self.db.membership_identity_docs.update_one.call_args.args[0]["_id"],ref[5:])
        with self.assertRaises(HTTPException):
            await api.member_card("m1",dict(role="conference_staff"))

    async def test_replacement_retains_original(self):
        self.db.members.find_one.return_value=dict(MEMBER,college_id_url="card:original")
        with patch.object(api,"send_member_link",AsyncMock(return_value=True)):
            await api.request_reupload_college_id("m1",ADMIN)
        updated=self.db.members.update_one.call_args.args[1]["$set"]
        self.assertNotIn("college_id_url",updated)
        self.assertTrue(updated["replacement_pending"])

    async def test_expired_link(self):
        with self.assertRaises(HTTPException):
            await api.public_membership_lookup({"access":"expired"})

    async def test_lookup(self):
        with patch.object(api,"authorised_member",AsyncMock(return_value=MEMBER)):
            result=await api.public_membership_lookup({})
        self.assertTrue(result["can_upgrade"])
        self.assertTrue(result["needs_details"])
        self.assertNotIn("college_id_url",result)

    async def test_directory_projection(self):
        await api.get_public_members()
        projection=self.db.members.find.call_args.args[1]
        for field in ("identity_proof_url","permanent_address","email","payment_status","phone","college_id_url","alternate_phone"):
            self.assertFalse(projection.get(field))
        self.assertEqual(projection["membership_id"],1)

    async def test_payment_guard(self):
        self.db.members.find_one.return_value=dict(MEMBER,membership_type="International")
        self.assertEqual(await api.validate_membership_payment("m1","International","USD",125),125)
        self.db.members.find_one.return_value=dict(MEMBER,source_registration_id="event")
        with self.assertRaises(HTTPException):
            await api.validate_membership_payment("m1","Student","INR",1000)

    async def test_payer_sync(self):
        await api.admin_add_manual_payment({"member_id":"m1","amount":1000,"payment_method":"manual"},ADMIN)
        self.assertEqual(self.db.members.update_one.call_args.args[1]["$set"]["payment_status"],"paid")
        self.db.event_registrations.find_one.return_value={"currency":"INR","membership_fee":1000}
        await api.sync_receipt({"event_registration_id":"event","amount":1800},"paid")
        query,change=self.db.members.update_one.call_args.args
        self.assertEqual(query,{"source_registration_id":"event"})
        self.assertEqual(change["$set"]["event_membership_fee"],1000)

    async def test_renewal(self):
        self.db.members.find_one.return_value=dict(MEMBER,college_id_verified=True)
        req=dict(id="r",member_id="m1",old_membership_id=MEMBER["membership_id"],kind="renewal",amount=1000,utr_number="TEST-REFERENCE")
        self.db.upgrade_requests.find_one.return_value=req
        await api.admin_approve_upgrade("r",BackgroundTasks(),ADMIN)
        change=self.db.members.update_one.call_args.args[1]["$set"]
        self.assertTrue(change["validity_end"].startswith("2036-01-01"))
        self.assertNotIn("membership_id",change)

    async def test_reports(self):
        self.db.payments.aggregate.return_value.to_list.return_value=[{"_id":"INR","amount":1000},{"_id":"USD","amount":125}]
        stats=await api.admin_reports_stats(ADMIN)
        self.assertEqual(stats["total_revenue"],1000)
        self.assertEqual(stats["revenue_by_currency"]["USD"],125)
        self.db.payments.aggregate.return_value.to_list.return_value=[]
        await api.admin_monthly_growth(ADMIN)
        stages=self.db.payments.aggregate.call_args.args[0]
        self.assertEqual(stages[-3:], [{"$sort":{"_id":-1}},{"$limit":12},{"$sort":{"_id":1}}])

    async def test_gateway_review(self):
        payment=dict(id="sale",status="paid",amount=100,currency="INR",payment_method="razorpay",
                     razorpay_payment_id="pay_test",razorpay_order_id="order_example",member_id="member")
        data=dict(mode="gateway",confirm="pay_test",amount_minor=10000,currency="INR")
        admin=dict(role="super_admin",id="test")
        with self.assertRaises(HTTPException):
            await api.gateway_refund(payment,data,ADMIN)
        with patch.object(api,"get_effective_razorpay_keys",AsyncMock(return_value=("fake","fake"))),patch.object(api.httpx,"AsyncClient") as client:
            gateway=client.return_value.__aenter__.return_value
            gateway.get=AsyncMock(return_value=MagicMock())
            gateway.get.return_value.json.return_value=dict(order_id="order_example",status="captured",amount=10000,currency="INR")
            gateway.post=AsyncMock(return_value=MagicMock())
            refund=dict(id="rfnd_stub",status="pending",amount=10000,currency="INR",payment_id="pay_test")
            gateway.post.return_value.json.return_value=refund
            await api.gateway_refund(payment,data,admin)
            self.db.members.update_one.assert_not_awaited()
            gateway.get.return_value.json.return_value=dict(refund,status="processed")
            await api.gateway_refund(payment,dict(mode="check",reference="rfnd_stub"),admin)
            self.assertEqual(self.db.members.update_one.call_args.args[1]["$set"]["payment_status"],"refunded")
            gateway.post.assert_awaited_once()
            self.db.payments.update_one.return_value.modified_count=0
            gateway.get.return_value.json.return_value=dict(order_id="order_example",status="captured",amount=10000,currency="INR")
            with self.assertRaises(HTTPException):
                await api.gateway_refund(payment,data,admin)
            gateway.post.assert_awaited_once()

    async def test_alias_filter(self):
        self.db.members.distinct.return_value=["Student","students_membership","ug_students","Academic"]
        self.assertEqual(set((await api.membership_filter_value("Student"))["$in"]),{"Student","students_membership","ug_students"})
        self.db.certificate_templates.distinct.return_value=["student"]
        await api.member_template("Student")
        self.assertIn("student",self.db.certificate_templates.find_one.call_args.args[0]["$or"][0]["linked_membership_types"]["$in"])

    async def test_recovery_completion(self):
        member=dict(MEMBER,replacement_pending=True,payment_status="paid")
        with patch.object(api,"authorised_member",AsyncMock(return_value=member)):
            form=api.MemberCreate(name="Test",phone="123",photo_url="/api/uploads/member_abcdef123456.jpg",membership_type="Student",
                year_of_study="2",graduation_year="2028",enrollment_number="test",college_id_url="card:"+"a"*32,email=member["email"])
            await api.complete_membership(form,SimpleNamespace(headers={}))
            changes=self.db.members.update_one.call_args.args[1]["$set"]
            self.assertFalse(changes["college_id_verified"])
            self.assertFalse(changes["replacement_pending"])
            self.assertNotIn("payment_status",changes)

    async def test_upgrade(self):
        req=dict(id="r",member_id="m1",old_membership_id=MEMBER["membership_id"],kind="upgrade",amount=3100,utr_number="TEST-REFERENCE")
        self.db.upgrade_requests.find_one.return_value=req
        with patch.object(api,"generate_membership_id",AsyncMock(return_value="ACD/IDSEA/0021")):
            await api.admin_approve_upgrade("r",BackgroundTasks(),ADMIN)
        changes=self.db.members.update_one.call_args.args[1]["$set"]
        self.assertEqual(changes["membership_type"],"Academic")
        self.assertEqual(changes["validity_end"],"")
        self.assertEqual(changes["upgraded_from"],MEMBER["membership_id"])

    async def test_event_member_form(self):
        with patch.object(api,"authorised_member",AsyncMock(return_value=dict(MEMBER,source_registration_id="event",completion_required=True))):
            state=await api.public_membership_lookup({})
            self.assertTrue(state["event_billing"])
            self.assertTrue(state["needs_details"])


    async def test_routes(self):
        paths=[r.path for r in api.api_router.routes]
        self.assertLess(paths.index("/api/admin/members/search"),paths.index("/api/admin/members/{member_id}"))
        self.assertIn("/api/public/membership-complete",paths)
        self.assertIn("/api/public/member-access",paths)

if __name__=="__main__":
    unittest.main()
