from fastapi import FastAPI, APIRouter, HTTPException, Depends, BackgroundTasks, UploadFile, File, Query, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from starlette.background import BackgroundTask
from fastapi.responses import StreamingResponse, FileResponse, Response
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os, logging, uuid, hmac, hashlib, smtplib, io, asyncio, base64, re, html as html_module
import httpx
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime, timezone, timedelta
from jose import jwt, JWTError
from passlib.context import CryptContext
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.lib.units import inch, mm
from reportlab.pdfgen import canvas
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.enums import TA_CENTER, TA_LEFT
import openpyxl
import razorpay
import qrcode
import aiofiles

try:
    import razorpay
    RAZORPAY_AVAILABLE = True
except ImportError:
    RAZORPAY_AVAILABLE = False

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
db_name = os.environ.get('DB_NAME', 'idsea_db')
db_client = AsyncIOMotorClient(mongo_url)
db = db_client[db_name]

app = FastAPI(title="IDSEA API")
api_router = APIRouter(prefix="/api")

SECRET_KEY = os.environ.get('JWT_SECRET_KEY', 'idsea-secret-key-2024')
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()

RAZORPAY_KEY_ID = os.environ.get('RAZORPAY_KEY_ID', '')
RAZORPAY_KEY_SECRET = os.environ.get('RAZORPAY_KEY_SECRET', '')

async def get_effective_razorpay_keys():
    """Get Razorpay keys from DB first, fallback to env vars"""
    settings = await db.payment_settings.find_one({}, {"_id": 0})
    if settings:
        db_key = settings.get("razorpay_key_id", "")
        db_secret = settings.get("razorpay_key_secret", "")
        if db_key and db_secret:
            return db_key, db_secret
    return RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET
SMTP_HOST = os.environ.get('SMTP_HOST', '')
SMTP_PORT_VAL = int(os.environ.get('SMTP_PORT', '587'))
SMTP_USER = os.environ.get('SMTP_USER', '')
SMTP_PASS = os.environ.get('SMTP_PASS', '')
FROM_EMAIL = os.environ.get('FROM_EMAIL', 'noreply@idsea.org')

UPLOAD_DIR = ROOT_DIR / 'uploads'
UPLOAD_DIR.mkdir(exist_ok=True)


def now_iso():
    return datetime.now(timezone.utc).isoformat()


# =================== MODELS ===================

class AdminUser(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    username: str
    email: str
    password_hash: str
    role: str = "admin"
    permissions: Optional[list] = Field(default_factory=list)
    created_at: str = Field(default_factory=now_iso)


ROLE_PERMISSIONS = {
    "super_admin": ["*"],
    "admin": ["members", "events", "certificates", "cms", "email", "whatsapp", "payments", "gallery", "announcements", "publications", "executive", "archives"],
    "event_manager": ["events", "certificates", "gallery"],
    "conference_staff": ["events"],
}


def check_permission(admin: dict, module: str):
    role = admin.get("role", "admin")
    perms = ROLE_PERMISSIONS.get(role, [])
    custom_perms = admin.get("permissions", [])
    if "*" in perms or module in perms or module in custom_perms:
        return True
    raise HTTPException(status_code=403, detail=f"Access denied. Your role '{role}' cannot access '{module}'.")


class AdminLogin(BaseModel):
    email: str
    password: str


class Member(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    prefix: Optional[str] = ""
    name: str
    qualification: Optional[str] = ""
    specialization: Optional[str] = ""
    organization: Optional[str] = ""
    farm_name: Optional[str] = ""
    application_form_profile: Optional[str] = ""
    permanent_address: Optional[dict] = Field(default_factory=lambda: {"line1": "", "line2": "", "line3": "", "state": "", "district": "", "pincode": ""})
    contact_address: Optional[dict] = Field(default_factory=lambda: {"line1": "", "line2": "", "line3": "", "state": "", "district": "", "pincode": ""})
    contact_same_as_permanent: Optional[bool] = False
    address: Optional[str] = ""
    state: Optional[str] = ""
    country: Optional[str] = "India"
    phone: Optional[str] = ""
    alternate_phone: Optional[str] = ""
    email: str
    photo_url: Optional[str] = ""
    identity_proof_url: Optional[str] = ""
    college_id_url: Optional[str] = ""
    membership_type: str
    membership_id: Optional[str] = ""
    join_date: Optional[str] = ""
    payment_status: str = "pending"
    status: str = "pending"
    amount_paid: Optional[float] = 0
    year_of_study: Optional[str] = ""
    graduation_year: Optional[str] = ""
    enrollment_number: Optional[str] = ""
    college_id_verified: Optional[bool] = False
    validity_start: Optional[str] = ""
    validity_end: Optional[str] = ""
    upgraded_from: Optional[str] = ""
    created_at: str = Field(default_factory=now_iso)
    updated_at: str = Field(default_factory=now_iso)


class MemberCreate(BaseModel):
    prefix: Optional[str] = ""
    name: str
    qualification: Optional[str] = ""
    specialization: Optional[str] = ""
    organization: Optional[str] = ""
    farm_name: Optional[str] = ""
    permanent_address: Optional[dict] = Field(default_factory=lambda: {"line1": "", "line2": "", "line3": "", "state": "", "district": "", "pincode": ""})
    contact_address: Optional[dict] = Field(default_factory=lambda: {"line1": "", "line2": "", "line3": "", "state": "", "district": "", "pincode": ""})
    contact_same_as_permanent: Optional[bool] = False
    address: Optional[str] = ""
    state: Optional[str] = ""
    country: Optional[str] = "India"
    phone: Optional[str] = ""
    alternate_phone: Optional[str] = ""
    email: str
    photo_url: Optional[str] = ""
    identity_proof_url: Optional[str] = ""
    college_id_url: Optional[str] = ""
    membership_type: str
    payment_status: str = "pending"
    year_of_study: Optional[str] = ""
    graduation_year: Optional[str] = ""
    enrollment_number: Optional[str] = ""


class MemberUpdate(BaseModel):
    prefix: Optional[str] = None
    name: Optional[str] = None
    qualification: Optional[str] = None
    specialization: Optional[str] = None
    organization: Optional[str] = None
    farm_name: Optional[str] = None
    permanent_address: Optional[dict] = None
    contact_address: Optional[dict] = None
    contact_same_as_permanent: Optional[bool] = None
    address: Optional[str] = None
    state: Optional[str] = None
    phone: Optional[str] = None
    alternate_phone: Optional[str] = None
    email: Optional[str] = None
    photo_url: Optional[str] = None
    membership_type: Optional[str] = None
    membership_id: Optional[str] = None
    payment_status: Optional[str] = None
    status: Optional[str] = None
    college_id_url: Optional[str] = None
    year_of_study: Optional[str] = None
    graduation_year: Optional[str] = None
    enrollment_number: Optional[str] = None
    college_id_verified: Optional[bool] = None
    validity_start: Optional[str] = None
    validity_end: Optional[str] = None


class FeeTier(BaseModel):
    name: str = ""  # "early_bird" or "regular"
    deadline: str = ""
    fees: dict = {}  # {member: 0, non_member: 0, student: 0, international: 0}
    accommodation_fees: dict = {}  # {member: 0, non_member: 0, student: 0, international: 0}


class HotelOption(BaseModel):
    name: str = ""
    fee: float = 0
    description: Optional[str] = ""


class AccommodationConfig(BaseModel):
    enabled: bool = False
    self_option: bool = True
    free_categories: List[str] = []
    hotels: List[dict] = []


class Event(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    conference_config: Optional[dict] = None
    registration_master: Optional[dict] = None
    date: str
    end_date: Optional[str] = ""
    venue: str
    venue_map_link: Optional[str] = ""
    description: Optional[str] = ""
    registration_fee: Optional[float] = 0
    brochure_url: Optional[str] = ""
    status: str = "upcoming"
    image_url: Optional[str] = ""
    is_visible: bool = True
    registration_enabled: bool = False
    allow_membership_registration: bool = False
    fee_tiers: List[dict] = []  # [{name, deadline, fees: {member, non_member, student, international}}]
    accommodation: dict = {}
    additional_person_fee: float = 0
    additional_person_fee_usd: float = 0
    registration_addons: List[dict] = []
    premium_hotels: List[dict] = []
    created_at: str = Field(default_factory=now_iso)


class EventCreate(BaseModel):
    title: str
    lifecycle_reason: Optional[str] = None
    conference_config: Optional[dict] = None
    registration_master: Optional[dict] = None
    date: str
    end_date: Optional[str] = ""
    venue: str
    venue_map_link: Optional[str] = ""
    description: Optional[str] = ""
    registration_fee: Optional[float] = 0
    brochure_url: Optional[str] = ""
    status: str = "upcoming"
    image_url: Optional[str] = ""
    is_visible: bool = True
    registration_enabled: bool = False
    allow_membership_registration: bool = False
    fee_tiers: List[dict] = []
    accommodation: dict = {}
    additional_person_fee: float = 0
    additional_person_fee_usd: float = 0
    registration_addons: List[dict] = []
    premium_hotels: List[dict] = []


class EventRegistration(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    event_id: str
    custom_responses: List[dict] = Field(default_factory=list)
    delegate_id: Optional[str] = None
    coupon_code: Optional[str] = ""
    discount_amount: float = 0
    complimentary_reason: Optional[str] = ""
    currency: Optional[str] = None
    registration_category_label: Optional[str] = ""
    fee_tier_name: Optional[str] = ""
    is_member: bool = False
    member_id: Optional[str] = ""
    member_category: Optional[str] = ""
    registration_category: str = ""  # member, non_member, student, international
    name: str
    email: str
    phone: str
    qualification: Optional[str] = ""
    organization: Optional[str] = ""
    state: Optional[str] = ""
    # Address fields (non-member, international)
    address_line1: Optional[str] = ""
    address_line2: Optional[str] = ""
    district: Optional[str] = ""
    address_state: Optional[str] = ""
    country: Optional[str] = "India"
    pincode: Optional[str] = ""
    # Student fields
    college: Optional[str] = ""
    university: Optional[str] = ""
    # File uploads (PDFs)
    identity_proof_url: Optional[str] = ""
    bonafide_cert_url: Optional[str] = ""
    student_proof_url: Optional[str] = ""
    # Accommodation
    accommodation_choice: Optional[str] = ""  # none, default, self_hotel
    hotel_name: Optional[str] = ""
    hotel_room_type: Optional[str] = ""
    hotel_tax_percent: float = 0
    hotel_base_amount: float = 0
    # Additional persons for accommodation
    additional_persons: List[dict] = []  # [{name, age, mobile}]
    additional_persons_fee: float = 0
    # Membership
    wants_membership: bool = False
    membership_type: Optional[str] = ""
    # Add-ons
    selected_addons: List[str] = []
    addon_fee: float = 0
    # Fees
    registration_fee: float = 0
    accommodation_fee: float = 0
    hotel_tax_amount: float = 0
    membership_fee: float = 0
    total_amount: float = 0
    payment_status: str = "pending"
    payment_mode: str = "offline"
    # Admin fields
    assigned_room_no: Optional[str] = ""
    assigned_location: Optional[str] = ""
    assigned_location_type: Optional[str] = ""
    assigned_map_link: Optional[str] = ""
    accommodation_notified: bool = False
    created_at: str = Field(default_factory=now_iso)


class News(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    content: str
    category: str = "general"
    image_url: Optional[str] = ""
    published_date: str
    status: str = "published"
    created_at: str = Field(default_factory=now_iso)


class NewsCreate(BaseModel):
    title: str
    content: str
    category: str = "general"
    image_url: Optional[str] = ""
    published_date: str
    status: str = "published"


class GalleryAlbum(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: Optional[str] = ""
    cover_image: Optional[str] = ""
    category: str = "conference"
    created_at: str = Field(default_factory=now_iso)


class GalleryAlbumCreate(BaseModel):
    title: str
    description: Optional[str] = ""
    cover_image: Optional[str] = ""
    category: str = "conference"


class GalleryPhoto(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    album_id: str
    title: Optional[str] = ""
    image_url: str
    created_at: str = Field(default_factory=now_iso)


class GalleryPhotoCreate(BaseModel):
    album_id: str
    title: Optional[str] = ""
    image_url: str


class Publication(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    author: str
    abstract: Optional[str] = ""
    pdf_url: Optional[str] = ""
    category: str = "research"
    published_date: Optional[str] = ""
    created_at: str = Field(default_factory=now_iso)


class PublicationCreate(BaseModel):
    title: str
    author: str
    abstract: Optional[str] = ""
    pdf_url: Optional[str] = ""
    category: str = "research"
    published_date: Optional[str] = ""


class ExecutiveCommittee(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    member_id: Optional[str] = ""
    prefix: Optional[str] = ""
    name: str
    designation: str
    sub_division: Optional[str] = ""
    frontend_section: Optional[str] = "office_bearers"
    affiliation: Optional[str] = ""
    profile: Optional[str] = ""
    photo_url: Optional[str] = ""
    email: Optional[str] = ""
    phone: Optional[str] = ""
    category: str = "council"
    order: int = 0
    created_at: str = Field(default_factory=now_iso)


class ExecutiveCreate(BaseModel):
    member_id: Optional[str] = ""
    prefix: Optional[str] = ""
    name: str
    designation: str
    sub_division: Optional[str] = ""
    frontend_section: Optional[str] = "office_bearers"
    affiliation: Optional[str] = ""
    profile: Optional[str] = ""
    photo_url: Optional[str] = ""
    email: Optional[str] = ""
    phone: Optional[str] = ""
    category: str = "council"
    order: int = 0


class Payment(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    member_id: Optional[str] = ""
    member_name: Optional[str] = ""
    member_email: Optional[str] = ""
    membership_type: Optional[str] = ""
    event_registration_id: Optional[str] = ""
    purpose: str = "membership"  # membership, event_registration
    amount: float
    currency: str = "INR"
    payment_method: str = "razorpay"  # razorpay, upi, bank_transfer, manual
    razorpay_order_id: Optional[str] = ""
    razorpay_payment_id: Optional[str] = ""
    utr_number: Optional[str] = ""
    status: str = "pending"  # pending, verification_pending, paid, rejected, refunded
    refund_status: Optional[str] = ""  # "", initiated, completed
    refund_date: Optional[str] = ""
    notes: Optional[str] = ""
    created_at: str = Field(default_factory=now_iso)


class PaymentOrder(BaseModel):
    amount: float
    currency: str = "INR"
    member_id: Optional[str] = ""
    member_name: Optional[str] = ""
    member_email: Optional[str] = ""
    membership_type: Optional[str] = ""
    event_registration_id: Optional[str] = ""
    purpose: str = "membership"
    event_access_token: Optional[str] = ""


class PaymentVerify(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    payment_id: str


class EmailRequest(BaseModel):
    recipients: List[str] = []
    subject: str
    body: str
    recipient_group: Optional[str] = "custom"


class CertificateRequest(BaseModel):
    member_id: str
    certificate_type: str
    event_name: Optional[str] = ""
    issue_date: Optional[str] = ""


class Slider(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: Optional[str] = ""
    subtitle: Optional[str] = ""
    image_url: str
    link_url: Optional[str] = ""
    order: int = 0
    is_active: bool = True
    created_at: str = Field(default_factory=now_iso)


class SliderCreate(BaseModel):
    title: Optional[str] = ""
    subtitle: Optional[str] = ""
    image_url: str
    link_url: Optional[str] = ""
    order: int = 0
    is_active: bool = True


class CMSSettings(BaseModel):
    about_content: Optional[str] = ""
    vision: Optional[str] = ""
    mission: Optional[str] = ""
    contact_email: Optional[str] = ""
    contact_phone: Optional[str] = ""
    contact_address: Optional[str] = ""
    facebook_url: Optional[str] = ""
    twitter_url: Optional[str] = ""
    linkedin_url: Optional[str] = ""
    youtube_url: Optional[str] = ""
    instagram_url: Optional[str] = ""
    website_name: Optional[str] = "IDSEA"
    logo_url: Optional[str] = ""
    hero_title: Optional[str] = ""
    hero_subtitle: Optional[str] = ""
    favicon_url: Optional[str] = ""
    custom_head_scripts: Optional[str] = ""
    custom_body_start_scripts: Optional[str] = ""
    custom_body_end_scripts: Optional[str] = ""
    site_url: Optional[str] = ""
    membership_cc_email: Optional[str] = ""
    byelaws_pdf_url: Optional[str] = ""
    document_pdfs: Optional[list] = Field(default_factory=list)  # [{id, title, url, page}]
    terms_conditions: Optional[str] = ""
    map_embed_url: Optional[str] = ""


# =================== AUTH UTILS ===================

def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


async def get_current_admin(request: Request, credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        admin_id = payload.get("sub")
        if not admin_id:
            raise HTTPException(status_code=401, detail="Invalid token")
        admin = await db.admins.find_one({"id": admin_id}, {"_id": 0})
        if not admin:
            raise HTTPException(status_code=401, detail="Admin not found")
        if admin.get("role") == "conference_staff":
            path = request.url.path
            allowed = request.method == "GET" and (
                path in ("/api/auth/me", "/api/admin/events") or
                re.fullmatch(r"/api/admin/events/[^/]+/(dashboard|preview|registrations|registrations/export|registrations/export/pdf|registrations/accommodation-report|delegates/[^/]+)", path)
            )
            if not allowed:
                raise HTTPException(403, "Conference staff access is limited to assigned event operations")
        return admin
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")


def get_razorpay_client():
    """Sync version - tries env keys only. Use async version for DB keys."""
    if RAZORPAY_AVAILABLE and RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET:
        return razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))
    return None

async def get_razorpay_client_async():
    """Async version - checks DB keys first, then env vars"""
    key_id, key_secret = await get_effective_razorpay_keys()
    if RAZORPAY_AVAILABLE and key_id and key_secret:
        return razorpay.Client(auth=(key_id, key_secret)), key_id
    return None, ""


def send_email_smtp(recipients: List[str], subject: str, body: str, smtp_settings: dict = None, attachments: list = None, cc: list = None):
    host = smtp_settings.get("smtp_host", SMTP_HOST) if smtp_settings else SMTP_HOST
    port = int(smtp_settings.get("smtp_port", SMTP_PORT_VAL) if smtp_settings else SMTP_PORT_VAL)
    user = smtp_settings.get("smtp_user", SMTP_USER) if smtp_settings else SMTP_USER
    passwd = smtp_settings.get("smtp_pass", SMTP_PASS) if smtp_settings else SMTP_PASS
    from_email = smtp_settings.get("from_email", FROM_EMAIL) if smtp_settings else FROM_EMAIL
    if not host or not user:
        logging.warning("SMTP not configured, email skipped")
        return False
    try:
        msg = MIMEMultipart('mixed')
        msg['Subject'] = subject
        msg['From'] = f"IDSEA <{from_email}>"
        msg['To'] = ', '.join(recipients[:50])
        if cc:
            msg['Cc'] = ', '.join(cc)
        msg.attach(MIMEText(body, 'html'))
        if attachments:
            for att in attachments:
                part = MIMEApplication(att["data"], Name=att["filename"])
                part['Content-Disposition'] = f'attachment; filename="{att["filename"]}"'
                msg.attach(part)
        all_recipients = list(recipients) + (cc or [])
        with smtplib.SMTP(host, port) as server:
            server.starttls()
            server.login(user, passwd)
            server.sendmail(from_email, all_recipients, msg.as_string())
        return True
    except Exception as e:
        logging.error(f"Email error: {e}")
        return False


# =================== EMAIL TEMPLATE ENGINE ===================

DEFAULT_EMAIL_TEMPLATES = {
    "registration_submitted": {
        "name": "Registration Submitted",
        "subject": "IDSEA - Membership Application Received",
        "description": "Sent when a new member submits their application",
        "variables": ["member_name", "email", "phone", "qualification", "organization", "membership_type", "state", "payment_status", "application_date"],
        "body": """<div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #ffffff;">
  <div style="background: #0c3c60; padding: 32px 24px; text-align: center;">
    <h1 style="color: white; margin: 0; font-size: 22px; font-weight: 700; letter-spacing: 0.5px;">IDSEA</h1>
    <p style="color: rgba(255,255,255,0.8); margin: 6px 0 0; font-size: 12px;">Indian Dairy Scientists and Entrepreneurs Association</p>
  </div>
  <div style="padding: 36px 28px;">
    <h2 style="color: #0c3c60; font-size: 20px; margin: 0 0 12px;">Application Received!</h2>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Dear <strong>{{member_name}}</strong>,</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Thank you for submitting your membership application to IDSEA. We have received your details and our team will review your application shortly.</p>
    <div style="background: #f0f9ff; border-radius: 10px; padding: 20px; margin: 24px 0; border-left: 4px solid #0c3c60;">
      <h3 style="color: #0c3c60; margin: 0 0 14px; font-size: 15px;">Application Summary</h3>
      <table style="width: 100%; font-size: 13px; color: #374151;">
        <tr><td style="padding: 6px 0; color: #6b7280; width: 40%;">Full Name</td><td style="padding: 6px 0; font-weight: 600;">{{member_name}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Email</td><td style="padding: 6px 0;">{{email}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Phone</td><td style="padding: 6px 0;">{{phone}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Qualification</td><td style="padding: 6px 0;">{{qualification}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Organization</td><td style="padding: 6px 0;">{{organization}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Membership Type</td><td style="padding: 6px 0;"><span style="background: #dbeafe; color: #1e40af; padding: 2px 10px; border-radius: 10px; font-size: 12px; font-weight: 600;">{{membership_type}}</span></td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">State</td><td style="padding: 6px 0;">{{state}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Payment Status</td><td style="padding: 6px 0;"><span style="background: #fef3c7; color: #92400e; padding: 2px 10px; border-radius: 10px; font-size: 12px; font-weight: 600;">{{payment_status}}</span></td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Application Date</td><td style="padding: 6px 0;">{{application_date}}</td></tr>
      </table>
    </div>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Our membership committee will review your application and notify you once it is approved. If you have any questions, please contact us.</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Warm regards,<br><strong style="color: #0c3c60;">IDSEA Team</strong></p>
  </div>
  <div style="background: #f8fafc; padding: 20px 28px; text-align: center; border-top: 1px solid #e5e7eb;">
    <p style="color: #9ca3af; font-size: 11px; margin: 0;">Indian Dairy Scientists and Entrepreneurs Association (IDSEA)</p>
    <p style="color: #c4b5fd; font-size: 10px; margin: 6px 0 0; font-style: italic;">Developed by ANIMitra Softwares — Engineering the Future of Animal Health</p>
    <p style="color: #9ca3af; font-size: 11px; margin: 4px 0 0;">This is an automated email. Please do not reply directly.</p>
  </div>
</div>"""
    },
    "membership_approved": {
        "name": "Membership Approved",
        "subject": "Welcome to IDSEA! - Membership Approved",
        "description": "Sent when membership is approved (with certificate attached)",
        "variables": ["member_name", "email", "membership_id", "membership_type", "qualification", "organization", "state", "join_date"],
        "body": """<div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #ffffff;">
  <div style="background: #0c3c60; padding: 32px 24px; text-align: center;">
    <h1 style="color: white; margin: 0; font-size: 22px; font-weight: 700; letter-spacing: 0.5px;">IDSEA</h1>
    <p style="color: rgba(255,255,255,0.8); margin: 6px 0 0; font-size: 12px;">Indian Dairy Scientists and Entrepreneurs Association</p>
  </div>
  <div style="padding: 36px 28px;">
    <div style="text-align: center; margin-bottom: 24px;">
      <div style="width: 64px; height: 64px; background: #d1fae5; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; font-size: 28px;">&#10003;</div>
    </div>
    <h2 style="color: #1e7a4d; font-size: 22px; margin: 0 0 12px; text-align: center;">Welcome to IDSEA!</h2>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7; text-align: center;">Dear <strong>{{member_name}}</strong>, your membership has been approved.</p>
    <div style="background: #f0fdf4; border-radius: 10px; padding: 24px; margin: 24px 0; border: 1px solid #bbf7d0; text-align: center;">
      <p style="color: #6b7280; font-size: 12px; margin: 0 0 6px;">Your Membership ID</p>
      <p style="color: #0c3c60; font-size: 28px; font-weight: 800; margin: 0; letter-spacing: 2px;">{{membership_id}}</p>
    </div>
    <div style="background: #f0f9ff; border-radius: 10px; padding: 20px; margin: 24px 0;">
      <h3 style="color: #0c3c60; margin: 0 0 14px; font-size: 15px;">Membership Details</h3>
      <table style="width: 100%; font-size: 13px; color: #374151;">
        <tr><td style="padding: 6px 0; color: #6b7280; width: 40%;">Full Name</td><td style="padding: 6px 0; font-weight: 600;">{{member_name}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Email</td><td style="padding: 6px 0;">{{email}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Membership Type</td><td style="padding: 6px 0;"><span style="background: #d1fae5; color: #065f46; padding: 2px 10px; border-radius: 10px; font-size: 12px; font-weight: 600;">{{membership_type}}</span></td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Qualification</td><td style="padding: 6px 0;">{{qualification}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Organization</td><td style="padding: 6px 0;">{{organization}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">State</td><td style="padding: 6px 0;">{{state}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Member Since</td><td style="padding: 6px 0;">{{join_date}}</td></tr>
      </table>
    </div>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Your membership certificate is attached to this email. Please keep it for your records.</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">We look forward to your active participation in IDSEA activities.</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Warm regards,<br><strong style="color: #0c3c60;">IDSEA Team</strong></p>
  </div>
  <div style="background: #f8fafc; padding: 20px 28px; text-align: center; border-top: 1px solid #e5e7eb;">
    <p style="color: #9ca3af; font-size: 11px; margin: 0;">Indian Dairy Scientists and Entrepreneurs Association (IDSEA)</p>
    <p style="color: #c4b5fd; font-size: 10px; margin: 6px 0 0; font-style: italic;">Developed by ANIMitra Softwares — Engineering the Future of Animal Health</p>
    <p style="color: #9ca3af; font-size: 11px; margin: 4px 0 0;">This is an automated email. Please do not reply directly.</p>
  </div>
</div>"""
    },
    "event_notification": {
        "name": "New Event Notification",
        "subject": "IDSEA - New Event: {{event_title}}",
        "description": "Sent to approved members when a new event is created (batch: 50 per 30 mins)",
        "variables": ["member_name", "event_title", "event_date", "event_end_date", "event_venue", "venue_map_link", "event_description", "registration_fee"],
        "body": """<div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #ffffff;">
  <div style="background: #0c3c60; padding: 32px 24px; text-align: center;">
    <h1 style="color: white; margin: 0; font-size: 22px; font-weight: 700; letter-spacing: 0.5px;">IDSEA</h1>
    <p style="color: rgba(255,255,255,0.8); margin: 6px 0 0; font-size: 12px;">Indian Dairy Scientists and Entrepreneurs Association</p>
  </div>
  <div style="padding: 36px 28px;">
    <h2 style="color: #0c3c60; font-size: 20px; margin: 0 0 8px;">New Event Announcement</h2>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Dear <strong>{{member_name}}</strong>,</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">We are excited to announce a new event:</p>
    <div style="background: #f0f9ff; border-radius: 10px; padding: 24px; margin: 20px 0; border-left: 4px solid #0c3c60;">
      <h3 style="color: #0c3c60; margin: 0 0 16px; font-size: 18px;">{{event_title}}</h3>
      <table style="width: 100%; font-size: 13px; color: #374151;">
        <tr><td style="padding: 6px 0; color: #6b7280; width: 35%;">Date</td><td style="padding: 6px 0; font-weight: 600;">{{event_date}} - {{event_end_date}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Venue</td><td style="padding: 6px 0;">{{event_venue}} {{venue_map_link}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Registration Fee</td><td style="padding: 6px 0; font-weight: 600;">₹{{registration_fee}}</td></tr>
      </table>
    </div>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">{{event_description}}</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">We encourage all members to participate. For registration and queries, please contact us.</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Warm regards,<br><strong style="color: #0c3c60;">IDSEA Team</strong></p>
  </div>
  <div style="background: #f8fafc; padding: 20px 28px; text-align: center; border-top: 1px solid #e5e7eb;">
    <p style="color: #9ca3af; font-size: 11px; margin: 0;">Indian Dairy Scientists and Entrepreneurs Association (IDSEA)</p>
    <p style="color: #c4b5fd; font-size: 10px; margin: 6px 0 0; font-style: italic;">Developed by ANIMitra Softwares — Engineering the Future of Animal Health</p>
    <p style="color: #9ca3af; font-size: 11px; margin: 4px 0 0;">This is an automated email. Please do not reply directly.</p>
  </div>
</div>"""
    },
    "event_participation": {
        "name": "Event Participation Certificate",
        "subject": "IDSEA - Thank You for Participating in {{event_title}}",
        "description": "Sent to participants when event is closed (with certificate attached)",
        "variables": ["member_name", "membership_id", "event_title", "event_date", "event_venue"],
        "body": """<div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #ffffff;">
  <div style="background: #0c3c60; padding: 32px 24px; text-align: center;">
    <h1 style="color: white; margin: 0; font-size: 22px; font-weight: 700; letter-spacing: 0.5px;">IDSEA</h1>
    <p style="color: rgba(255,255,255,0.8); margin: 6px 0 0; font-size: 12px;">Indian Dairy Scientists and Entrepreneurs Association</p>
  </div>
  <div style="padding: 36px 28px;">
    <h2 style="color: #0c3c60; font-size: 20px; margin: 0 0 12px;">Thank You for Your Participation!</h2>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Dear <strong>{{member_name}}</strong>,</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Thank you for participating in <strong>{{event_title}}</strong> held at {{event_venue}} on {{event_date}}.</p>
    <div style="background: #f0fdf4; border-radius: 10px; padding: 24px; margin: 24px 0; text-align: center; border: 1px solid #bbf7d0;">
      <p style="color: #1e7a4d; font-size: 16px; font-weight: 700; margin: 0;">Your participation certificate is attached!</p>
      <p style="color: #6b7280; font-size: 12px; margin: 8px 0 0;">Member ID: {{membership_id}}</p>
    </div>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">We hope you found the event valuable. Please keep the attached certificate for your records.</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">We look forward to seeing you at future IDSEA events!</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Warm regards,<br><strong style="color: #0c3c60;">IDSEA Team</strong></p>
  </div>
  <div style="background: #f8fafc; padding: 20px 28px; text-align: center; border-top: 1px solid #e5e7eb;">
    <p style="color: #9ca3af; font-size: 11px; margin: 0;">Indian Dairy Scientists and Entrepreneurs Association (IDSEA)</p>
    <p style="color: #c4b5fd; font-size: 10px; margin: 6px 0 0; font-style: italic;">Developed by ANIMitra Softwares — Engineering the Future of Animal Health</p>
    <p style="color: #9ca3af; font-size: 11px; margin: 4px 0 0;">This is an automated email. Please do not reply directly.</p>
  </div>
</div>"""
    },
    "membership_rejected": {
        "name": "Membership Rejected",
        "subject": "IDSEA - Membership Application Update",
        "description": "Sent when membership application is rejected",
        "variables": ["member_name", "email", "membership_type", "rejection_reason"],
        "body": """<div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #ffffff;">
  <div style="background: #0c3c60; padding: 32px 24px; text-align: center;">
    <h1 style="color: white; margin: 0; font-size: 22px; font-weight: 700;">IDSEA</h1>
    <p style="color: rgba(255,255,255,0.8); margin: 6px 0 0; font-size: 12px;">Indian Dairy Scientists and Entrepreneurs Association</p>
  </div>
  <div style="padding: 36px 28px;">
    <h2 style="color: #dc2626; font-size: 20px; margin: 0 0 12px;">Application Update</h2>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Dear <strong>{{member_name}}</strong>,</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">We regret to inform you that your membership application for <strong>{{membership_type}}</strong> category could not be approved at this time.</p>
    <div style="background: #fef2f2; border-radius: 10px; padding: 20px; margin: 24px 0; border-left: 4px solid #dc2626;">
      <p style="color: #991b1b; font-size: 13px; margin: 0;"><strong>Reason:</strong> {{rejection_reason}}</p>
    </div>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">You may reapply after addressing the above concerns. For queries, please contact us.</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Regards,<br><strong style="color: #0c3c60;">IDSEA Team</strong></p>
  </div>
  <div style="background: #f8fafc; padding: 20px 28px; text-align: center; border-top: 1px solid #e5e7eb;">
    <p style="color: #9ca3af; font-size: 11px; margin: 0;">Indian Dairy Scientists and Entrepreneurs Association (IDSEA)</p>
    <p style="color: #c4b5fd; font-size: 10px; margin: 6px 0 0; font-style: italic;">Developed by ANIMitra Softwares — Engineering the Future of Animal Health</p>
  </div>
</div>"""
    },
    "membership_expiry_reminder": {
        "name": "Membership Expiry Reminder",
        "subject": "IDSEA - Your Student Membership Expires on {{expiry_date}}",
        "description": "Sent monthly to student members 3 months before expiry",
        "variables": ["member_name", "membership_id", "expiry_date", "days_left", "membership_type"],
        "body": """<div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #ffffff;">
  <div style="background: #0c3c60; padding: 32px 24px; text-align: center;">
    <h1 style="color: white; margin: 0; font-size: 22px; font-weight: 700;">IDSEA</h1>
    <p style="color: rgba(255,255,255,0.8); margin: 6px 0 0; font-size: 12px;">Indian Dairy Scientists and Entrepreneurs Association</p>
  </div>
  <div style="padding: 36px 28px;">
    <div style="text-align: center; margin-bottom: 24px;">
      <div style="width: 64px; height: 64px; background: #fef3c7; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; font-size: 28px;">&#9888;</div>
    </div>
    <h2 style="color: #d97706; font-size: 20px; margin: 0 0 12px; text-align: center;">Membership Expiring Soon</h2>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7; text-align: center;">Dear <strong>{{member_name}}</strong>,</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7; text-align: center;">Your <strong>{{membership_type}}</strong> membership (ID: <strong>{{membership_id}}</strong>) will expire on <strong>{{expiry_date}}</strong>.</p>
    <div style="background: #fffbeb; border-radius: 10px; padding: 24px; margin: 24px 0; border: 1px solid #fcd34d; text-align: center;">
      <p style="color: #92400e; font-size: 36px; font-weight: 800; margin: 0;">{{days_left}}</p>
      <p style="color: #92400e; font-size: 13px; margin: 4px 0 0;">days remaining</p>
    </div>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">You can renew your membership or upgrade to <strong>Academic Membership</strong> (lifetime) to continue enjoying all IDSEA benefits.</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">For renewal or upgrade, please contact us or visit our website.</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Regards,<br><strong style="color: #0c3c60;">IDSEA Team</strong></p>
  </div>
  <div style="background: #f8fafc; padding: 20px 28px; text-align: center; border-top: 1px solid #e5e7eb;">
    <p style="color: #9ca3af; font-size: 11px; margin: 0;">Indian Dairy Scientists and Entrepreneurs Association (IDSEA)</p>
    <p style="color: #c4b5fd; font-size: 10px; margin: 6px 0 0; font-style: italic;">Developed by ANIMitra Softwares — Engineering the Future of Animal Health</p>
  </div>
</div>"""
    },
    "event_registration_confirmed": {
        "name": "Event Registration Confirmed",
        "subject": "IDSEA - Registration Confirmed for {{event_title}}",
        "description": "Sent when someone successfully registers for an event",
        "variables": ["participant_name", "participant_email", "event_title", "event_date", "event_venue", "registration_id", "registration_type", "amount_paid"],
        "body": """<div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #ffffff;">
  <div style="background: #0c3c60; padding: 32px 24px; text-align: center;">
    <h1 style="color: white; margin: 0; font-size: 22px; font-weight: 700;">IDSEA</h1>
    <p style="color: rgba(255,255,255,0.8); margin: 6px 0 0; font-size: 12px;">Indian Dairy Scientists and Entrepreneurs Association</p>
  </div>
  <div style="padding: 36px 28px;">
    <div style="text-align: center; margin-bottom: 24px;">
      <div style="width: 64px; height: 64px; background: #d1fae5; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; font-size: 28px;">&#10003;</div>
    </div>
    <h2 style="color: #1e7a4d; font-size: 20px; margin: 0 0 12px; text-align: center;">Registration Confirmed!</h2>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Dear <strong>{{participant_name}}</strong>,</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Your registration for the following event has been confirmed:</p>
    <div style="background: #f0f9ff; border-radius: 10px; padding: 20px; margin: 20px 0; border-left: 4px solid #0c3c60;">
      <h3 style="color: #0c3c60; margin: 0 0 14px; font-size: 17px;">{{event_title}}</h3>
      <table style="width: 100%; font-size: 13px; color: #374151;">
        <tr><td style="padding: 6px 0; color: #6b7280; width: 40%;">Registration ID</td><td style="padding: 6px 0; font-weight: 600;">{{registration_id}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Date</td><td style="padding: 6px 0;">{{event_date}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Venue</td><td style="padding: 6px 0;">{{event_venue}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Category</td><td style="padding: 6px 0;">{{registration_type}}</td></tr>
        <tr><td style="padding: 6px 0; color: #6b7280;">Amount Paid</td><td style="padding: 6px 0; font-weight: 600; color: #1e7a4d;">{{amount_paid}}</td></tr>
      </table>
    </div>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Please save this email for your records. We look forward to seeing you!</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Warm regards,<br><strong style="color: #0c3c60;">IDSEA Team</strong></p>
  </div>
  <div style="background: #f8fafc; padding: 20px 28px; text-align: center; border-top: 1px solid #e5e7eb;">
    <p style="color: #9ca3af; font-size: 11px; margin: 0;">Indian Dairy Scientists and Entrepreneurs Association (IDSEA)</p>
    <p style="color: #c4b5fd; font-size: 10px; margin: 6px 0 0; font-style: italic;">Developed by ANIMitra Softwares — Engineering the Future of Animal Health</p>
  </div>
</div>"""
    },
    "certificate_issued": {
        "name": "Certificate Issued",
        "subject": "IDSEA - Your Certificate is Ready",
        "description": "Sent when a certificate is generated and available for download",
        "variables": ["member_name", "certificate_type", "event_title", "certificate_id", "verify_url"],
        "body": """<div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #ffffff;">
  <div style="background: #0c3c60; padding: 32px 24px; text-align: center;">
    <h1 style="color: white; margin: 0; font-size: 22px; font-weight: 700;">IDSEA</h1>
    <p style="color: rgba(255,255,255,0.8); margin: 6px 0 0; font-size: 12px;">Indian Dairy Scientists and Entrepreneurs Association</p>
  </div>
  <div style="padding: 36px 28px;">
    <h2 style="color: #0c3c60; font-size: 20px; margin: 0 0 12px;">Certificate Issued</h2>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Dear <strong>{{member_name}}</strong>,</p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Your <strong>{{certificate_type}}</strong> certificate has been issued.</p>
    <div style="background: #f0fdf4; border-radius: 10px; padding: 24px; margin: 24px 0; text-align: center; border: 1px solid #bbf7d0;">
      <p style="color: #6b7280; font-size: 12px; margin: 0 0 6px;">Certificate ID</p>
      <p style="color: #0c3c60; font-size: 22px; font-weight: 800; margin: 0; letter-spacing: 1px;">{{certificate_id}}</p>
      <p style="color: #6b7280; font-size: 12px; margin: 10px 0 0;">{{event_title}}</p>
    </div>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">You can verify your certificate online at: <a href="{{verify_url}}" style="color: #2563eb;">{{verify_url}}</a></p>
    <p style="color: #4b5563; font-size: 14px; line-height: 1.7;">Warm regards,<br><strong style="color: #0c3c60;">IDSEA Team</strong></p>
  </div>
  <div style="background: #f8fafc; padding: 20px 28px; text-align: center; border-top: 1px solid #e5e7eb;">
    <p style="color: #9ca3af; font-size: 11px; margin: 0;">Indian Dairy Scientists and Entrepreneurs Association (IDSEA)</p>
    <p style="color: #c4b5fd; font-size: 10px; margin: 6px 0 0; font-style: italic;">Developed by ANIMitra Softwares — Engineering the Future of Animal Health</p>
  </div>
</div>"""
    },
}


def render_template(template_body: str, variables: dict) -> str:
    """Replace {{variable_name}} placeholders with actual values"""
    rendered = template_body
    for key, value in variables.items():
        rendered = rendered.replace("{{" + key + "}}", str(value or ""))
    return rendered


def generate_registration_pdf(member: dict) -> bytes:
    """Generate a membership application form PDF with all filled data."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=40, bottomMargin=40, leftMargin=40, rightMargin=40)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('TitleStyle', parent=styles['Title'], fontName='Helvetica-Bold', fontSize=18, textColor=colors.HexColor('#0c3c60'), spaceAfter=4, alignment=TA_CENTER)
    subtitle_style = ParagraphStyle('SubStyle', parent=styles['Normal'], fontName='Helvetica', fontSize=10, textColor=colors.HexColor('#6b7280'), spaceAfter=20, alignment=TA_CENTER)
    section_style = ParagraphStyle('SectionStyle', parent=styles['Heading2'], fontName='Helvetica-Bold', fontSize=12, textColor=colors.HexColor('#0c3c60'), spaceBefore=16, spaceAfter=8, borderPadding=(0, 0, 4, 0))
    elements = []

    # Header
    elements.append(Paragraph("IDSEA Membership Application", title_style))
    elements.append(Paragraph("Indian Dairy Scientists and Entrepreneurs Association", subtitle_style))
    elements.append(Spacer(1, 4))

    # Personal Information
    elements.append(Paragraph("Personal Information", section_style))
    full_name = f"{member.get('prefix', '')} {member.get('name', '')}".strip()
    personal_data = [
        ["Full Name", full_name],
        ["Email", member.get("email", "")],
        ["Phone", member.get("phone", "")],
        ["Qualification", member.get("qualification", "")],
        ["Specialization", member.get("specialization", "")],
        ["Organization", member.get("organization", "")],
        ["Country", member.get("country", "India")],
    ]
    if member.get("application_form_profile")=="farmer" or (not member.get("application_form_profile") and membership_key_family(member.get("membership_type"))=="farmer"):
        personal_data=[row for row in personal_data if row[0] not in ("Qualification","Specialization","Organization")]
        personal_data.insert(3,["Farm Name",member.get("farm_name") or "Not provided"])
    t = Table(personal_data, colWidths=[140, 370])
    t.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor('#374151')),
        ('TEXTCOLOR', (1, 0), (1, -1), colors.HexColor('#111827')),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('LINEBELOW', (0, 0), (-1, -2), 0.5, colors.HexColor('#e5e7eb')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    elements.append(t)

    # Address
    def format_addr(addr):
        if not addr or not isinstance(addr, dict):
            return ""
        parts = [addr.get("line1", ""), addr.get("line2", ""), addr.get("line3", "")]
        parts = [p for p in parts if p]
        loc = ", ".join([addr.get("district", ""), addr.get("state", ""), addr.get("pincode", "")])
        loc = ", ".join([p for p in loc.split(", ") if p])
        if loc:
            parts.append(loc)
        return ", ".join(parts)

    perm_addr = format_addr(member.get("permanent_address"))
    cont_addr = format_addr(member.get("contact_address"))

    if perm_addr or cont_addr:
        elements.append(Paragraph("Address Details", section_style))
        addr_data = []
        if perm_addr:
            addr_data.append(["Permanent Address", perm_addr])
        if cont_addr and cont_addr != perm_addr:
            addr_data.append(["Contact Address", cont_addr])
        elif member.get("contact_same_as_permanent"):
            addr_data.append(["Contact Address", "Same as Permanent Address"])
        if addr_data:
            t2 = Table(addr_data, colWidths=[140, 370])
            t2.setStyle(TableStyle([
                ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
                ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor('#374151')),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('LINEBELOW', (0, 0), (-1, -2), 0.5, colors.HexColor('#e5e7eb')),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ]))
            elements.append(t2)

    # Membership Details
    elements.append(Paragraph("Membership Details", section_style))
    mtype_labels = {"academic": "Academic", "entrepreneur": "Entrepreneur", "corporate": "Corporate", "international": "International"}
    mem_data = [
        ["Membership Type", mtype_labels.get(member.get("membership_type", ""), member.get("membership_type", ""))],
        ["Application Date", member.get("join_date", datetime.now().strftime("%Y-%m-%d"))],
        ["Payment Status", member.get("payment_status", "pending").capitalize()],
        ["Application Status", member.get("status", "pending").capitalize()],
    ]
    t3 = Table(mem_data, colWidths=[140, 370])
    t3.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor('#374151')),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('LINEBELOW', (0, 0), (-1, -2), 0.5, colors.HexColor('#e5e7eb')),
    ]))
    elements.append(t3)

    # Footer
    elements.append(Spacer(1, 30))
    footer_style = ParagraphStyle('FooterStyle', parent=styles['Normal'], fontName='Helvetica', fontSize=8, textColor=colors.HexColor('#9ca3af'), alignment=TA_CENTER)
    elements.append(Paragraph(f"This is a computer-generated application form. Generated on {datetime.now().strftime('%d %B %Y at %I:%M %p')}", footer_style))
    elements.append(Paragraph("Indian Dairy Scientists and Entrepreneurs Association (IDSEA) | www.idsea.in", footer_style))

    doc.build(elements)
    return buf.getvalue()


def generate_certificate_pdf_bytes(member_name: str, membership_id: str, cert_type: str = "membership", event_name: str = "", issue_date: str = "") -> bytes:
    """Generate certificate PDF in memory and return bytes (NOT stored in DB)"""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=landscape(A4))
    w, h = landscape(A4)
    if not issue_date:
        issue_date = datetime.now().strftime("%d %B %Y")

    c.setStrokeColor(colors.HexColor('#0c3c60'))
    c.setLineWidth(4)
    c.rect(30, 30, w - 60, h - 60)
    c.setStrokeColor(colors.HexColor('#1e7a4d'))
    c.setLineWidth(2)
    c.rect(40, 40, w - 80, h - 80)

    c.setFillColor(colors.HexColor('#0c3c60'))
    c.setFont("Helvetica-Bold", 28)
    c.drawCentredString(w / 2, h - 100, "Indian Dairy Scientists and")
    c.drawCentredString(w / 2, h - 135, "Entrepreneurs Association")
    c.setFont("Helvetica", 12)
    c.setFillColor(colors.HexColor('#6b7280'))
    c.drawCentredString(w / 2, h - 158, "IDSEA")

    cert_type_label = {"membership": "Certificate of Membership", "event": "Certificate of Participation", "appreciation": "Certificate of Appreciation"}.get(cert_type, "Certificate")
    c.setFillColor(colors.HexColor('#1e7a4d'))
    c.setFont("Helvetica-Bold", 22)
    c.drawCentredString(w / 2, h - 210, cert_type_label)

    c.setFillColor(colors.HexColor('#374151'))
    c.setFont("Helvetica", 14)
    c.drawCentredString(w / 2, h - 260, "This is to certify that")

    c.setFillColor(colors.HexColor('#0c3c60'))
    c.setFont("Helvetica-Bold", 26)
    c.drawCentredString(w / 2, h - 300, member_name)

    c.setFillColor(colors.HexColor('#6b7280'))
    c.setFont("Helvetica", 12)
    if membership_id:
        c.drawCentredString(w / 2, h - 325, f"Member ID: {membership_id}")

    c.setFillColor(colors.HexColor('#374151'))
    c.setFont("Helvetica", 13)
    if cert_type == "event" and event_name:
        c.drawCentredString(w / 2, h - 358, "has successfully participated in")
        c.setFont("Helvetica-Bold", 15)
        c.setFillColor(colors.HexColor('#1e7a4d'))
        c.drawCentredString(w / 2, h - 380, event_name)
    elif cert_type == "membership":
        c.drawCentredString(w / 2, h - 358, "is a registered member of IDSEA")
    else:
        c.drawCentredString(w / 2, h - 358, "is recognized by IDSEA for their contributions")

    c.setFillColor(colors.HexColor('#6b7280'))
    c.setFont("Helvetica", 11)
    c.drawString(80, 90, f"Date: {issue_date}")
    c.line(w - 280, 100, w - 80, 100)
    c.setFont("Helvetica", 11)
    c.drawCentredString(w - 180, 82, "Authorized Signatory")
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(w - 180, 110, "IDSEA")

    c.save()
    buf.seek(0)
    return buf.getvalue()


async def send_templated_email(template_key: str, recipients: list, variables: dict, attachments: list = None):
    """Send email using template from DB (or default), with optional attachments and CC"""
    template = await db.email_templates.find_one({"key": template_key}, {"_id": 0})
    if not template:
        template = DEFAULT_EMAIL_TEMPLATES.get(template_key)
    if not template:
        logging.error(f"Email template not found: {template_key}")
        return

    subject = render_template(template.get("subject", ""), variables)
    body = render_template(template.get("body", ""), variables)
    smtp_settings = await db.smtp_settings.find_one({}, {"_id": 0})

    # Get CC email from CMS for membership-related emails
    cc = None
    if template_key.startswith("membership_") or template_key.startswith("registration_"):
        cms = await db.cms_settings.find_one({}, {"_id": 0, "membership_cc_email": 1})
        cc_email = (cms or {}).get("membership_cc_email", "")
        if cc_email:
            cc = [e.strip() for e in cc_email.split(",") if e.strip()]

    log_id = str(uuid.uuid4())
    log = {
        "id": log_id,
        "subject": subject,
        "body": body[:300],
        "recipients_count": len(recipients),
        "recipient_group": template_key,
        "sent_by": "system",
        "created_at": now_iso(),
        "sent_at": "",
        "status": "sending"
    }
    await db.email_logs.insert_one(log)

    try:
        success = send_email_smtp(recipients, subject, body, smtp_settings, attachments, cc=cc)
        if success:
            await db.email_logs.update_one({"id": log_id}, {"$set": {"status": "sent", "sent_at": now_iso()}})
            logging.info(f"Templated email [{template_key}] sent to {len(recipients)} recipients")
        else:
            await db.email_logs.update_one({"id": log_id}, {"$set": {"status": "failed", "error": "SMTP send returned False"}})
            logging.warning(f"Templated email [{template_key}] FAILED for {len(recipients)} recipients")
    except Exception as e:
        await db.email_logs.update_one({"id": log_id}, {"$set": {"status": "failed", "error": str(e)[:200]}})
        logging.error(f"Templated email [{template_key}] error: {e}")


async def batch_event_notification(event: dict, membership_type_filter: str = "all"):
    """Send event notification in batches of 50 every 30 mins"""
    query = {"status": "approved"}
    if membership_type_filter and membership_type_filter not in ("all", ""):
        query["membership_type"] = await membership_filter_value(membership_type_filter)

    members = await db.members.find(query, {"_id": 0}).to_list(10000)
    members_with_email = [m for m in members if m.get("email")]
    batch_size = 50
    smtp_settings = await db.smtp_settings.find_one({}, {"_id": 0})

    template = await db.email_templates.find_one({"key": "event_notification"}, {"_id": 0})
    if not template:
        template = DEFAULT_EMAIL_TEMPLATES["event_notification"]

    for i in range(0, len(members_with_email), batch_size):
        batch = members_with_email[i:i + batch_size]
        for member in batch:
            variables = {
                "member_name": _full_name(member),
                "event_title": event.get("title", ""),
                "event_date": event.get("date", ""),
                "event_end_date": event.get("end_date", ""),
                "event_venue": event.get("venue", ""),
                "venue_map_link": f'<a href="{event.get("venue_map_link", "")}">[View on Map]</a>' if event.get("venue_map_link") else "",
                "event_description": event.get("description", ""),
                "registration_fee": str(event.get("registration_fee", 0)),
            }
            subject = render_template(template.get("subject", ""), variables)
            body = render_template(template.get("body", ""), variables)
            send_email_smtp([member["email"]], subject, body, smtp_settings)

        sent_count = min(i + batch_size, len(members_with_email))
        await db.email_logs.insert_one({
            "id": str(uuid.uuid4()),
            "subject": f"Event: {event.get('title', '')} (batch {i // batch_size + 1})",
            "body": f"Batch notification for event",
            "recipients_count": len(batch),
            "recipient_group": f"event_batch_{membership_type_filter}",
            "sent_by": "system",
            "sent_at": now_iso(),
            "status": "sent"
        })
        # WhatsApp event invite for members with phone
        for member in batch:
            if member.get("phone"):
                await send_whatsapp_notification(member["phone"], "event_invite", {
                    "name": _full_name(member),
                    "event_title": event.get("title", ""),
                    "event_date": event.get("date", ""),
                    "event_venue": event.get("venue", ""),
                    "event_description": event.get("description", "")[:200],
                })
                await asyncio.sleep(0.5)
        logging.info(f"Event notification batch {i // batch_size + 1}: sent to {len(batch)} members ({sent_count}/{len(members_with_email)})")

        if i + batch_size < len(members_with_email):
            await asyncio.sleep(1800)  # 30 minutes between batches


async def send_event_participation_certificates(event: dict):
    """Send participation certificates to all approved members when event closes"""
    members = await db.members.find({"status": "approved"}, {"_id": 0}).to_list(10000)
    members_with_email = [m for m in members if m.get("email")]
    smtp_settings = await db.smtp_settings.find_one({}, {"_id": 0})

    template = await db.email_templates.find_one({"key": "event_participation"}, {"_id": 0})
    if not template:
        template = DEFAULT_EMAIL_TEMPLATES["event_participation"]

    batch_size = 50
    for i in range(0, len(members_with_email), batch_size):
        batch = members_with_email[i:i + batch_size]
        for member in batch:
            variables = {
                "member_name": _full_name(member),
                "membership_id": member.get("membership_id", ""),
                "event_title": event.get("title", ""),
                "event_date": event.get("date", ""),
                "event_venue": event.get("venue", ""),
            }
            subject = render_template(template.get("subject", ""), variables)
            body = render_template(template.get("body", ""), variables)

            # Generate certificate on-the-fly (NOT stored in DB)
            cert_pdf = generate_certificate_pdf_bytes(
                member_name=_full_name(member),
                membership_id=member.get("membership_id", ""),
                cert_type="event",
                event_name=event.get("title", ""),
                issue_date=datetime.now().strftime("%d %B %Y")
            )
            attachments = [{"filename": f"IDSEA_Certificate_{event.get('title', 'Event').replace(' ', '_')}.pdf", "data": cert_pdf}]
            send_email_smtp([member["email"]], subject, body, smtp_settings, attachments)

            # WhatsApp: Send participation certificate
            if member.get("phone"):
                wa_vars = {
                    "name": _full_name(member),
                    "event_title": event.get("title", ""),
                    "event_date": event.get("date", ""),
                    "event_venue": event.get("venue", ""),
                }
                wa_msg = await _render_wa_template("event_certificate", wa_vars)
                if wa_msg:
                    await send_whatsapp_document_bytes(
                        member["phone"], cert_pdf,
                        f"IDSEA_Certificate_{event.get('title', 'Event').replace(' ', '_')}.pdf",
                        wa_msg
                    )
                    await asyncio.sleep(0.5)

        await db.email_logs.insert_one({
            "id": str(uuid.uuid4()),
            "subject": f"Participation Cert: {event.get('title', '')} (batch {i // batch_size + 1})",
            "body": "Auto-generated participation certificates",
            "recipients_count": len(batch),
            "recipient_group": "event_participation",
            "sent_by": "system",
            "sent_at": now_iso(),
            "status": "sent"
        })
        if i + batch_size < len(members_with_email):
            await asyncio.sleep(1800)


# =================== AUTH ROUTES ===================

@api_router.post("/auth/login")
async def admin_login(data: AdminLogin):
    email = (data.email or "").strip().lower()
    admin = await db.admins.find_one({"email": email}, {"_id": 0})
    if not admin or not verify_password(data.password, admin.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token({"sub": admin["id"], "role": admin["role"]})
    return {
        "access_token": token,
        "token_type": "bearer",
        "admin": {"id": admin["id"], "email": admin["email"], "role": admin["role"], "username": admin["username"]}
    }


@api_router.get("/auth/me")
async def get_me(admin=Depends(get_current_admin)):
    return {"id": admin["id"], "email": admin["email"], "role": admin.get("role", "admin"), "username": admin["username"], "permissions": admin.get("permissions", [])}


# =================== ADMIN USER MANAGEMENT ===================

@api_router.get("/admin/users")
async def admin_list_users(admin=Depends(get_current_admin)):
    check_permission(admin, "admin_users")
    if admin.get("role") != "super_admin":
        raise HTTPException(403, "Only Super Admin can manage users")
    users = await db.admins.find({}, {"_id": 0, "password_hash": 0}).sort("created_at", 1).to_list(50)
    return users


@api_router.post("/admin/users")
async def admin_create_user(data: dict, admin=Depends(get_current_admin)):
    if admin.get("role") != "super_admin":
        raise HTTPException(403, "Only Super Admin can create users")
    email = data.get("email", "").strip().lower()
    username = data.get("username", "").strip()
    password = data.get("password", "")
    role = data.get("role", "admin")
    permissions = data.get("permissions", [])
    if not email or not password or not username:
        raise HTTPException(400, "Email, username and password required")
    if role not in ("super_admin", "admin", "event_manager", "conference_staff"):
        raise HTTPException(400, "Invalid role")
    existing = await db.admins.find_one({"email": email})
    if existing:
        raise HTTPException(400, "Email already exists")
    new_admin = AdminUser(
        username=username, email=email,
        password_hash=hash_password(password),
        role=role, permissions=permissions,
    )
    await db.admins.insert_one(new_admin.model_dump())
    return {"message": f"Admin '{username}' created with role '{role}'", "id": new_admin.id}


@api_router.put("/admin/users/{user_id}")
async def admin_update_user(user_id: str, data: dict, admin=Depends(get_current_admin)):
    if admin.get("role") != "super_admin":
        raise HTTPException(403, "Only Super Admin can update users")
    target = await db.admins.find_one({"id": user_id}, {"_id": 0})
    if not target:
        raise HTTPException(404, "User not found")
    update = {}
    if "username" in data and data["username"]:
        update["username"] = data["username"]
    if "email" in data and data["email"]:
        update["email"] = data["email"].strip().lower()
    if "role" in data and data["role"] in ("super_admin", "admin", "event_manager", "conference_staff"):
        update["role"] = data["role"]
    if "permissions" in data:
        update["permissions"] = data["permissions"]
    if update:
        update["updated_at"] = now_iso()
        await db.admins.update_one({"id": user_id}, {"$set": update})
    return {"message": "User updated"}


@api_router.put("/admin/users/{user_id}/reset-password")
async def admin_reset_password(user_id: str, data: dict, admin=Depends(get_current_admin)):
    if admin.get("role") != "super_admin":
        raise HTTPException(403, "Only Super Admin can reset passwords")
    new_password = data.get("password", "")
    if not new_password or len(new_password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")
    await db.admins.update_one({"id": user_id}, {"$set": {"password_hash": hash_password(new_password), "updated_at": now_iso()}})
    return {"message": "Password reset successful"}


@api_router.delete("/admin/users/{user_id}")
async def admin_delete_user(user_id: str, admin=Depends(get_current_admin)):
    if admin.get("role") != "super_admin":
        raise HTTPException(403, "Only Super Admin can delete users")
    if user_id == admin["id"]:
        raise HTTPException(400, "Cannot delete yourself")
    await db.admins.delete_one({"id": user_id})
    return {"message": "User deleted"}


# =================== PUBLIC ROUTES ===================

@api_router.get("/public/stats")
async def get_public_stats():
    return {
        "total_members": await db.members.count_documents({"status": "approved"}),
        "total_events": await db.events.count_documents({}),
        "total_publications": await db.publications.count_documents({}),
        "upcoming_events": await db.events.count_documents({"status": "upcoming"})
    }


# Resolve legacy membership keys without rewriting stored members, plans or IDs.
def membership_key_text(value):
    return re.sub(r"[^a-z0-9]+"," ",str(value or "").strip().lower()).strip()

def membership_key_family(value):
    key=re.sub(r"\b(?:membership|memberships|member|members|plan|plans)\b"," ",membership_key_text(value))
    key=" ".join(key.split())
    aliases={
        "academic":"academic","academics":"academic",
        "entrepreneur":"entrepreneur","entrepreneurs":"entrepreneur",
        "corporate":"corporate","corporates":"corporate",
        "international":"international","international delegate":"international","international delegates":"international",
        "student":"student","students":"student","ug student":"student","ug students":"student",
        "undergraduate student":"student","undergraduate students":"student",
        "under graduate student":"student","under graduate students":"student",
        "farmer":"farmer","farmers":"farmer","small scale farmer":"farmer","small scale farmers":"farmer"}
    return aliases.get(key,"")

def resolve_membership_plan(value,plans):
    exact=[p for p in plans if p.get("key")==value]
    if len(exact)==1: return exact[0]
    if exact: return None
    normalized=membership_key_text(value)
    if not normalized: return None
    matches=[p for p in plans if normalized in (membership_key_text(p.get("key")),membership_key_text(p.get("label")))]
    if len(matches)==1: return matches[0]
    if matches: return None
    family=membership_key_family(value)
    matches=[p for p in plans if family and family in (membership_key_family(p.get("key")),membership_key_family(p.get("label")))]
    return matches[0] if len(matches)==1 else None

async def membership_catalogue_all():
    plans=await db.membership_plans.find({},{"_id":0}).to_list(None)
    return plans if plans else await public_get_membership_plans()

async def membership_filter_value(value):
    plans=await membership_catalogue_all()
    target=resolve_membership_plan(value,plans)
    if not target:
        return value
    keys=await db.members.distinct("membership_type")
    return {"$in":list(dict.fromkeys([target["key"]]+[k for k in keys if isinstance(k,str) and (resolve_membership_plan(k,plans) or {}).get("key")==target["key"]]))}

def membership_student_format(value,plan=None):
    return any(membership_key_family(k)=="student" for k in (value,(plan or {}).get("key"),(plan or {}).get("label")))

def international_plan(plan):
    return any(membership_key_family(plan.get(field)) == "international" for field in ("key", "label"))


async def enabled_plan(key):
    plan = resolve_membership_plan(key, await public_get_membership_plans())
    if not plan:
        raise HTTPException(400, "Membership plan unavailable or ambiguous")
    return plan


async def member_keys(key):
    value = await membership_filter_value(key)
    keys = value["$in"] if isinstance(value, dict) else [value]
    plans = await membership_catalogue_all()
    target = resolve_membership_plan(key,plans)
    if target:
        known = await db.certificate_templates.distinct("linked_membership_types")
        known += await db.certificate_templates.distinct("linked_membership_type")
        keys += [k for k in known if isinstance(k,str) and resolve_membership_plan(k,plans)==target]
    return list(dict.fromkeys(keys))


async def member_template(key):
    keys = await member_keys(key)
    for match in (key, {"$in": keys}):
        template = await db.certificate_templates.find_one({"$or":[{"linked_membership_types":match},{"linked_membership_type":match}]},{"_id":0})
        if template:
            return template
    return None


def member_search(query, text):
    if text and text.strip():
        query["$or"] = [{field: {"$regex": re.escape(text.strip()), "$options": "i"}}
                        for field in ("name", "email", "phone", "membership_id", "organization")]
    return query


async def record_member_action(admin, action, member_id):
    await db.membership_audit.insert_one({"actor": admin.get("id"), "action": action,
                                           "member_id": member_id, "created_at": now_iso()})


def membership_plan_flags(plan):
    return {**plan, "membership_services":2, "form_profile": membership_form_profile(plan), "student_format": membership_student_format(plan.get("key"), plan),
            "international_format": international_plan(plan)}


async def is_student_membership(key):
    if membership_student_format(key):
        return True
    plan = resolve_membership_plan(key, await membership_catalogue_all())
    return membership_student_format(key, plan)


def validate_student_application(data):
    if not all((value or "").strip() for value in (
        data.year_of_study, data.graduation_year, data.enrollment_number
    )):
        raise HTTPException(400, "Year of study, graduation year and enrollment number are required")
    url = data.college_id_url or ""
    if not re.fullmatch(r"card:[0-9a-f]{32}",url):
        raise HTTPException(400, "Please upload your college ID card")


@api_router.get("/public/member-stats")
async def get_public_member_stats(approved_only: bool = False):
    query={"status":"approved"} if approved_only else {}
    plans=await membership_catalogue_all()
    active=[p for p in plans if p.get("enabled") is True and p.get("key")]
    results=await db.members.aggregate([{"$match":query},{"$group":{"_id":"$membership_type","count":{"$sum":1}}}]).to_list(None)
    counts={p["key"]:0 for p in active}
    unmatched=0
    for r in results:
        plan=resolve_membership_plan(r.get("_id"),plans)
        key=(plan or {}).get("key")
        if key in counts: counts[key]+=r["count"]
        else: unmatched+=r["count"]
    return {"total":sum(r["count"] for r in results),"categories":counts,
            "category_labels":{p["key"]:p.get("label") or p["key"] for p in active},"unmatched":unmatched}


@api_router.get("/public/members")
async def get_public_members(
    state: Optional[str] = None,
    specialization: Optional[str] = None,
    membership_type: Optional[str] = None,
    search: Optional[str] = None
):
    query: dict = {"status": "approved"}
    if state and state != "all":
        query["state"] = state
    if specialization:
        query["specialization"] = {"$regex": specialization, "$options": "i"}
    if membership_type and membership_type != "all":
        query["membership_type"] = await membership_filter_value(membership_type)
    if search:
        query["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"organization": {"$regex": search, "$options": "i"}},
            {"specialization": {"$regex": search, "$options": "i"}}
        ]
    public_fields = {key: 1 for key in ("prefix", "name", "membership_type", "membership_id",
        "photo_url", "qualification", "organization", "state", "specialization")}
    members = await db.members.find(query, {**public_fields, "_id": 0}).to_list(None)
    for member in members:
        member["id"] = member.get("membership_id")
    plans=await membership_catalogue_all()
    for member in members:
        plan=resolve_membership_plan(member.get("membership_type"),plans)
        if plan:
            member["membership_plan_key"]=plan["key"]
            member["membership_plan_label"]=plan.get("label") or plan["key"]
            member["membership_plan_family"]=membership_key_family(plan["key"]) or membership_key_family(plan.get("label"))
    return members


def membership_form_profile(plan):
    # Compatibility for existing farmer plan; explicit configuration wins.
    return plan.get("form_profile") or ("farmer" if membership_key_family(plan.get("key"))=="farmer" else "standard")

@api_router.post("/public/membership-identity")
async def upload_membership_identity(file: UploadFile = File(...)):
    # Keep passport and national ID files outside public static uploads.
    limit = 10 * 1024 * 1024
    content = await file.read(limit + 1)
    if len(content) > limit or not (file.filename or "").lower().endswith(".pdf") or not content.startswith(b"%PDF-"):
        raise HTTPException(400, "Upload a PDF identity proof up to 10 MB")
    token = uuid.uuid4().hex
    await db.membership_identity_docs.create_index("expires_at", expireAfterSeconds=0)
    await db.membership_identity_docs.insert_one({
        "_id": token, "content": content, "expires_at": datetime.now(timezone.utc) + timedelta(days=1)
    })
    return {"file_url": "private:" + token}


@api_router.get("/admin/members/{member_id}/identity-proof")
async def download_membership_identity(member_id: str, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    member = await db.members.find_one({"id": member_id}, {"identity_proof_url": 1})
    ref = (member or {}).get("identity_proof_url") or ""
    if ref.startswith("private:"):
        doc = await db.membership_identity_docs.find_one({"_id": ref[8:], "member_id": member_id})
        if doc:
            return Response(content=bytes(doc["content"]), media_type="application/pdf", headers={
                "Cache-Control": "private, no-store", "Content-Disposition": 'attachment; filename="identity-proof.pdf"'})
    elif re.fullmatch(r"/api/uploads/[0-9a-f-]{36}\.pdf", ref, re.I):
        path = UPLOAD_DIR / Path(ref).name
        if path.is_file():
            return FileResponse(path, filename="identity-proof.pdf", headers={"Cache-Control": "private, no-store"})
    raise HTTPException(404, "Identity proof unavailable")


async def claim_student_card(ref, member_id):
    result = await db.membership_identity_docs.update_one({"_id":ref[5:],"kind":"college","member_id":{"$exists":False},
        "expires_at":{"$gt":datetime.now(timezone.utc)}},{"$set":{"member_id":member_id},"$unset":{"expires_at":""}})
    if not result.matched_count:
        raise HTTPException(409,"Please upload a fresh student ID")


@api_router.get("/admin/members/{member_id}/college-card")
async def member_card(member_id: str, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    member = await db.members.find_one({"id":member_id},{"college_id_url":1})
    ref = (member or {}).get("college_id_url") or ""
    if ref.startswith("card:"):
        doc=await db.membership_identity_docs.find_one({"_id":ref[5:],"kind":"college","member_id":member_id})
        if doc:
            return Response(content=bytes(doc["content"]),media_type="image/webp",headers={"Cache-Control":"private, no-store"})
    raise HTTPException(404,"No private card")


@api_router.post("/public/members/apply")
async def apply_membership(data: MemberCreate, background_tasks: BackgroundTasks):
    plans=await public_get_membership_plans()
    plan=next((p for p in plans if p.get("key")==data.membership_type),None)
    if not plan:
        raise HTTPException(400,"Membership plan is unavailable")
    if membership_student_format(data.membership_type, plan):
        validate_student_application(data)
    if international_plan(plan):
        addr = data.permanent_address or {}
        if any(not str(addr.get(k) or "").strip() for k in ("line1", "state", "country", "pincode")):
            raise HTTPException(400, "Complete the international address including country and postal code")
        data.country = addr["country"].strip()
        if not re.fullmatch(r"private:[0-9a-f]{32}", data.identity_proof_url or ""):
            raise HTTPException(400, "Upload your passport or national ID as a PDF")
    else:
        data.identity_proof_url = ""
    profile=membership_form_profile(plan)
    if profile=="farmer":
        if data.prefix not in ("Mr.","Mrs.","Ms."):
            raise HTTPException(400,"Select Mr., Mrs. or Ms.")
        if not data.name.strip() or not data.email.strip() or not (data.phone or "").strip() or not data.photo_url:
            raise HTTPException(400,"Name, email, phone and profile photo are required")
        address=data.permanent_address or {}
        if any(not str(address.get(k) or "").strip() for k in ("line1","line2","line3","state","district","pincode")):
            raise HTTPException(400,"Complete the permanent address")
        data.farm_name=(data.farm_name or "").strip()
        if len(data.farm_name)>200:
            raise HTTPException(400,"Farm name must be at most 200 characters")
        data.qualification=""
        data.specialization=""
        data.organization=""
    else:
        data.farm_name=""
    data.email=data.email.strip().lower()
    existing = await db.members.find_one({"email":re.compile("^"+re.escape(data.email)+"$",re.I)})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    member = Member(**{**data.model_dump(), "payment_status": "pending", "application_form_profile":profile})
    member.join_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    # Derive state from permanent_address for backward compat
    if data.permanent_address and data.permanent_address.get("state"):
        member.state = data.permanent_address["state"]
    if membership_student_format(data.membership_type,plan):
        await claim_student_card(data.college_id_url,member.id)
    else:
        member.college_id_url=""
    if international_plan(plan):
        claim = await db.membership_identity_docs.update_one(
            {"_id": data.identity_proof_url[8:], "kind":{"$ne":"college"}, "member_id": {"$exists": False},
             "expires_at": {"$gt": datetime.now(timezone.utc)}},
            {"$set": {"member_id": member.id}, "$unset": {"expires_at": ""}})
        if not claim.matched_count:
            raise HTTPException(400, "Identity proof expired or already used. Please upload again.")
    try:
        await db.members.insert_one(member.model_dump())
    except Exception:
        if (international_plan(plan) or member.college_id_url) and not await db.members.find_one({"id": member.id}, {"_id": 1}):
            await db.membership_identity_docs.update_one(
                {"member_id":member.id},
                {"$unset": {"member_id": ""}, "$set": {"expires_at": datetime.now(timezone.utc) + timedelta(days=1)}})
        raise

    # Acknowledgements must not block the saved application response.
    async def _send_application_acknowledgements():
        app_pdf = None
        pdf_filename = f"IDSEA_Application_{member.name.replace(' ', '_')}.pdf"
        try:
            app_pdf = await asyncio.to_thread(generate_registration_pdf, member.model_dump())
        except Exception:
            logging.exception("Application PDF generation failed for %s", member.id)
        try:
            label = await _configured_membership_label(member.membership_type)
        except Exception:
            label = member.membership_type
        if member.email:
            try:
                variables = {
                    "member_name": _full_name(member.model_dump()), "email": member.email,
                    "phone": member.phone or "", "qualification": member.qualification or "",
                    "organization": member.organization or "", "farm_name": member.farm_name or "", "membership_type": label,
                    "state": member.state or "", "payment_status": member.payment_status,
                    "application_date": member.join_date,
                }
                attachments = [{"filename": pdf_filename, "data": app_pdf}] if app_pdf else []
                await send_templated_email("registration_submitted", [member.email], variables, attachments)
            except Exception:
                logging.exception("Application email failed for %s", member.id)
        if member.phone:
            try:
                wa_greeting = f"Hello {member.prefix} {member.name}!\n\nThank you for applying for IDSEA {label} membership. Your application has been received and is under review.\n\nRegards,\nIDSEA Team"
                await send_whatsapp_message(member.phone, wa_greeting)
                if app_pdf:
                    await asyncio.sleep(2)
                    await send_whatsapp_document_bytes(member.phone, app_pdf, pdf_filename, f"Application Form - {member.prefix} {member.name}")
            except Exception:
                logging.exception("Application WhatsApp failed for %s", member.id)
    background_tasks.add_task(_send_application_acknowledgements)

    return {"message": "Application submitted successfully", "id": member.id}


@api_router.post("/public/upload-photo")
async def public_upload_photo(file: UploadFile = File(...)):
    try:
        ext = Path(file.filename).suffix.lower()
        if ext not in ['.jpg', '.jpeg', '.png', '.webp']:
            raise HTTPException(status_code=400, detail="Only image files (jpg, png, webp) allowed")
        content = await file.read()
        if len(content) > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File too large (max 5MB)")
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        unique_name = f"member_{uuid.uuid4().hex[:12]}{ext}"
        file_path = UPLOAD_DIR / unique_name
        with open(file_path, 'wb') as f:
            f.write(content)
        if not file_path.exists():
            raise HTTPException(status_code=500, detail="File verification failed")
        logging.info(f"Photo upload OK: {file_path} size={len(content)}")
        return {"file_url": f"/api/uploads/{unique_name}"}
    except HTTPException:
        raise


@api_router.post("/public/upload-college-id")
async def public_upload_college_id(file: UploadFile = File(...)):
    """Upload college ID card — image only, auto-compress to WebP, delete original"""
    try:
        ext = Path(file.filename).suffix.lower()
        if ext not in ['.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif']:
            raise HTTPException(status_code=400, detail="Only image files allowed (JPG, PNG, WebP)")
        content = await file.read()
        if len(content) > 10 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File too large (max 10MB)")
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        # Compress to WebP
        from PIL import Image as PILImage
        img = PILImage.open(io.BytesIO(content))
        # Resize if too large (max 1200px wide)
        if img.width > 1200:
            ratio = 1200 / img.width
            img = img.resize((1200, int(img.height * ratio)), PILImage.LANCZOS)
        # Convert to RGB if needed (RGBA/P modes can't save as WebP directly)
        if img.mode in ('RGBA', 'P', 'LA'):
            img = img.convert('RGB')
        buffer=io.BytesIO()
        img.save(buffer,format="WEBP",quality=70,optimize=True)
        token=uuid.uuid4().hex
        await db.membership_identity_docs.create_index("expires_at",expireAfterSeconds=0)
        await db.membership_identity_docs.insert_one({"_id":token,"kind":"college","content":buffer.getvalue(),
            "expires_at":datetime.now(timezone.utc)+timedelta(days=1)})
        return {"file_url":"card:"+token}
    except HTTPException:
        raise
    except Exception as e:
        logging.error(f"College ID upload failed: {e}")
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")


    except Exception as e:
        logging.error(f"Photo upload failed: {e}")
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")


# Conference360 configuration is optional for legacy events.
CONFERENCE_MODULES = ("registration", "payments", "international", "abstracts", "review",
    "programme", "speakers", "delegate_cards", "attendance", "session_attendance",
    "sponsors", "exhibition", "accommodation", "travel", "food", "kits", "feedback",
    "certificates", "awards", "proceedings", "finance", "streaming")

def event_registration_open(event, today=None):
    if not event.get("registration_enabled") or event.get("is_visible") is False:
        return False
    if event.get("status") in ("completed", "past", "cancelled", "postponed", "archived", "draft"):
        return False
    config = event.get("conference_config") or {}
    if config.get("modules", {}).get("registration") is False:
        return False
    today = today or datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat()
    return not ((config.get("registration_start") and today < config["registration_start"]) or
                (config.get("registration_end") and today > config["registration_end"]))

def public_event_payload(event):
    event = dict(event)
    event["registration_enabled"] = event_registration_open(event)
    config = dict(event.get("conference_config") or {})
    config.pop("assigned_admin_ids", None)
    config.pop("staff_permissions", None)
    event.pop("lifecycle_history", None)
    event["conference_config"] = config
    return event

def event_public_query(event_id):
    return {"$or": [{"id": event_id}, {"conference_config.slug": event_id}],
            "is_visible": {"$ne": False}, "status": {"$nin": ["draft", "archived"]}}

def validate_conference_config(data):
    c = data.get("conference_config")
    if c is None:
        return
    if not isinstance(c, dict):
        raise HTTPException(400, "Invalid conference configuration")
    allowed = {"short_name", "event_type", "mode", "level", "theme", "slug", "registration_start",
        "registration_end", "abstract_start", "abstract_end", "organizer", "collaborators",
        "seo_title", "seo_description", "seo_keywords", "og_image", "og_title", "og_description",
        "modules", "venues", "assigned_admin_ids", "event_logo", "mobile_banner", "accent_color", "institutions", "staff_permissions"}
    if set(c) - allowed:
        raise HTTPException(400, "Unknown conference configuration fields")
    for key, value in c.items():
        if key not in ("modules", "venues", "assigned_admin_ids", "institutions", "staff_permissions") and (not isinstance(value, str) or len(value) > 2000):
            raise HTTPException(400, f"Invalid {key}")
    for key in ("registration_start", "registration_end", "abstract_start", "abstract_end"):
        if c.get(key):
            try:
                datetime.strptime(c[key], "%Y-%m-%d")
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", c[key]):
                    raise ValueError()
            except ValueError:
                raise HTTPException(400, f"Invalid date: {key}")
    for start, end in (("registration_start", "registration_end"), ("abstract_start", "abstract_end")):
        if c.get(start) and c.get(end) and c[start] > c[end]:
            raise HTTPException(400, f"{end} must not precede {start}")
    if c.get("slug") and (not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", c["slug"]) or len(c["slug"]) > 100):
        raise HTTPException(400, "Slug must contain lowercase letters, numbers and hyphens")
    modules = c.get("modules", {})
    if not isinstance(modules, dict) or any(k not in CONFERENCE_MODULES or type(v) is not bool for k,v in modules.items()):
        raise HTTPException(400, "Invalid module switches")
    for key in ("venues", "assigned_admin_ids"):
        value = c.get(key, [])
        if not isinstance(value, list) or len(value) > 100 or any(not isinstance(v, str) or len(v)>500 for v in value):
            raise HTTPException(400, f"Invalid {key}")
    staff_permissions = c.get("staff_permissions", {})
    if not isinstance(staff_permissions,dict) or any(not isinstance(k,str) or not isinstance(v,list) or any(p not in ("view","preview","registrations","export") for p in v) for k,v in staff_permissions.items()):
        raise HTTPException(400,"Invalid staff permissions")
    institutions = c.get("institutions", [])
    if not isinstance(institutions, list) or len(institutions)>30:
        raise HTTPException(400, "Invalid institution list")
    for institution in institutions:
        if not isinstance(institution, dict) or set(institution)-{"name","logo","website","type"} or any(not isinstance(v,str) or len(v)>1000 for v in institution.values()):
            raise HTTPException(400, "Invalid institution")
    if c.get("accent_color") and not re.fullmatch(r"#[0-9a-fA-F]{6}", c["accent_color"]):
        raise HTTPException(400, "Invalid accent colour")
    if c.get("mode") and c["mode"] not in ("physical", "virtual", "hybrid"):
        raise HTTPException(400, "Invalid event mode")

REGISTRATION_CATEGORY_KEYS = ("member", "non_member", "student", "international")
REGISTRATION_FIELD_TYPES = ("text", "textarea", "select", "checkbox", "date", "number")

def validate_registration_master(master):
    if master is None:
        return
    if not isinstance(master,dict) or set(master)-{"categories","fields","member_plans","delegate_prefix","delegate_digits"}:
        raise HTTPException(400,"Invalid registration master")
    prefix=master.get("delegate_prefix","")
    digits=master.get("delegate_digits",5)
    if not isinstance(prefix,str) or (prefix and not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{0,19}",prefix)) or type(digits) is not int or not 3<=digits<=8:
        raise HTTPException(400,"Invalid delegate ID prefix or serial length")
    categories=master.get("categories",{})
    if not isinstance(categories,dict) or len(categories)>50 or any(k not in REGISTRATION_CATEGORY_KEYS and not re.fullmatch(r"custom_[a-z0-9_]{1,32}",k) for k in categories):
        raise HTTPException(400,"Invalid registration categories")
    for key,category in categories.items():
        if not isinstance(category,dict) or set(category)-{"label","enabled","description"} or not isinstance(category.get("label",""),str) or len(category.get("label",""))>120 or type(category.get("enabled",True)) is not bool:
            raise HTTPException(400,"Invalid category settings")
    member_plans=master.get("member_plans",{})
    if not isinstance(member_plans,dict) or len(member_plans)>500 or any(not isinstance(k,str) or not isinstance(v,dict) or set(v)-{"enabled"} or type(v.get("enabled",True)) is not bool for k,v in member_plans.items()):
        raise HTTPException(400,"Invalid membership plan settings")
    fields=master.get("fields",[])
    if not isinstance(fields,list) or len(fields)>30:
        raise HTTPException(400,"Maximum 30 custom fields")
    keys=set()
    for field in fields:
        if not isinstance(field,dict) or set(field)-{"key","label","type","required","options"}:
            raise HTTPException(400,"Invalid custom field")
        key=field.get("key","")
        label=field.get("label","")
        kind=field.get("type","")
        if not isinstance(key,str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,39}",key) or key in keys or not isinstance(label,str) or not label.strip() or len(label)>120 or kind not in REGISTRATION_FIELD_TYPES or type(field.get("required",False)) is not bool:
            raise HTTPException(400,"Each custom field needs a unique key, label and valid type")
        keys.add(key)
        options=field.get("options",[])
        if not isinstance(options,list) or len(options)>30 or any(not isinstance(x,str) or not x.strip() or len(x)>120 for x in options) or len(set(options))!=len(options) or (kind=="select" and not options):
            raise HTTPException(400,"Invalid dropdown options")

def registration_custom_responses(event, data):
    master=event.get("registration_master") or {}
    validate_registration_master(master)
    category=data.get("registration_category","")
    if (category not in REGISTRATION_CATEGORY_KEYS and category not in master.get("categories",{})) or master.get("categories",{}).get(category,{}).get("enabled") is False:
        raise HTTPException(400,"Registration category unavailable")
    answers=data.get("custom_answers",{})
    if not isinstance(answers,dict):
        raise HTTPException(400,"Invalid custom answers")
    responses=[]
    for field in master.get("fields",[]):
        value=answers.get(field["key"],False if field["type"]=="checkbox" else "")
        kind=field["type"]
        if kind=="checkbox":
            if type(value) is not bool or (field.get("required") and not value):
                raise HTTPException(400,"Please confirm "+field["label"])
        else:
            if not isinstance(value,str) or len(value)>2000:
                raise HTTPException(400,"Invalid answer for "+field["label"])
            value=value.strip()
            if field.get("required") and not value:
                raise HTTPException(400,"Required: "+field["label"])
            if value and kind=="select" and value not in field.get("options",[]):
                raise HTTPException(400,"Invalid selection for "+field["label"])
            if value and kind=="date":
                try:
                    datetime.strptime(value,"%Y-%m-%d")
                except ValueError:
                    raise HTTPException(400,"Invalid date for "+field["label"])
            if value and kind=="number":
                import math
                try:
                    if not math.isfinite(float(value)):
                        raise ValueError()
                except ValueError:
                    raise HTTPException(400,"Invalid number for "+field["label"])
        responses.append({"key":field["key"],"label":field["label"],"value":value})
    return responses

def event_current_fee_tier(event):
    from datetime import timedelta
    today=(datetime.now(timezone.utc)+timedelta(hours=5,minutes=30)).date().isoformat()
    tiers=sorted(event.get("fee_tiers") or [],key=lambda t:t.get("deadline") or "")
    return next((t for t in tiers if t.get("deadline") and today<=t["deadline"]),tiers[-1] if tiers else None)

def event_fee_key(category,member_plan):
    return "member_plan_"+member_plan if category=="member" and member_plan else category

def event_fee_value(value):
    import math
    try:
        amount=float(value)
        if not math.isfinite(amount) or amount<0 or amount>100000000:
            raise ValueError()
        return round(amount,2)
    except (ValueError,TypeError,OverflowError):
        raise HTTPException(400,"Invalid configured event fee")

async def calculate_event_registration_price(event,data):
    category=data["registration_category"]
    plan_key=data.get("member_category") or ""
    fee_key=event_fee_key(category,plan_key)
    currency="USD" if category=="international" else "INR"
    tier=event_current_fee_tier(event)
    fees=(tier or {}).get("fees") or {}
    if category.startswith("custom_") and fee_key not in fees:
        raise HTTPException(400,"Registration fee has not been configured for this category")
    registration_fee=event_fee_value(fees.get(fee_key,fees.get(category,event.get("registration_fee",0) if not tier else 0)))
    accom=event.get("accommodation") or {}
    choice=data.get("accommodation_choice") or "none"
    if not accom.get("enabled"):
        choice="none"
    if choice not in ("none","self","default","premium_hotel"):
        raise HTTPException(400,"Invalid accommodation selection")
    accommodation_fee=hotel_tax_percent=hotel_base_amount=hotel_tax_amount=0
    if choice=="default":
        free=accom.get("free_categories") or []
        if fee_key not in free and category not in free:
            prices=(tier or {}).get("accommodation_fees") or {}
            accommodation_fee=event_fee_value(prices.get(fee_key,prices.get(category,0)))
    elif choice=="premium_hotel":
        hotel=next((h for h in event.get("premium_hotels",[]) if h.get("name")==data.get("hotel_name")),None)
        room=next((r for r in (hotel or {}).get("room_types",[]) if r.get("type")==data.get("hotel_room_type")),None)
        if not room:
            raise HTTPException(400,"Selected hotel or room is unavailable")
        hotel_base_amount=event_fee_value(room.get("price_usd" if currency=="USD" else "price",0))
        hotel_tax_percent=event_fee_value(hotel.get("tax_percent",0))
        import math
        hotel_tax_amount=math.floor(hotel_base_amount*hotel_tax_percent/100+0.5)
        accommodation_fee=hotel_base_amount+hotel_tax_amount
    persons=data.get("additional_persons") or []
    if not isinstance(persons,list) or len(persons)>50 or any(not isinstance(p,dict) for p in persons):
        raise HTTPException(400,"Invalid additional persons")
    persons=[p for p in persons if str(p.get("name") or "").strip()] if choice in ("default","premium_hotel") else []
    person_fee=len(persons)*event_fee_value(event.get("additional_person_fee_usd" if currency=="USD" else "additional_person_fee",0))
    addons=data.get("selected_addons") or []
    if not isinstance(addons,list) or any(not isinstance(a,str) for a in addons):
        raise HTTPException(400,"Invalid add-ons")
    addons=list(dict.fromkeys(addons))
    addon_catalogue={a.get("name"):a for a in event.get("registration_addons",[])}
    if any(a not in addon_catalogue for a in addons):
        raise HTTPException(400,"Selected add-on is unavailable")
    addon_fee=sum(event_fee_value(addon_catalogue[a].get("fee_usd" if currency=="USD" else "fee_inr",0)) for a in addons)
    membership_fee=0
    wants_membership=bool(data.get("wants_membership")) and category!="member"
    if wants_membership:
        if not event.get("allow_membership_registration"):
            raise HTTPException(400,"Membership add-on is not available")
        plans=await public_get_membership_plans()
        plan=next((p for p in plans if p.get("key")==data.get("membership_type")),None)
        if not plan:
            raise HTTPException(400,"Selected membership plan is unavailable")
        membership_fee=event_fee_value(plan.get("fee_usd" if currency=="USD" else "fee_inr",0))
        if membership_fee<=0:
            raise HTTPException(400,"Membership fee is unavailable in this currency")
    total=round(registration_fee+accommodation_fee+person_fee+addon_fee+membership_fee,2)
    data.update({"currency":currency,"registration_fee":registration_fee,"accommodation_choice":choice,"accommodation_fee":accommodation_fee,"hotel_tax_percent":hotel_tax_percent,"hotel_base_amount":hotel_base_amount,"hotel_tax_amount":hotel_tax_amount,"additional_persons":persons,"additional_persons_fee":person_fee,"selected_addons":addons,"addon_fee":addon_fee,"wants_membership":wants_membership,"membership_type":data.get("membership_type","") if wants_membership else "","membership_fee":membership_fee,"total_amount":total,"fee_tier_name":(tier or {}).get("name","")})
    data["registration_category_label"]=(event.get("registration_master") or {}).get("categories",{}).get(category,{}).get("label") or category.replace("_"," ").title()
    return data

async def validate_event_config_write(data, event_id=None):
    validate_registration_master(data.get("registration_master"))
    validate_conference_config(data)
    c = data.get("conference_config") or {}
    slug = c.get("slug")
    if slug:
        await ensure_event_slug_index()
    if slug and await db.events.find_one({"id": {"$ne": event_id}, "$or": [{"id": slug}, {"conference_config.slug": slug}]}):
        raise HTTPException(409, "Event slug already exists")
    if data.get("date") and data.get("end_date") and data["date"] > data["end_date"]:
        raise HTTPException(400, "Event end date must not precede start date")

@api_router.get("/public/events")
async def get_public_events():
    return [public_event_payload(e) for e in await db.events.find({"is_visible": {"$ne": False}, "status": {"$nin": ["draft", "archived"]}}, {"_id": 0}).sort("date", -1).to_list(100)]


@api_router.get("/public/events/{event_id}")
async def get_public_event(event_id: str):
    event = await db.events.find_one(event_public_query(event_id), {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return public_event_payload(event)


# Render event metadata in the original SPA HTML for crawlers and all visitors.
# This route is opt-in via the IDSEA-only Nginx location; other pages are unchanged.
@api_router.get("/public/event-page/{event_id}")
async def public_event_html(event_id: str):
    import json
    from urllib.parse import urlsplit, urljoin, quote
    from fastapi.responses import HTMLResponse
    event = await db.events.find_one(event_public_query(event_id), {"_id": 0})
    if not event:
        return HTMLResponse('<!doctype html><html><head><meta name="robots" content="noindex"><title>Event not found | IDSEA</title></head><body><h1>Event not found</h1><a href="/events">All events</a></body></html>', status_code=404, headers={"Cache-Control":"no-store"})
    config = event.get("conference_config") or {}
    base = "https://idsea.in"
    canonical = base + "/events/" + quote(str(config.get("slug") or event["id"]), safe="")
    def plain(value):
        return re.sub(r"\s+", " ", html_module.unescape(re.sub(r"<[^>]*>", " ", str(value or "")))).strip()
    def asset(value):
        url = urljoin(base+"/", str(value or ""))
        parsed = urlsplit(url)
        return url if value and parsed.scheme in ("http","https") and parsed.netloc and not parsed.username and not parsed.password else ""
    def esc(value):
        return html_module.escape(str(value or ""), quote=True)
    title = plain(config.get("seo_title") or (event["title"]+" | IDSEA"))
    description = plain(config.get("seo_description") or event.get("description") or event["title"])[:300]
    image = asset(config.get("og_image") or event.get("image_url"))
    og_title = plain(config.get("og_title") or title)
    og_description = plain(config.get("og_description") or description)
    schema = {"@context":"https://schema.org","@type":"Event","name":plain(event["title"]),"url":canonical,"description":description}
    for key, field in (("startDate","date"),("endDate","end_date")):
        if event.get(field):
            schema[key] = str(event[field])
    modes = {"physical":"OfflineEventAttendanceMode","virtual":"OnlineEventAttendanceMode","hybrid":"MixedEventAttendanceMode"}
    if config.get("mode") in modes:
        schema["eventAttendanceMode"]="https://schema.org/"+modes[config["mode"]]
    statuses={"cancelled":"EventCancelled","postponed":"EventPostponed","upcoming":"EventScheduled"}
    if event.get("status") in statuses:
        schema["eventStatus"]="https://schema.org/"+statuses[event["status"]]
    if event.get("venue") and config.get("mode") != "virtual":
        schema["location"]={"@type":"Place","name":plain(event["venue"])}
    if image:
        schema["image"]=[image]
    schema["organizer"]={"@type":"Organization","name":plain(config.get("organizer") or "IDSEA")}
    # Prevent JSON-LD from closing its script element, even for malicious stored text.
    structured=json.dumps(schema,ensure_ascii=True).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    tags=[f"<title>{esc(title)}</title>"]
    for name,value in (("description",description),("keywords",config.get("seo_keywords")),("robots","index, follow"),("twitter:card","summary_large_image" if image else "summary"),("twitter:title",og_title),("twitter:description",og_description),("twitter:image",image)):
        if value:
            tags.append(f'<meta name="{name}" content="{esc(value)}">')
    for name,value in (("og:type","website"),("og:title",og_title),("og:description",og_description),("og:url",canonical),("og:site_name","IDSEA"),("og:image",image)):
        if value:
            tags.append(f'<meta property="{name}" content="{esc(value)}">')
    tags.append(f'<link rel="canonical" href="{esc(canonical)}">')
    tags.append('<script type="application/ld+json">'+structured+'</script>')
    try:
        document = (ROOT_DIR.parent/"frontend"/"build"/"index.html").read_text(encoding="utf-8")
    except OSError:
        raise HTTPException(503,"Frontend build unavailable")
    # Remove only conflicting metadata from the static shell; retain assets and favicon.
    document = re.sub(r"<title\b[^>]*>.*?</title>", "", document, flags=re.I|re.S)
    document = re.sub(r'<meta\b[^>]*(?:name|property)\s*=\s*["\'](?:description|keywords|robots|og:[^"\']+|twitter:[^"\']+)["\'][^>]*>', "", document, flags=re.I)
    document = re.sub(r'<link\b[^>]*rel\s*=\s*["\']canonical["\'][^>]*>', "", document, flags=re.I)
    document = re.sub(r"</head>", lambda _: "".join(tags)+"</head>", document, count=1, flags=re.I)
    return HTMLResponse(document,headers={"Cache-Control":"no-cache","X-Content-Type-Options":"nosniff","X-Frame-Options":"SAMEORIGIN"})

@api_router.get("/public/events/{event_id}/details")
async def get_public_event_details(event_id: str):
    event = await db.events.find_one(event_public_query(event_id), {"_id": 0})
    if not event:
        raise HTTPException(404, "Event not found")
    doc = await db.event_details.find_one({"event_id": event["id"]}, {"_id": 0})
    return doc or {"event_id": event["id"]}


@api_router.get("/admin/events/{event_id}/details")
async def get_admin_event_details(event_id: str, admin=Depends(get_current_admin)):
    check_permission(admin, "events")
    doc = await db.event_details.find_one({"event_id": event_id}, {"_id": 0})
    return doc or {"event_id": event_id}


@api_router.put("/admin/events/{event_id}/details")
async def update_admin_event_details(event_id: str, data: dict, admin=Depends(get_current_admin)):
    check_permission(admin, "events")
    data["event_id"] = event_id
    data["updated_at"] = now_iso()
    await db.event_details.update_one(
        {"event_id": event_id},
        {"$set": data},
        upsert=True
    )
    return {"message": "Event details updated"}


@api_router.get("/public/news")
async def get_public_news(category: Optional[str] = None):
    query: dict = {"status": "published"}
    if category and category != "all":
        query["category"] = category
    return await db.news.find(query, {"_id": 0}).sort("published_date", -1).to_list(50)


@api_router.get("/public/news/{news_id}")
async def get_public_news_single(news_id: str):
    item = await db.news.find_one({"id": news_id, "status": "published"}, {"_id": 0})
    if not item:
        raise HTTPException(status_code=404, detail="Not found")
    return item


@api_router.get("/public/gallery")
async def get_public_gallery():
    albums = await db.gallery_albums.find({}, {"_id": 0}).to_list(50)
    for album in albums:
        photos = await db.gallery_photos.find({"album_id": album["id"]}, {"_id": 0}).to_list(50)
        album["photos"] = photos
        album["photo_count"] = len(photos)
    return albums


@api_router.get("/public/publications")
async def get_public_publications(category: Optional[str] = None):
    query: dict = {}
    if category and category != "all":
        query["category"] = category
    return await db.publications.find(query, {"_id": 0}).to_list(100)


@api_router.get("/public/executive")
async def get_public_executive():
    members = await db.executive_committee.find({"category": "council"}, {"_id": 0}).sort("order", 1).to_list(100)
    # Enrich: if member has prefix, prepend to display_name
    for m in members:
        prefix = m.get("prefix", "")
        if prefix:
            m["display_name"] = f"{prefix} {m.get('name', '')}".strip()
        else:
            m["display_name"] = m.get("name", "")
    return members


@api_router.get("/public/founders")
async def get_public_founders():
    founders = await db.executive_committee.find({"category": "founder"}, {"_id": 0}).sort("order", 1).to_list(50)
    for f in founders:
        prefix = f.get("prefix", "")
        if prefix:
            f["display_name"] = f"{prefix} {f.get('name', '')}".strip()
        else:
            f["display_name"] = f.get("name", "")
    return founders


@api_router.get("/public/advisory-board")
async def get_public_advisory_board():
    members = await db.executive_committee.find({"category": "advisory"}, {"_id": 0}).sort("order", 1).to_list(100)
    for m in members:
        prefix = m.get("prefix", "")
        m["display_name"] = f"{prefix} {m.get('name', '')}".strip() if prefix else m.get("name", "")
    return members


# Persistent public page-view counter. The opening balance is supplied by IDSEA.
# Initialization only inserts a missing record; no startup or deployment resets it.
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

async def website_counter_record():
    try:
        await db.website_counters.update_one(
            {"_id": "public_views"},
            {"$setOnInsert": {"views": 10345, "opening_balance": 10345, "created_at": now_iso()}},
            upsert=True
        )
    except DuplicateKeyError:
        pass  # Another worker initialized the same singleton.

@api_router.get("/public/website-views")
async def public_website_views():
    await website_counter_record()
    record = await db.website_counters.find_one({"_id": "public_views"})
    return {"views": record["views"]}

@api_router.post("/public/website-views")
async def increment_website_views():
    await website_counter_record()
    record = await db.website_counters.find_one_and_update(
        {"_id": "public_views"}, {"$inc": {"views": 1}},
        return_document=ReturnDocument.AFTER
    )
    return {"views": record["views"]}


@api_router.get("/public/cms")
async def get_public_cms():
    settings = await db.cms_settings.find_one({}, {"_id": 0})
    return settings or {}


@api_router.get("/public/page-content/{page}")
async def get_public_page_content(page: str):
    doc = await db.page_contents.find_one({"page": page}, {"_id": 0})
    return doc.get("content", {}) if doc else {}


@api_router.post("/public/contact")
async def submit_contact_form(data: dict, background_tasks: BackgroundTasks):
    name = data.get("name", "").strip()
    email = data.get("email", "").strip()
    subject = data.get("subject", "").strip()
    message = data.get("message", "").strip()
    if not name or not email or not subject or not message:
        raise HTTPException(status_code=400, detail="All fields are required")

    # Store in DB
    contact_entry = {
        "id": str(uuid.uuid4()),
        "name": name, "email": email, "subject": subject, "message": message,
        "status": "new", "created_at": now_iso()
    }
    await db.contact_messages.insert_one(contact_entry)

    # Send email to IDSEA admin with CC to sender
    to_email = "idsea2026@gmail.com"
    smtp_settings = await db.smtp_settings.find_one({}, {"_id": 0})
    email_body = f"""<div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto;">
  <div style="background: #0c3c60; padding: 24px; text-align: center;">
    <h1 style="color: white; margin: 0; font-size: 20px;">New Contact Message</h1>
  </div>
  <div style="padding: 28px; background: white;">
    <table style="width: 100%; font-size: 14px; color: #374151; border-collapse: collapse;">
      <tr><td style="padding: 10px 0; color: #6b7280; width: 100px; vertical-align: top; font-weight: 600;">Name</td><td style="padding: 10px 0;">{name}</td></tr>
      <tr><td style="padding: 10px 0; color: #6b7280; vertical-align: top; font-weight: 600;">Email</td><td style="padding: 10px 0;"><a href="mailto:{email}">{email}</a></td></tr>
      <tr><td style="padding: 10px 0; color: #6b7280; vertical-align: top; font-weight: 600;">Subject</td><td style="padding: 10px 0; font-weight: 600;">{subject}</td></tr>
      <tr><td style="padding: 10px 0; color: #6b7280; vertical-align: top; font-weight: 600;">Message</td><td style="padding: 10px 0; line-height: 1.7;">{message}</td></tr>
    </table>
    <div style="margin-top: 20px; padding: 14px; background: #f0f9ff; border-radius: 8px; font-size: 12px; color: #6b7280;">
      Received on {datetime.now().strftime('%d %B %Y at %I:%M %p')}
    </div>
  </div>
  <div style="padding: 16px; background: #f8fafc; text-align: center; font-size: 11px; color: #9ca3af;">
    IDSEA Contact Form | www.idsea.in
  </div>
</div>"""

    async def _send_contact_email():
        try:
            host = smtp_settings.get("smtp_host", SMTP_HOST) if smtp_settings else SMTP_HOST
            port = int(smtp_settings.get("smtp_port", SMTP_PORT_VAL) if smtp_settings else SMTP_PORT_VAL)
            user = smtp_settings.get("smtp_user", SMTP_USER) if smtp_settings else SMTP_USER
            passwd = smtp_settings.get("smtp_pass", SMTP_PASS) if smtp_settings else SMTP_PASS
            from_email = smtp_settings.get("from_email", FROM_EMAIL) if smtp_settings else FROM_EMAIL
            if not host or not user:
                logging.warning("SMTP not configured, contact email skipped")
                return
            msg = MIMEMultipart('mixed')
            msg['Subject'] = f"[IDSEA Contact] {subject}"
            msg['From'] = f"IDSEA Website <{from_email}>"
            msg['To'] = to_email
            msg['Cc'] = email
            msg['Reply-To'] = email
            msg.attach(MIMEText(email_body, 'html'))
            with smtplib.SMTP(host, port) as server:
                server.starttls()
                server.login(user, passwd)
                server.sendmail(from_email, [to_email, email], msg.as_string())
            await db.contact_messages.update_one({"id": contact_entry["id"]}, {"$set": {"status": "emailed"}})
            logging.info(f"Contact form email sent to {to_email}, CC: {email}")
        except Exception as e:
            logging.error(f"Contact form email error: {e}")
            await db.contact_messages.update_one({"id": contact_entry["id"]}, {"$set": {"status": "email_failed", "error": str(e)[:200]}})

    background_tasks.add_task(_send_contact_email)
    return {"message": "Your message has been sent. We'll get back to you soon."}




@api_router.get("/public/robots.txt")
async def get_robots_txt():
    from fastapi.responses import PlainTextResponse
    base_url = "https://idsea.org"
    robots = f"""User-agent: *
Allow: /
Sitemap: {base_url}/api/public/sitemap.xml
"""
    return PlainTextResponse(content=robots, media_type="text/plain")


@api_router.get("/public/sitemap.xml")
async def get_sitemap_xml():
    from fastapi.responses import Response
    base_url = "https://idsea.in"
    pages = [
        {"loc": "/", "priority": "1.0", "changefreq": "weekly"},
        {"loc": "/about", "priority": "0.9", "changefreq": "monthly"},
        {"loc": "/ec-members", "priority": "0.8", "changefreq": "monthly"},
        {"loc": "/members", "priority": "0.8", "changefreq": "weekly"},
        {"loc": "/events", "priority": "0.9", "changefreq": "weekly"},
        {"loc": "/publications", "priority": "0.7", "changefreq": "monthly"},
        {"loc": "/gallery", "priority": "0.6", "changefreq": "monthly"},
        {"loc": "/contact", "priority": "0.7", "changefreq": "yearly"},
        {"loc": "/apply", "priority": "0.8", "changefreq": "monthly"},
    ]
    from urllib.parse import quote
    async for event in db.events.find({"is_visible": {"$ne": False}, "status": {"$nin": ["draft", "archived"]}}, {"id": 1, "conference_config.slug": 1}):
        key = (event.get("conference_config") or {}).get("slug") or event.get("id")
        if key:
            pages.append({"loc": "/events/" + quote(str(key), safe=""), "priority": "0.8", "changefreq": "weekly"})
    urls = ""
    for p in pages:
        urls += f"""  <url>
    <loc>{base_url}{p['loc']}</loc>
    <changefreq>{p['changefreq']}</changefreq>
    <priority>{p['priority']}</priority>
  </url>\n"""
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{urls}</urlset>"""
    return Response(content=xml, media_type="application/xml")


# =================== ADMIN MEMBER ROUTES ===================

@api_router.get("/admin/members")
async def admin_get_members(
    status: Optional[str] = None,
    membership_type: Optional[str] = None,
    search: Optional[str] = None,
    admin=Depends(get_current_admin)
):
    check_permission(admin,"members")
    query: dict = {}
    if status and status != "all":
        query["status"] = status
    if membership_type and membership_type != "all":
        query["membership_type"] = await membership_filter_value(membership_type)
    member_search(query, search)
    members=await db.members.find(query, {"_id": 0}).to_list(None)
    plans=await membership_catalogue_all()
    for member in members:
        plan=resolve_membership_plan(member.get("membership_type"),plans)
        if plan: member["membership_plan_label"]=plan.get("label") or plan["key"]
    return members


@api_router.get("/admin/members/search")
async def admin_search_members(q: str = "", admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    if len(q) < 2:
        return []
    query = {"name": {"$regex": q, "$options": "i"}, "status": "approved"}
    members = await db.members.find(query, {"_id": 0, "id": 1, "name": 1, "qualification": 1, "organization": 1, "email": 1, "phone": 1, "photo_url": 1}).limit(15).to_list(15)
    return members


@api_router.get("/admin/members/{member_id}")
async def admin_get_member(member_id: str, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    member = await db.members.find_one({"id": member_id}, {"_id": 0})
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    return member


async def membership_validity_fields(mtype: str, start=None):
    plan = resolve_membership_plan(mtype, await membership_catalogue_all())
    months = int((plan or {}).get("validity_months") or 0)
    if not plan and membership_student_format(mtype):
        raise HTTPException(409, "Configure the student plan validity before approval")
    if months <= 0:
        return {"validity_start": "", "validity_end": ""}
    from dateutil.relativedelta import relativedelta
    start = start or datetime.now(timezone.utc)
    return {"validity_start": start.isoformat(), "validity_end": (start + relativedelta(months=months)).isoformat()}


@api_router.post("/admin/members")
async def admin_create_member(data: MemberCreate, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    data.email=data.email.strip().lower()
    existing = await db.members.find_one({"email":re.compile("^"+re.escape(data.email)+"$",re.I)})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    plan = await enabled_plan(data.membership_type)
    data.membership_type = plan["key"]
    if membership_student_format(plan["key"], plan) or international_plan(plan):
        member = Member(**data.model_dump(), status="pending", application_form_profile=membership_form_profile(plan))
        member.join_date = now_iso()[:10]
        await db.members.insert_one({**member.model_dump(),"completion_required":True})
        return {"id": member.id, "status": "pending", "message": "Pending document review. Use Send completion link."}
    member = Member(**data.model_dump(), status="approved", application_form_profile=membership_form_profile(plan))
    validity = await membership_validity_fields(data.membership_type)
    member.validity_start = validity["validity_start"]
    member.validity_end = validity["validity_end"]
    member.join_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    member.membership_id = await generate_membership_id(data.membership_type)
    if data.permanent_address and data.permanent_address.get("state"):
        member.state = data.permanent_address["state"]
    await db.members.insert_one(member.model_dump())
    return member.model_dump()


@api_router.put("/admin/members/{member_id}")
async def admin_update_member(member_id: str, data: MemberUpdate, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    update_data = {k: v for k, v in data.model_dump().items() if v is not None}
    existing = await db.members.find_one({"id": member_id})
    if not existing:
        raise HTTPException(404, "Member not found")
    if update_data.get("email") and update_data["email"]!=existing.get("email"):
        email=update_data["email"].strip().lower()
        if await db.members.find_one({"id":{"$ne":member_id},"email":re.compile("^"+re.escape(email)+"$",re.I)}):
            raise HTTPException(409,"Email already registered")
        update_data["email"]=email
    for protected in ("status", "membership_id", "college_id_url", "college_id_verified", "validity_start", "validity_end"):
        update_data.pop(protected, None)
    if update_data.get("membership_type") and update_data["membership_type"] != existing.get("membership_type"):
        raise HTTPException(409, "Use Change Type to update the membership and ID together")
    await record_member_action(admin, "edit", member_id)
    update_data["updated_at"] = now_iso()
    await db.members.update_one({"id": member_id}, {"$set": update_data})
    return {"message": "Member updated"}


@api_router.delete("/admin/members/{member_id}")
async def admin_delete_member(member_id: str, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    deleted = await db.members.delete_one({"id": member_id})
    if deleted.deleted_count:
        await db.membership_identity_docs.delete_many({"member_id": member_id})
    return {"message": "Member deleted"}


@api_router.put("/admin/members/{member_id}/approve")
async def approve_member(member_id: str, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    member = await db.members.find_one({"id": member_id}, {"_id": 0})
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")

    # Block approval for student members whose college ID is not verified
    mtype = member.get("membership_type", "academic")
    if member.get("source_registration_id") and member.get("payment_status") not in ("paid","complimentary"):
        raise HTTPException(409,"Confirm the combined event payment first")
    if member.get("completion_required") or member.get("replacement_pending"):
        raise HTTPException(409, "Awaiting application details or replacement document")
    plan = resolve_membership_plan(mtype, await membership_catalogue_all())
    if international_plan(plan or {"key": mtype}) and not member.get("identity_proof_url"):
        raise HTTPException(409, "International identity proof is required")
    if await is_student_membership(mtype):
        if not all(member.get(k) for k in ("college_id_url","college_id_verified","year_of_study","graduation_year","enrollment_number")):
            raise HTTPException(status_code=400, detail="Cannot approve: Student's college ID must be verified first")

    # Generate membership ID — reuse existing if member already has one (prevents gaps on re-approval)
    existing_mid = member.get("membership_id", "")
    if existing_mid and member.get("status") == "approved":
        membership_id = existing_mid
    else:
        membership_id = existing_mid if existing_mid else await generate_membership_id(mtype)

    # Derive state from permanent address if not set
    state = member.get("state", "") or member.get("permanent_address", {}).get("state", "")

    # Calculate validity using the selected plan, preserving dates on re-approval.
    update_fields = {"status": "approved", "membership_id": membership_id, "state": state, "approved_at": now_iso(), "updated_at": now_iso()}
    if member.get("membership_id") and member.get("validity_end"):
        update_fields.update({"validity_start": member.get("validity_start", ""), "validity_end": member["validity_end"]})
    else:
        update_fields.update(await membership_validity_fields(mtype))

    result = await db.members.update_one({"id": member_id, "status": member["status"],
        "membership_type": mtype, "college_id_url": member.get("college_id_url"),
        "college_id_verified": member.get("college_id_verified"), "replacement_pending": {"$ne": True}}, {"$set": update_fields})
    if not result.matched_count:
        raise HTTPException(409, "Member changed. Refresh and retry")
    await record_member_action(admin, "approve", member_id)

    # Generate membership certificate using Certificate Designer template (if linked)
    cert_pdf = None
    cert_id = ""
    cert_filename = f"IDSEA_Membership_Certificate_{membership_id.replace('/', '_')}.pdf"
    cert_template = await member_template(mtype)
    if cert_template:
        # Use membership ID as certificate ID
        cert_id = membership_id if membership_id else _gen_cert_id("MEM")
        site_url = await _get_site_url()
        cert_data = {
            "name": f"{member.get('prefix', '')} {member.get('name', '')}".strip(),
            "membership_id": membership_id,
            "date": datetime.now().strftime("%d.%m.%Y"), "year": str(datetime.now().year),
            "email": member.get("email", ""), "phone": member.get("phone", ""),
            "qualification": member.get("qualification", ""), "specialization": member.get("specialization", ""),
            "organization": member.get("organization", ""), "membership_type": await _configured_membership_label(mtype),
            "state": state, "country": member.get("country", "India"),
            "certificate_id": cert_id, "_site_url": site_url,
            "photo_url": member.get("photo_url", ""),
        }
        # Add validity dates for student certificates
        if update_fields.get("validity_start"):
            try: cert_data["validity_start"] = datetime.fromisoformat(update_fields["validity_start"].replace("Z","+00:00")).strftime("%d/%m/%Y")
            except: pass
        if update_fields.get("validity_end"):
            try: cert_data["validity_end"] = datetime.fromisoformat(update_fields["validity_end"].replace("Z","+00:00")).strftime("%d/%m/%Y")
            except: pass
        try:
            cert_pdf = generate_template_pdf(cert_template, cert_data, cert_id=cert_id)
            # Remove old record if exists (re-generation)
            await db.certificate_records.delete_many({"cert_id": cert_id})
            # Store certificate record (metadata only, no PDF) - strip internal fields
            store_data = {k: v for k, v in cert_data.items() if not k.startswith("_")}
            await db.certificate_records.insert_one({
                "cert_id": cert_id, "type": "membership", "template_id": cert_template.get("id", ""),
                "member_id": member_id, "recipient_name": cert_data["name"],
                "membership_id": membership_id, "membership_type": await _configured_membership_label(mtype),
                "issued_date": now_iso(), "data": store_data,
            })
            logging.info(f"Certificate {cert_id} generated for member {member_id} using designer template")
        except Exception as e:
            logging.error(f"Certificate Designer template generation failed: {e}")
            cert_pdf = None
    # Fallback to basic certificate if no template linked or generation failed
    if not cert_pdf:
        cert_pdf = generate_certificate_pdf_bytes(
            member_name=_full_name(member),
            membership_id=membership_id,
            cert_type="membership",
        )

    # Send welcome email with membership certificate attached
    if member.get("email"):
        variables = {
            "member_name": _full_name(member),
            "email": member.get("email", ""),
            "membership_id": membership_id,
            "membership_type": await _configured_membership_label(member.get("membership_type", "")),
            "qualification": member.get("qualification", ""),
            "organization": member.get("organization", ""),
            "state": member.get("state", ""),
            "join_date": datetime.now().strftime("%d %B %Y"),
        }
        attachments = [{"filename": cert_filename, "data": cert_pdf}]
        background_tasks.add_task(send_templated_email, "membership_approved", [member["email"]], variables, attachments)

    # Send WhatsApp notification with certificate attached
    if member.get("phone"):
        wa_variables = {"name": _full_name(member), "membership_id": membership_id, "membership_type": await _configured_membership_label(mtype)}
        # Build WhatsApp message from template
        db_wa_template = await db.whatsapp_templates.find_one({"key": "membership_approved"}, {"_id": 0})
        wa_msg_text = ""
        if db_wa_template and db_wa_template.get("enabled", True):
            wa_msg_text = db_wa_template.get("message", "")
        else:
            wa_msg_text = "Congratulations {name}!\n\nYour IDSEA membership has been approved.\n\nMembership ID: {membership_id}\nType: {membership_type}\n\nWelcome to the IDSEA family!\n\nRegards,\nIDSEA Team"
        try:
            wa_msg_text = wa_msg_text.format(**wa_variables)
        except KeyError:
            for k, v in wa_variables.items():
                wa_msg_text = wa_msg_text.replace("{" + k + "}", str(v))
        # Send WhatsApp text message first, then certificate PDF separately
        async def _send_wa_approval():
            try:
                if wa_msg_text:
                    await send_whatsapp_message(member["phone"], wa_msg_text)
                    await asyncio.sleep(2)
                await send_whatsapp_document_bytes(member["phone"], cert_pdf, cert_filename, f"Membership Certificate - {_full_name(member)}")
            except Exception as e:
                logging.error(f"WhatsApp approval send error: {e}")
        background_tasks.add_task(_send_wa_approval)

    return {"message": "Member approved", "membership_id": membership_id}


@api_router.put("/admin/members/{member_id}/reject")
async def reject_member(member_id: str, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    member = await db.members.find_one({"id": member_id}, {"_id": 0})
    await db.members.update_one(
        {"id": member_id},
        {"$set": {"status": "rejected", "updated_at": now_iso()}}
    )
    # Send WhatsApp notification
    if member and member.get("phone"):
        background_tasks.add_task(
            send_whatsapp_notification, member["phone"], "membership_denied",
            {"name": _full_name(member)}
        )
    return {"message": "Member rejected"}


@api_router.put("/admin/members/{member_id}/hold")
async def hold_member(member_id: str, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    await db.members.update_one(
        {"id": member_id},
        {"$set": {"status": "hold", "updated_at": now_iso()}}
    )
    return {"message": "Member put on hold"}


@api_router.put("/admin/members/{member_id}/change-type")
async def change_member_type(member_id: str, data: dict, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    """Change membership type and regenerate membership ID if already approved"""
    member = await db.members.find_one({"id": member_id}, {"_id": 0})
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    new_type = data.get("membership_type")
    if new_type == member.get("membership_type"):
        return {"message": "Membership type unchanged", "membership_id": member.get("membership_id", "")}
    plan = await enabled_plan(new_type)
    new_type = plan["key"]
    if member.get("status") in ("approved","expired"):
        if membership_student_format(new_type,plan) and not (member.get("college_id_url") and member.get("college_id_verified")):
            raise HTTPException(409, "Verify the student ID before changing type")
        if international_plan(plan) and not member.get("identity_proof_url"):
            raise HTTPException(409, "Identity proof required")
    update = {"membership_type": new_type, "application_form_profile": membership_form_profile(plan), "updated_at": now_iso()}
    await record_member_action(admin, "change-type", member_id)
    # Regenerate ID if already approved
    if member.get("status") in ("approved","expired"):
        update["membership_id"] = await generate_membership_id(new_type)
        update.update(await membership_validity_fields(new_type))
    await db.members.update_one({"id": member_id}, {"$set": update})
    return {"message": "Membership type changed", "membership_id": update.get("membership_id", member.get("membership_id", ""))}


@api_router.post("/admin/members/{member_id}/send-email")
async def send_member_email(member_id: str, data: dict, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    member = await db.members.find_one({"id": member_id}, {"_id": 0})
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    subject = data.get("subject", "")
    body = data.get("body", "")
    cc = data.get("cc", "")
    send_email = data.get("send_email", True)
    send_whatsapp = data.get("send_whatsapp", False)
    attachment_files = data.get("attachments", [])  # list of {filename, data_url}
    if not subject or not body:
        raise HTTPException(status_code=400, detail="Subject and body required")

    # Wrap body in styled HTML template with branded sign-off
    member_name = _full_name(member)
    html_body = f"""<div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto;">
  <div style="background: #0c3c60; padding: 24px; text-align: center;">
    <h1 style="color: white; margin: 0; font-size: 20px;">IDSEA</h1>
    <p style="color: rgba(255,255,255,0.7); margin: 4px 0 0; font-size: 12px;">Indian Dairy Scientists and Entrepreneurs Association</p>
  </div>
  <div style="padding: 28px; background: white;">
    {body}
    <div style="margin-top: 28px; padding-top: 20px; border-top: 1px solid #e5e7eb;">
      <p style="color: #374151; font-size: 14px; margin: 0;">Regards,</p>
      <p style="color: #0c3c60; font-size: 14px; font-weight: 700; margin: 4px 0 0;">IDSEA Team</p>
      <p style="color: #9ca3af; font-size: 12px; margin: 4px 0 0;">Indian Dairy Scientists and Entrepreneurs Association</p>
    </div>
  </div>
  <div style="padding: 16px; background: #f8fafc; text-align: center; font-size: 11px; color: #9ca3af;">
    <p style="margin: 0;">www.idsea.in</p>
    <p style="color: #c4b5fd; font-size: 10px; margin: 6px 0 0; font-style: italic;">Developed by ANIMitra Softwares</p>
  </div>
</div>"""

    # Parse attachments from base64 data URLs
    email_attachments = []
    for att in attachment_files:
        try:
            fname = att.get("filename", "attachment")
            data_url = att.get("data_url", "")
            if data_url and "," in data_url:
                b64_data = data_url.split(",", 1)[1]
                file_bytes = base64.b64decode(b64_data)
                email_attachments.append({"filename": fname, "data": file_bytes})
        except Exception as ae:
            logging.warning(f"Attachment parse error: {ae}")

    # Parse CC
    cc_list = [c.strip() for c in cc.split(",") if c.strip() and "@" in c.strip()] if cc else []

    results = {"email": None, "whatsapp": None}

    if send_email and member.get("email"):
        log_id = str(uuid.uuid4())
        await db.email_logs.insert_one({
            "id": log_id, "to": member["email"], "subject": subject,
            "status": "sending", "created_at": now_iso(), "sent_at": "", "template": "custom"
        })
        async def _send_email_and_update():
            smtp_settings = await db.smtp_settings.find_one({}, {"_id": 0})
            try:
                success = send_email_smtp([member["email"]], subject, html_body, smtp_settings, email_attachments or None, cc=cc_list or None)
                if success:
                    await db.email_logs.update_one({"id": log_id}, {"$set": {"status": "sent", "sent_at": now_iso()}})
                else:
                    await db.email_logs.update_one({"id": log_id}, {"$set": {"status": "failed", "error": "SMTP send failed"}})
            except Exception as e:
                await db.email_logs.update_one({"id": log_id}, {"$set": {"status": "failed", "error": str(e)[:200]}})
        background_tasks.add_task(_send_email_and_update)
        results["email"] = "sending"

    if send_whatsapp and member.get("phone"):
        # Strip HTML for WhatsApp plain text — decode HTML entities like &nbsp;
        plain_text = re.sub(r'<br\s*/?>', '\n', body)
        plain_text = re.sub(r'</p>', '\n', plain_text)
        plain_text = re.sub(r'<[^>]+>', '', plain_text)
        plain_text = html_module.unescape(plain_text)
        plain_text = re.sub(r'\n{3,}', '\n\n', plain_text).strip()
        async def _send_wa():
            try:
                if plain_text:
                    await send_whatsapp_message(member["phone"], plain_text)
                # Send attachments — images as images, others as documents
                for att in email_attachments:
                    await asyncio.sleep(1)
                    fname = att["filename"].lower()
                    if fname.endswith(('.jpg', '.jpeg', '.png', '.gif', '.webp')):
                        # Save temp image and send as WhatsApp image
                        import tempfile
                        with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(fname)[1]) as tmp:
                            tmp.write(att["data"])
                            tmp_path = tmp.name
                        try:
                            await send_whatsapp_image(member["phone"], tmp_path, att["filename"])
                        finally:
                            os.unlink(tmp_path)
                    else:
                        await send_whatsapp_document_bytes(member["phone"], att["data"], att["filename"], "")
            except Exception as e:
                logging.error(f"WhatsApp custom send error: {e}")
        background_tasks.add_task(_send_wa)
        results["whatsapp"] = "sending"

    channels = []
    if results["email"]: channels.append("Email")
    if results["whatsapp"]: channels.append("WhatsApp")
    return {"message": f"{' & '.join(channels)} sending to {member_name}", "results": results}


@api_router.post("/admin/members/{member_id}/send-whatsapp")
async def send_member_whatsapp(member_id: str, data: dict, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    """Send a custom WhatsApp message to a specific member"""
    member = await db.members.find_one({"id": member_id}, {"_id": 0})
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    if not member.get("phone"):
        raise HTTPException(status_code=400, detail="Member has no phone number")
    message = data.get("message", "")
    if not message:
        raise HTTPException(status_code=400, detail="Message is required")
    # Use custom_message template
    success = await send_whatsapp_notification(member["phone"], "custom_message", {
        "name": _full_name(member), "message": message
    })
    return {"status": "success" if success else "error", "message": "WhatsApp sent" if success else "Send failed"}


@api_router.post("/admin/members/regenerate-certificates")
async def regenerate_certificates(data: dict, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    """Regenerate certificates for approved members using latest template and optionally email them"""
    send_email_flag = data.get("send_email", True)
    membership_type_filter = data.get("membership_type", "all")
    
    query = {"status": "approved", "membership_id": {"$ne": ""}}
    if membership_type_filter and membership_type_filter != "all":
        query["membership_type"] = await membership_filter_value(membership_type_filter)
    if data.get("status","all") not in ("all","approved"):
        raise HTTPException(400,"Select approved members to regenerate certificates")
    member_search(query, data.get("search"))
    members = await db.members.find(query, {"_id":0}).to_list(None)
    if not members:
        raise HTTPException(400, "No approved members found")
    
    async def _regenerate_and_send():
        success_count = 0
        fail_count = 0
        for member in members:
            try:
                mtype = member.get("membership_type", "academic")
                membership_id = member.get("membership_id", "")
                if not membership_id:
                    continue
                state = member.get("state", "") or member.get("permanent_address", {}).get("state", "")
                
                # Find latest template for this membership type
                cert_template = await member_template(mtype)
                cert_pdf = None
                cert_id = membership_id
                cert_filename = f"IDSEA_Membership_Certificate_{membership_id.replace('/', '_')}.pdf"
                
                if cert_template:
                    site_url = await _get_site_url()
                    cert_data = {
                        "name": _full_name(member),
                        "membership_id": membership_id,
                        "date": datetime.now().strftime("%d.%m.%Y"), "year": str(datetime.now().year),
                        "email": member.get("email", ""), "phone": member.get("phone", ""),
                        "qualification": member.get("qualification", ""), "specialization": member.get("specialization", ""),
                        "organization": member.get("organization", ""), "membership_type": await _configured_membership_label(mtype),
                        "state": state, "country": member.get("country", "India"),
                        "certificate_id": cert_id, "_site_url": site_url,
                        "photo_url": member.get("photo_url", ""),
                    }
                    # Add validity dates for student certificates
                    if member.get("validity_start"):
                        try: cert_data["validity_start"] = datetime.fromisoformat(member["validity_start"].replace("Z","+00:00")).strftime("%d/%m/%Y")
                        except: pass
                    if member.get("validity_end"):
                        try: cert_data["validity_end"] = datetime.fromisoformat(member["validity_end"].replace("Z","+00:00")).strftime("%d/%m/%Y")
                        except: pass
                    try:
                        cert_pdf = generate_template_pdf(cert_template, cert_data, cert_id=cert_id)
                        # Update certificate record
                        await db.certificate_records.delete_many({"cert_id": cert_id})
                        store_data = {k: v for k, v in cert_data.items() if not k.startswith("_")}
                        await db.certificate_records.insert_one({
                            "cert_id": cert_id, "type": "membership", "template_id": cert_template.get("id", ""),
                            "member_id": member["id"], "recipient_name": cert_data["name"],
                            "membership_id": membership_id, "membership_type": await _configured_membership_label(mtype),
                            "issued_date": now_iso(), "data": store_data,
                        })
                    except Exception as e:
                        logging.error(f"Cert regen failed for {membership_id}: {e}")
                        cert_pdf = None
                
                if not cert_pdf:
                    cert_pdf = generate_certificate_pdf_bytes(member_name=_full_name(member), membership_id=membership_id, cert_type="membership")
                
                # Send email with certificate if requested
                if send_email_flag and member.get("email"):
                    variables = {
                        "member_name": _full_name(member),
                        "email": member.get("email", ""),
                        "membership_id": membership_id,
                        "membership_type": await _configured_membership_label(mtype),
                        "qualification": member.get("qualification", ""),
                        "organization": member.get("organization", ""),
                        "state": state,
                        "join_date": member.get("join_date", ""),
                    }
                    attachments = [{"filename": cert_filename, "data": cert_pdf}]
                    await send_templated_email("membership_approved", [member["email"]], variables, attachments)
                    await asyncio.sleep(1)  # Rate limit
                
                success_count += 1
            except Exception as e:
                logging.error(f"Cert regen error for member {member.get('id','?')}: {e}")
                fail_count += 1
        
        logging.info(f"Certificate regeneration complete: {success_count} success, {fail_count} failed")
        # Store result for polling
        await db.background_tasks.insert_one({
            "id": str(uuid.uuid4()), "type": "cert_regen", "status": "completed",
            "success_count": success_count, "fail_count": fail_count,
            "total": len(members), "completed_at": now_iso()
        })
    
    background_tasks.add_task(_regenerate_and_send)
    return {"message": f"Regenerating certificates for {len(members)} members", "total": len(members)}


@api_router.post("/admin/members/send-payment-reminder")
async def send_payment_reminders(data: dict, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    """Send payment reminder to members with pending payments"""
    target = data.get("target", "all")  # all, specific member_ids list
    member_ids = data.get("member_ids", [])
    if target not in ("specific","all") or (target == "specific" and (not isinstance(member_ids,list) or not member_ids)):
        raise HTTPException(400,"Select recipients or explicitly choose all")
    query = {"payment_status": {"$in":["pending","unpaid","failed"]}, "status": {"$in": ["pending", "approved"]}}
    if target == "specific":
        query["id"] = {"$in": member_ids}
    members = await db.members.find(query, {"_id": 0}).to_list(10000)
    sent_count = 0

    async def _send_reminders():
        nonlocal sent_count
        plans = {p["key"]: p for p in await db.membership_plans.find({}, {"_id": 0}).to_list(None)}
        for m in members:
            if m.get("source_registration_id"):
                continue
            mtype = m.get("membership_type", "academic")
            plan = resolve_membership_plan(mtype,list(plans.values())) or {}
            fee = plan.get("fee_inr", 0)
            if international_plan(plan):
                fee = " / ".join(f"{code} {plan[field]}" for code, field in (("USD", "fee_usd"), ("INR", "fee_inr")) if float(plan.get(field) or 0) > 0)
            if m.get("phone"):
                await send_whatsapp_notification(m["phone"], "payment_reminder", {
                    "name": _full_name(m), "membership_type": mtype,
                    "amount": str(fee), "membership_id": m.get("membership_id", ""),
                })
                sent_count += 1
                await asyncio.sleep(0.5)

    background_tasks.add_task(_send_reminders)
    return {"message": f"Payment reminders being sent to {len(members)} members"}


@api_router.post("/admin/members/send-renewal-reminder")
async def send_renewal_reminders(data: dict, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    """Remind only members with a current term nearing expiry."""
    member_ids = data.get("member_ids", [])
    query = {"status": "approved", "validity_end":{"$gte": now_iso(), "$lte": (datetime.now(timezone.utc)+timedelta(days=90)).isoformat()}}
    if member_ids:
        query["id"] = {"$in": member_ids}
    members = await db.members.find(query, {"_id": 0}).to_list(10000)

    async def _send_renewals():
        for m in members:
            if m.get("phone"):
                await send_whatsapp_notification(m["phone"], "membership_renewal", {
                    "name": _full_name(m),
                    "membership_type": m.get("membership_type", ""),
                    "membership_id": m.get("membership_id", ""),
                })
                await asyncio.sleep(0.5)

    background_tasks.add_task(_send_renewals)
    return {"message": f"Renewal reminders being sent to {len(members)} members"}


# =================== ADMIN EVENT ROUTES ===================

async def require_event_access(admin, event_id, permission="view"):
    check_permission(admin, "events")
    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not event:
        raise HTTPException(404, "Event not found")
    if admin.get("role") == "conference_staff":
        config = event.get("conference_config") or {}
        if admin["id"] not in config.get("assigned_admin_ids", []):
            raise HTTPException(403, "Event is not assigned to you")
        allowed = config.get("staff_permissions", {}).get(admin["id"], ["view","preview","registrations","export"])
        if permission not in allowed:
            raise HTTPException(403,"This event permission is not assigned to you")
    return event

async def ensure_event_slug_index():
    # Partial unique index permits legacy events without a slug.
    try:
        await db.events.create_index("conference_config.slug", name="conference_slug_unique",
            unique=True, partialFilterExpression={"conference_config.slug": {"$type": "string", "$gt": ""}})
    except Exception:
        logging.exception("Conference slug index unavailable")
        raise HTTPException(503, "Cannot verify unique event URLs; contact administrator")

@api_router.get("/admin/events/{event_id}/dashboard")
async def conference_dashboard(event_id: str, admin=Depends(get_current_admin)):
    event = await require_event_access(admin, event_id)
    query = {"event_id": event_id}
    registrations = await db.event_registrations.count_documents(query)
    paid = await db.event_registrations.count_documents({**query, "payment_status": "paid"})
    complimentary=await db.event_registrations.count_documents({**query,"payment_status":"complimentary"})
    categories = await db.event_registrations.aggregate([{"$match": query},{"$group":{"_id":"$registration_category","count":{"$sum":1}}}]).to_list(None)
    currencies = await db.event_registrations.aggregate([{"$match":query},{"$lookup":{"from":"payments","localField":"id","foreignField":"event_registration_id","as":"payments"}},{"$unwind":"$payments"},{"$match":{"payments.status":"paid"}},{"$group":{"_id":"$payments.currency","amount":{"$sum":"$payments.amount"}}}]).to_list(None)
    member_plan_counts=await db.event_registrations.aggregate([{"$match":{**query,"is_member":True,"member_category":{"$exists":True,"$nin":["",None]}}},{"$group":{"_id":"$member_category","count":{"$sum":1}}}]).to_list(None)
    plans=await membership_catalogue_all()
    combined={}
    for row in member_plan_counts:
        plan=resolve_membership_plan(row["_id"],plans)
        key=(plan or {}).get("key") or row["_id"]
        if key not in combined:
            combined[key]={"_id":key,"label":(plan or {}).get("label") or key,"count":0}
        combined[key]["count"]+=row["count"]
    member_plan_counts=list(combined.values())
    trend = await db.event_registrations.aggregate([{"$match":{**query,"created_at":{"$type":"string"}}},{"$group":{"_id":{"$substrBytes":["$created_at",0,10]},"count":{"$sum":1}}},{"$sort":{"_id":-1}},{"$limit":90}]).to_list(90)
    permissions = (event.get("conference_config") or {}).get("staff_permissions",{}).get(admin["id"],["view","preview","registrations","export"]) if admin.get("role")=="conference_staff" else ["view","preview","registrations","export"]
    return {"member_plan_counts":member_plan_counts,"trend":list(reversed(trend)),"permissions":permissions,"event":public_event_payload(event),"registration_count":registrations,"paid_count":paid,
        "complimentary_count":complimentary,"not_paid_count":registrations-paid-complimentary,"categories":categories,"payment_totals":currencies,
        "accommodation_count":await db.event_registrations.count_documents({**query,"accommodation_choice":{"$exists":True,"$nin":["","none",None]}}),
        "sponsor_count":await db.sponsors.count_documents(query),
        "certificate_count":await db.certificate_records.count_documents(query),
        "history":event.get("lifecycle_history", [])[-50:]}

@api_router.get("/admin/events/{event_id}/preview")
async def conference_preview(event_id: str, admin=Depends(get_current_admin)):
    event = await require_event_access(admin,event_id,"preview")
    details = await db.event_details.find_one({"event_id":event_id},{"_id":0})
    return {"event":{**public_event_payload(event),"registration_enabled":False},"details":details or {}}

@api_router.get("/admin/events/{event_id}/staff")
async def conference_staff_list(event_id: str, admin=Depends(get_current_admin)):
    if admin.get("role") != "super_admin":
        raise HTTPException(403, "Super administrator required")
    event = await require_event_access(admin,event_id)
    staff = await db.admins.find({"role":"conference_staff"},{"_id":0,"id":1,"username":1,"email":1}).to_list(500)
    return {"staff":staff,"assigned":(event.get("conference_config") or {}).get("assigned_admin_ids",[]),"permissions":(event.get("conference_config") or {}).get("staff_permissions",{})}

@api_router.put("/admin/events/{event_id}/staff")
async def conference_assign_staff(event_id: str, data: dict, admin=Depends(get_current_admin)):
    if admin.get("role") != "super_admin":
        raise HTTPException(403, "Super administrator required")
    event = await require_event_access(admin,event_id)
    ids = data.get("ids",[])
    if not isinstance(ids,list) or len(ids)>100 or any(not isinstance(i,str) for i in ids):
        raise HTTPException(400,"Invalid staff list")
    ids = list(set(ids))
    if await db.admins.count_documents({"id":{"$in":ids},"role":"conference_staff"}) != len(ids):
        raise HTTPException(400,"Only conference staff accounts can be assigned")
    if event.get("conference_config") is None:
        await db.events.update_one({"id":event_id,"conference_config":None},{"$set":{"conference_config":{}}})
    permissions = data.get("permissions",{})
    if not isinstance(permissions,dict) or any(k not in ids or not isinstance(v,list) or any(p not in ("view","preview","registrations","export") for p in v) for k,v in permissions.items()):
        raise HTTPException(400,"Invalid staff permissions")
    permissions = {k:list(set(v+["view"])) for k,v in permissions.items()}
    await db.events.update_one({"id":event_id},{"$set":{"conference_config.assigned_admin_ids":ids,"conference_config.staff_permissions":permissions}})
    return {"message":"Staff assignments saved"}

@api_router.post("/admin/events/{event_id}/duplicate")
async def conference_duplicate(event_id: str, data: dict, admin=Depends(get_current_admin)):
    event = await require_event_access(admin,event_id)
    selected = data.get("sections",[])
    if not isinstance(selected,list) or any(not isinstance(x,str) for x in selected):
        raise HTTPException(400,"Invalid duplicate selection")
    selected=set(selected)
    payload={k:event[k] for k in ("title","venue") if k in event}
    payload.update({"title":event["title"]+" (Copy)","date":"","end_date":"","status":"draft","is_visible":False,"registration_enabled":False})
    groups={"basic":["description","venue_map_link","image_url","brochure_url"],"fees":["fee_tiers","registration_fee","allow_membership_registration"],"accommodation":["accommodation","premium_hotels","additional_person_fee","additional_person_fee_usd"],"addons":["registration_addons"]}
    for group,keys in groups.items():
        if group in selected:
            payload.update({k:event[k] for k in keys if k in event})
    if "fee_tiers" in payload:
        payload["fee_tiers"]=[{**tier,"deadline":""} for tier in payload["fee_tiers"]]
    c=event.get("conference_config") or {}
    config={}
    config_groups={"basic":["short_name","event_type","mode","level","theme","venues"],"branding":["event_logo","mobile_banner","accent_color","institutions","organizer","collaborators"],"modules":["modules"],"seo":["seo_title","seo_description","seo_keywords","og_title","og_description","og_image"]}
    for group,keys in config_groups.items():
        if group in selected:
            config.update({k:c[k] for k in keys if k in c})
    payload["conference_config"]=config
    new_event=Event(**payload).model_dump()
    await db.events.insert_one(dict(new_event))
    details=await db.event_details.find_one({"event_id":event_id},{"_id":0}) or {}
    copied={}
    for group,keys in {"details":["gallery_images","about_content","objectives","highlights","themes","awards","venue_info","how_to_reach","weather","sightseeing_places"],"sponsors":["sponsors"],"committee":["committee","contacts"]}.items():
        if group in selected:
            copied.update({k:details[k] for k in keys if k in details})
    if copied:
        await db.event_details.insert_one({"event_id":new_event["id"],**copied})
    return new_event

@api_router.get("/admin/events")
async def admin_get_events(admin=Depends(get_current_admin)):
    check_permission(admin, "events")
    return await db.events.find({"conference_config.assigned_admin_ids":admin["id"]} if admin.get("role")=="conference_staff" else {}, {"_id": 0}).sort("date", -1).to_list(200)


@api_router.post("/admin/events")
async def admin_create_event(data: EventCreate, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    check_permission(admin, "events")
    payload = data.model_dump()
    payload.pop("lifecycle_reason",None)
    if payload.get("conference_config"):
        payload["conference_config"].pop("assigned_admin_ids",None)
        payload["conference_config"].pop("staff_permissions",None)
    await validate_event_config_write(payload)
    event = Event(**payload)
    try:
        await db.events.insert_one(event.model_dump())
    except DuplicateKeyError:
        raise HTTPException(409,"Event URL already exists")
    return event.model_dump()


@api_router.post("/admin/events/{event_id}/notify")
async def notify_event(event_id: str, background_tasks: BackgroundTasks, membership_type: str = "all", admin=Depends(get_current_admin)):
    await require_event_access(admin,event_id)
    """Send event notification to approved members in batches (50 per 30 mins)"""
    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    background_tasks.add_task(batch_event_notification, event, membership_type)
    return {"message": f"Event notification queued for '{membership_type}' members (batch: 50 per 30 mins)"}


@api_router.put("/admin/events/{event_id}/close")
async def close_event(event_id: str, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    await require_event_access(admin,event_id)
    """Close event and auto-send participation certificates to all approved members"""
    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    await db.events.update_one({"id": event_id}, {"$set": {"status": "completed", "registration_enabled":False,"updated_at": now_iso()},"$push":{"lifecycle_history":{"from":event.get("status"),"to":"completed","by":admin.get("username"),"at":now_iso()}}})
    return {"message": "Event closed. Certificates must be issued separately."}


@api_router.put("/admin/events/{event_id}")
async def admin_update_event(event_id: str, data: EventCreate, admin=Depends(get_current_admin)):
    check_permission(admin, "events")
    payload = data.model_dump()
    reason = (payload.pop("lifecycle_reason",None) or "").strip()[:500]
    if "conference_config" not in data.model_fields_set:
        payload.pop("conference_config", None)
    if "registration_master" not in data.model_fields_set:
        payload.pop("registration_master",None)
    await validate_event_config_write(payload, event_id)
    previous = await require_event_access(admin,event_id)
    if "conference_config" in payload:
        config = dict(payload["conference_config"] or {})
        config["assigned_admin_ids"] = (previous.get("conference_config") or {}).get("assigned_admin_ids",[])
        config["staff_permissions"] = (previous.get("conference_config") or {}).get("staff_permissions",{})
        payload["conference_config"] = config
    update = {"$set":payload}
    if previous.get("status") != payload.get("status") and payload.get("status") in ("cancelled","postponed") and not reason:
        raise HTTPException(400,"Enter a reason for cancellation or postponement")
    if previous.get("status") != payload.get("status") or previous.get("is_visible",True) != payload.get("is_visible",True):
        update["$push"]={"lifecycle_history":{"from":previous.get("status"),"to":payload.get("status"),"visible":payload.get("is_visible"),"reason":reason,"by":admin.get("username"),"at":now_iso()}}
    try:
        result = await db.events.update_one({"id": event_id}, update)
    except DuplicateKeyError:
        raise HTTPException(409,"Event URL already exists")
    if not result.matched_count:
        raise HTTPException(404, "Event not found")
    return {"message": "Event updated"}


@api_router.delete("/admin/events/{event_id}")
async def admin_delete_event(event_id: str, admin=Depends(get_current_admin)):
    check_permission(admin, "events")
    event = await require_event_access(admin,event_id)
    result = await db.events.update_one({"id": event_id}, {"$set": {"status": "archived", "is_visible": False, "registration_enabled": False},"$push":{"lifecycle_history":{"from":event.get("status"),"to":"archived","by":admin.get("username"),"at":now_iso()}}})
    if not result.matched_count:
        raise HTTPException(404, "Event not found")
    return {"message": "Event archived"}


# =================== EVENT REGISTRATION ===================

MEMBERSHIP_FEES = {"academic": 3100, "entrepreneur": 5100, "corporate": 25100}


@api_router.get("/public/events/{event_id}/registration-info")
async def get_event_registration_info(event_id: str):
    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    if not event_registration_open(event):
        raise HTTPException(status_code=400, detail="Registration not enabled for this event")
    # Use the shared membership catalogue, including newly created plans.
    plans = await public_get_membership_plans()
    member_settings = (event.get("registration_master") or {}).get("member_plans",{})
    eligible_plans = [{"key":p["key"],"label":p.get("label") or p["key"]} for p in plans if member_settings.get(p["key"],{}).get("enabled") is not False]
    return {
        "id": event["id"],
        "title": event["title"],
        "date": event.get("date", ""),
        "end_date": event.get("end_date", ""),
        "venue": event.get("venue", ""),
        "venue_map_link": event.get("venue_map_link", ""),
        "description": event.get("description", ""),
        "image_url": event.get("image_url", ""),
        "fee_tiers": event.get("fee_tiers", []),
        "registration_master": event.get("registration_master") or {},
        "current_fee_tier":event_current_fee_tier(event),
        "registration_fee":event.get("registration_fee",0),
        "accommodation": event.get("accommodation", {}),
        "allow_membership_registration": event.get("allow_membership_registration", False),
        "membership_plans": plans,
        "event_member_plans": eligible_plans,
        "additional_person_fee": event.get("additional_person_fee", 0),
        "additional_person_fee_usd": event.get("additional_person_fee_usd", 0),
        "registration_addons": event.get("registration_addons", []),
        "premium_hotels": event.get("premium_hotels", []),
    }


# Event verification tokens are opaque and stored only as hashes.
def event_token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

async def issue_event_access(event_id,purpose,entity_id):
    import secrets
    from datetime import timedelta
    token=secrets.token_urlsafe(32)
    await db.event_access_tokens.create_index("expires_at",expireAfterSeconds=0)
    await db.event_access_tokens.insert_one({"_id":event_token_hash(token),"event_id":event_id,"purpose":purpose,"entity_id":entity_id,"expires_at":datetime.now(timezone.utc)+timedelta(hours=1)})
    return token

async def require_event_token(token,event_id,purpose,entity_id):
    if not isinstance(token,str) or not 30<=len(token)<=100:
        raise HTTPException(401,"Please verify your email again")
    access=await db.event_access_tokens.find_one({"_id":event_token_hash(token),"event_id":event_id,"purpose":purpose,"entity_id":entity_id,"expires_at":{"$gt":datetime.now(timezone.utc)}})
    if not access:
        raise HTTPException(401,"Verification expired. Please verify your email again")

async def event_verification_indexes():
    await db.event_verification.create_index("expires_at",expireAfterSeconds=0)
    await db.event_access_tokens.create_index("expires_at",expireAfterSeconds=0)
    await db.event_verification_limits.create_index("expires_at",expireAfterSeconds=0)

@api_router.post("/public/events/{event_id}/verification/request")
async def request_event_verification(event_id:str,data:dict,background_tasks:BackgroundTasks):
    import secrets
    from datetime import timedelta
    purpose=data.get("purpose")
    email=str(data.get("email") or "").strip().lower()
    mid=str(data.get("membership_id") or "").strip()
    if purpose not in ("member","recovery") or len(email)>254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email) or len(mid)>100 or (purpose=="member" and not mid):
        raise HTTPException(400,"Enter valid verification details")
    event=await db.events.find_one(event_public_query(event_id),{"_id":0,"id":1,"title":1,"status":1,"registration_enabled":1,"is_visible":1,"conference_config":1,"date":1})
    if not event or (purpose=="member" and not event_registration_open(event)):
        raise HTTPException(404,"Event unavailable")
    event_id=event["id"]
    await event_verification_indexes()
    now=datetime.now(timezone.utc)
    # One atomic fixed-window counter per email and a global per-minute limit.
    for label,limit,bucket,expiry in (("email:"+email,5,int(now.timestamp())//900,1800),("global",120,int(now.timestamp())//60,120)):
        key=event_token_hash(label+":"+str(bucket))
        count=await db.event_verification_limits.find_one_and_update({"_id":key},{"$inc":{"count":1},"$setOnInsert":{"expires_at":now+timedelta(seconds=expiry)}},upsert=True,return_document=ReturnDocument.AFTER)
        if count["count"]>limit:
            raise HTTPException(429,"Too many verification requests. Try again later.")
    email_query={"$regex":"^"+re.escape(email)+"$","$options":"i"}
    if purpose=="member":
        entity=await db.members.find_one({"membership_id":mid,"email":email_query,"status":"approved"},{"_id":0,"id":1,"email":1})
    else:
        matches=await db.event_registrations.find({"event_id":event_id,"email":email_query},{"_id":0,"id":1,"email":1}).limit(2).to_list(2)
        entity=matches[0] if len(matches)==1 else None
    challenge=secrets.token_urlsafe(24)
    code=str(secrets.randbelow(1000000)).zfill(6)
    # A random per-challenge secret avoids dependence on the legacy JWT fallback.
    salt=secrets.token_hex(32)
    digest=hmac.new(salt.encode(),code.encode(),hashlib.sha256).hexdigest()
    await db.event_verification.insert_one({"_id":challenge,"event_id":event_id,"purpose":purpose,"entity_id":entity["id"] if entity else None,"salt":salt,"digest":digest,"attempts":0,"expires_at":now+timedelta(minutes=10)})
    if entity:
        async def deliver():
            settings=await db.smtp_settings.find_one({},{"_id":0})
            # Do not use membership CC or email logs for security codes.
            await asyncio.to_thread(send_email_smtp,[entity["email"]],"IDSEA event verification code",f"<p>Your IDSEA verification code is <strong>{code}</strong>.</p><p>Valid for 10 minutes. Do not share this code.</p>",settings)
        background_tasks.add_task(deliver)
    return {"challenge":challenge,"message":"If the details match an existing record, a verification code will be sent to the registered email."}

@api_router.post("/public/events/{event_id}/verification/confirm")
async def confirm_event_verification(event_id:str,data:dict):
    event=await db.events.find_one(event_public_query(event_id),{"_id":0,"id":1})
    if not event:
        raise HTTPException(404,"Event unavailable")
    event_id=event["id"]
    challenge=str(data.get("challenge") or "")
    code=str(data.get("code") or "")
    if not re.fullmatch(r"[0-9]{6}",code) or len(challenge)>100:
        raise HTTPException(400,"Invalid verification code")
    now=datetime.now(timezone.utc)
    query={"_id":challenge,"event_id":event_id,"expires_at":{"$gt":now},"attempts":{"$lt":5},"used":{"$ne":True}}
    record=await db.event_verification.find_one_and_update(query,{"$inc":{"attempts":1}},return_document=ReturnDocument.AFTER)
    if not record or not record.get("entity_id") or not hmac.compare_digest(record["digest"],hmac.new(record["salt"].encode(),code.encode(),hashlib.sha256).hexdigest()):
        raise HTTPException(400,"Invalid or expired verification code")
    used=await db.event_verification.update_one({"_id":challenge,"used":{"$ne":True},"expires_at":{"$gt":now}},{"$set":{"used":True}})
    if not used.modified_count:
        raise HTTPException(400,"Verification code already used")
    if record["purpose"]=="member":
        member=await db.members.find_one({"id":record["entity_id"],"status":"approved"},{"_id":0,"id":1,"name":1,"email":1,"phone":1,"membership_id":1,"membership_type":1,"organization":1,"qualification":1,"state":1})
        if not member:
            raise HTTPException(400,"Membership unavailable")
        matched_plan=resolve_membership_plan(member.get("membership_type"),await membership_catalogue_all())
        if matched_plan:
            member["membership_type"]=matched_plan["key"]
        token=await issue_event_access(event_id,"member",member["id"])
        return {"member":member,"token":token}
    registration=await db.event_registrations.find_one({"id":record["entity_id"],"event_id":event_id},{"_id":0,"id":1,"name":1,"email":1,"phone":1,"registration_category":1,"registration_category_label":1,"delegate_id":1,"registration_fee":1,"total_amount":1,"currency":1,"payment_status":1})
    if not registration:
        raise HTTPException(404,"Registration unavailable")
    token=await issue_event_access(event_id,"payment",registration["id"])
    return {"registration":registration,"token":token}

@api_router.get("/public/members/lookup")
async def lookup_member_by_phone(phone:str):
    # Retired unauthenticated personal-data lookup.
    raise HTTPException(410,"Verify your membership through the event registration form")

@api_router.post("/public/events/{event_id}/register")
async def register_for_event(event_id: str, data: dict, background_tasks: BackgroundTasks):
    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    if not event_registration_open(event):
        raise HTTPException(status_code=400, detail="Registration not enabled")

    responses = registration_custom_responses(event,data)
    email = str(data.get("email") or "").strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email) or not str(data.get("name") or "").strip() or not str(data.get("phone") or "").strip():
        raise HTTPException(400,"Name, valid email and phone are required")
    if data.get("registration_category") == "member":
        # Resolve actual membership type from the stored member, never a supplied category.
        mid = str(data.get("member_id") or "").strip()
        if not mid:
            raise HTTPException(400,"Membership ID required")
        member = await db.members.find_one({"membership_id":mid,"status":"approved"},{"_id":0,"id":1,"membership_type":1,"email":1,"phone":1,"membership_id":1})
        if not member or str(member.get("email") or "").strip().lower()!=email or re.sub(r"\D","",str(member.get("phone") or ""))!=re.sub(r"\D","",str(data.get("phone") or "")):
            raise HTTPException(400,"Membership details do not match the approved record")
        await require_event_token(data.get("member_access_token"),event_id,"member",member["id"])
        plans=await public_get_membership_plans()
        matched_plan=resolve_membership_plan(member.get("membership_type"),await membership_catalogue_all())
        plan_key=(matched_plan or {}).get("key")
        settings=(event.get("registration_master") or {}).get("member_plans",{})
        if not any(p.get("key")==plan_key for p in plans) or settings.get(plan_key,{}).get("enabled") is False:
            raise HTTPException(400,"Your membership plan is not available for this event")
        data["is_member"]=True
        data["member_category"]=plan_key
        data["member_id"]=member["membership_id"]
    else:
        data["is_member"]=False
        data["member_category"]=""
        data["member_id"]=""
    data=await calculate_event_registration_price(event,data)
    if data.get("wants_membership") and await db.members.find_one({"email": re.compile("^"+re.escape(email)+"$",re.I)},{"_id":1}):
        raise HTTPException(409, "An application already exists. Remove the add-on and use membership recovery.")
    # Never disclose another registration to an unauthenticated caller.
    if email:
        import re as _re
        safe_email = _re.escape(email)
        existing_reg = await db.event_registrations.find_one(
            {"event_id": event_id, "email": {"$regex": f"^{safe_email}$", "$options": "i"}},
            {"_id": 0}
        )
        if existing_reg:
            raise HTTPException(409,"A registration already exists for this email. Contact the event registration desk for payment recovery.")

    reg = EventRegistration(
        event_id=event_id,
        custom_responses=responses,
        currency=data["currency"],
        registration_category_label=data["registration_category_label"],
        fee_tier_name=data["fee_tier_name"],
        is_member=data.get("is_member", False),
        member_id=data.get("member_id", ""),
        member_category=data.get("member_category", ""),
        registration_category=data.get("registration_category", ""),
        name=data.get("name", ""),
        email=email,
        phone=data.get("phone", ""),
        qualification=data.get("qualification", ""),
        organization=data.get("organization", ""),
        state=data.get("state", ""),
        address_line1=data.get("address_line1", ""),
        address_line2=data.get("address_line2", ""),
        district=data.get("district", ""),
        address_state=data.get("address_state", ""),
        country=data.get("country", "India"),
        pincode=data.get("pincode", ""),
        college=data.get("college", ""),
        university=data.get("university", ""),
        identity_proof_url=data.get("identity_proof_url", ""),
        bonafide_cert_url=data.get("bonafide_cert_url", ""),
        student_proof_url=data.get("student_proof_url", ""),
        accommodation_choice=data.get("accommodation_choice", "none"),
        hotel_name=data.get("hotel_name", ""),
        hotel_room_type=data.get("hotel_room_type", ""),
        hotel_tax_percent=float(data.get("hotel_tax_percent", 0)),
        hotel_base_amount=float(data.get("hotel_base_amount", 0)),
        additional_persons=data.get("additional_persons", []),
        additional_persons_fee=float(data.get("additional_persons_fee", 0)),
        wants_membership=data.get("wants_membership", False),
        membership_type=data.get("membership_type", ""),
        selected_addons=data.get("selected_addons", []),
        addon_fee=float(data.get("addon_fee", 0)),
        registration_fee=float(data.get("registration_fee", 0)),
        accommodation_fee=float(data.get("accommodation_fee", 0)),
        hotel_tax_amount=float(data.get("hotel_tax_amount", 0)),
        membership_fee=float(data.get("membership_fee", 0)),
        total_amount=float(data.get("total_amount", 0)),
        payment_status="pending",
        payment_mode=data.get("payment_mode", "offline"),
    )
    await db.event_registrations.create_index("public_registration_key",unique=True,partialFilterExpression={"public_registration_key":{"$type":"string"}},name="unique_public_event_registration")
    reg.delegate_id=await allocate_delegate_id(event)
    reservation=await reserve_event_coupon(event,data,reg.id,email)
    if reservation:
        reg.coupon_code=reservation["code"]
        reg.discount_amount=reservation["amount"]
        reg.total_amount=round(reg.total_amount-reg.discount_amount,2)
    if reg.total_amount==0:
        reg.payment_status="complimentary"
        reg.payment_mode="waiver"
        reg.complimentary_reason="Configured event fees or coupon"
    document=reg.model_dump()
    document["public_registration_key"]=event_token_hash(event_id+"\n"+email)
    try:
        await db.event_registrations.insert_one(document)
    except DuplicateKeyError:
        if reservation:
            await db.event_coupons.update_one({"_id":reservation["key"],"claims.registration_id":reg.id},{"$inc":{"used":-1},"$pull":{"claims":{"registration_id":reg.id}}})
        raise HTTPException(409,"A registration already exists for this email. Use resume registration.")

    if reg.wants_membership and reg.membership_type:
        try:
            plan = await enabled_plan(reg.membership_type)
            new_member = Member(name=reg.name, email=reg.email, phone=reg.phone, qualification=reg.qualification or "",
                organization=reg.organization or "", state=reg.state or "", membership_type=reg.membership_type,
                application_form_profile=membership_form_profile(plan), status="pending",
                payment_status=reg.payment_status, join_date=now_iso()[:10])
            await db.members.insert_one({**new_member.model_dump(),"source_registration_id":reg.id,
                "completion_required":True,"payment_currency":reg.currency})
        except Exception:
            await db.event_registrations.delete_one({"id":reg.id, "payment_status":reg.payment_status})
            if reservation:
                await db.event_coupons.update_one({"_id":reservation["key"],"claims.registration_id":reg.id},
                    {"$inc":{"used":-1},"$pull":{"claims":{"registration_id":reg.id}}})
            raise
        background_tasks.add_task(send_member_link,new_member.model_dump())

    result = reg.model_dump()
    result.pop("_id", None)

    # Send WhatsApp notification for event registration
    if reg.phone:
        background_tasks.add_task(
            send_whatsapp_notification, reg.phone, "event_registered",
            {"name": reg.name, "event_title": event.get("title", ""), "event_date": event.get("date", ""),
             "event_venue": event.get("venue", ""), "venue_map_link": f'Map: {event.get("venue_map_link", "")}' if event.get("venue_map_link") else "", "total_amount": str(reg.total_amount), "payment_status": reg.payment_status}
        )

    payment_token=await issue_event_access(event_id,"payment",reg.id)
    return {"message": "Registration successful", "registration": result,"event_access_token":payment_token}


# Coupons are private event master records. Never return their catalogue publicly.
def coupon_normalize(code):
    return str(code or "").strip().upper()

@api_router.get("/admin/events/{event_id}/offers")
async def get_event_offers(event_id:str,admin=Depends(get_current_admin)):
    event=await require_event_access(admin,event_id,"registrations")
    coupons=await db.event_coupons.find({"event_id":event_id},{"_id":0,"claims":0}).sort("created_at",-1).limit(200).to_list(200)
    groups=await db.event_delegate_groups.find({"event_id":event_id},{"_id":0}).sort("created_at",-1).limit(200).to_list(200)
    plans=await public_get_membership_plans()
    return {"event":{"id":event_id,"title":event.get("title"),"categories":(event.get("registration_master") or {}).get("categories",{})},"coupons":coupons,"groups":groups,"membership_plans":plans}

@api_router.post("/admin/events/{event_id}/coupons")
async def save_event_coupon(event_id:str,data:dict,admin=Depends(get_current_admin)):
    event=await require_event_access(admin,event_id,"registrations")
    code=coupon_normalize(data.get("code"))
    kind=data.get("kind")
    currency=data.get("currency","INR")
    amount=event_fee_value(data.get("value"))
    limit=data.get("usage_limit")
    categories=data.get("categories",[])
    plans=data.get("member_plans",[])
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{1,31}",code) or kind not in ("fixed","percent") or currency not in ("INR","USD") or amount<=0 or (kind=="percent" and amount>100) or type(limit) is not int or not 1<=limit<=10000 or type(data.get("enabled",True)) is not bool:
        raise HTTPException(400,"Invalid coupon settings")
    keys=set(REGISTRATION_CATEGORY_KEYS)|set((event.get("registration_master") or {}).get("categories",{}))
    if not isinstance(categories,list) or any(not isinstance(k,str) or k not in keys for k in categories) or not isinstance(plans,list) or any(not isinstance(k,str) for k in plans):
        raise HTTPException(400,"Invalid coupon eligibility")
    plan_keys={p["key"] for p in await public_get_membership_plans()}
    if any(k not in plan_keys for k in plans):
        raise HTTPException(400,"Unknown membership plan")
    start=data.get("start_date") or ""
    end=data.get("end_date") or ""
    for d in (start,end):
        if d:
            try:
                if datetime.strptime(d,"%Y-%m-%d").date().isoformat()!=d:raise ValueError()
            except (ValueError,TypeError):
                raise HTTPException(400,"Invalid coupon dates")
    if start and end and start>end:
        raise HTTPException(400,"End date must follow start date")
    # Code is the stable event-scoped key. Existing usage is never reset by editing.
    key=event_token_hash(event_id+"\n"+code)
    settings={"event_id":event_id,"code":code,"kind":kind,"currency":currency,"value":amount,"usage_limit":limit,"categories":list(dict.fromkeys(categories)),"member_plans":list(dict.fromkeys(plans)),"start_date":start,"end_date":end,"enabled":data.get("enabled",True),"updated_at":now_iso(),"updated_by":admin.get("username")}
    existing=await db.event_coupons.find_one({"_id":key},{"used":1})
    if existing and existing.get("used",0)>limit:
        raise HTTPException(400,"Usage limit cannot be below existing redemptions")
    await db.event_coupons.update_one({"_id":key},{"$set":settings,"$inc":{"revision":1},"$setOnInsert":{"used":0,"claims":[],"created_at":now_iso()}},upsert=True)
    return {"message":"Coupon saved"}

async def reserve_event_coupon(event,data,registration_id,email):
    code=coupon_normalize(data.get("coupon_code"))
    if not code:return None
    key=event_token_hash(event["id"]+"\n"+code)
    coupon=await db.event_coupons.find_one({"_id":key,"enabled":True},{"claims":0})
    today=datetime.now(timezone(timedelta(hours=5,minutes=30))).date().isoformat()
    if not coupon or coupon.get("currency")!=data["currency"] or (coupon.get("start_date") and today<coupon["start_date"]) or (coupon.get("end_date") and today>coupon["end_date"]) or (coupon.get("categories") and data["registration_category"] not in coupon["categories"]) or (coupon.get("member_plans") and (data["registration_category"]!="member" or data.get("member_category") not in coupon["member_plans"])):
        raise HTTPException(400,"Coupon is unavailable for this registration")
    fee=data["registration_fee"]
    discount=min(fee,event_fee_value(fee*coupon["value"]/100 if coupon["kind"]=="percent" else coupon["value"]))
    if discount<=0:raise HTTPException(400,"Coupon has no applicable registration fee")
    claim={"registration_id":registration_id,"email_hash":event_token_hash(email),"amount":discount}
    reserved=await db.event_coupons.update_one({"_id":key,"revision":coupon["revision"],"enabled":True,"used":{"$lt":coupon["usage_limit"]},"claims.email_hash":{"$ne":claim["email_hash"]}},{"$inc":{"used":1},"$push":{"claims":claim}})
    if not reserved.modified_count:raise HTTPException(409,"Coupon limit reached, already used, or settings changed. Please retry or remove the code.")
    return {"key":key,"code":code,"amount":discount}

@api_router.post("/admin/events/{event_id}/complimentary")
async def create_complimentary_delegate(event_id:str,data:dict,admin=Depends(get_current_admin)):
    event=await require_event_access(admin,event_id,"registrations")
    name=str(data.get("name") or "").strip()
    email=str(data.get("email") or "").strip().lower()
    phone=str(data.get("phone") or "").strip()
    reason=str(data.get("reason") or "").strip()
    category=str(data.get("registration_category") or "non_member")
    if not name or len(name)>200 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email) or len(email)>254 or not phone or not reason or len(reason)>500 or category=="member":
        raise HTTPException(400,"Name, email, phone, non-member category and reason are required")
    if event.get("status") in ("archived","cancelled","completed","past"):
        raise HTTPException(400,"Event is closed")
    master=event.get("registration_master") or {}
    if category not in REGISTRATION_CATEGORY_KEYS and category not in master.get("categories",{}):
        raise HTTPException(400,"Unknown category")
    if master.get("categories",{}).get(category,{}).get("enabled") is False:
        raise HTTPException(400,"Category disabled")
    if await db.event_registrations.find_one({"event_id":event_id,"email":{"$regex":"^"+re.escape(email)+"$","$options":"i"}}):
        raise HTTPException(409,"Delegate already registered")
    reg=EventRegistration(event_id=event_id,delegate_id=await allocate_delegate_id(event),name=name,email=email,phone=phone,registration_category=category,registration_category_label=master.get("categories",{}).get(category,{}).get("label") or category.replace("_"," ").title(),currency="USD" if category=="international" else "INR",payment_status="complimentary",payment_mode="waiver",complimentary_reason=reason)
    await db.event_registrations.create_index("public_registration_key",unique=True,partialFilterExpression={"public_registration_key":{"$type":"string"}},name="unique_public_event_registration")
    try:
        await db.event_registrations.insert_one({**reg.model_dump(),"public_registration_key":event_token_hash(event_id+"\n"+email),"complimentary_approved_by":admin.get("username"),"complimentary_approved_at":now_iso()})
    except DuplicateKeyError:
        raise HTTPException(409,"Delegate already registered")
    return {"registration":reg.model_dump()}

@api_router.post("/admin/events/{event_id}/groups")
async def create_delegate_group(event_id:str,data:dict,admin=Depends(get_current_admin)):
    await require_event_access(admin,event_id,"registrations")
    name=str(data.get("name") or "").strip()
    ids=data.get("registration_ids",[])
    if not name or len(name)>150 or not isinstance(ids,list) or any(not isinstance(i,str) for i in ids) or not 2<=len(set(ids))<=50:
        raise HTTPException(400,"Group name and 2–50 existing delegates required")
    ids=list(dict.fromkeys(ids))
    if await db.event_registrations.count_documents({"event_id":event_id,"id":{"$in":ids}})!=len(ids):
        raise HTTPException(400,"All group members must belong to this event")
    # Unique multikey index prevents a delegate joining two groups in the same event.
    await db.event_delegate_groups.create_index([("event_id",1),("registration_ids",1)],unique=True,name="unique_event_group_members")
    group={"id":str(uuid.uuid4()),"event_id":event_id,"name":name,"registration_ids":ids,"created_by":admin.get("username"),"created_at":now_iso()}
    try:
        await db.event_delegate_groups.insert_one(dict(group))
    except DuplicateKeyError:
        raise HTTPException(409,"One or more delegates already belong to a group")
    return group

async def allocate_delegate_id(event):
    # Scoped sequence; never reset a counter when prefix or padding changes.
    master=event.get("registration_master") or {}
    prefix=master.get("delegate_prefix") or "EVT-"+event["id"].replace("-","")[:8].upper()
    digits=master.get("delegate_digits",5)
    await db.event_registrations.create_index([("event_id",1),("delegate_id",1)],unique=True,partialFilterExpression={"delegate_id":{"$type":"string","$gt":""}},name="unique_event_delegate_id")
    counter=await db.event_delegate_counters.find_one_and_update({"_id":event["id"]},{"$inc":{"sequence":1}},upsert=True,return_document=ReturnDocument.AFTER)
    return prefix+"-"+str(counter["sequence"]).zfill(digits)

@api_router.get("/admin/events/{event_id}/delegates/{reg_id}")
async def get_delegate_profile(event_id:str,reg_id:str,admin=Depends(get_current_admin)):
    event=await require_event_access(admin,event_id,"registrations")
    reg=await db.event_registrations.find_one({"event_id":event_id,"id":reg_id},{"_id":0,"public_registration_key":0})
    if not reg:
        raise HTTPException(404,"Delegate not found")
    payment_fields={"_id":0,"id":1,"amount":1,"currency":1,"status":1,"payment_method":1,"created_at":1,"utr_number":1,"razorpay_payment_id":1}
    payments=await db.payments.find({"event_registration_id":reg_id},payment_fields).sort("created_at",-1).limit(200).to_list(200)
    certificates=await db.certificate_records.find({"event_id":event_id,"registration_id":reg_id},{"_id":0,"cert_id":1,"type":1,"issued_date":1}).sort("issued_date",-1).limit(100).to_list(100)
    communications=await db.event_delegate_activity.find({"event_id":event_id,"registration_id":reg_id},{"_id":0,"action":1,"channel":1,"status":1,"actor":1,"created_at":1}).sort("created_at",-1).limit(100).to_list(100)
    plan=resolve_membership_plan(reg.get("member_category"),await membership_catalogue_all()) if reg.get("member_category") else None
    group=await db.event_delegate_groups.find_one({"event_id":event_id,"registration_ids":reg_id},{"_id":0,"id":1,"name":1})
    return {"group":group,"event":{"id":event_id,"title":event.get("title"),"date":event.get("date"),"venue":event.get("venue")},"registration":reg,"payments":payments,"certificates":certificates,"communications":communications,"member_plan_label":(plan or {}).get("label") or reg.get("member_category",""),"can_assign_id":admin.get("role")!="conference_staff"}

@api_router.post("/admin/events/{event_id}/delegates/{reg_id}/assign-id")
async def assign_legacy_delegate_id(event_id:str,reg_id:str,admin=Depends(get_current_admin)):
    event=await require_event_access(admin,event_id,"registrations")
    reg=await db.event_registrations.find_one({"event_id":event_id,"id":reg_id},{"_id":0,"delegate_id":1})
    if not reg:
        raise HTTPException(404,"Delegate not found")
    if reg.get("delegate_id"):
        return {"delegate_id":reg["delegate_id"]}
    new_id=await allocate_delegate_id(event)
    updated=await db.event_registrations.find_one_and_update({"event_id":event_id,"id":reg_id,"$or":[{"delegate_id":None},{"delegate_id":""}]},{"$set":{"delegate_id":new_id}},return_document=ReturnDocument.AFTER,projection={"_id":0,"delegate_id":1})
    if not updated:
        updated=await db.event_registrations.find_one({"event_id":event_id,"id":reg_id},{"_id":0,"delegate_id":1})
    if not updated:
        raise HTTPException(404,"Delegate not found")
    return updated

@api_router.get("/admin/events/{event_id}/registrations")
async def admin_get_event_registrations(event_id: str, admin=Depends(get_current_admin)):
    await require_event_access(admin,event_id,"registrations")
    regs = await db.event_registrations.find({"event_id": event_id}, {"_id": 0}).sort("created_at", -1).to_list(5000)
    plans=await membership_catalogue_all()
    for reg in regs:
        plan=resolve_membership_plan(reg.get("member_category"),plans)
        if plan:
            reg["member_plan_key"]=plan["key"]
            reg["member_plan_label"]=plan.get("label") or plan["key"]
    return regs


@api_router.get("/admin/events/{event_id}/registrations/export")
async def admin_export_event_registrations(event_id: str, admin=Depends(get_current_admin)):
    await require_event_access(admin,event_id,"export")
    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    regs = await db.event_registrations.find({"event_id": event_id}, {"_id": 0}).sort("created_at", -1).to_list(5000)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Registrations"
    headers = [
        "S.No", "Name", "Email", "Phone", "Organization", "Qualification",
        "Reg Category", "Member", "Member ID", "Member Type",
        "Address Line 1", "Address Line 2", "District", "State", "Country", "Pincode",
        "College", "University",
        "Accommodation", "Hotel", "Room Type", "Hotel Base Amt", "Hotel Tax %", "Hotel Tax Amt",
        "Additional Persons", "Add. Persons Fee",
        "Add-ons", "Add-on Fee",
        "Wants Membership", "Membership Type", "Membership Fee",
        "Reg Fee", "Accom Fee", "Total Amount",
        "Payment Status", "Payment Mode",
        "Assigned Room", "Assigned Location", "Notified", "Registered On", "Delegate ID", "Currency"
    ]
    header_fill = openpyxl.styles.PatternFill(start_color="0C3C60", end_color="0C3C60", fill_type="solid")
    header_font = openpyxl.styles.Font(bold=True, color="FFFFFF", size=11)
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.fill = header_fill
        cell.font = header_font

    for i, r in enumerate(regs, 1):
        row = i + 1
        ws.cell(row=row, column=1, value=i)
        ws.cell(row=row, column=2, value=r.get("name", ""))
        ws.cell(row=row, column=3, value=r.get("email", ""))
        ws.cell(row=row, column=4, value=r.get("phone", ""))
        ws.cell(row=row, column=5, value=r.get("organization", ""))
        ws.cell(row=row, column=6, value=r.get("qualification", ""))
        ws.cell(row=row, column=7, value=r.get("registration_category", ""))
        ws.cell(row=row, column=8, value="Yes" if r.get("is_member") else "No")
        ws.cell(row=row, column=9, value=r.get("member_id", ""))
        ws.cell(row=row, column=10, value=r.get("member_category", ""))
        ws.cell(row=row, column=11, value=r.get("address_line1", ""))
        ws.cell(row=row, column=12, value=r.get("address_line2", ""))
        ws.cell(row=row, column=13, value=r.get("district", ""))
        ws.cell(row=row, column=14, value=r.get("address_state", r.get("state", "")))
        ws.cell(row=row, column=15, value=r.get("country", "India"))
        ws.cell(row=row, column=16, value=r.get("pincode", ""))
        ws.cell(row=row, column=17, value=r.get("college", ""))
        ws.cell(row=row, column=18, value=r.get("university", ""))
        ws.cell(row=row, column=19, value=r.get("accommodation_choice", ""))
        ws.cell(row=row, column=20, value=r.get("hotel_name", ""))
        ws.cell(row=row, column=21, value=r.get("hotel_room_type", ""))
        ws.cell(row=row, column=22, value=r.get("hotel_base_amount", 0))
        ws.cell(row=row, column=23, value=r.get("hotel_tax_percent", 0))
        ws.cell(row=row, column=24, value=r.get("hotel_tax_amount", 0))
        add_persons = r.get("additional_persons", [])
        ws.cell(row=row, column=25, value=", ".join([f"{p.get('name','')} (Age:{p.get('age','')}, Mob:{p.get('mobile','')})" for p in add_persons]) if add_persons else "")
        ws.cell(row=row, column=26, value=r.get("additional_persons_fee", 0))
        ws.cell(row=row, column=27, value=", ".join(r.get("selected_addons", [])))
        ws.cell(row=row, column=28, value=r.get("addon_fee", 0))
        ws.cell(row=row, column=29, value="Yes" if r.get("wants_membership") else "No")
        ws.cell(row=row, column=30, value=r.get("membership_type", ""))
        ws.cell(row=row, column=31, value=r.get("membership_fee", 0))
        ws.cell(row=row, column=32, value=r.get("registration_fee", 0))
        ws.cell(row=row, column=33, value=r.get("accommodation_fee", 0))
        ws.cell(row=row, column=34, value=r.get("total_amount", 0))
        ws.cell(row=row, column=35, value=r.get("payment_status", ""))
        ws.cell(row=row, column=36, value=r.get("payment_mode", ""))
        ws.cell(row=row, column=37, value=r.get("assigned_room_no", ""))
        ws.cell(row=row, column=38, value=r.get("assigned_location", ""))
        ws.cell(row=row, column=39, value="Yes" if r.get("accommodation_notified") else "No")
        ws.cell(row=row, column=40, value=r.get("created_at", ""))
        ws.cell(row=row, column=41, value=r.get("delegate_id") or "")
        ws.cell(row=row, column=42, value=r.get("currency") or ("USD" if r.get("registration_category")=="international" else "INR"))

    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 3, 40)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    title_clean = event.get("title", "Event").replace(" ", "_")[:30]
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           headers={"Content-Disposition": f"attachment; filename=IDSEA_{title_clean}_Registrations.xlsx"})


@api_router.put("/admin/event-registrations/{reg_id}/payment")
async def admin_update_registration_payment(reg_id: str, data: dict, admin=Depends(get_current_admin)):
    reg=await db.event_registrations.find_one({"id":reg_id},{"_id":0,"event_id":1,"payment_status":1})
    if not reg:raise HTTPException(404,"Registration not found")
    await require_event_access(admin,reg["event_id"],"registrations")
    status = data.get("payment_status", "paid")
    if reg.get("payment_status")=="complimentary" or status=="complimentary":
        raise HTTPException(400,"Complimentary registrations require a dedicated waiver workflow")
    await db.event_registrations.update_one({"id": reg_id}, {"$set": {"payment_status": status}})
    await sync_event_membership(reg_id,status)
    return {"message": "Payment status updated"}


@api_router.put("/admin/event-registrations/{reg_id}/accommodation")
async def admin_update_registration_accommodation(reg_id: str, data: dict, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    update = {
        "assigned_room_no": data.get("assigned_room_no", ""),
        "assigned_location": data.get("assigned_location", ""),
        "assigned_location_type": data.get("assigned_location_type", ""),
        "assigned_map_link": data.get("assigned_map_link", ""),
    }
    await db.event_registrations.update_one({"id": reg_id}, {"$set": update})

    # Send WhatsApp notification for room allotment
    reg = await db.event_registrations.find_one({"id": reg_id}, {"_id": 0})
    if reg and reg.get("phone") and update.get("assigned_room_no"):
        event = await db.events.find_one({"id": reg.get("event_id", "")}, {"_id": 0})
        map_link = f"Map: {update['assigned_map_link']}" if update.get("assigned_map_link") else ""
        background_tasks.add_task(
            send_whatsapp_notification, reg["phone"], "room_allotment",
            {"name": reg.get("name", ""), "event_title": event.get("title", "") if event else "",
             "room_no": update["assigned_room_no"], "location": update.get("assigned_location", ""), "map_link": map_link}
        )

    return {"message": "Accommodation details updated"}


@api_router.put("/admin/event-registrations/{reg_id}")
async def admin_update_registration(reg_id: str, data: dict, admin=Depends(get_current_admin)):
    reg = await db.event_registrations.find_one({"id": reg_id}, {"_id": 0})
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")
    await require_event_access(admin,reg["event_id"],"registrations")
    if reg.get("payment_status")=="complimentary":
        raise HTTPException(400,"Edit complimentary delegates through a future dedicated waiver workflow")
    if data.get("payment_status")=="complimentary":
        raise HTTPException(400,"Use the dedicated complimentary registration workflow")
    allowed = ["name", "email", "phone", "qualification", "organization", "state",
               "is_member", "member_id", "member_category", "registration_category",
               "address_line1", "address_line2", "district", "address_state", "country", "pincode",
               "college", "university",
               "accommodation_choice", "hotel_name", "hotel_room_type",
               "wants_membership", "membership_type", "selected_addons",
               "registration_fee", "accommodation_fee", "addon_fee",
               "additional_persons_fee", "membership_fee", "total_amount",
               "payment_status", "payment_mode"]
    float_fields = {"registration_fee", "accommodation_fee", "addon_fee",
                    "additional_persons_fee", "membership_fee", "total_amount"}
    bool_fields = {"is_member", "wants_membership"}
    update = {}
    for f in allowed:
        if f in data:
            val = data[f]
            if f in float_fields:
                val = float(val)
            elif f in bool_fields:
                val = bool(val)
            update[f] = val
    if update:
        await db.event_registrations.update_one({"id": reg_id}, {"$set": update})
    return {"message": "Registration updated"}


@api_router.delete("/admin/event-registrations/{reg_id}")
async def admin_delete_registration(reg_id: str, admin=Depends(get_current_admin)):
    reg = await db.event_registrations.find_one({"id": reg_id}, {"_id": 0})
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")
    await require_event_access(admin,reg["event_id"],"registrations")
    if reg.get("coupon_code") or reg.get("payment_status")=="complimentary" or await db.event_delegate_groups.find_one({"event_id":reg["event_id"],"registration_ids":reg_id}):
        raise HTTPException(409,"Linked offer or group registrations cannot be deleted through this action")
    await db.event_registrations.delete_one({"id": reg_id})
    return {"message": "Registration deleted"}


@api_router.post("/admin/events/{event_id}/register-manual")
async def admin_manual_registration(event_id: str, data: dict, admin=Depends(get_current_admin)):
    await require_event_access(admin,event_id)
    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    reg = EventRegistration(
        event_id=event_id,
        is_member=data.get("is_member", False),
        member_id=data.get("member_id", ""),
        member_category=data.get("member_category", ""),
        registration_category=data.get("registration_category", "non_member"),
        name=data.get("name", ""),
        email=data.get("email", ""),
        phone=data.get("phone", ""),
        qualification=data.get("qualification", ""),
        organization=data.get("organization", ""),
        state=data.get("state", data.get("address_state", "")),
        address_line1=data.get("address_line1", ""),
        address_line2=data.get("address_line2", ""),
        district=data.get("district", ""),
        address_state=data.get("address_state", ""),
        country=data.get("country", "India"),
        pincode=data.get("pincode", ""),
        college=data.get("college", ""),
        university=data.get("university", ""),
        accommodation_choice=data.get("accommodation_choice", "none"),
        hotel_name=data.get("hotel_name", ""),
        hotel_room_type=data.get("hotel_room_type", ""),
        additional_persons=data.get("additional_persons", []),
        additional_persons_fee=float(data.get("additional_persons_fee", 0)),
        selected_addons=data.get("selected_addons", []),
        addon_fee=float(data.get("addon_fee", 0)),
        wants_membership=data.get("wants_membership", False),
        membership_type=data.get("membership_type", ""),
        registration_fee=float(data.get("registration_fee", 0)),
        accommodation_fee=float(data.get("accommodation_fee", 0)),
        membership_fee=float(data.get("membership_fee", 0)),
        total_amount=float(data.get("total_amount", 0)),
        payment_status=data.get("payment_status", "pending"),
        payment_mode=data.get("payment_mode", "manual"),
    )
    reg.delegate_id=await allocate_delegate_id(event)
    reg.currency="USD" if reg.registration_category=="international" else "INR"
    await db.event_registrations.insert_one(reg.model_dump())
    result = reg.model_dump()
    result.pop("_id", None)
    return {"message": "Registration created", "registration": result}


@api_router.get("/admin/events/{event_id}/registrations/export/pdf")
async def admin_export_registrations_pdf(event_id: str, admin=Depends(get_current_admin)):
    await require_event_access(admin,event_id,"export")
    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    regs = await db.event_registrations.find({"event_id": event_id}, {"_id": 0}).sort("created_at", -1).to_list(5000)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), topMargin=20, bottomMargin=20, leftMargin=20, rightMargin=20)
    styles = getSampleStyleSheet()
    elements = []

    title_style = ParagraphStyle("Title", parent=styles["Title"], fontSize=16, textColor=colors.HexColor("#0c3c60"), spaceAfter=6)
    sub_style = ParagraphStyle("Sub", parent=styles["Normal"], fontSize=10, textColor=colors.grey, alignment=TA_CENTER, spaceAfter=12)
    cell_style = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=7, leading=9)

    elements.append(Paragraph(f"IDSEA - {event.get('title', 'Event')}", title_style))
    elements.append(Paragraph(f"Date: {event.get('date', '')} | Venue: {event.get('venue', '')} | Total: {len(regs)} registrations", sub_style))

    pdf_headers = ["#", "Name", "Email", "Phone", "Organization", "Reg Category", "State", "Accom", "Hotel", "Room", "Total", "Payment"]
    data = [pdf_headers]
    cat_labels = {"member": "Member", "non_member": "Non-Member", "student": "Student", "international": "Intl"}
    for idx, r in enumerate(regs, 1):
        accom = r.get("accommodation_choice", "-")
        if accom in ("premium_hotel", "hotel"):
            accom = r.get("hotel_name", "Hotel")[:16]
        data.append([
            str(idx),
            Paragraph(r.get("name", "")[:26], cell_style),
            Paragraph(r.get("email", "")[:24], cell_style),
            r.get("phone", "")[:14],
            Paragraph(r.get("organization", "")[:22], cell_style),
            cat_labels.get(r.get("registration_category", ""), r.get("registration_category", "-"))[:12],
            r.get("address_state", r.get("state", ""))[:12],
            accom[:14],
            r.get("hotel_name", "")[:14] if r.get("accommodation_choice") in ("premium_hotel", "hotel") else "-",
            r.get("assigned_room_no", "") or "-",
            f"{r.get('total_amount', 0)}",
            r.get("payment_status", "")[:10],
        ])

    col_widths = [22, 78, 78, 58, 72, 48, 48, 52, 52, 35, 40, 42]
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0c3c60")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("FONTSIZE", (0, 1), (-1, -1), 7),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("ALIGN", (0, 1), (0, -1), "CENTER"),
        ("ALIGN", (-2, 1), (-1, -1), "CENTER"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d1d5db")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(table)
    doc.build(elements)
    buf.seek(0)

    title_clean = event.get("title", "Event").replace(" ", "_")[:30]
    return StreamingResponse(buf, media_type="application/pdf",
                           headers={"Content-Disposition": f"attachment; filename=IDSEA_{title_clean}_Registrations.pdf"})


@api_router.get("/admin/events/{event_id}/registrations/accommodation-report")
async def admin_export_accommodation_report(event_id: str, admin=Depends(get_current_admin)):
    await require_event_access(admin,event_id,"export")
    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    regs = await db.event_registrations.find(
        {"event_id": event_id, "accommodation_choice": {"$ne": "self"}},
        {"_id": 0}
    ).sort("created_at", -1).to_list(5000)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Accommodation"
    headers = ["#", "Name", "Phone", "Email", "Category", "Accom Choice", "Hotel/Location", "Room No", "Assigned Location", "Location Type", "Map Link", "Accom Fee", "Notified"]
    header_fill = openpyxl.styles.PatternFill(start_color="0C3C60", end_color="0C3C60", fill_type="solid")
    header_font = openpyxl.styles.Font(bold=True, color="FFFFFF", size=11)
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.fill = header_fill
        cell.font = header_font

    for i, r in enumerate(regs, 1):
        ws.cell(row=i + 1, column=1, value=i)
        ws.cell(row=i + 1, column=2, value=r.get("name", ""))
        ws.cell(row=i + 1, column=3, value=r.get("phone", ""))
        ws.cell(row=i + 1, column=4, value=r.get("email", ""))
        ws.cell(row=i + 1, column=5, value=r.get("member_category", ""))
        ws.cell(row=i + 1, column=6, value=r.get("accommodation_choice", ""))
        ws.cell(row=i + 1, column=7, value=r.get("hotel_name", ""))
        ws.cell(row=i + 1, column=8, value=r.get("assigned_room_no", ""))
        ws.cell(row=i + 1, column=9, value=r.get("assigned_location", ""))
        ws.cell(row=i + 1, column=10, value=r.get("assigned_location_type", ""))
        ws.cell(row=i + 1, column=11, value=r.get("assigned_map_link", ""))
        ws.cell(row=i + 1, column=12, value=r.get("accommodation_fee", 0))
        ws.cell(row=i + 1, column=13, value="Yes" if r.get("accommodation_notified") else "No")

    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 3, 40)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    title_clean = event.get("title", "Event").replace(" ", "_")[:30]
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           headers={"Content-Disposition": f"attachment; filename=IDSEA_{title_clean}_Accommodation.xlsx"})


@api_router.post("/admin/event-registrations/{reg_id}/send-accommodation")
async def admin_send_accommodation_details(reg_id: str, data: dict, admin=Depends(get_current_admin)):
    reg = await db.event_registrations.find_one({"id": reg_id}, {"_id": 0})
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")
    event = await require_event_access(admin,reg["event_id"],"registrations")
    channel = data.get("channel", "email")

    if channel == "email":
        smtp = await db.smtp_settings.find_one({}, {"_id": 0})
        if smtp and smtp.get("smtp_host") and smtp.get("smtp_user"):
            try:
                import smtplib
                from email.mime.multipart import MIMEMultipart
                from email.mime.text import MIMEText

                room = reg.get("assigned_room_no", "TBD")
                location = reg.get("assigned_location", reg.get("hotel_name", "TBD"))
                loc_type = reg.get("assigned_location_type", "")
                map_link = reg.get("assigned_map_link", "")

                body = f"""<html><body style="font-family: Arial, sans-serif;">
                <h2 style="color:#0c3c60;">Accommodation Details - {event.get('title','Event')}</h2>
                <p>Dear {reg.get('name','')},</p>
                <p>Your accommodation details for <strong>{event.get('title','')}</strong> are confirmed:</p>
                <table style="border-collapse:collapse;margin:16px 0;">
                <tr><td style="padding:8px;border:1px solid #ddd;font-weight:bold;">Location Type</td><td style="padding:8px;border:1px solid #ddd;">{loc_type}</td></tr>
                <tr><td style="padding:8px;border:1px solid #ddd;font-weight:bold;">Location</td><td style="padding:8px;border:1px solid #ddd;">{location}</td></tr>
                <tr><td style="padding:8px;border:1px solid #ddd;font-weight:bold;">Room No</td><td style="padding:8px;border:1px solid #ddd;">{room}</td></tr>
                <tr><td style="padding:8px;border:1px solid #ddd;font-weight:bold;">Event Dates</td><td style="padding:8px;border:1px solid #ddd;">{event.get('date','')} - {event.get('end_date','')}</td></tr>
                <tr><td style="padding:8px;border:1px solid #ddd;font-weight:bold;">Venue</td><td style="padding:8px;border:1px solid #ddd;">{event.get('venue','')}</td></tr>
                </table>
                {"<p><strong>Map Link:</strong> <a href='" + map_link + "'>" + map_link + "</a></p>" if map_link else ""}
                <p>For any queries, please contact IDSEA.</p>
                <p>Regards,<br/>IDSEA Team</p><p style="color:#c4b5fd;font-size:10px;font-style:italic;margin-top:16px;">Developed by ANIMitra Softwares — Engineering the Future of Animal Health</p></body></html>"""

                msg = MIMEMultipart("alternative")
                msg["Subject"] = f"Accommodation Details - {event.get('title','')}"
                msg["From"] = smtp.get("from_email", smtp["smtp_user"])
                msg["To"] = reg.get("email", "")
                msg.attach(MIMEText(body, "html"))

                server = smtplib.SMTP(smtp["smtp_host"], int(smtp.get("smtp_port", 587)))
                server.starttls()
                server.login(smtp["smtp_user"], smtp["smtp_pass"])
                server.send_message(msg)
                server.quit()
                await db.event_registrations.update_one({"id": reg_id}, {"$set": {"accommodation_notified": True}})
                await db.event_delegate_activity.insert_one({"event_id":reg["event_id"],"registration_id":reg_id,"action":"Accommodation details","channel":"email","status":"sent","actor":admin.get("username"),"created_at":now_iso()})
                return {"message": f"Email sent to {reg.get('email', '')}"}
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Email failed: {str(e)}")
        else:
            return {"message": "SMTP not configured. Please configure SMTP settings first.", "warning": True}

    elif channel == "whatsapp":
        await db.event_registrations.update_one({"id": reg_id}, {"$set": {"accommodation_notified": True}})
        room = reg.get("assigned_room_no", "TBD")
        location = reg.get("assigned_location", reg.get("hotel_name", "TBD"))
        loc_type = reg.get("assigned_location_type", "")
        map_link = reg.get("assigned_map_link", "")
        text = f"*IDSEA - Accommodation Details*\n\n*Event:* {event.get('title','')}\n*Location:* {loc_type} - {location}\n*Room No:* {room}\n*Dates:* {event.get('date','')} - {event.get('end_date','')}\n*Venue:* {event.get('venue','')}"
        if map_link:
            text += f"\n*Map:* {map_link}"
        phone = reg.get("phone", "").replace(" ", "").replace("+", "")
        if not phone.startswith("91"):
            phone = "91" + phone
        wa_url = f"https://wa.me/{phone}?text={text}"
        await db.event_delegate_activity.insert_one({"event_id":reg["event_id"],"registration_id":reg_id,"action":"Accommodation details","channel":"whatsapp","status":"link_generated","actor":admin.get("username"),"created_at":now_iso()})
        return {"message": "WhatsApp link generated", "whatsapp_url": wa_url}

    return {"message": "Invalid channel"}


@api_router.post("/admin/events/{event_id}/registrations/send-all-accommodation")
async def admin_send_all_accommodation(event_id: str, data: dict, admin=Depends(get_current_admin)):
    await require_event_access(admin,event_id)
    channel = data.get("channel", "email")
    regs = await db.event_registrations.find(
        {"event_id": event_id, "accommodation_choice": {"$ne": "self"},
         "assigned_room_no": {"$ne": ""}, "assigned_location": {"$ne": ""}},
        {"_id": 0}
    ).to_list(5000)

    if not regs:
        return {"message": "No registrations with assigned accommodation found", "sent": 0}

    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    sent = 0
    errors = 0

    if channel == "email":
        smtp = await db.smtp_settings.find_one({}, {"_id": 0})
        if not smtp or not smtp.get("smtp_host"):
            return {"message": "SMTP not configured", "sent": 0, "warning": True}
        try:
            import smtplib
            from email.mime.multipart import MIMEMultipart
            from email.mime.text import MIMEText
            server = smtplib.SMTP(smtp["smtp_host"], int(smtp.get("smtp_port", 587)))
            server.starttls()
            server.login(smtp["smtp_user"], smtp["smtp_pass"])

            for reg in regs:
                try:
                    room = reg.get("assigned_room_no", "TBD")
                    location = reg.get("assigned_location", "TBD")
                    loc_type = reg.get("assigned_location_type", "")
                    map_link = reg.get("assigned_map_link", "")
                    body = f"""<html><body style="font-family:Arial,sans-serif;">
                    <h2 style="color:#0c3c60;">Accommodation Details - {event.get('title','')}</h2>
                    <p>Dear {reg.get('name','')},</p>
                    <p>Your accommodation: <strong>{loc_type} - {location}, Room {room}</strong></p>
                    {"<p>Map: <a href='" + map_link + "'>" + map_link + "</a></p>" if map_link else ""}
                    <p>Event: {event.get('date','')} - {event.get('end_date','')} at {event.get('venue','')}</p>
                    <p>Regards, IDSEA Team</p><p style="color:#c4b5fd;font-size:10px;font-style:italic;margin-top:16px;">Developed by ANIMitra Softwares — Engineering the Future of Animal Health</p></body></html>"""
                    msg = MIMEMultipart("alternative")
                    msg["Subject"] = f"Accommodation Details - {event.get('title','')}"
                    msg["From"] = smtp.get("from_email", smtp["smtp_user"])
                    msg["To"] = reg.get("email", "")
                    msg.attach(MIMEText(body, "html"))
                    server.send_message(msg)
                    await db.event_registrations.update_one({"id": reg["id"]}, {"$set": {"accommodation_notified": True}})
                    sent += 1
                except:
                    errors += 1
            server.quit()
        except Exception as e:
            return {"message": f"SMTP error: {str(e)}", "sent": sent}

    return {"message": f"Sent to {sent} registrants ({errors} errors)", "sent": sent, "errors": errors}


# =================== ADMIN NEWS ROUTES ===================

@api_router.get("/admin/news")
async def admin_get_news(admin=Depends(get_current_admin)):
    return await db.news.find({}, {"_id": 0}).sort("published_date", -1).to_list(200)


@api_router.post("/admin/news")
async def admin_create_news(data: NewsCreate, admin=Depends(get_current_admin)):
    news_item = News(**data.model_dump())
    await db.news.insert_one(news_item.model_dump())
    return news_item.model_dump()


@api_router.put("/admin/news/{news_id}")
async def admin_update_news(news_id: str, data: NewsCreate, admin=Depends(get_current_admin)):
    await db.news.update_one({"id": news_id}, {"$set": data.model_dump()})
    return {"message": "News updated"}


@api_router.delete("/admin/news/{news_id}")
async def admin_delete_news(news_id: str, admin=Depends(get_current_admin)):
    await db.news.delete_one({"id": news_id})
    return {"message": "News deleted"}


# =================== ADMIN GALLERY ROUTES ===================

@api_router.get("/admin/gallery/albums")
async def admin_get_albums(admin=Depends(get_current_admin)):
    albums = await db.gallery_albums.find({}, {"_id": 0}).to_list(100)
    for album in albums:
        photos = await db.gallery_photos.find({"album_id": album["id"]}, {"_id": 0}).to_list(100)
        album["photos"] = photos
        album["photo_count"] = len(photos)
    return albums


@api_router.post("/admin/gallery/albums")
async def admin_create_album(data: GalleryAlbumCreate, admin=Depends(get_current_admin)):
    album = GalleryAlbum(**data.model_dump())
    await db.gallery_albums.insert_one(album.model_dump())
    return album.model_dump()


@api_router.put("/admin/gallery/albums/{album_id}")
async def admin_update_album(album_id: str, data: GalleryAlbumCreate, admin=Depends(get_current_admin)):
    await db.gallery_albums.update_one({"id": album_id}, {"$set": data.model_dump()})
    return {"message": "Album updated"}


@api_router.delete("/admin/gallery/albums/{album_id}")
async def admin_delete_album(album_id: str, admin=Depends(get_current_admin)):
    await db.gallery_albums.delete_one({"id": album_id})
    await db.gallery_photos.delete_many({"album_id": album_id})
    return {"message": "Album deleted"}


@api_router.get("/admin/gallery/photos/{album_id}")
async def admin_get_photos(album_id: str, admin=Depends(get_current_admin)):
    return await db.gallery_photos.find({"album_id": album_id}, {"_id": 0}).to_list(200)


@api_router.post("/admin/gallery/photos")
async def admin_add_photo(data: GalleryPhotoCreate, admin=Depends(get_current_admin)):
    photo = GalleryPhoto(**data.model_dump())
    await db.gallery_photos.insert_one(photo.model_dump())
    album = await db.gallery_albums.find_one({"id": data.album_id})
    if album and not album.get("cover_image"):
        await db.gallery_albums.update_one({"id": data.album_id}, {"$set": {"cover_image": data.image_url}})
    return photo.model_dump()


@api_router.delete("/admin/gallery/photos/{photo_id}")
async def admin_delete_photo(photo_id: str, admin=Depends(get_current_admin)):
    await db.gallery_photos.delete_one({"id": photo_id})
    return {"message": "Photo deleted"}


# =================== ADMIN PUBLICATIONS ===================

@api_router.get("/admin/publications")
async def admin_get_publications(admin=Depends(get_current_admin)):
    return await db.publications.find({}, {"_id": 0}).to_list(200)


@api_router.post("/admin/publications")
async def admin_create_publication(data: PublicationCreate, admin=Depends(get_current_admin)):
    pub = Publication(**data.model_dump())
    await db.publications.insert_one(pub.model_dump())
    return pub.model_dump()


@api_router.put("/admin/publications/{pub_id}")
async def admin_update_publication(pub_id: str, data: PublicationCreate, admin=Depends(get_current_admin)):
    await db.publications.update_one({"id": pub_id}, {"$set": data.model_dump()})
    return {"message": "Publication updated"}


@api_router.delete("/admin/publications/{pub_id}")
async def admin_delete_publication(pub_id: str, admin=Depends(get_current_admin)):
    await db.publications.delete_one({"id": pub_id})
    return {"message": "Publication deleted"}


# =================== ADMIN EXECUTIVE ===================

@api_router.get("/admin/executive")
async def admin_get_executive(category: Optional[str] = None, admin=Depends(get_current_admin)):
    query = {}
    if category:
        query["category"] = category
    return await db.executive_committee.find(query, {"_id": 0}).sort("order", 1).to_list(100)


@api_router.post("/admin/executive")
async def admin_create_executive(data: ExecutiveCreate, admin=Depends(get_current_admin)):
    exec_member = ExecutiveCommittee(**data.model_dump())
    await db.executive_committee.insert_one(exec_member.model_dump())
    return exec_member.model_dump()


@api_router.put("/admin/executive/{exec_id}")
async def admin_update_executive(exec_id: str, data: ExecutiveCreate, admin=Depends(get_current_admin)):
    await db.executive_committee.update_one({"id": exec_id}, {"$set": data.model_dump()})
    return {"message": "Updated"}


@api_router.delete("/admin/executive/{exec_id}")
async def admin_delete_executive(exec_id: str, admin=Depends(get_current_admin)):
    await db.executive_committee.delete_one({"id": exec_id})
    return {"message": "Deleted"}


# =================== ADMIN EMAIL ===================

@api_router.post("/admin/email/send")
async def admin_send_email(data: EmailRequest, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    recipients = list(data.recipients)
    if data.recipient_group != "custom":
        query: dict = {"status": "approved"}
        if data.recipient_group != "all":
            plan = await enabled_plan(data.recipient_group)
            query["membership_type"] = await membership_filter_value(plan["key"])
        members = await db.members.find(query, {"email": 1, "_id": 0}).to_list(None)
        recipients = [m["email"] for m in members if m.get("email")]
    log_id = str(uuid.uuid4())
    log = {
        "id": log_id,
        "subject": data.subject,
        "body": data.body[:300],
        "recipients_count": len(recipients),
        "recipient_group": data.recipient_group,
        "sent_by": admin["email"],
        "created_at": now_iso(),
        "sent_at": "",
        "status": "sending"
    }
    await db.email_logs.insert_one(log)
    smtp_settings = await db.smtp_settings.find_one({}, {"_id": 0})

    async def _send_and_update():
        try:
            success = send_email_smtp(recipients, data.subject, data.body, smtp_settings)
            if success:
                await db.email_logs.update_one({"id": log_id}, {"$set": {"status": "sent", "sent_at": now_iso()}})
            else:
                await db.email_logs.update_one({"id": log_id}, {"$set": {"status": "failed", "error": "SMTP send returned False"}})
        except Exception as e:
            await db.email_logs.update_one({"id": log_id}, {"$set": {"status": "failed", "error": str(e)[:200]}})

    background_tasks.add_task(_send_and_update)
    return {"message": f"Email sending to {len(recipients)} recipients", "log_id": log_id}


@api_router.get("/admin/email/logs")
async def admin_get_email_logs(admin=Depends(get_current_admin)):
    logs = await db.email_logs.find({}, {"_id": 0}).sort("sent_at", -1).to_list(100)
    return logs


# =================== PAYMENTS ===================

async def approved_member_counts():
    plans=await membership_catalogue_all()
    counts={p.get("label") or p["key"]:0 for p in plans if p.get("enabled")}
    rows=await db.members.aggregate([{"$match":{"status":"approved"}},{"$group":{"_id":"$membership_type","count":{"$sum":1}}}]).to_list(None)
    for row in rows:
        plan=resolve_membership_plan(row["_id"],plans) or {}
        name=plan.get("label") or row["_id"] or "Other"
        counts[name]=counts.get(name,0)+row["count"]
    return counts


async def sync_event_membership(reg_id, status):
    if not reg_id:
        return
    reg = await db.event_registrations.find_one({"id":reg_id,"wants_membership":True},{"_id":0})
    if not reg:
        return
    await db.members.update_one({"source_registration_id":reg_id},
        {"$set":{"payment_status":status,"payment_currency":reg.get("currency","INR"),
            "event_membership_fee":reg.get("membership_fee",0),"updated_at":now_iso()}})


async def sync_receipt(receipt, status):
    if receipt.get("event_registration_id"):
        rid = receipt["event_registration_id"]
        await db.event_registrations.update_one({"id":rid},{"$set":{"payment_status":status}})
        await sync_event_membership(rid,status)
    elif receipt.get("member_id"):
        await db.members.update_one({"id":receipt["member_id"]},{"$set":{
            "payment_status":status,"amount_paid":receipt["amount"] if status=="paid" else 0,
            "payment_currency":receipt.get("currency","INR"),"updated_at":now_iso()}})


async def validate_membership_payment(member_id, membership_type, currency, amount):
    if not member_id:
        raise HTTPException(400, "Save your membership application before paying")
    member = await db.members.find_one({"id": member_id}, {"_id": 0})
    if not member:
        raise HTTPException(404, "Membership application not found")
    if member.get("source_registration_id"):
        raise HTTPException(409,"Membership is billed with event registration")
    if member.get("payment_status") in ("paid", "verification_pending", "refunded", "complimentary"):
        raise HTTPException(409, "Payment is already paid or awaiting verification")
    actual_type = member.get("membership_type")
    if membership_type and membership_type != actual_type:
        raise HTTPException(400, "Membership plan does not match application")
    plan = await enabled_plan(actual_type)
    if currency not in ("INR", "USD") or (currency == "USD" and not international_plan(plan)):
        raise HTTPException(400, "Currency is not available for this membership")
    expected = float(plan.get("fee_usd" if currency == "USD" else "fee_inr") or 0)
    if not (expected > 0 and amount > 0 and round(amount * 100) == round(expected * 100)):
        raise HTTPException(400, "Payment amount does not match the configured membership fee")
    return expected


async def validate_event_payment(registration_id,email,currency,amount,access_token):
    if not registration_id:
        raise HTTPException(400,"Save your event registration before paying")
    registration=await db.event_registrations.find_one({"id":registration_id},{"_id":0})
    if not registration or str(registration.get("email") or "").strip().lower()!=str(email or "").strip().lower():
        raise HTTPException(404,"Registration not found")
    await require_event_token(access_token,registration["event_id"],"payment",registration_id)
    if registration.get("payment_status") in ("paid","verification_pending","refunded","complimentary"):
        raise HTTPException(409,"Registration payment is already processed or awaiting verification")
    expected_currency=registration.get("currency") or ("USD" if registration.get("registration_category")=="international" else "INR")
    expected=event_fee_value(registration.get("total_amount",0))
    if currency!=expected_currency or expected<=0 or event_fee_value(amount)!=expected:
        raise HTTPException(400,"Amount or currency does not match the saved registration")
    return expected

@api_router.post("/payments/create-order")
async def create_payment_order(data: PaymentOrder):
    if data.purpose not in ("membership","event_registration"):
        raise HTTPException(400,"Unsupported payment purpose")
    if data.event_registration_id or data.purpose=="event_registration":
        if data.purpose!="event_registration":
            raise HTTPException(400,"Invalid event payment purpose")
        data.amount=await validate_event_payment(data.event_registration_id,data.member_email,data.currency,data.amount,data.event_access_token)
        # Event payment must never update an unrelated membership record.
        data.member_id=""
    elif data.purpose == "membership":
        data.amount = await validate_membership_payment(data.member_id, data.membership_type, data.currency, data.amount)
    payment = Payment(
        member_id=data.member_id,
        member_name=data.member_name,
        member_email=data.member_email,
        membership_type=data.membership_type,
        event_registration_id=data.event_registration_id,
        purpose=data.purpose,
        amount=data.amount,
        currency=data.currency
    )
    razorpay_order_id = ""
    rzp_client, key_id = await get_razorpay_client_async()
    if rzp_client:
        try:
            order = rzp_client.order.create({
                "amount": round(data.amount * 100),
                "currency": data.currency,
                "payment_capture": 1,
                "receipt": f"rcpt_{payment.id[:20]}"
            })
            razorpay_order_id = order["id"]
            payment.razorpay_order_id = razorpay_order_id
        except Exception as e:
            logging.error(f"Razorpay error: {e}")
    await db.payments.insert_one(payment.model_dump())
    result = payment.model_dump()
    result.pop("_id", None)
    return {
        "payment_id": payment.id,
        "razorpay_order_id": razorpay_order_id,
        "amount": data.amount,
        "currency": data.currency,
        "key_id": key_id
    }


@api_router.post("/payments/verify")
async def verify_payment(data: PaymentVerify):
    _, key_secret = await get_effective_razorpay_keys()
    if not key_secret:
        raise HTTPException(503, "Payment verification is unavailable")
    stored = await db.payments.find_one({"id": data.payment_id}, {"_id": 0})
    if not stored or stored.get("razorpay_order_id") != data.razorpay_order_id or stored.get("payment_method") != "razorpay":
        raise HTTPException(400, "Payment order does not match")
    if key_secret:
        msg = f"{data.razorpay_order_id}|{data.razorpay_payment_id}"
        expected = hmac.new(
            key_secret.encode('utf-8'),
            msg.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, data.razorpay_signature):
            raise HTTPException(status_code=400, detail="Payment verification failed")
    if stored.get("status") == "refunded":
        raise HTTPException(409,"Refund already recorded")
    if stored.get("status") == "paid":
        if stored.get("razorpay_payment_id") == data.razorpay_payment_id:
            return {"message": "Payment already verified", "status": "paid"}
        raise HTTPException(409, "Payment already verified")
    rzp_client, _ = await get_razorpay_client_async()
    if not rzp_client:
        raise HTTPException(503, "Payment verification is unavailable")
    try:
        gateway_payment = await asyncio.to_thread(rzp_client.payment.fetch, data.razorpay_payment_id)
    except Exception:
        raise HTTPException(502, "Unable to confirm payment with Razorpay")
    if (gateway_payment.get("order_id") != data.razorpay_order_id
        or gateway_payment.get("amount") != round(float(stored["amount"]) * 100)
        or gateway_payment.get("currency") != stored.get("currency", "INR")
        or gateway_payment.get("status") != "captured"):
        raise HTTPException(400, "Payment has not been captured for the correct amount and currency")
    captured = await db.payments.update_one(
        {"id": data.payment_id, "status":stored.get("status")},
        {"$set": {"razorpay_payment_id": data.razorpay_payment_id, "status": "paid"}}
    )
    if not captured.modified_count:
        raise HTTPException(409,"Payment already processed. Refresh the status.")
    payment = await db.payments.find_one({"id": data.payment_id}, {"_id": 0})
    if payment:
        await sync_receipt(payment,"paid")
        if payment.get("member_id"):
            await db.members.update_one(
                {"id": payment["member_id"]},
                {"$set": {"payment_status": "paid", "amount_paid": payment["amount"]}}
            )
            # WhatsApp: Payment received for membership
            member = await db.members.find_one({"id": payment["member_id"]}, {"_id": 0})
            if member and member.get("phone"):
                await send_whatsapp_notification(member["phone"], "payment_received", {
                    "name": _full_name(member), "amount": str(payment.get("amount", 0)),
                    "reference": data.razorpay_payment_id,
                })
        if payment.get("event_registration_id"):
            await db.event_registrations.update_one(
                {"id": payment["event_registration_id"]},
                {"$set": {"payment_status": "paid", "payment_mode": "razorpay"}}
            )
            # WhatsApp: Event payment confirmed
            reg = await db.event_registrations.find_one({"id": payment["event_registration_id"]}, {"_id": 0})
            if reg and reg.get("phone"):
                event = await db.events.find_one({"id": reg.get("event_id", "")}, {"_id": 0})
                await send_whatsapp_notification(reg["phone"], "event_payment_confirmed", {
                    "name": reg.get("name", ""), "event_title": event.get("title", "") if event else "",
                    "amount": str(payment.get("amount", 0)), "transaction_id": data.razorpay_payment_id,
                    "registration_id": reg.get("id", ""),
                })
    return {"message": "Payment verified", "status": "paid"}


@api_router.post("/payments/submit-utr")
async def submit_utr_payment(data: dict):
    utr = data.get("utr_number", "").strip().upper()
    payment_method = data.get("payment_method", "upi")
    amount = float(data.get("amount", 0))
    purpose = data.get("purpose", "membership")
    if purpose not in ("membership","event_registration"):
        raise HTTPException(400,"Unsupported payment purpose")
    if not utr:
        raise HTTPException(status_code=400, detail="UTR number is required")

    if data.get("event_registration_id") or purpose=="event_registration":
        if purpose!="event_registration" or not data.get("event_registration_id"):
            raise HTTPException(400,"Invalid event payment purpose")
        reg=await db.event_registrations.find_one({"id":data["event_registration_id"]},{"_id":0,"event_id":1,"email":1})
        if not reg or str(reg.get("email") or "").strip().lower()!=str(data.get("email") or "").strip().lower():
            raise HTTPException(404,"Registration not found")
        await require_event_token(data.get("event_access_token"),reg["event_id"],"payment",data["event_registration_id"])
        data["member_id"]=""
    # Check for duplicate UTR
    existing = await db.payments.find_one({"utr_number": utr}, {"_id": 0})
    if existing:
        same_application = (bool(data.get("member_id") or data.get("event_registration_id")) and existing.get("member_id", "") == data.get("member_id", "")
            and existing.get("event_registration_id", "") == data.get("event_registration_id", "")
            and str(existing.get("member_email") or "").lower() == str(data.get("email", "")).lower())
        if same_application and existing.get("status") in ("verification_pending", "paid"):
            return {"message": "Payment already submitted", "duplicate": True, "status": existing["status"]}
        raise HTTPException(409, "Transaction reference already submitted; contact IDSEA")
    if payment_method not in ("upi", "bank_transfer"):
        raise HTTPException(400, "Invalid manual payment method")
    if data.get("currency", "INR") != "INR":
        raise HTTPException(400, "UPI and domestic bank transfer require INR")
    if data.get("event_registration_id") or purpose=="event_registration":
        if purpose!="event_registration":
            raise HTTPException(400,"Invalid event payment purpose")
        amount=await validate_event_payment(data.get("event_registration_id"),data.get("email"),"INR",amount,data.get("event_access_token"))
        data["member_id"]=""
    elif purpose == "membership":
        amount = await validate_membership_payment(data.get("member_id"), data.get("membership_type"), "INR", amount)

    payment = Payment(
        member_id=data.get("member_id", ""),
        member_name=data.get("name", ""),
        member_email=data.get("email", ""),
        membership_type=data.get("membership_type", ""),
        event_registration_id=data.get("event_registration_id", ""),
        purpose=purpose,
        amount=amount,
        currency="INR",
        payment_method=payment_method,
        utr_number=utr,
        status="verification_pending"
    )
    await db.payments.insert_one(payment.model_dump())

    if data.get("event_registration_id"):
        await db.event_registrations.update_one(
            {"id": data["event_registration_id"]},
            {"$set": {"payment_status": "verification_pending", "payment_mode": payment_method}}
        )
    if data.get("member_id"):
        await db.members.update_one(
            {"id": data["member_id"], "payment_status": {"$ne": "paid"}},
            {"$set": {"payment_status": "verification_pending"}}
        )

    result = payment.model_dump()
    result.pop("_id", None)
    await sync_event_membership(payment.event_registration_id,"verification_pending")
    return {"message": "Payment submitted for verification", "payment": result}


@api_router.get("/payments/upi-qr")
async def generate_upi_qr(amount: float, name: str = "IDSEA"):
    settings = await db.payment_settings.find_one({}, {"_id": 0})
    if not settings or not settings.get("upi_ids"):
        raise HTTPException(status_code=400, detail="UPI not configured")
    upi_id = settings["upi_ids"][0].get("upi_id", "")
    if not upi_id:
        raise HTTPException(status_code=400, detail="UPI ID not set")

    upi_url = f"upi://pay?pa={upi_id}&pn={name}&am={amount}&cu=INR"
    qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=8, border=2)
    qr.add_data(upi_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0c3c60", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    img_b64 = base64.b64encode(buf.getvalue()).decode()
    return {"qr_image": f"data:image/png;base64,{img_b64}", "upi_url": upi_url, "upi_id": upi_id, "amount": amount}


@api_router.get("/public/payment-settings")
async def get_public_payment_settings():
    settings = await db.payment_settings.find_one({}, {"_id": 0})
    key_id, key_secret = await get_effective_razorpay_keys()
    if not settings:
        return {"bank_accounts": [], "upi_ids": [], "razorpay_enabled": bool(key_id and key_secret),
                "methods_enabled": {"razorpay": bool(key_id), "upi": True, "bank_transfer": True}}
    methods = settings.get("methods_enabled", {"razorpay": True, "upi": True, "bank_transfer": True})
    rzp_configured = bool(key_id and key_secret)
    return {
        "bank_accounts": settings.get("bank_accounts", []) if methods.get("bank_transfer", True) else [],
        "upi_ids": [{"upi_id": u.get("upi_id", ""), "name": u.get("name", "")} for u in settings.get("upi_ids", [])] if methods.get("upi", True) else [],
        "razorpay_enabled": rzp_configured and methods.get("razorpay", True),
        "methods_enabled": methods
    }


# =================== ADMIN PAYMENT SETTINGS ===================

@api_router.get("/admin/payment-settings")
async def admin_get_payment_settings(admin=Depends(get_current_admin)):
    settings = await db.payment_settings.find_one({}, {"_id": 0})
    key_id, key_secret = await get_effective_razorpay_keys()
    if not settings:
        settings = {"bank_accounts": [], "upi_ids": []}
    settings["razorpay_key_id"] = settings.get("razorpay_key_id", "") or RAZORPAY_KEY_ID
    settings["razorpay_configured"] = bool(key_id and key_secret)
    if "methods_enabled" not in settings:
        settings["methods_enabled"] = {"razorpay": True, "upi": True, "bank_transfer": True}
    # Mask secret for display
    settings["razorpay_key_secret_masked"] = ("*" * 20 + key_secret[-4:]) if key_secret else ""
    return settings


@api_router.put("/admin/payment-settings")
async def admin_update_payment_settings(data: dict, admin=Depends(get_current_admin)):
    update = {
        "bank_accounts": data.get("bank_accounts", []),
        "upi_ids": data.get("upi_ids", []),
        "methods_enabled": data.get("methods_enabled", {"razorpay": True, "upi": True, "bank_transfer": True}),
    }
    # Store Razorpay keys in DB if provided
    if data.get("razorpay_key_id"):
        update["razorpay_key_id"] = data["razorpay_key_id"]
    if data.get("razorpay_key_secret") and not data["razorpay_key_secret"].startswith("*"):
        update["razorpay_key_secret"] = data["razorpay_key_secret"]
    await db.payment_settings.update_one({}, {"$set": update}, upsert=True)
    return {"message": "Payment settings updated"}


@api_router.put("/admin/payments/{payment_id}/verify-utr")
async def admin_verify_utr(payment_id: str, data: dict, admin=Depends(get_current_admin)):
    check_permission(admin,"payments")
    action = data.get("action", "approve")
    payment = await db.payments.find_one({"id": payment_id}, {"_id": 0})
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")

    if payment.get("status")!="verification_pending":
        raise HTTPException(409,"This payment is no longer waiting for verification")
    if action not in ("approve","reject"):
        raise HTTPException(400,"Invalid payment action")
    status = "paid" if action=="approve" else "rejected"
    result = await db.payments.update_one({"id":payment_id,"status":"verification_pending"},{"$set":{"status":status}})
    if not result.modified_count:
        raise HTTPException(409,"Already reviewed")
    await sync_receipt(payment,status)
    await record_member_action(admin,"payment-"+action,payment_id)
    if action == "approve":
        if payment.get("member_id"):
            await db.members.update_one({"id": payment["member_id"]}, {"$set": {"payment_status": "paid", "amount_paid": payment["amount"]}})
            # WhatsApp: Payment received
            member = await db.members.find_one({"id": payment["member_id"]}, {"_id": 0})
            if member and member.get("phone"):
                await send_whatsapp_notification(member["phone"], "payment_received", {
                    "name": _full_name(member), "amount": str(payment.get("amount", 0)),
                    "reference": payment.get("utr_number", payment_id[:8]),
                })
        if payment.get("event_registration_id"):
            await db.event_registrations.update_one({"id": payment["event_registration_id"]}, {"$set": {"payment_status": "paid"}})
            # WhatsApp: Event payment confirmed
            reg = await db.event_registrations.find_one({"id": payment["event_registration_id"]}, {"_id": 0})
            if reg and reg.get("phone"):
                event = await db.events.find_one({"id": reg.get("event_id", "")}, {"_id": 0})
                await send_whatsapp_notification(reg["phone"], "event_payment_confirmed", {
                    "name": reg.get("name", ""), "event_title": event.get("title", "") if event else "",
                    "amount": str(payment.get("amount", 0)),
                    "transaction_id": payment.get("utr_number", payment_id[:8]),
                    "registration_id": reg.get("id", ""),
                })
        return {"message": "Payment approved"}
    else:
        return {"message": "Payment rejected"}


@api_router.put("/admin/payments/{payment_id}")
async def admin_update_payment(payment_id: str, data: dict, admin=Depends(get_current_admin)):
    check_permission(admin,"payments")
    payment = await db.payments.find_one({"id": payment_id}, {"_id": 0})
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    if payment.get("refund_status") in REFUND_LOCKED:
        raise HTTPException(409,"Resolve the refund before changing this payment")
    update = {}
    for field in ["utr_number", "notes", "member_name", "member_email", "amount", "payment_method"]:
        if field in data:
            update[field] = data[field]
    if "amount" in update:
        update["amount"] = float(update["amount"])
        if not 0<update["amount"]<1e10:
            raise HTTPException(400,"Enter a positive amount")
        if payment.get("razorpay_order_id") and update["amount"] != payment["amount"]:
            raise HTTPException(409,"Gateway amounts cannot be edited")
    if update:
        await db.payments.update_one({"id": payment_id}, {"$set": update})
    if "amount" in update and payment.get("status")=="paid":
        await sync_receipt({**payment,**update},"paid")
    return {"message": "Payment updated"}


@api_router.delete("/admin/payments/{payment_id}")
async def admin_delete_payment(payment_id: str, admin=Depends(get_current_admin)):
    check_permission(admin,"payments")
    payment = await db.payments.find_one({"id": payment_id}, {"_id": 0})
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    if payment.get("refund_status") in REFUND_LOCKED:
        raise HTTPException(409,"Resolve the refund before changing this payment")
    await db.payments.delete_one({"id": payment_id})
    if payment.get("member_id") or payment.get("event_registration_id"):
        field = "event_registration_id" if payment.get("event_registration_id") else "member_id"
        previous = await db.payments.find_one({field: payment[field],"status":{"$in":["paid","verification_pending"]}},sort=[("created_at",-1)])
        await sync_receipt(previous or payment,previous["status"] if previous else "pending")
    return {"message": "Payment deleted"}


REFUND_LOCKED = ("submitting", "pending", "review")


async def gateway_refund(payment, data, admin):
    if admin.get("role") != "super_admin":
        raise HTTPException(403, "Only Super Admin can issue or reconcile a gateway refund")
    pid = payment["id"]
    gateway_id = payment.get("razorpay_payment_id","")
    order = payment.get("razorpay_order_id","")
    amount = round(float(payment["amount"])*100)
    currency = payment.get("currency","INR")
    if not (order and payment.get("payment_method")=="razorpay" and re.fullmatch(r"pay_[a-zA-Z0-9]+",gateway_id) and amount>0):
        raise HTTPException(409, "This receipt is not a verified gateway payment")
    key,secret=await get_effective_razorpay_keys()
    if not key or not secret:
        raise HTTPException(503,"Gateway unavailable")
    creating = data.get("mode")=="gateway"
    refund_id=payment.get("gateway_refund_id") or str(data.get("reference","")).strip()
    if creating and (data.get("confirm")!=gateway_id or data.get("amount_minor")!=amount or data.get("currency")!=currency):
        raise HTTPException(400,"Confirm the original payment ID, amount and currency")
    if not creating and not re.fullmatch(r"rfnd_[A-Za-z0-9]+",refund_id):
        raise HTTPException(400,"Enter the Razorpay refund ID to check its status")
    locked=False
    try:
        async with httpx.AsyncClient(base_url="https://api.razorpay.com/v1/",auth=(key,secret),timeout=20) as gateway:
            if creating:
                original=await gateway.get("payments/"+gateway_id)
                original.raise_for_status()
                remote=original.json()
                if (remote.get("order_id")!=order or remote.get("amount")!=amount or remote.get("currency")!=currency
                        or remote.get("status")!="captured" or remote.get("amount_refunded",0)!=0):
                    raise HTTPException(409,"Check the original payment and any previous refunds in Razorpay")
                claim=await db.payments.update_one({"id":pid,"status":"paid","amount":payment["amount"],
                    "refund_status":{"$nin":list(REFUND_LOCKED)}},{"$set":{"refund_status":"submitting",
                    "refund_requested_by":admin["id"],"refund_requested_at":now_iso()}})
                if not claim.modified_count:
                    raise HTTPException(409,"Already requested. Check status instead")
                locked=True
                response=await gateway.post("payments/"+gateway_id+"/refund",
                    json={"amount":amount,"speed":"normal","receipt":pid[:36]})
            else:
                response=await gateway.get("refunds/"+refund_id)
            response.raise_for_status()
            refund=response.json()
            if (refund.get("payment_id")!=gateway_id or refund.get("amount")!=amount
                    or refund.get("currency")!=currency or not refund.get("id")
                    or refund.get("status") not in ("processed","failed","pending")):
                raise ValueError("Unexpected refund details")
    except HTTPException:
        raise
    except Exception:
        if locked:
            await db.payments.update_one({"id":pid,"refund_status":"submitting"},{"$set":{"refund_status":"review"}})
        raise HTTPException(502,"Cannot confirm refund. Check the gateway before reconciling by refund ID.")
    status=refund["status"]
    changes={"gateway_refund_id":refund["id"],"refund_status":status,"refund_checked_at":now_iso()}
    if status=="processed":
        changes.update(status="refunded",refund_date=now_iso())
    result=await db.payments.update_one({"id":pid,"status":"paid"},{"$set":changes})
    if result.matched_count and status=="processed":
        await sync_receipt(payment,"refunded")
    await record_member_action(admin,"gateway-refund-"+status,pid)
    return {"message":"Razorpay refund "+status,"reference":refund["id"]}



@api_router.post("/admin/payments/{payment_id}/refund")
async def admin_refund_payment(payment_id: str, data: dict, admin=Depends(get_current_admin)):
    check_permission(admin,"payments")
    payment = await db.payments.find_one({"id": payment_id}, {"_id": 0})
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    if payment.get("status")!="paid":
        raise HTTPException(409,"Only paid receipts can be marked refunded")
    if data.get("mode") in ("gateway","check"):
        return await gateway_refund(payment,data,admin)
    if payment.get("razorpay_order_id") or payment.get("refund_status") in REFUND_LOCKED:
        raise HTTPException(409,"Reconcile this receipt with Razorpay using its refund ID")
    if data.get("external_confirmation") is not True or not str(data.get("notes") or "").strip():
        raise HTTPException(400,"Confirm the external refund and enter its reference")
    refund_notes = data.get("notes", "")
    await db.payments.update_one({"id": payment_id}, {"$set": {
        "status": "refunded", "refund_status": "completed",
        "refund_date": now_iso(), "notes": refund_notes
    }})
    if payment.get("event_registration_id"):
        await db.event_registrations.update_one({"id": payment["event_registration_id"]}, {"$set": {"payment_status": "refunded"}})
    if payment.get("member_id"):
        await db.members.update_one({"id": payment["member_id"]}, {"$set": {"payment_status": "refunded"}})
    await sync_receipt(payment,"refunded")
    await record_member_action(admin,"external-refund",payment_id)
    return {"message": "External refund recorded"}


@api_router.get("/admin/payments")
async def admin_get_payments(admin=Depends(get_current_admin)):
    check_permission(admin,"payments")
    return await db.payments.find({}, {"_id": 0}).sort("created_at", -1).to_list(None)


@api_router.post("/admin/payments/manual")
async def admin_add_manual_payment(data: dict, admin=Depends(get_current_admin)):
    check_permission(admin,"payments")
    currency=data.get("currency","INR")
    if currency not in ("INR","USD") or not 0<float(data.get("amount") or 0)<1e10:
        raise HTTPException(400,"Enter a valid currency and positive amount")
    data["utr_number"]=str(data.get("utr_number") or "").strip().upper()
    if data.get("utr_number") and await db.payments.find_one({"utr_number":data["utr_number"]}):
        raise HTTPException(409,"Duplicate payment reference")
    if data.get("purpose","membership")!="membership":
        data["member_id"]=""
        rid=str(data.get("event_registration_id","")).strip()
        event_receipt=await db.event_registrations.find_one({"id":rid})
        if not event_receipt or event_receipt.get("payment_status") in ("paid","verification_pending","complimentary"):
            raise HTTPException(409,"Enter a valid unpaid event registration ID")
        if currency!=event_receipt.get("currency","INR") or round(float(data["amount"])*100)!=round(event_receipt["total_amount"]*100):
            raise HTTPException(409,"Payment does not match the event registration")
        data.update(event_registration_id=rid,member_name=event_receipt.get("name",""),member_email=event_receipt["email"])
    else:
        data["event_registration_id"]=""
    if data.get("member_id"):
        m=await db.members.find_one({"id":data["member_id"]})
        if not m or m.get("source_registration_id") or m.get("payment_status") in ("paid","verification_pending"):
            raise HTTPException(409,"Check linked membership and existing receipts")
        data["membership_type"]=m["membership_type"]
        data["member_email"]=m["email"]
        data["member_name"]=_full_name(m)
    method = data.get("payment_method", "manual")
    status = "paid" if method in ["manual", "razorpay"] else "verification_pending"
    payment = Payment(currency=currency,
        member_id=data.get("member_id", ""),
        member_name=data.get("member_name", ""),
        member_email=data.get("member_email", ""),
        membership_type=data.get("membership_type", ""),
        event_registration_id=data.get("event_registration_id", ""),
        purpose=data.get("purpose", "membership"),
        amount=float(data.get("amount", 0)),
        payment_method=method,
        utr_number=data.get("utr_number", ""),
        razorpay_payment_id=data.get("utr_number", "") if method == "razorpay" else "",
        status=status,
        notes=data.get("notes", "")
    )
    await db.payments.insert_one(payment.model_dump())
    await sync_receipt(payment.model_dump(), status)
    await record_member_action(admin,"manual-payment",payment.id)
    result = payment.model_dump()
    result.pop("_id", None)
    return result


# =================== REPORTS & DASHBOARD ===================

@api_router.get("/admin/reports/stats")
async def admin_reports_stats(admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    total_members = await db.members.count_documents({})
    approved = await db.members.count_documents({"status": "approved"})
    pending = await db.members.count_documents({"status": "pending"})
    start_of_month = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
    new_month = await db.members.count_documents({"created_at": {"$gte": start_of_month}})
    totals = await db.payments.aggregate([{"$match":{"status":"paid"}},
        {"$group":{"_id":{"$ifNull":["$currency","INR"]},"amount":{"$sum":"$amount"}}}]).to_list(None)
    revenue = {r["_id"]:r["amount"] for r in totals}
    type_counts = await approved_member_counts()
    pipeline = [{"$match":{"status":"approved","state":{"$nin":["",None]}}},
                {"$group":{"_id":"$state","count":{"$sum":1}}},{"$sort":{"count":-1}},{"$limit":10}]
    state_stats = await db.members.aggregate(pipeline).to_list(10)
    state_stats = [{"state": s["_id"], "count": s["count"]} for s in state_stats if s["_id"]]
    return {
        "total_members": total_members,
        "approved_members": approved,
        "pending_members": pending,
        "new_this_month": new_month,
        "total_revenue": revenue.get("INR",0), "revenue_by_currency":revenue,
        "membership_types": type_counts,
        "events": {
            "total": await db.events.count_documents({}),
            "upcoming": await db.events.count_documents({"status": "upcoming"})
        },
        "state_stats": state_stats
    }


@api_router.get("/admin/dashboard")
async def admin_dashboard(admin=Depends(get_current_admin)):
    total_members = await db.members.count_documents({})
    pending_approvals = await db.members.count_documents({"status": "pending"})
    start_of_month = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
    new_this_month = await db.members.count_documents({"created_at": {"$gte": start_of_month}})
    upcoming_events = await db.events.count_documents({"status": "upcoming"})
    recent_members = await db.members.find({}, {"_id": 0, "name": 1, "membership_type": 1, "status": 1, "created_at": 1, "email": 1}).sort("created_at", -1).to_list(5)
    recent_payments = await db.payments.find({}, {"_id": 0, "currency":1, "member_name": 1, "amount": 1, "status": 1, "created_at": 1, "membership_type": 1}).sort("created_at", -1).to_list(5)
    return {
        "total_members": total_members,
        "pending_approvals": pending_approvals,
        "new_this_month": new_this_month,
        "upcoming_events": upcoming_events,
        "recent_members": recent_members,
        "recent_payments": recent_payments
    }


# =================== CMS ===================

@api_router.get("/admin/cms")
async def admin_get_cms(admin=Depends(get_current_admin)):
    settings = await db.cms_settings.find_one({}, {"_id": 0})
    return settings or {}


@api_router.put("/admin/cms")
async def admin_update_cms(data: CMSSettings, admin=Depends(get_current_admin)):
    settings_dict = data.model_dump()
    settings_dict["updated_at"] = now_iso()
    await db.cms_settings.update_one({}, {"$set": settings_dict}, upsert=True)
    return {"message": "CMS updated"}


@api_router.get("/admin/page-content/{page}")
async def admin_get_page_content(page: str, admin=Depends(get_current_admin)):
    doc = await db.page_contents.find_one({"page": page}, {"_id": 0})
    return doc.get("content", {}) if doc else {}


@api_router.put("/admin/page-content/{page}")
async def admin_update_page_content(page: str, data: dict, admin=Depends(get_current_admin)):
    await db.page_contents.update_one(
        {"page": page},
        {"$set": {"page": page, "content": data, "updated_at": now_iso()}},
        upsert=True
    )
    return {"message": f"Page content for '{page}' updated"}


# =================== CERTIFICATES ===================

@api_router.post("/admin/certificates/generate")
async def generate_certificate(data: CertificateRequest, admin=Depends(get_current_admin)):
    member = await db.members.find_one({"id": data.member_id}, {"_id": 0})
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    cert_id = str(uuid.uuid4())[:8].upper()
    issue_date = data.issue_date or datetime.now().strftime("%d %B %Y")
    certificate = {
        "id": cert_id,
        "member_id": data.member_id,
        "member_name": member["name"],
        "membership_id": member.get("membership_id", ""),
        "certificate_type": data.certificate_type,
        "event_name": data.event_name,
        "issue_date": issue_date,
        "issued_by": admin["username"],
        "created_at": now_iso()
    }
    await db.certificates.insert_one(certificate)
    # Remove MongoDB _id before returning
    certificate.pop("_id", None)
    return certificate


@api_router.get("/admin/certificates")
async def admin_get_certificates(admin=Depends(get_current_admin)):
    return await db.certificates.find({}, {"_id": 0}).sort("created_at", -1).to_list(200)


# =================== CERTIFICATE PDF ===================

@api_router.get("/admin/certificates/{cert_id}/pdf")
async def download_certificate_pdf(cert_id: str, admin=Depends(get_current_admin)):
    cert = await db.certificates.find_one({"id": cert_id}, {"_id": 0})
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found")

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=landscape(A4))
    w, h = landscape(A4)

    # Border
    c.setStrokeColor(colors.HexColor('#0c3c60'))
    c.setLineWidth(4)
    c.rect(30, 30, w - 60, h - 60)
    c.setStrokeColor(colors.HexColor('#1e7a4d'))
    c.setLineWidth(2)
    c.rect(40, 40, w - 80, h - 80)

    # Header
    c.setFillColor(colors.HexColor('#0c3c60'))
    c.setFont("Helvetica-Bold", 28)
    c.drawCentredString(w / 2, h - 100, "Indian Dairy Scientists and")
    c.drawCentredString(w / 2, h - 135, "Entrepreneurs Association")
    c.setFont("Helvetica", 12)
    c.setFillColor(colors.HexColor('#6b7280'))
    c.drawCentredString(w / 2, h - 158, "IDSEA")

    # Certificate type
    cert_type_label = {
        "membership": "Certificate of Membership",
        "event": "Certificate of Participation",
        "appreciation": "Certificate of Appreciation"
    }.get(cert.get("certificate_type", ""), "Certificate")

    c.setFillColor(colors.HexColor('#1e7a4d'))
    c.setFont("Helvetica-Bold", 22)
    c.drawCentredString(w / 2, h - 210, cert_type_label)

    # "This is to certify..."
    c.setFillColor(colors.HexColor('#374151'))
    c.setFont("Helvetica", 14)
    c.drawCentredString(w / 2, h - 260, "This is to certify that")

    # Name
    c.setFillColor(colors.HexColor('#0c3c60'))
    c.setFont("Helvetica-Bold", 26)
    c.drawCentredString(w / 2, h - 300, cert.get("member_name", ""))

    # Membership ID
    c.setFillColor(colors.HexColor('#6b7280'))
    c.setFont("Helvetica", 12)
    mid = cert.get("membership_id", "")
    if mid:
        c.drawCentredString(w / 2, h - 325, f"Member ID: {mid}")

    # Body text
    c.setFillColor(colors.HexColor('#374151'))
    c.setFont("Helvetica", 13)
    if cert.get("certificate_type") == "event" and cert.get("event_name"):
        c.drawCentredString(w / 2, h - 358, f"has successfully participated in")
        c.setFont("Helvetica-Bold", 15)
        c.setFillColor(colors.HexColor('#1e7a4d'))
        c.drawCentredString(w / 2, h - 380, cert["event_name"])
    elif cert.get("certificate_type") == "membership":
        c.drawCentredString(w / 2, h - 358, "is a registered member of IDSEA")
    else:
        c.drawCentredString(w / 2, h - 358, "is recognized by IDSEA for their contributions")

    # Date and signature
    c.setFillColor(colors.HexColor('#6b7280'))
    c.setFont("Helvetica", 11)
    c.drawString(80, 90, f"Date: {cert.get('issue_date', '')}")
    c.drawString(80, 75, f"Certificate ID: {cert_id}")
    c.line(w - 280, 100, w - 80, 100)
    c.setFont("Helvetica", 11)
    c.drawCentredString(w - 180, 82, "Authorized Signatory")
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(w - 180, 110, cert.get("issued_by", "IDSEA"))

    c.save()
    buf.seek(0)
    filename = f"IDSEA_Certificate_{cert_id}.pdf"
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename={filename}"})


# ============ CERTIFICATE TEMPLATE DESIGNER ============

def _map_font(family, weight="normal", style="normal"):
    fm = {
        ("Helvetica","normal","normal"): "Helvetica", ("Helvetica","bold","normal"): "Helvetica-Bold",
        ("Helvetica","normal","italic"): "Helvetica-Oblique", ("Helvetica","bold","italic"): "Helvetica-BoldOblique",
        ("Times-Roman","normal","normal"): "Times-Roman", ("Times-Roman","bold","normal"): "Times-Bold",
        ("Times-Roman","normal","italic"): "Times-Italic", ("Times-Roman","bold","italic"): "Times-BoldItalic",
        ("Courier","normal","normal"): "Courier", ("Courier","bold","normal"): "Courier-Bold",
        ("Courier","normal","italic"): "Courier-Oblique", ("Courier","bold","italic"): "Courier-BoldOblique",
    }
    return fm.get((family, weight, style), "Helvetica")


def _resolve_img_path(url_or_path: str) -> str:
    if not url_or_path:
        return ""
    p = url_or_path
    # Handle full HTTP URLs - download to temp file
    if p.startswith("http://") or p.startswith("https://"):
        try:
            import urllib.request, tempfile
            suffix = os.path.splitext(p.split("?")[0])[-1] or ".png"
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
            urllib.request.urlretrieve(p, tmp.name)
            return tmp.name
        except Exception:
            return ""
    # Handle /api/uploads/... paths (strip /api prefix)
    if p.startswith("/api/"):
        p = p[5:]  # Remove "/api/" -> "uploads/..."
    elif p.startswith("/"):
        p = p.lstrip("/")
    # Try relative path first (CWD is /app/backend)
    if os.path.exists(p):
        return p
    # Try absolute path
    abs_path = os.path.join("/app/backend", p)
    if os.path.exists(abs_path):
        return abs_path
    return ""


def generate_template_pdf(template: dict, data: dict, cert_id: str = "") -> bytes:
    from reportlab.platypus import Paragraph as RLParagraph
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
    from reportlab.lib.utils import ImageReader

    pw = template.get("page_width", 1000)
    ph = template.get("page_height", 707)
    orient = template.get("orientation", "landscape")
    if orient == "landscape":
        pdf_w, pdf_h = landscape(A4)
    else:
        pdf_w, pdf_h = A4
    sx, sy = pdf_w / pw, pdf_h / ph

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(pdf_w, pdf_h))

    bg_color = template.get("background_color", "#ffffff")
    if bg_color and bg_color.lower() != "#ffffff":
        c.setFillColor(colors.HexColor(bg_color))
        c.rect(0, 0, pdf_w, pdf_h, fill=1, stroke=0)

    bg_img = _resolve_img_path(template.get("background_image_url", ""))
    if bg_img:
        try:
            # Compress background image to reduce PDF size
            from PIL import Image as PILImage
            pil_img = PILImage.open(bg_img)
            # Resize if too large (max 2000px wide)
            max_dim = 2000
            if pil_img.width > max_dim or pil_img.height > max_dim:
                pil_img.thumbnail((max_dim, max_dim), PILImage.LANCZOS)
            # Convert to RGB if needed and compress as JPEG
            if pil_img.mode in ('RGBA', 'P'):
                bg_buf = io.BytesIO()
                pil_img = pil_img.convert('RGB')
                pil_img.save(bg_buf, format='JPEG', quality=75, optimize=True)
            else:
                bg_buf = io.BytesIO()
                pil_img.save(bg_buf, format='JPEG', quality=75, optimize=True)
            bg_buf.seek(0)
            c.drawImage(ImageReader(bg_buf), 0, 0, width=pdf_w, height=pdf_h, preserveAspectRatio=False)
        except Exception as bg_err:
            logging.warning(f"Background image load failed: {bg_err}")
            try:
                c.drawImage(bg_img, 0, 0, width=pdf_w, height=pdf_h, preserveAspectRatio=False)
            except Exception:
                pass

    for el in template.get("elements", []):
        etype = el.get("type", "text")
        ex = el.get("x", 0) * sx
        ew = el.get("width", 200) * sx
        eh = el.get("height", 30) * sy
        ey = pdf_h - (el.get("y", 0) * sy) - eh
        clr = el.get("color", "#000000")
        opacity = el.get("opacity", 100) / 100.0
        fs = max(6, el.get("font_size", 16) * min(sx, sy))

        if etype in ("text", "placeholder"):
            content = el.get("content", "")
            if etype == "placeholder":
                key = el.get("placeholder_key", "")
                # Handle photo_url as image, not text
                if key == "photo_url":
                    photo_path = _resolve_img_path(data.get("photo_url", ""))
                    if photo_path:
                        try:
                            c.drawImage(photo_path, ex, ey, width=ew, height=eh, preserveAspectRatio=True, mask='auto')
                        except Exception as pe:
                            logging.warning(f"Photo render failed: {pe}")
                    continue
                content = str(data.get(key, f"{{{{{key}}}}}"))
            if not content:
                continue
            ff = el.get("font_family", "Helvetica")
            fw_val = el.get("font_weight", "normal")
            fi = el.get("font_style", "normal")
            ta = el.get("text_align", "left")
            td = el.get("text_decoration", "none")
            fn = _map_font(ff, fw_val, fi)

            # Use Paragraph for multi-line text wrapping
            align_map = {"left": TA_LEFT, "center": TA_CENTER, "right": TA_RIGHT}
            leading = fs * 1.3
            style = ParagraphStyle(
                name='el', fontName=fn, fontSize=fs,
                leading=leading, textColor=colors.HexColor(clr),
                alignment=align_map.get(ta, TA_LEFT),
                spaceBefore=0, spaceAfter=0,
            )
            # Handle multi-line content (newlines from textarea)
            content_clean = content.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            content_clean = content_clean.replace("\n", "<br/>")
            if td == "underline":
                content_clean = f"<u>{content_clean}</u>"
            para = RLParagraph(content_clean, style)
            para_w, para_h = para.wrap(ew, max(eh, fs * 10))
            # Top-align text within the element box (matches CSS flex align-items: flex-start)
            y_offset = ey + eh - min(para_h, eh)
            para.drawOn(c, ex, max(ey, y_offset))

        elif etype == "image":
            ip = _resolve_img_path(el.get("image_url", ""))
            if ip:
                try:
                    c.drawImage(ip, ex, ey, width=ew, height=eh, preserveAspectRatio=True, mask='auto')
                except Exception:
                    pass

        elif etype == "signature_block":
            sn = el.get("signer_name", "")
            st_val = el.get("signer_title", "")
            si = _resolve_img_path(el.get("signature_image_url", ""))
            c.setFillColor(colors.HexColor(clr))
            if si:
                try:
                    sig_h = eh * 0.45
                    c.drawImage(si, ex + ew * 0.1, ey + eh * 0.5, width=ew * 0.8, height=sig_h, preserveAspectRatio=True, mask='auto')
                except Exception:
                    pass
            c.setStrokeColor(colors.HexColor("#999999"))
            c.setLineWidth(0.6)
            c.line(ex + 8, ey + eh * 0.42, ex + ew - 8, ey + eh * 0.42)
            c.setFont("Helvetica-Bold", max(6, fs * 0.85))
            c.drawCentredString(ex + ew / 2, ey + eh * 0.22, sn)
            c.setFont("Helvetica", max(6, fs * 0.7))
            c.drawCentredString(ex + ew / 2, ey + eh * 0.06, st_val)

        elif etype == "line":
            lc = el.get("line_color", "#000000")
            lw_val = max(0.5, el.get("line_width", 2) * sx)
            c.setStrokeColor(colors.HexColor(lc))
            c.setLineWidth(lw_val)
            c.line(ex, ey + eh / 2, ex + ew, ey + eh / 2)

        elif etype == "qrcode":
            qr_data = cert_id or data.get("certificate_id", "") or data.get("membership_id", "SAMPLE")
            verify_base = el.get("verify_url", "")
            # Auto-construct verify URL if not set: use site_url from data or fallback
            if not verify_base:
                site_base = data.get("_site_url", "")
                if site_base:
                    verify_base = f"{site_base.rstrip('/')}/verify"
            if verify_base:
                qr_url = f"{verify_base}?id={qr_data}"
            else:
                qr_url = qr_data
            try:
                qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=1)
                qr.add_data(qr_url)
                qr.make(fit=True)
                qr_img = qr.make_image(fill_color="black", back_color="white")
                # Use in-memory buffer instead of tempfile for reliability
                qr_buf = io.BytesIO()
                qr_img.save(qr_buf, format="PNG")
                qr_buf.seek(0)
                qr_reader = ImageReader(qr_buf)
                qr_size = min(ew, eh)
                qr_x = ex + (ew - qr_size) / 2
                qr_y = ey + (eh - qr_size) / 2
                c.drawImage(qr_reader, qr_x, qr_y, width=qr_size, height=qr_size, preserveAspectRatio=True)
                # Draw cert ID text below QR
                c.setFillColor(colors.HexColor(clr))
                c.setFont("Helvetica", max(5, fs * 0.55))
                c.drawCentredString(ex + ew / 2, qr_y - max(5, fs * 0.6), qr_data)
            except Exception as qr_err:
                logging.error(f"QR code generation failed: {qr_err}")
                # Fallback: draw text of the QR data
                c.setFillColor(colors.HexColor(clr))
                c.setFont("Helvetica", max(6, fs * 0.7))
                c.drawCentredString(ex + ew / 2, ey + eh / 2, qr_data)

    c.showPage()
    c.save()
    buf.seek(0)
    return buf.getvalue()


@api_router.get("/admin/certificate-templates")
async def list_cert_templates(admin=Depends(get_current_admin)):
    return await db.certificate_templates.find({}, {"_id": 0}).sort("updated_at", -1).to_list(100)


@api_router.post("/admin/certificate-templates")
async def create_cert_template(request: Request, admin=Depends(get_current_admin)):
    data = await request.json()
    orient = data.get("orientation", "landscape")
    tpl = {
        "id": str(uuid.uuid4()),
        "name": data.get("name", "Untitled Template"),
        "type": data.get("type", "custom"),
        "orientation": orient,
        "page_width": 1000 if orient == "landscape" else 707,
        "page_height": 707 if orient == "landscape" else 1000,
        "background_color": data.get("background_color", "#ffffff"),
        "background_image_url": data.get("background_image_url", ""),
        "linked_membership_type": data.get("linked_membership_type", ""),
        "linked_membership_types": data.get("linked_membership_types", []),
        "elements": data.get("elements", []),
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    await db.certificate_templates.insert_one(tpl)
    tpl.pop("_id", None)
    return tpl


@api_router.get("/admin/certificate-templates/{tpl_id}")
async def get_cert_template(tpl_id: str, admin=Depends(get_current_admin)):
    t = await db.certificate_templates.find_one({"id": tpl_id}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Template not found")
    return t


@api_router.put("/admin/certificate-templates/{tpl_id}")
async def update_cert_template(tpl_id: str, request: Request, admin=Depends(get_current_admin)):
    data = await request.json()
    data["updated_at"] = now_iso()
    data.pop("id", None)
    data.pop("_id", None)
    data.pop("created_at", None)
    r = await db.certificate_templates.update_one({"id": tpl_id}, {"$set": data})
    if r.matched_count == 0:
        raise HTTPException(404, "Template not found")
    return await db.certificate_templates.find_one({"id": tpl_id}, {"_id": 0})


@api_router.delete("/admin/certificate-templates/{tpl_id}")
async def delete_cert_template(tpl_id: str, admin=Depends(get_current_admin)):
    r = await db.certificate_templates.delete_one({"id": tpl_id})
    if r.deleted_count == 0:
        raise HTTPException(404, "Template not found")
    return {"message": "Template deleted"}


@api_router.post("/admin/certificate-templates/{tpl_id}/clone")
async def clone_cert_template(tpl_id: str, admin=Depends(get_current_admin)):
    t = await db.certificate_templates.find_one({"id": tpl_id}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Template not found")
    t["id"] = str(uuid.uuid4())
    t["name"] = t.get("name", "") + " (Copy)"
    t["created_at"] = now_iso()
    t["updated_at"] = now_iso()
    await db.certificate_templates.insert_one(t)
    t.pop("_id", None)
    return t


@api_router.put("/admin/certificate-templates/{tpl_id}/link-plan")
async def link_template_to_plan(tpl_id: str, request: Request, admin=Depends(get_current_admin)):
    data = await request.json()
    mtype = data.get("membership_type", "")
    action = data.get("action", "toggle")  # "toggle", "add", "remove", "set"

    tpl = await db.certificate_templates.find_one({"id": tpl_id}, {"_id": 0})
    if not tpl:
        raise HTTPException(404, "Template not found")

    current_types = tpl.get("linked_membership_types", [])
    # Migrate from old single field if needed
    if not current_types and tpl.get("linked_membership_type"):
        current_types = [tpl["linked_membership_type"]]

    if not mtype:
        # Clear all links
        new_types = []
    elif action == "remove":
        new_types = [t for t in current_types if t != mtype]
    elif action == "add":
        new_types = list(set(current_types + [mtype]))
    else:
        # toggle
        if mtype in current_types:
            new_types = [t for t in current_types if t != mtype]
        else:
            new_types = list(set(current_types + [mtype]))

    await db.certificate_templates.update_one(
        {"id": tpl_id},
        {"$set": {
            "linked_membership_types": new_types,
            "linked_membership_type": new_types[0] if new_types else "",
            "updated_at": now_iso()
        }}
    )
    return {"message": f"Template linked to {', '.join(new_types)}" if new_types else "Template unlinked", "linked_membership_types": new_types}


@api_router.get("/admin/certificate-templates/by-plan/{membership_type}")
async def get_template_by_plan(membership_type: str, admin=Depends(get_current_admin)):
    # Search in both old and new fields for backward compatibility
    t = await member_template(membership_type)
    if not t:
        raise HTTPException(404, f"No template linked to {membership_type}")
    return t




@api_router.post("/admin/certificate-templates/{tpl_id}/preview")
async def preview_cert_template(tpl_id: str, request: Request, admin=Depends(get_current_admin)):
    t = await db.certificate_templates.find_one({"id": tpl_id}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Template not found")
    sample = {
        "name": "Dr. Sample Person", "membership_id": "ACD/IDSEA/0001",
        "date": datetime.now().strftime("%d.%m.%Y"), "year": str(datetime.now().year),
        "email": "sample@example.com", "phone": "+91 98765 43210",
        "qualification": "Ph.D. in Dairy Science", "organization": "IDSEA Research Institute",
        "membership_type": "Academic", "state": "Tamil Nadu",
        "event_title": "IDSEA Annual Conference 2026", "event_date": "20-22 March 2026",
        "event_venue": "VCRI, Namakkal", "registration_id": "REG-2026-0001",
        "paper_title": "Advances in Dairy Processing", "specialization": "Dairy Technology",
        "certificate_id": "IDSEA-SAMPLE-0000",
        "photo_url": "",
        "validity_start": datetime.now().strftime("%d/%m/%Y"),
        "validity_end": (datetime.now() + timedelta(days=365)).strftime("%d/%m/%Y"),
    }
    body = await request.json() if request.headers.get("content-length") and int(request.headers.get("content-length", 0)) > 0 else {}
    if body.get("data"):
        sample.update(body["data"])
    site_url = await _get_site_url()
    sample["_site_url"] = site_url
    pdf = generate_template_pdf(t, sample, cert_id="IDSEA-SAMPLE-0000")
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf",
                             headers={"Content-Disposition": f'inline; filename="preview.pdf"'})


def _gen_cert_id(prefix="CERT"):
    import random, string
    code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
    return f"IDSEA-{prefix}-{code}"


_MTYPE_LABELS = {"academic": "Academic", "entrepreneur": "Entrepreneur", "corporate": "Corporate", "international": "International", "life": "Life", "student": "Student", "students_membership": "Student"}

def _membership_label(raw_type: str) -> str:
    """Convert membership type key to clean label (e.g., 'academic' -> 'Academic', 'Academic Member' -> 'Academic')"""
    if not raw_type:
        return ""
    # Remove trailing ' Member' if present
    label = raw_type.replace(" Member", "").replace(" member", "").strip()
    # Look up from known labels
    return _MTYPE_LABELS.get(label.lower(), label.capitalize())


async def _configured_membership_label(raw_type: str) -> str:
    if raw_type:
        plan = await db.membership_plans.find_one({"key": raw_type}, {"_id": 0, "label": 1})
        if plan and plan.get("label"):
            return plan["label"]
    return _membership_label(raw_type)


def _full_name(member: dict) -> str:
    """Get full name with prefix (e.g., 'Dr. John Doe')"""
    prefix = member.get("prefix", "")
    name = member.get("name", "")
    return f"{prefix} {name}".strip() if prefix else name


async def _get_site_url() -> str:
    """Get site URL from CMS settings for QR code generation"""
    cms = await db.cms_settings.find_one({}, {"_id": 0, "site_url": 1})
    return (cms or {}).get("site_url", "") or ""


@api_router.post("/admin/certificate-templates/{tpl_id}/generate-member/{member_id}")
async def gen_cert_member(tpl_id: str, member_id: str, admin=Depends(get_current_admin)):
    t = await db.certificate_templates.find_one({"id": tpl_id}, {"_id": 0})
    m = await db.members.find_one({"id": member_id}, {"_id": 0})
    if not t or not m:
        raise HTTPException(404, "Not found")
    # Use membership ID as certificate ID for membership certs
    membership_id = m.get("membership_id", "")
    cert_id = membership_id if membership_id else _gen_cert_id("MEM")
    site_url = await _get_site_url()
    # Use approval date for certificate issue date
    approval_date_str = m.get("approved_at", "") or m.get("updated_at", "")
    if approval_date_str:
        try:
            approval_dt = datetime.fromisoformat(approval_date_str.replace("Z", "+00:00"))
            cert_date = approval_dt.strftime("%d.%m.%Y")
            cert_year = str(approval_dt.year)
        except (ValueError, AttributeError):
            cert_date = datetime.now().strftime("%d.%m.%Y")
            cert_year = str(datetime.now().year)
    else:
        cert_date = datetime.now().strftime("%d.%m.%Y")
        cert_year = str(datetime.now().year)
    data = {
        "name": f"{m.get('prefix','')} {m.get('name','')}".strip(),
        "membership_id": membership_id,
        "date": cert_date, "year": cert_year,
        "email": m.get("email", ""), "phone": m.get("phone", ""),
        "qualification": m.get("qualification", ""), "specialization": m.get("specialization", ""),
        "organization": m.get("organization", ""), "membership_type": await _configured_membership_label(m.get("membership_type", "")),
        "state": m.get("state", ""), "country": m.get("country", "India"),
        "photo_url": m.get("photo_url", ""),
        "certificate_id": cert_id, "_site_url": site_url,
    }
    # Add validity dates if student
    vs = m.get("validity_start", "")
    ve = m.get("validity_end", "")
    if vs:
        try: data["validity_start"] = datetime.fromisoformat(vs.replace("Z", "+00:00")).strftime("%d/%m/%Y")
        except: data["validity_start"] = vs
    if ve:
        try: data["validity_end"] = datetime.fromisoformat(ve.replace("Z", "+00:00")).strftime("%d/%m/%Y")
        except: data["validity_end"] = ve
    # Remove old record if exists (re-generation)
    await db.certificate_records.delete_many({"cert_id": cert_id})
    # Store certificate record (metadata only, no PDF) - strip internal fields
    store_data = {k: v for k, v in data.items() if not k.startswith("_")}
    await db.certificate_records.insert_one({
        "cert_id": cert_id, "type": "membership", "template_id": tpl_id,
        "member_id": member_id, "recipient_name": data["name"],
        "membership_id": membership_id,
        "membership_type": data.get("membership_type", ""),
        "issued_date": now_iso(), "data": store_data,
    })
    pdf = generate_template_pdf(t, data, cert_id=cert_id)
    fn = f"certificate_{m.get('name','member').replace(' ','_')}.pdf"
    # WhatsApp: Certificate issued notification with PDF
    if m.get("phone"):
        wa_msg = await _render_wa_template("certificate_issued", {
            "name": data["name"], "certificate_type": "Membership",
            "certificate_id": cert_id,
        })
        if wa_msg:
            await send_whatsapp_document_bytes(m["phone"], pdf, fn, wa_msg)
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{fn}"'})


@api_router.post("/admin/certificate-templates/{tpl_id}/generate-event/{event_id}")
async def gen_cert_event_bulk(tpl_id: str, event_id: str, admin=Depends(get_current_admin)):
    await require_event_access(admin,event_id)
    import zipfile as zf
    t = await db.certificate_templates.find_one({"id": tpl_id}, {"_id": 0})
    ev = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not t or not ev:
        raise HTTPException(404, "Not found")
    regs = await db.event_registrations.find({"event_id": event_id, "payment_status": "paid"}, {"_id": 0}).to_list(5000)
    site_url = await _get_site_url()
    zbuf = io.BytesIO()
    with zf.ZipFile(zbuf, 'w', zf.ZIP_DEFLATED) as z:
        for r in regs:
            cert_id = _gen_cert_id("EVT")
            data = {
                "name": r.get("name", ""), "email": r.get("email", ""),
                "phone": r.get("phone", ""), "qualification": r.get("qualification", ""),
                "organization": r.get("organization", ""), "state": r.get("state", ""),
                "event_title": ev.get("title", ""), "event_venue": ev.get("venue", ""),
                "event_date": f"{ev.get('date','')} to {ev.get('end_date','')}",
                "registration_id": r.get("id", ""),
                "date": datetime.now().strftime("%d.%m.%Y"), "year": str(datetime.now().year),
                "certificate_id": cert_id, "_site_url": site_url,
            }
            # Store record (metadata only, no PDF) - strip internal fields
            store_data = {k: v for k, v in data.items() if not k.startswith("_")}
            await db.certificate_records.insert_one({
                "cert_id": cert_id, "type": "event", "template_id": tpl_id,
                "event_id": event_id, "registration_id": r.get("id", ""),
                "recipient_name": data["name"], "event_title": ev.get("title", ""),
                "issued_date": now_iso(), "data": store_data,
            })
            pdf = generate_template_pdf(t, data, cert_id=cert_id)
            sn = r.get("name", "p").replace(" ", "_")[:40]
            z.writestr(f"certificate_{sn}.pdf", pdf)
    zbuf.seek(0)
    fn = f"certificates_{ev.get('title','event').replace(' ','_')[:30]}.zip"
    return StreamingResponse(zbuf, media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{fn}"'})


# =================== PUBLIC CERTIFICATE VERIFICATION ===================

@api_router.get("/public/certificates/verify/{cert_id:path}")
async def verify_certificate(cert_id: str):
    cert_id = cert_id.strip()
    rec = await db.certificate_records.find_one({"cert_id": cert_id}, {"_id": 0})
    if not rec:
        # Fallback: search by membership_id
        rec = await db.certificate_records.find_one({"membership_id": cert_id}, {"_id": 0})
    if not rec:
        return {"verified": False, "message": "Certificate not found"}
    # Refresh member data for latest name/type
    name = rec.get("recipient_name", "")
    m_type = rec.get("membership_type", "")
    m_id = rec.get("membership_id", "")
    if rec.get("member_id"):
        member = await db.members.find_one({"id": rec["member_id"]}, {"_id": 0})
        if member:
            name = _full_name(member)
            m_type = await _configured_membership_label(member.get("membership_type", ""))
            m_id = member.get("membership_id", m_id)
    return {
        "verified": True,
        "cert_id": rec["cert_id"],
        "type": rec.get("type", ""),
        "recipient_name": name,
        "membership_id": m_id,
        "membership_type": m_type,
        "event_title": rec.get("event_title", ""),
        "issued_date": rec.get("issued_date", ""),
    }


@api_router.get("/public/certificates/download/{cert_id:path}")
async def download_certificate(cert_id: str):
    cert_id = cert_id.strip()
    rec = await db.certificate_records.find_one({"cert_id": cert_id}, {"_id": 0})
    if not rec:
        rec = await db.certificate_records.find_one({"membership_id": cert_id}, {"_id": 0})
    if not rec:
        raise HTTPException(404, "Certificate not found")
    tpl = await db.certificate_templates.find_one({"id": rec.get("template_id")}, {"_id": 0})
    if not tpl:
        raise HTTPException(404, "Certificate template not found")
    data = rec.get("data", {})
    data["certificate_id"] = cert_id
    site_url = await _get_site_url()
    data["_site_url"] = site_url
    # Always refresh cert data from latest member record (admin may have edited name, photo, etc.)
    if rec.get("member_id"):
        member = await db.members.find_one({"id": rec["member_id"]}, {"_id": 0})
        if member:
            mtype = member.get("membership_type", "academic")
            state = member.get("state", "") or member.get("permanent_address", {}).get("state", "")
            data["name"] = _full_name(member)
            data["email"] = member.get("email", "")
            data["phone"] = member.get("phone", "")
            data["qualification"] = member.get("qualification", "")
            data["specialization"] = member.get("specialization", "")
            data["organization"] = member.get("organization", "")
            data["membership_type"] = await _configured_membership_label(mtype)
            data["state"] = state
            data["country"] = member.get("country", "India")
            data["photo_url"] = member.get("photo_url", "")
            data["membership_id"] = member.get("membership_id", data.get("membership_id", ""))
            if member.get("validity_start"):
                try: data["validity_start"] = datetime.fromisoformat(member["validity_start"].replace("Z","+00:00")).strftime("%d/%m/%Y")
                except: pass
            if member.get("validity_end"):
                try: data["validity_end"] = datetime.fromisoformat(member["validity_end"].replace("Z","+00:00")).strftime("%d/%m/%Y")
                except: pass
    pdf = generate_template_pdf(tpl, data, cert_id=cert_id)
    fn = f"certificate_{cert_id}.pdf"
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{fn}"'})



# =================== CORPORATE SPONSORS & LOGOS ===================

@api_router.get("/admin/sponsors")
async def admin_get_sponsors(admin=Depends(get_current_admin)):
    return await db.sponsors.find({}, {"_id": 0}).sort("order", 1).to_list(500)

@api_router.post("/admin/sponsors")
async def admin_create_sponsor(data: dict, admin=Depends(get_current_admin)):
    sponsor = {
        "id": str(uuid.uuid4()),
        "name": data.get("name", ""),
        "logo_url": data.get("logo_url", ""),
        "website_url": data.get("website_url", ""),
        "tier": data.get("tier", "corporate"),
        "event_id": data.get("event_id", ""),
        "heading": data.get("heading", ""),
        "order": data.get("order", 0),
        "enabled": True,
        "created_at": now_iso()
    }
    await db.sponsors.insert_one(dict(sponsor))
    sponsor.pop("_id", None)
    return sponsor

@api_router.put("/admin/sponsors/{sponsor_id}")
async def admin_update_sponsor(sponsor_id: str, data: dict, admin=Depends(get_current_admin)):
    update = {k: v for k, v in data.items() if k != "id"}
    update["updated_at"] = now_iso()
    await db.sponsors.update_one({"id": sponsor_id}, {"$set": update})
    return {"message": "Sponsor updated"}

@api_router.delete("/admin/sponsors/{sponsor_id}")
async def admin_delete_sponsor(sponsor_id: str, admin=Depends(get_current_admin)):
    await db.sponsors.delete_one({"id": sponsor_id})
    return {"message": "Sponsor deleted"}

@api_router.get("/public/sponsors")
async def public_get_sponsors(event_id: Optional[str] = None):
    query = {"enabled": True}
    if event_id:
        query["event_id"] = event_id
    else:
        query["$or"] = [{"event_id": ""}, {"event_id": None}, {"event_id": {"$exists": False}}]
    return await db.sponsors.find(query, {"_id": 0}).sort("order", 1).to_list(500)


# =================== HOMEPAGE POPUP ===================

@api_router.get("/admin/popup")
async def admin_get_popup(admin=Depends(get_current_admin)):
    popup = await db.site_popup.find_one({}, {"_id": 0})
    return popup or {}

@api_router.put("/admin/popup")
async def admin_update_popup(data: dict, admin=Depends(get_current_admin)):
    data["updated_at"] = now_iso()
    await db.site_popup.update_one({}, {"$set": data}, upsert=True)
    return {"message": "Popup updated"}

@api_router.get("/public/popup")
async def public_get_popup():
    popup = await db.site_popup.find_one({}, {"_id": 0})
    if not popup or not popup.get("enabled"):
        return None
    return popup


# =================== MEMBER EXPORT ===================

@api_router.get("/admin/members/export/excel")
async def export_members_excel(search: Optional[str] = None, status: Optional[str] = None, membership_type: Optional[str] = None, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    query = {}
    if status:
        query["status"] = status
    if membership_type:
        query["membership_type"] = await membership_filter_value(membership_type)
    members = await db.members.find(member_search(query,search), {"_id": 0}).sort("created_at", -1).to_list(None)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Members"

    headers = ["S.No", "Member ID", "Name", "Email", "Phone", "Qualification", "Organization", "State", "Membership Type", "Status", "Payment Status", "Join Date"]
    header_fill = openpyxl.styles.PatternFill(start_color="0C3C60", end_color="0C3C60", fill_type="solid")
    header_font = openpyxl.styles.Font(bold=True, color="FFFFFF", size=11)
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.fill = header_fill
        cell.font = header_font

    for i, m in enumerate(members, 1):
        ws.cell(row=i + 1, column=1, value=i)
        ws.cell(row=i + 1, column=2, value=m.get("membership_id", ""))
        ws.cell(row=i + 1, column=3, value=_full_name(m))
        ws.cell(row=i + 1, column=4, value=m.get("email", ""))
        ws.cell(row=i + 1, column=5, value=m.get("phone", ""))
        ws.cell(row=i + 1, column=6, value=m.get("qualification", ""))
        ws.cell(row=i + 1, column=7, value=m.get("organization", ""))
        ws.cell(row=i + 1, column=8, value=m.get("state", ""))
        ws.cell(row=i + 1, column=9, value=m.get("membership_type", ""))
        ws.cell(row=i + 1, column=10, value=m.get("status", ""))
        ws.cell(row=i + 1, column=11, value=m.get("payment_status", ""))
        ws.cell(row=i + 1, column=12, value=m.get("join_date", ""))

    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 3, 40)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           headers={"Content-Disposition": "attachment; filename=IDSEA_Members.xlsx"})


@api_router.get("/admin/members/export/pdf")
async def export_members_pdf(search: Optional[str] = None, status: Optional[str] = None, membership_type: Optional[str] = None, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    query = {}
    if status:
        query["status"] = status
    if membership_type:
        query["membership_type"] = await membership_filter_value(membership_type)
    members = await db.members.find(member_search(query,search), {"_id": 0}).sort("created_at", -1).to_list(None)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), topMargin=30, bottomMargin=30, leftMargin=30, rightMargin=30)
    elements = []

    title_style = ParagraphStyle('title', fontName='Helvetica-Bold', fontSize=16, alignment=TA_CENTER, spaceAfter=6, textColor=colors.HexColor('#0c3c60'))
    subtitle_style = ParagraphStyle('subtitle', fontName='Helvetica', fontSize=10, alignment=TA_CENTER, spaceAfter=16, textColor=colors.HexColor('#6b7280'))
    elements.append(Paragraph("IDSEA - Member Directory", title_style))
    elements.append(Paragraph(f"Generated on {datetime.now().strftime('%d %B %Y')} | Total: {len(members)} members", subtitle_style))

    data = [["#", "Member ID", "Name", "Email", "Organization", "State", "Type", "Status"]]
    for i, m in enumerate(members, 1):
        data.append([
            str(i), m.get("membership_id", "")[:12], _full_name(m)[:25],
            m.get("email", "")[:28], m.get("organization", "")[:30],
            m.get("state", "")[:15], m.get("membership_type", "")[:12],
            m.get("status", "")
        ])

    col_widths = [30, 70, 120, 140, 150, 80, 70, 60]
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0c3c60')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 9),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('ALIGN', (0, 0), (0, -1), 'CENTER'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e5e7eb')),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(t)
    doc.build(elements)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=IDSEA_Members.pdf"})


# =================== FILE UPLOAD ===================

ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx'}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB


@api_router.post("/upload")
async def upload_file(file: UploadFile = File(...), admin=Depends(get_current_admin)):
    try:
        ext = Path(file.filename).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"File type {ext} not allowed")
        content = await file.read()
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(status_code=400, detail="File too large (max 10MB)")
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        unique_name = f"{uuid.uuid4().hex[:12]}{ext}"
        file_path = UPLOAD_DIR / unique_name
        with open(file_path, 'wb') as f:
            f.write(content)
        if not file_path.exists():
            raise HTTPException(status_code=500, detail="File verification failed")
        file_record = {
            "id": str(uuid.uuid4()),
            "original_name": file.filename,
            "stored_name": unique_name,
            "file_url": f"/api/uploads/{unique_name}",
            "file_type": ext,
            "file_size": len(content),
            "uploaded_by": admin["email"],
            "uploaded_at": now_iso()
        }
        await db.uploads.insert_one(file_record)
        logging.info(f"Upload OK: {file_path} size={len(content)} exists={file_path.exists()}")
        return {"file_url": file_record["file_url"], "original_name": file.filename, "id": file_record["id"]}
    except HTTPException:
        raise
    except Exception as e:
        logging.error(f"Admin upload failed: {e}")
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")


@api_router.get("/uploads/{filename}")
async def serve_upload(filename: str):
    file_path = UPLOAD_DIR / filename
    if not file_path.exists():
        logging.error(f"Upload not found: {file_path} (UPLOAD_DIR={UPLOAD_DIR}, exists={UPLOAD_DIR.exists()}, files={len(list(UPLOAD_DIR.iterdir())) if UPLOAD_DIR.exists() else 0})")
        raise HTTPException(status_code=404, detail=f"File not found: {filename}")
    ext = file_path.suffix.lower()
    content_types = {
        '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png',
        '.gif': 'image/gif', '.webp': 'image/webp', '.pdf': 'application/pdf',
        '.doc': 'application/msword', '.docx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.document',
        '.xls': 'application/vnd.ms-excel', '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    }
    ct = content_types.get(ext, 'application/octet-stream')
    headers = {"Cache-Control": "public, max-age=2592000", "Access-Control-Allow-Origin": "*"}
    return StreamingResponse(open(file_path, 'rb'), media_type=ct, headers=headers)


@api_router.get("/admin/upload-debug")
async def upload_debug(admin=Depends(get_current_admin)):
    """Debug endpoint to check upload directory on VPS"""
    files = list(UPLOAD_DIR.iterdir()) if UPLOAD_DIR.exists() else []
    return {
        "upload_dir": str(UPLOAD_DIR),
        "exists": UPLOAD_DIR.exists(),
        "writable": os.access(str(UPLOAD_DIR), os.W_OK) if UPLOAD_DIR.exists() else False,
        "file_count": len(files),
        "recent_files": [f.name for f in sorted(files, key=lambda x: x.stat().st_mtime, reverse=True)[:10]] if files else [],
        "dir_owner": str(UPLOAD_DIR.stat().st_uid) if UPLOAD_DIR.exists() else "N/A",
    }


# =================== SMTP SETTINGS ===================

@api_router.get("/admin/smtp-settings")
async def admin_get_smtp_settings(admin=Depends(get_current_admin)):
    settings = await db.smtp_settings.find_one({}, {"_id": 0})
    if settings:
        settings["smtp_pass"] = "••••••••" if settings.get("smtp_pass") else ""
    return settings or {"smtp_host": SMTP_HOST, "smtp_port": SMTP_PORT_VAL, "smtp_user": SMTP_USER, "smtp_pass": "••••••••" if SMTP_PASS else "", "from_email": FROM_EMAIL, "is_configured": bool(SMTP_HOST and SMTP_USER)}


@api_router.put("/admin/smtp-settings")
async def admin_update_smtp_settings(data: dict, admin=Depends(get_current_admin)):
    if admin.get("role") != "super_admin":
        raise HTTPException(status_code=403, detail="Only super admin can update SMTP settings")
    settings = {"smtp_host": data.get("smtp_host", ""), "smtp_port": int(data.get("smtp_port", 587)), "smtp_user": data.get("smtp_user", ""), "from_email": data.get("from_email", "noreply@idsea.org"), "updated_at": now_iso()}
    if data.get("smtp_pass") and data["smtp_pass"] != "••••••••":
        settings["smtp_pass"] = data["smtp_pass"]
    else:
        existing = await db.smtp_settings.find_one({}, {"_id": 0})
        if existing:
            settings["smtp_pass"] = existing.get("smtp_pass", "")
    settings["is_configured"] = bool(settings["smtp_host"] and settings["smtp_user"])
    await db.smtp_settings.update_one({}, {"$set": settings}, upsert=True)
    return {"message": "SMTP settings updated", "is_configured": settings["is_configured"]}


@api_router.post("/admin/smtp-settings/test")
async def test_smtp_settings(admin=Depends(get_current_admin)):
    settings = await db.smtp_settings.find_one({}, {"_id": 0})
    if not settings or not settings.get("smtp_host"):
        return {"success": False, "message": "SMTP not configured. Please save settings first."}
    success = send_email_smtp([admin["email"]], "IDSEA - SMTP Test Email", "<h2>SMTP Configuration Test</h2><p>This is a test email from IDSEA admin panel. If you received this, your SMTP settings are working correctly!</p>", settings)
    return {"success": success, "message": "Test email sent to " + admin["email"] if success else "Failed to send. Check SMTP credentials."}


# =================== EMAIL TEMPLATES ===================

@api_router.get("/admin/email-templates")
async def admin_get_email_templates(admin=Depends(get_current_admin)):
    templates = await db.email_templates.find({}, {"_id": 0}).to_list(50)
    existing_keys = {t["key"] for t in templates}
    # Merge with defaults for any missing templates
    for key, default in DEFAULT_EMAIL_TEMPLATES.items():
        if key not in existing_keys:
            templates.append({"key": key, **default, "is_default": True, "is_custom": False})
        else:
            for t in templates:
                if t["key"] == key:
                    t["is_default"] = t.get("updated_at") is None
                    t["is_custom"] = False
    # Mark custom templates
    for t in templates:
        if t["key"] not in DEFAULT_EMAIL_TEMPLATES:
            t["is_custom"] = True
            t["is_default"] = False
    default_keys = list(DEFAULT_EMAIL_TEMPLATES.keys())
    return sorted(templates, key=lambda t: default_keys.index(t["key"]) if t["key"] in DEFAULT_EMAIL_TEMPLATES else 99)


@api_router.get("/admin/email-templates/{template_key}")
async def admin_get_email_template(template_key: str, admin=Depends(get_current_admin)):
    template = await db.email_templates.find_one({"key": template_key}, {"_id": 0})
    if not template:
        default = DEFAULT_EMAIL_TEMPLATES.get(template_key)
        if default:
            return {"key": template_key, **default, "is_default": True}
        raise HTTPException(status_code=404, detail="Template not found")
    template["is_default"] = False
    return template


@api_router.put("/admin/email-templates/{template_key}")
async def admin_update_email_template(template_key: str, data: dict, admin=Depends(get_current_admin)):
    is_default = template_key in DEFAULT_EMAIL_TEMPLATES
    if is_default:
        update = {
            "key": template_key,
            "name": data.get("name", DEFAULT_EMAIL_TEMPLATES[template_key]["name"]),
            "subject": data.get("subject", ""),
            "body": data.get("body", ""),
            "description": data.get("description", ""),
            "variables": data.get("variables", DEFAULT_EMAIL_TEMPLATES[template_key]["variables"]),
            "updated_at": now_iso(),
            "updated_by": admin["email"]
        }
    else:
        existing = await db.email_templates.find_one({"key": template_key})
        if not existing:
            raise HTTPException(status_code=404, detail="Template not found")
        update = {
            "name": data.get("name", existing.get("name", "")),
            "subject": data.get("subject", ""),
            "body": data.get("body", ""),
            "description": data.get("description", ""),
            "variables": data.get("variables", existing.get("variables", [])),
            "updated_at": now_iso(),
            "updated_by": admin["email"]
        }
    await db.email_templates.update_one({"key": template_key}, {"$set": update}, upsert=True)
    return {"message": f"Template '{template_key}' updated"}


@api_router.post("/admin/email-templates/{template_key}/reset")
async def admin_reset_email_template(template_key: str, admin=Depends(get_current_admin)):
    if template_key not in DEFAULT_EMAIL_TEMPLATES:
        raise HTTPException(status_code=400, detail="Unknown template key")
    await db.email_templates.delete_one({"key": template_key})
    return {"message": f"Template '{template_key}' reset to default"}


@api_router.post("/admin/email-templates/{template_key}/preview")
async def admin_preview_email_template(template_key: str, admin=Depends(get_current_admin)):
    template = await db.email_templates.find_one({"key": template_key}, {"_id": 0})
    if not template:
        template = DEFAULT_EMAIL_TEMPLATES.get(template_key)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    sample_vars = {
        "member_name": "Dr. John Doe",
        "email": "john.doe@example.com",
        "phone": "+91 98765 43210",
        "qualification": "Ph.D. (Dairy Science)",
        "organization": "National Dairy Research Institute",
        "membership_type": "Academic",
        "membership_id": "IDSEA20260001",
        "state": "Tamil Nadu",
        "payment_status": "Pending",
        "application_date": datetime.now().strftime("%d %B %Y"),
        "join_date": datetime.now().strftime("%d %B %Y"),
        "event_title": "International Dairy Conference 2026",
        "event_date": "15 March 2026",
        "event_end_date": "17 March 2026",
        "event_venue": "VCRI Namakkal, Tamil Nadu",
        "event_description": "A premier conference bringing together dairy scientists and entrepreneurs.",
        "registration_fee": "2,500",
        "speaker_details": "Dr. A. Elango, Dr. G. Kumaresan",
        "venue_map_link": "",
        "rejection_reason": "Incomplete documentation submitted",
        "participant_name": "Dr. John Doe",
        "participant_email": "john.doe@example.com",
        "registration_id": "REG-20260001",
        "registration_type": "Academic",
        "amount_paid": "Rs. 2,500",
        "certificate_type": "Participation",
        "certificate_id": "CERT-20260001",
        "verify_url": "https://idsea.org/verify/CERT-20260001",
    }
    rendered_subject = render_template(template.get("subject", ""), sample_vars)
    rendered_body = render_template(template.get("body", ""), sample_vars)
    return {"subject": rendered_subject, "body": rendered_body, "variables": template.get("variables", [])}


# =================== CUSTOM TEMPLATE CREATION ===================

@api_router.post("/admin/email-templates")
async def admin_create_custom_template(data: dict, admin=Depends(get_current_admin)):
    key = data.get("key", "").strip().lower().replace(" ", "_")
    if not key or not data.get("name") or not data.get("subject"):
        raise HTTPException(status_code=400, detail="Key, name, and subject required")
    if key in DEFAULT_EMAIL_TEMPLATES:
        raise HTTPException(status_code=400, detail="Cannot create template with reserved key")
    existing = await db.email_templates.find_one({"key": key})
    if existing:
        raise HTTPException(status_code=400, detail="Template key already exists")
    template = {
        "key": key,
        "name": data.get("name", ""),
        "subject": data.get("subject", ""),
        "body": data.get("body", DEFAULT_EMAIL_TEMPLATES["registration_submitted"]["body"]),
        "description": data.get("description", ""),
        "variables": data.get("variables", []),
        "is_custom": True,
        "created_at": now_iso(),
        "created_by": admin["email"]
    }
    await db.email_templates.insert_one(template)
    return {"message": f"Template '{key}' created", "key": key}


@api_router.delete("/admin/email-templates/{template_key}")
async def admin_delete_custom_template(template_key: str, admin=Depends(get_current_admin)):
    if template_key in DEFAULT_EMAIL_TEMPLATES:
        raise HTTPException(status_code=400, detail="Cannot delete default template. Use reset instead.")
    result = await db.email_templates.delete_one({"key": template_key})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Template not found")
    return {"message": f"Template '{template_key}' deleted"}


# =================== EMAIL QUEUE & CAMPAIGNS ===================

EMAIL_BATCH_SIZE = 50
EMAIL_BATCH_INTERVAL = 300  # 5 minutes in seconds
_email_scheduler_running = False


async def process_email_queue():
    """Background task: process pending emails in batches of 50 every 5 minutes"""
    global _email_scheduler_running
    _email_scheduler_running = True
    while True:
        try:
            pending = await db.email_queue.find(
                {"status": "pending"}
            ).sort("created_at", 1).limit(EMAIL_BATCH_SIZE).to_list(EMAIL_BATCH_SIZE)

            if pending:
                smtp_settings = await db.smtp_settings.find_one({}, {"_id": 0})
                sent_count = 0
                failed_count = 0
                for email_item in pending:
                    try:
                        await db.email_queue.update_one(
                            {"id": email_item["id"]},
                            {"$set": {"status": "processing"}}
                        )
                        success = send_email_smtp(
                            [email_item["recipient_email"]],
                            email_item["subject"],
                            email_item["body"],
                            smtp_settings
                        )
                        if success:
                            await db.email_queue.update_one(
                                {"id": email_item["id"]},
                                {"$set": {"status": "sent", "sent_at": now_iso()}}
                            )
                            sent_count += 1
                        else:
                            await db.email_queue.update_one(
                                {"id": email_item["id"]},
                                {"$set": {"status": "failed", "error": "SMTP send returned False", "retry_count": email_item.get("retry_count", 0) + 1}}
                            )
                            failed_count += 1
                    except Exception as e:
                        await db.email_queue.update_one(
                            {"id": email_item["id"]},
                            {"$set": {"status": "failed", "error": str(e)[:200], "retry_count": email_item.get("retry_count", 0) + 1}}
                        )
                        failed_count += 1

                logging.info(f"Email queue batch: sent={sent_count}, failed={failed_count}, remaining pending")

        except Exception as e:
            logging.error(f"Email queue processor error: {e}")

        await asyncio.sleep(EMAIL_BATCH_INTERVAL)


async def queue_email(recipient_email: str, recipient_name: str, subject: str, body: str, campaign_id: str = "", campaign_name: str = "", template_key: str = ""):
    """Add an email to the queue for batch processing"""
    await db.email_queue.insert_one({
        "id": str(uuid.uuid4()),
        "recipient_email": recipient_email,
        "recipient_name": recipient_name,
        "subject": subject,
        "body": body,
        "template_key": template_key,
        "campaign_id": campaign_id,
        "campaign_name": campaign_name,
        "status": "pending",
        "error": "",
        "retry_count": 0,
        "created_at": now_iso(),
        "scheduled_at": now_iso(),
        "sent_at": ""
    })


async def queue_bulk_emails(template_key: str, recipients: list, variables_list: list, campaign_name: str = ""):
    """Queue bulk emails using a template for batch sending"""
    template = await db.email_templates.find_one({"key": template_key}, {"_id": 0})
    if not template:
        template = DEFAULT_EMAIL_TEMPLATES.get(template_key)
    if not template:
        return 0

    campaign_id = str(uuid.uuid4())
    count = 0
    for i, recipient in enumerate(recipients):
        variables = variables_list[i] if i < len(variables_list) else {}
        subject = render_template(template.get("subject", ""), variables)
        body = render_template(template.get("body", ""), variables)
        await queue_email(
            recipient_email=recipient.get("email", ""),
            recipient_name=recipient.get("name", ""),
            subject=subject,
            body=body,
            campaign_id=campaign_id,
            campaign_name=campaign_name or template.get("name", ""),
            template_key=template_key
        )
        count += 1

    await db.email_logs.insert_one({
        "id": str(uuid.uuid4()),
        "subject": campaign_name or template.get("name", ""),
        "body": f"Queued {count} emails for batch sending",
        "recipients_count": count,
        "recipient_group": campaign_name,
        "campaign_id": campaign_id,
        "sent_by": "system",
        "sent_at": now_iso(),
        "status": "queued"
    })
    return count


@api_router.get("/admin/email-queue")
async def admin_get_email_queue(status: Optional[str] = None, limit: int = 100, admin=Depends(get_current_admin)):
    query = {}
    if status:
        query["status"] = status
    items = await db.email_queue.find(query, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)
    return items


@api_router.get("/admin/email-queue/stats")
async def admin_email_queue_stats(admin=Depends(get_current_admin)):
    pipeline = [{"$group": {"_id": "$status", "count": {"$sum": 1}}}]
    queue_stats = await db.email_queue.aggregate(pipeline).to_list(10)
    log_stats = await db.email_logs.aggregate(pipeline).to_list(10)
    queue_counts = {s["_id"]: s["count"] for s in queue_stats if s["_id"]}
    log_counts = {s["_id"]: s["count"] for s in log_stats if s["_id"]}
    return {
        "queue": queue_counts,
        "queue_total": sum(queue_counts.values()),
        "logs": log_counts,
        "logs_total": sum(log_counts.values()),
        "batch_size": EMAIL_BATCH_SIZE,
        "batch_interval_mins": EMAIL_BATCH_INTERVAL // 60,
        "scheduler_running": _email_scheduler_running,
    }


@api_router.post("/admin/email-queue/{email_id}/retry")
async def admin_retry_queued_email(email_id: str, admin=Depends(get_current_admin)):
    result = await db.email_queue.update_one(
        {"id": email_id, "status": "failed"},
        {"$set": {"status": "pending", "error": ""}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Email not found or not in failed state")
    return {"message": "Email re-queued for sending"}


@api_router.post("/admin/email-queue/retry-all-failed")
async def admin_retry_all_failed(admin=Depends(get_current_admin)):
    result = await db.email_queue.update_many(
        {"status": "failed"},
        {"$set": {"status": "pending", "error": ""}}
    )
    return {"message": f"{result.modified_count} failed emails re-queued"}


@api_router.delete("/admin/email-queue/clear-sent")
async def admin_clear_sent_queue(admin=Depends(get_current_admin)):
    result = await db.email_queue.delete_many({"status": "sent"})
    return {"message": f"{result.deleted_count} sent emails cleared"}


@api_router.post("/admin/email-campaign/send")
async def admin_send_campaign(data: dict, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    """Send email campaign to selected recipients using a template"""
    template_key = data.get("template_key")
    recipient_group = data.get("recipient_group", "all_members")
    campaign_name = data.get("campaign_name", "Manual Campaign")
    custom_variables = data.get("custom_variables", {})

    if not template_key:
        raise HTTPException(status_code=400, detail="template_key required")

    # Validate template exists
    tmpl = await db.email_templates.find_one({"key": template_key}, {"_id": 0})
    if not tmpl and template_key not in DEFAULT_EMAIL_TEMPLATES:
        raise HTTPException(status_code=400, detail=f"Template '{template_key}' not found")

    query = {"status": "approved"}
    if recipient_group != "all_members":
        if not await db.membership_plans.find_one({"key": recipient_group}) and recipient_group not in DEFAULT_ID_PREFIXES:
            raise HTTPException(400, "Invalid membership plan")
        query["membership_type"] = await membership_filter_value(recipient_group)

    members = await db.members.find(query, {"_id": 0}).to_list(10000)
    members_with_email = [m for m in members if m.get("email")]

    if not members_with_email:
        raise HTTPException(status_code=400, detail="No recipients found")

    recipients = [{"email": m["email"], "name": _full_name(m)} for m in members_with_email]
    variables_list = []
    for m in members_with_email:
        v = {
            "member_name": _full_name(m),
            "email": m.get("email", ""),
            "membership_id": m.get("membership_id", ""),
            "membership_type": m.get("membership_type", ""),
            "phone": m.get("phone", ""),
            **custom_variables,
        }
        variables_list.append(v)

    count = await queue_bulk_emails(template_key, recipients, variables_list, campaign_name)
    return {"message": f"Campaign '{campaign_name}' queued: {count} emails scheduled", "count": count}

@api_router.get("/admin/reports/monthly-growth")
async def admin_monthly_growth(admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    pipeline = [
        {"$addFields": {"month": {"$substr": ["$created_at", 0, 7]}}},
        {"$group": {"_id": "$month", "count": {"$sum": 1}}},
        {"$sort": {"_id": -1}},
        {"$limit": 12}, {"$sort":{"_id":1}}
    ]
    member_growth = await db.members.aggregate(pipeline).to_list(12)

    payment_pipeline = [
        {"$match": {"status": "paid"}},
        {"$addFields": {"month": {"$substr": ["$created_at", 0, 7]}}},
        {"$group": {"_id": "$month", "revenue": {"$sum":{"$cond":[{"$eq":[{"$ifNull":["$currency","INR"]},"INR"]},"$amount",0]}},
            "usd":{"$sum":{"$cond":[{"$eq":["$currency","USD"]},"$amount",0]}}, "count": {"$sum": 1}}},
        {"$sort": {"_id": -1}},
        {"$limit": 12}, {"$sort":{"_id":1}}
    ]
    revenue_growth = await db.payments.aggregate(payment_pipeline).to_list(12)

    type_dist = [{"_id":k,"count":v} for k,v in (await approved_member_counts()).items()]
    status_pipeline = [
        {"$group": {"_id": "$status", "count": {"$sum": 1}}}
    ]
    status_dist = await db.members.aggregate(status_pipeline).to_list(10)

    state_pipeline = [
        {"$match": {"status": "approved", "state": {"$nin": ["", None]}}},
        {"$group": {"_id": "$state", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 15}
    ]
    state_dist = await db.members.aggregate(state_pipeline).to_list(15)

    return {
        "member_growth": [{"month": m["_id"], "members": m["count"]} for m in member_growth],
        "revenue_growth": [{"month": r["_id"], "revenue": r["revenue"], "usd":r["usd"], "transactions": r["count"]} for r in revenue_growth],
        "type_distribution": [{"type": t["_id"], "count": t["count"]} for t in type_dist if t["_id"]],
        "status_distribution": [{"status": s["_id"], "count": s["count"]} for s in status_dist if s["_id"]],
        "state_distribution": [{"state": s["_id"], "count": s["count"]} for s in state_dist if s["_id"]],
    }


# =================== SLIDER MANAGEMENT ===================

@api_router.get("/public/sliders")
async def get_public_sliders():
    sliders = await db.sliders.find({"is_active": True}, {"_id": 0}).sort("order", 1).to_list(20)
    return sliders


@api_router.get("/admin/sliders")
async def admin_get_sliders(admin=Depends(get_current_admin)):
    return await db.sliders.find({}, {"_id": 0}).sort("order", 1).to_list(50)


@api_router.post("/admin/sliders")
async def admin_create_slider(data: SliderCreate, admin=Depends(get_current_admin)):
    slider = Slider(**data.model_dump())
    await db.sliders.insert_one(slider.model_dump())
    result = slider.model_dump()
    result.pop("_id", None)
    return result


@api_router.put("/admin/sliders/reorder")
async def admin_reorder_sliders(data: dict, admin=Depends(get_current_admin)):
    """Reorder sliders - must be before {slider_id} route"""
    items = data.get("items", [])
    for item in items:
        await db.sliders.update_one({"id": item["id"]}, {"$set": {"order": item["order"]}})
    return {"message": "Sliders reordered"}


@api_router.put("/admin/sliders/{slider_id}")
async def admin_update_slider(slider_id: str, data: SliderCreate, admin=Depends(get_current_admin)):
    update_data = data.model_dump()
    await db.sliders.update_one({"id": slider_id}, {"$set": update_data})
    return {"message": "Slider updated"}


@api_router.delete("/admin/sliders/{slider_id}")
async def admin_delete_slider(slider_id: str, admin=Depends(get_current_admin)):
    await db.sliders.delete_one({"id": slider_id})
    return {"message": "Slider deleted"}




# =================== MEMBERSHIP PLANS ===================

@api_router.get("/admin/membership-plans")
async def admin_get_membership_plans(admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    plans = await db.membership_plans.find({}, {"_id": 0}).to_list(100)
    if not plans:
        defaults = [
            {"id": str(uuid.uuid4()), "key": "academic", "label": "Academic", "fee_inr": 3100, "fee_usd": 50, "enabled": True, "description": "For academic professionals"},
            {"id": str(uuid.uuid4()), "key": "entrepreneur", "label": "Entrepreneur", "fee_inr": 5100, "fee_usd": 75, "enabled": True, "description": "For entrepreneurs in dairy industry"},
            {"id": str(uuid.uuid4()), "key": "corporate", "label": "Corporate", "fee_inr": 25100, "fee_usd": 300, "enabled": True, "description": "For corporate organizations"},
            {"id": str(uuid.uuid4()), "key": "international", "label": "International Delegates", "fee_inr": 0, "fee_usd": 100, "enabled": True, "description": "For international delegates"},
        ]
        for d in defaults:
            await db.membership_plans.insert_one(d)
        plans = defaults
    return [membership_plan_flags(p) for p in plans]


@api_router.post("/admin/membership-plans")
async def admin_create_membership_plan(data: dict, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    key = membership_key_text(data.get("key")).replace(" ", "_")
    if not key or key in ("all", "custom", "all_members") or resolve_membership_plan(key, await membership_catalogue_all()):
        raise HTTPException(409, "Choose a unique membership key")
    data["key"] = key
    if data.get("form_profile") not in (None,"standard","farmer"):
        raise HTTPException(400,"Invalid membership form profile")
    plan = {
        "id": str(uuid.uuid4()),
        "key": data.get("key", "").lower().replace(" ", "_"),
        "label": data.get("label", ""),
        "fee_inr": float(data.get("fee_inr", 0)),
        "fee_usd": float(data.get("fee_usd", 0)),
        "enabled": data.get("enabled", True),
        "description": data.get("description", ""),
        "validity_months": int(data.get("validity_months", 0)),
        "form_profile": data.get("form_profile") or ("farmer" if data.get("key","").lower().replace(" ","_")=="farmer" else "standard"),
        "created_at": now_iso(),
    }
    await db.membership_plans.insert_one(plan)
    plan.pop("_id", None)
    return plan


@api_router.put("/admin/membership-plans/{plan_id}")
async def admin_update_membership_plan(plan_id: str, data: dict, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    existing = await db.membership_plans.find_one({"id": plan_id})
    if not existing or data.get("key",existing["key"]) != existing["key"]:
        raise HTTPException(409,"Plan keys are permanent. Edit the display label instead.")
    if "validity_months" in data and int(data["validity_months"]) < 0:
        raise HTTPException(400,"Invalid validity")
    if "form_profile" in data and data["form_profile"] not in ("standard","farmer"):
        raise HTTPException(400,"Invalid membership form profile")
    update = {k: v for k, v in data.items() if k in ("key", "label", "fee_inr", "fee_usd", "enabled", "description", "validity_months","form_profile")}
    if "fee_inr" in update:
        update["fee_inr"] = float(update["fee_inr"])
    if "fee_usd" in update:
        update["fee_usd"] = float(update["fee_usd"])
    update["updated_at"] = now_iso()
    await db.membership_plans.update_one({"id": plan_id}, {"$set": update})
    return {"message": "Plan updated"}


@api_router.delete("/admin/membership-plans/{plan_id}")
async def admin_delete_membership_plan(plan_id: str, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    plan = await db.membership_plans.find_one({"id": plan_id})
    if not plan:
        raise HTTPException(404, "Plan not found")
    keys = await member_keys(plan["key"])
    for collection,fields in ((db.members, ["membership_type"]), (db.payments, ["membership_type"]),
        (db.event_registrations, ["membership_type", "member_category"]), (db.membership_id_config, ["type"]),
        (db.certificate_templates, ["linked_membership_types", "linked_membership_type"]),
        (db.upgrade_requests, ["old_type","new_type"])):
        if await collection.find_one({"$or":[{field:{"$in":keys}} for field in fields]}, {"_id":1}):
            raise HTTPException(409, "Plan is in use. Disable it instead.")
    await db.membership_plans.delete_one({"id": plan_id})
    return {"message": "Plan deleted"}


@api_router.get("/public/membership-plans")
async def public_get_membership_plans():
    plans = await db.membership_plans.find({"enabled": True}, {"_id": 0}).to_list(100)
    if not plans and not await db.membership_plans.count_documents({}):
        plans = [
            {"key": "academic", "label": "Academic", "fee_inr": 3100, "fee_usd": 50, "enabled": True},
            {"key": "entrepreneur", "label": "Entrepreneur", "fee_inr": 5100, "fee_usd": 75, "enabled": True},
            {"key": "corporate", "label": "Corporate", "fee_inr": 25100, "fee_usd": 300, "enabled": True},
            {"key": "international", "label": "International Delegates", "fee_inr": 0, "fee_usd": 100, "enabled": True},
        ]
    return [membership_plan_flags(p) for p in plans]


# =================== MEMBERSHIP ID CONFIG ===================

DEFAULT_ID_PREFIXES = {
    "academic": "ACD",
    "entrepreneur": "ENT",
    "corporate": "COP",
    "international": "INT",
    "student": "STUD",
    "students_membership": "STUD",
}


async def membership_prefix_resolution(membership_type,plans=None,configs=None):
    if plans is None: plans=await membership_catalogue_all()
    if configs is None: configs=await db.membership_id_config.find({},{"_id":0}).to_list(None)
    plan=resolve_membership_plan(membership_type,plans)
    key=(plan or {}).get("key",membership_type)
    family=membership_key_family(key) or membership_key_family((plan or {}).get("label"))
    matching=[]
    for c in configs:
        raw=c.get("type")
        if not raw or not c.get("prefix"): continue
        resolved=resolve_membership_plan(raw,plans)
        if raw==key or (plan and resolved and resolved.get("key")==key):
            matching.append(c)
    # Legacy-only categories retain exact stored configuration; do not guess across ambiguous plans.
    values=sorted({c["prefix"] for c in matching})
    preferred=next((c for c in matching if c["type"]==key),None) or (matching[0] if matching else None)
    fallback=DEFAULT_ID_PREFIXES.get(key,DEFAULT_ID_PREFIXES.get(family,"MEM"))
    return {"type":key,"label":(plan or {}).get("label") or key,"prefix":preferred["prefix"] if preferred else fallback,
            "is_default":not bool(preferred),"student_format":membership_student_format(key,plan),
            "source_type":preferred["type"] if preferred else key,"conflict":len(values)>1,
            "conflicting_prefixes":values if len(values)>1 else [],"matching_types":list(dict.fromkeys(c["type"] for c in matching))}

async def get_membership_prefix(membership_type: str) -> str:
    resolved=await membership_prefix_resolution(membership_type)
    if resolved["conflict"]:
        raise HTTPException(409,"Conflicting membership prefixes; review Membership ID Prefix settings before issuing an ID")
    return resolved["prefix"]


async def generate_membership_id(membership_type: str) -> str:
    """Generate next membership ID using configured prefix — continuous serial across ALL members (not just approved)"""
    prefix = await get_membership_prefix(membership_type)
    is_student = membership_student_format(membership_type,resolve_membership_plan(membership_type,await membership_catalogue_all()))
    # Seed with all historical serials, including inactive memberships.
    all_members = await db.members.find(
        {"membership_id": {"$regex": f"^{re.escape(prefix)}/"}},
        {"_id": 0, "membership_id": 1}
    ).to_list(None)
    max_serial = 0
    for m in all_members:
        try:
            s = int(m["membership_id"].split("/")[-1])
            if s > max_serial:
                max_serial = s
        except (ValueError, IndexError):
            pass
    # Bootstrap from historic IDs. Mongo serializes increments for concurrent approvals.
    counters = db.membership_serials
    try:
        await counters.update_one({"_id": prefix}, {"$max": {"last": max_serial}}, upsert=True)
    except DuplicateKeyError:
        await counters.update_one({"_id": prefix}, {"$max": {"last": max_serial}})
    serial_doc = await counters.find_one_and_update({"_id": prefix}, {"$inc": {"last": 1}}, return_document=True)
    max_serial = serial_doc["last"] - 1
    if is_student:
        # Student: STUD/IDSEA/YEAR/000001 (6 digits, year included, serial continuous)
        year = str(datetime.now().year)
        serial = str(max_serial + 1).zfill(6)
        return f"{prefix}/IDSEA/{year}/{serial}"
    else:
        serial = str(max_serial + 1).zfill(4)
        return f"{prefix}/IDSEA/{serial}"


# =================== JOURNAL MANAGEMENT ===================

@api_router.get("/admin/journal/settings")
async def admin_get_journal_settings(admin=Depends(get_current_admin)):
    settings = await db.journal_settings.find_one({}, {"_id": 0})
    if not settings:
        settings = {"coming_soon": True, "journal_name": "Journal of Dairy Science and Enterprise", "abbreviation": "JDSE", "description": "", "cover_image": "", "meta_title": "", "meta_description": "", "meta_keywords": ""}
    return settings


@api_router.put("/admin/journal/settings")
async def admin_update_journal_settings(data: dict, admin=Depends(get_current_admin)):
    data["updated_at"] = now_iso()
    await db.journal_settings.update_one({}, {"$set": data}, upsert=True)
    return {"message": "Journal settings updated"}


@api_router.get("/admin/journal/board")
async def admin_get_journal_board(admin=Depends(get_current_admin)):
    sections = await db.journal_board.find({}, {"_id": 0}).sort("order", 1).to_list(50)
    return sections


@api_router.post("/admin/journal/board")
async def admin_add_journal_section(data: dict, admin=Depends(get_current_admin)):
    section = {
        "id": str(uuid.uuid4()),
        "title": data.get("title", "New Section"),
        "order": data.get("order", 99),
        "members": data.get("members", []),
        "created_at": now_iso(),
    }
    await db.journal_board.insert_one(section)
    return {"message": "Section added", "id": section["id"]}


@api_router.put("/admin/journal/board/{section_id}")
async def admin_update_journal_section(section_id: str, data: dict, admin=Depends(get_current_admin)):
    data.pop("_id", None)
    data["updated_at"] = now_iso()
    await db.journal_board.update_one({"id": section_id}, {"$set": data})
    return {"message": "Section updated"}


@api_router.delete("/admin/journal/board/{section_id}")
async def admin_delete_journal_section(section_id: str, admin=Depends(get_current_admin)):
    await db.journal_board.delete_one({"id": section_id})
    return {"message": "Section deleted"}


@api_router.get("/public/journal")
async def get_public_journal():
    settings = await db.journal_settings.find_one({}, {"_id": 0}) or {"coming_soon": True, "journal_name": "Journal of Dairy Science and Enterprise", "abbreviation": "JDSE"}
    board = await db.journal_board.find({}, {"_id": 0}).sort("order", 1).to_list(50) if not settings.get("coming_soon") else []
    return {"settings": settings, "board": board}


@api_router.get("/admin/membership-id-config")
async def admin_get_membership_id_config(admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    plans=await membership_catalogue_all()
    configs=await db.membership_id_config.find({},{"_id":0}).to_list(None)
    rows=[]
    seen=set()
    for plan in plans:
        key=plan.get("key")
        if not key or key in seen: continue
        seen.add(key)
        row=await membership_prefix_resolution(key,plans,configs)
        prefix=row["prefix"]
        row["sample_id"]=f"{prefix}/IDSEA/{datetime.now().year}/000001" if row["student_format"] else f"{prefix}/IDSEA/0001"
        rows.append(row)
    return rows

@api_router.put("/admin/membership-id-config/{membership_type}")
async def admin_update_membership_id_prefix(membership_type: str, data: dict, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    prefix=str(data.get("prefix") or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{1,24}",prefix):
        raise HTTPException(400,"Prefix must contain 1–24 letters or digits")
    plans=await membership_catalogue_all()
    plan=resolve_membership_plan(membership_type,plans)
    if not plan: raise HTTPException(404,"Membership plan not found or ambiguous")
    resolved=await membership_prefix_resolution(plan["key"],plans)
    if resolved["conflict"]:
        raise HTTPException(409,"Conflicting historical prefix settings must be reviewed before editing")
    # Update the existing configuration(s), not a duplicate plan-key record.
    types=resolved["matching_types"]
    if types:
        await db.membership_id_config.update_many({"type":{"$in":types}},{"$set":{"prefix":prefix,"updated_at":now_iso(),"updated_by":admin["email"]}})
    else:
        await db.membership_id_config.update_one({"type":resolved["source_type"]},{"$set":{"prefix":prefix,"updated_at":now_iso(),"updated_by":admin["email"]}},upsert=True)
    sample=f"{prefix}/IDSEA/{datetime.now().year}/000001" if resolved["student_format"] else f"{prefix}/IDSEA/0001"
    return {"message":"Membership prefix updated; existing membership IDs unchanged","sample_id":sample}


# Public PDF upload for registration documents
@api_router.post("/public/upload-pdf")
async def public_upload_pdf(file: UploadFile = File(...)):
    try:
        if not file.filename.lower().endswith('.pdf'):
            raise HTTPException(status_code=400, detail="Only PDF files are allowed")
        content = await file.read()
        if len(content) > 10 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File too large. Max 10MB.")
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        ext = os.path.splitext(file.filename)[1]
        fname = f"{uuid.uuid4()}{ext}"
        fpath = UPLOAD_DIR / fname
        with open(fpath, 'wb') as f:
            f.write(content)
        if not fpath.exists():
            raise HTTPException(status_code=500, detail="File verification failed")
        logging.info(f"PDF upload OK: {fpath} size={len(content)}")
        return {"url": f"/api/uploads/{fname}", "file_url": f"/api/uploads/{fname}", "filename": fname}
    except HTTPException:
        raise
    except Exception as e:
        logging.error(f"PDF upload failed: {e}")
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")


# =================== WHATSAPP (AK NEXUS) SERVICE ===================


# WhatsApp Server Integration (whatsapp-server-4)


WHATSAPP_SERVER_URL = os.environ.get("WHATSAPP_SERVER_URL", "")


async def get_whatsapp_settings():
    settings = await db.whatsapp_settings.find_one({}, {"_id": 0})
    return settings or {}


async def wa_server_post(endpoint: str, body: dict, is_json: bool = True):
    """Make POST request to WhatsApp Server API with Bearer auth."""
    settings = await get_whatsapp_settings()
    token = settings.get("api_key", "")
    server_url = settings.get("server_url", "") or WHATSAPP_SERVER_URL
    if not token or not server_url:
        return {"ok": False, "error": "WhatsApp server URL or API key not configured"}
    url = f"{server_url.rstrip('/')}/{endpoint.lstrip('/')}"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            resp = await client.post(url, json=body, headers=headers)
            logging.info(f"WhatsApp Server {endpoint} -> HTTP {resp.status_code}")
            if resp.status_code == 401:
                return {"ok": False, "error": "Authentication failed. Check API key."}
            if resp.status_code == 429:
                return {"ok": False, "error": "Rate limited. Try again later."}
            try:
                data = resp.json()
            except Exception:
                return {"ok": False, "error": f"Invalid response: {resp.text[:200]}"}
            # Normalize: if response has 'detail' (error), convert to standard format
            if resp.status_code >= 400 or "detail" in data:
                return {"ok": False, "error": data.get("detail", data.get("error", f"HTTP {resp.status_code}"))}
            # Ensure ok field exists
            if "ok" not in data:
                data["ok"] = resp.status_code < 300
            return data
        except httpx.TimeoutException:
            return {"ok": False, "error": "Request timed out"}
        except Exception as e:
            logging.error(f"WhatsApp Server API error: {e}")
            return {"ok": False, "error": str(e)}


async def wa_server_get(endpoint: str):
    """Make GET request to WhatsApp Server API."""
    settings = await get_whatsapp_settings()
    token = settings.get("api_key", "")
    server_url = settings.get("server_url", "") or WHATSAPP_SERVER_URL
    if not token or not server_url:
        return {"ok": False, "error": "WhatsApp server URL or API key not configured"}
    url = f"{server_url.rstrip('/')}/{endpoint.lstrip('/')}"
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            resp = await client.get(url, headers=headers)
            if resp.status_code == 401:
                return {"ok": False, "error": "Auth failed. Check API key."}
            try:
                data = resp.json()
            except Exception:
                return {"ok": False, "error": resp.text[:200]}
            if resp.status_code >= 400 or "detail" in data:
                return {"ok": False, "error": data.get("detail", data.get("error", f"HTTP {resp.status_code}"))}
            if "ok" not in data:
                data["ok"] = resp.status_code < 300
            return data
        except Exception as e:
            return {"ok": False, "error": str(e)}


async def send_whatsapp_message(phone: str, message: str, session_id: str = None):
    """Send a WhatsApp text message via WhatsApp Server /api/v1/send/text."""
    settings = await get_whatsapp_settings()
    if not settings.get("enabled", False):
        return False
    sid = session_id or settings.get("session_id", "primary")
    phone = phone.strip().replace("+", "").replace(" ", "").replace("-", "")
    if len(phone) == 10:
        phone = "91" + phone
    body = {"session_id": sid, "to": phone, "text": message}
    result = await wa_server_post("api/v1/send/text", body)
    is_success = result.get("ok", False) is True
    await db.whatsapp_logs.insert_one({
        "id": str(uuid.uuid4()), "phone": phone, "message": message[:200],
        "session_id": sid, "msg_type": "text",
        "status": "sent" if is_success else "failed",
        "error": "" if is_success else result.get("error", ""),
        "response": str(result)[:500], "sent_at": now_iso()
    })
    if not is_success:
        logging.warning(f"WhatsApp text to {phone}: {result.get('error', 'unknown error')}")
    return is_success


async def send_whatsapp_image(phone: str, media_url: str, caption: str = "", session_id: str = None):
    """Send image via WhatsApp Server /api/v1/send/media."""
    settings = await get_whatsapp_settings()
    if not settings.get("enabled", False):
        return False
    sid = session_id or settings.get("session_id", "primary")
    phone = phone.strip().replace("+", "").replace(" ", "").replace("-", "")
    if len(phone) == 10:
        phone = "91" + phone
    # Download file and send via multipart
    server_url = settings.get("server_url", "") or WHATSAPP_SERVER_URL
    token = settings.get("api_key", "")
    if not server_url or not token:
        return False
    url = f"{server_url.rstrip('/')}/api/v1/send/media"
    async with httpx.AsyncClient(timeout=60) as client:
        try:
            # Download the image first
            img_resp = await client.get(media_url)
            if img_resp.status_code != 200:
                logging.warning(f"Failed to download image from {media_url}")
                return False
            files = {"file": ("image.jpg", img_resp.content, "image/jpeg")}
            data = {"session_id": sid, "to": phone, "media_type": "image"}
            if caption:
                data["caption"] = caption
            resp = await client.post(url, headers={"Authorization": f"Bearer {token}"}, files=files, data=data)
            result = resp.json() if resp.status_code == 200 else {"ok": False}
        except Exception as e:
            logging.error(f"WhatsApp image send error: {e}")
            result = {"ok": False, "error": str(e)}
    is_success = result.get("ok", False)
    await db.whatsapp_logs.insert_one({
        "id": str(uuid.uuid4()), "phone": phone, "message": caption[:200],
        "session_id": sid, "msg_type": "image", "media_url": media_url,
        "status": "sent" if is_success else "failed",
        "response": str(result)[:500], "sent_at": now_iso()
    })
    return is_success


async def send_whatsapp_document(phone: str, media_url: str, caption: str = "", session_id: str = None):
    """Send document via WhatsApp Server /api/v1/send/media."""
    settings = await get_whatsapp_settings()
    if not settings.get("enabled", False):
        return False
    sid = session_id or settings.get("session_id", "primary")
    phone = phone.strip().replace("+", "").replace(" ", "").replace("-", "")
    if len(phone) == 10:
        phone = "91" + phone
    server_url = settings.get("server_url", "") or WHATSAPP_SERVER_URL
    token = settings.get("api_key", "")
    if not server_url or not token:
        return False
    url = f"{server_url.rstrip('/')}/api/v1/send/media"
    async with httpx.AsyncClient(timeout=60) as client:
        try:
            doc_resp = await client.get(media_url)
            if doc_resp.status_code != 200:
                return False
            files = {"file": ("document.pdf", doc_resp.content, "application/pdf")}
            data = {"session_id": sid, "to": phone, "media_type": "document"}
            if caption:
                data["caption"] = caption
            resp = await client.post(url, headers={"Authorization": f"Bearer {token}"}, files=files, data=data)
            result = resp.json() if resp.status_code == 200 else {"ok": False}
        except Exception as e:
            logging.error(f"WhatsApp document send error: {e}")
            result = {"ok": False, "error": str(e)}
    is_success = result.get("ok", False) is True
    await db.whatsapp_logs.insert_one({
        "id": str(uuid.uuid4()), "phone": phone, "message": caption[:200],
        "session_id": sid, "msg_type": "document", "media_url": media_url,
        "status": "sent" if is_success else "failed",
        "response": str(result)[:500], "sent_at": now_iso()
    })
    return is_success


async def send_whatsapp_document_bytes(phone: str, file_bytes: bytes, filename: str, caption: str = "", session_id: str = None):
    """Send document from raw bytes via WhatsApp Server /api/v1/send/media."""
    settings = await get_whatsapp_settings()
    if not settings.get("enabled", False):
        return False
    sid = session_id or settings.get("session_id", "primary")
    phone = phone.strip().replace("+", "").replace(" ", "").replace("-", "")
    if len(phone) == 10:
        phone = "91" + phone
    server_url = settings.get("server_url", "") or WHATSAPP_SERVER_URL
    token = settings.get("api_key", "")
    if not server_url or not token:
        return False
    url = f"{server_url.rstrip('/')}/api/v1/send/media"
    async with httpx.AsyncClient(timeout=60) as client:
        try:
            files = {"file": (filename, file_bytes, "application/pdf")}
            data = {"session_id": sid, "to": phone, "media_type": "document"}
            if caption:
                data["caption"] = caption
            resp = await client.post(url, headers={"Authorization": f"Bearer {token}"}, files=files, data=data)
            result = resp.json() if resp.status_code < 300 else {"ok": False, "error": f"HTTP {resp.status_code}"}
        except Exception as e:
            logging.error(f"WhatsApp document bytes send error: {e}")
            result = {"ok": False, "error": str(e)}
    is_success = result.get("ok", False) is True
    await db.whatsapp_logs.insert_one({
        "id": str(uuid.uuid4()), "phone": phone, "message": caption[:200],
        "session_id": sid, "msg_type": "document",
        "status": "sent" if is_success else "failed",
        "response": str(result)[:500], "sent_at": now_iso()
    })
    return is_success


async def _render_wa_template(template_key: str, variables: dict) -> str:
    """Render a WhatsApp template message with variables. Returns empty string if template disabled."""
    db_tpl = await db.whatsapp_templates.find_one({"key": template_key}, {"_id": 0})
    if db_tpl and db_tpl.get("enabled", True):
        text = db_tpl.get("message", "")
    else:
        defaults = {d["key"]: d["message"] for d in WA_DEFAULT_TEMPLATES}
        text = defaults.get(template_key, "")
    if not text:
        return ""
    try:
        return text.format(**variables)
    except KeyError:
        for k, v in variables.items():
            text = text.replace("{" + k + "}", str(v))
        return text


async def send_whatsapp_notification(phone: str, notification_type: str, variables: dict):
    """Send WhatsApp notification using DB-stored templates with optional attachment."""
    # Try DB template first
    db_template = await db.whatsapp_templates.find_one({"key": notification_type}, {"_id": 0})
    if db_template and db_template.get("enabled", True):
        template_text = db_template.get("message", "")
        attachment_url = db_template.get("attachment_url", "")
        attachment_type = db_template.get("attachment_type", "")
    else:
        # Fallback to hardcoded defaults
        defaults = {d["key"]: d["message"] for d in WA_DEFAULT_TEMPLATES}
        template_text = defaults.get(notification_type, "")
        attachment_url = ""
        attachment_type = ""
    if not template_text:
        return False
    try:
        message = template_text.format(**variables)
    except KeyError:
        message = template_text
        for k, v in variables.items():
            message = message.replace("{" + k + "}", str(v))
    # Send with attachment if configured
    if attachment_url and attachment_type == "image":
        return await send_whatsapp_image(phone, attachment_url, message)
    elif attachment_url and attachment_type == "document":
        return await send_whatsapp_document(phone, attachment_url, message)
    return await send_whatsapp_message(phone, message)


# =================== WHATSAPP ADMIN ENDPOINTS ===================

@api_router.get("/admin/whatsapp-settings")
async def admin_get_whatsapp_settings(admin=Depends(get_current_admin)):
    settings = await get_whatsapp_settings()
    if not settings:
        settings = {"server_url": "", "api_key": "", "session_id": "primary", "enabled": False, "auto_notifications": {}}
    token = settings.get("api_key", "")
    settings["api_key_masked"] = ("*" * 8 + token[-5:]) if len(token) > 5 else token
    settings["api_key"] = token
    return settings


@api_router.put("/admin/whatsapp-settings")
async def admin_update_whatsapp_settings(data: dict, admin=Depends(get_current_admin)):
    update = {
        "enabled": data.get("enabled", False),
        "session_id": data.get("session_id", "primary"),
        "auto_notifications": data.get("auto_notifications", {
            "membership_submitted": True, "membership_approved": True,
            "membership_denied": True, "event_registered": True,
            "room_allotment": True, "payment_received": True,
            "event_invite": True, "event_certificate": True,
            "event_payment_confirmed": True, "certificate_issued": True,
        }),
        "updated_at": now_iso()
    }
    if data.get("api_key") and not data["api_key"].startswith("*"):
        update["api_key"] = data["api_key"]
    if data.get("server_url"):
        update["server_url"] = data["server_url"].rstrip("/")
    await db.whatsapp_settings.update_one({}, {"$set": update}, upsert=True)
    return {"message": "WhatsApp settings updated"}


@api_router.get("/admin/whatsapp/status")
async def admin_whatsapp_status(admin=Depends(get_current_admin)):
    settings = await get_whatsapp_settings()
    server_url = settings.get("server_url", "") or WHATSAPP_SERVER_URL
    sid = settings.get("session_id", "primary")
    token = settings.get("api_key", "")
    if not server_url or not token:
        return {"status": "not_configured", "session_id": sid}
    # WhatsApp server may not have a status endpoint — verify by checking server reachability
    url = f"{server_url.rstrip('/')}/api/v1/send/text"
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            # OPTIONS/HEAD to check server is alive without sending a message
            resp = await client.options(url, headers={"Authorization": f"Bearer {token}"})
            if resp.status_code in (200, 204, 405):
                return {"status": "success", "session_id": sid, "message": f"Server reachable, session: {sid}"}
            if resp.status_code == 401:
                return {"status": "error", "session_id": sid, "message": "API key invalid"}
            return {"status": "error", "session_id": sid, "message": f"Server returned HTTP {resp.status_code}"}
        except Exception as e:
            return {"status": "error", "session_id": sid, "message": f"Cannot reach server: {str(e)[:100]}"}


@api_router.post("/admin/whatsapp/send-test")
async def admin_whatsapp_send_test(data: dict, admin=Depends(get_current_admin)):
    phone = data.get("phone", "")
    message = data.get("message", "This is a test message from IDSEA Admin Panel.")
    media_url = data.get("media_url", "")
    media_type = data.get("media_type", "")
    if not phone:
        raise HTTPException(status_code=400, detail="Phone number required")
    settings = await get_whatsapp_settings()
    sid = settings.get("session_id", "primary")

    if media_type == "image" and media_url:
        success = await send_whatsapp_image(phone, media_url, message, sid)
    elif media_type == "document" and media_url:
        success = await send_whatsapp_document(phone, media_url, message, sid)
    else:
        success = await send_whatsapp_message(phone, message, sid)

    if not success:
        return {"status": "error", "message": "Send failed"}
    return {"status": "success", "message": "Test message sent"}


@api_router.post("/admin/whatsapp/send-bulk")
async def admin_whatsapp_send_bulk(data: dict, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    message = data.get("message", "")
    target = data.get("target", "all_members")
    event_id = data.get("event_id", "")
    membership_filter = data.get("membership_type", "")
    if not message:
        raise HTTPException(status_code=400, detail="Message is required")

    async def _send_bulk():
        recipients = []
        if target == "event_registered" and event_id:
            regs = await db.event_registrations.find({"event_id": event_id}, {"_id": 0}).to_list(5000)
            recipients = [{"name": r.get("name", ""), "phone": r.get("phone", "")} for r in regs if r.get("phone")]
        else:
            query = {"status": "approved"}
            if membership_filter and membership_filter != "all":
                query["membership_type"] = await membership_filter_value(membership_filter)
            members = await db.members.find(query, {"_id": 0}).to_list(10000)
            recipients = [{"name": _full_name(m), "phone": m.get("phone", "")} for m in members if m.get("phone")]
        sent, failed = 0, 0
        for r in recipients:
            personalized = message.replace("{name}", r["name"])
            success = await send_whatsapp_message(r["phone"], personalized)
            if success:
                sent += 1
            else:
                failed += 1
            await asyncio.sleep(1)
        await db.whatsapp_logs.insert_one({
            "id": str(uuid.uuid4()), "type": "bulk", "target": target,
            "event_id": event_id, "message": message[:200],
            "total_recipients": len(recipients), "sent": sent, "failed": failed, "sent_at": now_iso()
        })

    background_tasks.add_task(_send_bulk)
    return {"message": "Bulk message sending started in background"}


# ============ WHATSAPP MARKETING CAMPAIGN ============

def _gen_ref_code():
    import string, random
    chars = string.ascii_uppercase + string.digits
    return "IDSEA-" + "".join(random.choices(chars, k=6))


@api_router.post("/admin/whatsapp/campaign")
async def create_whatsapp_campaign(data: dict, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    message = data.get("message", "")
    if not message:
        raise HTTPException(400, "Message is required")

    campaign_id = str(uuid.uuid4())
    campaign = {
        "id": campaign_id,
        "name": data.get("name", "Untitled Campaign"),
        "message": message,
        "batch_size": max(1, min(50, int(data.get("batch_size", 10)))),
        "interval_seconds": max(5, int(data.get("interval_seconds", 30))),
        "target": data.get("target", "all_members"),
        "membership_type": data.get("membership_type", "all"),
        "event_id": data.get("event_id", ""),
        "custom_phones": data.get("custom_phones", []),
        "media_url": data.get("media_url", ""),
        "media_type": data.get("media_type", ""),
        "add_reference_code": data.get("add_reference_code", True),
        "status": "running",
        "total": 0, "sent": 0, "failed": 0,
        "created_at": now_iso(), "updated_at": now_iso(),
    }
    await db.whatsapp_campaigns.insert_one(campaign)
    campaign.pop("_id", None)

    async def _run_campaign():
        try:
            recipients = []
            target = campaign["target"]
            if target == "event_registered" and campaign["event_id"]:
                regs = await db.event_registrations.find({"event_id": campaign["event_id"]}, {"_id": 0}).to_list(5000)
                recipients = [{"name": r.get("name", ""), "phone": r.get("phone", "")} for r in regs if r.get("phone")]
            elif target == "custom":
                recipients = [p for p in campaign["custom_phones"] if p.get("phone")]
            else:
                query = {"status": "approved"}
                mf = campaign["membership_type"]
                if mf and mf != "all":
                    query["membership_type"] = await membership_filter_value(mf)
                members = await db.members.find(query, {"_id": 0}).to_list(10000)
                recipients = [{"name": _full_name(m), "phone": m.get("phone", "")} for m in members if m.get("phone")]

            total = len(recipients)
            await db.whatsapp_campaigns.update_one({"id": campaign_id}, {"$set": {"total": total, "updated_at": now_iso()}})

            batch_size = campaign["batch_size"]
            interval = campaign["interval_seconds"]
            media_url = campaign["media_url"]
            media_type = campaign["media_type"]
            add_ref = campaign["add_reference_code"]
            sent, failed = 0, 0

            for batch_start in range(0, total, batch_size):
                batch = recipients[batch_start:batch_start + batch_size]
                for r in batch:
                    ref = _gen_ref_code() if add_ref else ""
                    name = r.get("name", "Member")
                    personalized = message.replace("{name}", name)
                    if ref:
                        personalized += f"\n\nRef: {ref}"

                    success = False
                    if media_type == "image" and media_url:
                        success = await send_whatsapp_image(r["phone"], media_url, personalized)
                    elif media_type == "document" and media_url:
                        success = await send_whatsapp_document(r["phone"], media_url, personalized)
                    else:
                        success = await send_whatsapp_message(r["phone"], personalized)

                    if success:
                        sent += 1
                    else:
                        failed += 1

                    await asyncio.sleep(0.5)

                await db.whatsapp_campaigns.update_one(
                    {"id": campaign_id},
                    {"$set": {"sent": sent, "failed": failed, "updated_at": now_iso()}}
                )

                if batch_start + batch_size < total:
                    await asyncio.sleep(interval)

            await db.whatsapp_campaigns.update_one(
                {"id": campaign_id},
                {"$set": {"status": "completed", "sent": sent, "failed": failed, "updated_at": now_iso()}}
            )
        except Exception as e:
            logging.error(f"Campaign {campaign_id} error: {e}")
            await db.whatsapp_campaigns.update_one(
                {"id": campaign_id},
                {"$set": {"status": "failed", "updated_at": now_iso()}}
            )

    background_tasks.add_task(_run_campaign)
    return {"message": "Campaign started", "campaign_id": campaign_id, "campaign": campaign}


@api_router.get("/admin/whatsapp/campaigns")
async def list_whatsapp_campaigns(admin=Depends(get_current_admin)):
    return await db.whatsapp_campaigns.find({}, {"_id": 0}).sort("created_at", -1).to_list(50)


@api_router.get("/admin/whatsapp/campaigns/{campaign_id}")
async def get_whatsapp_campaign(campaign_id: str, admin=Depends(get_current_admin)):
    c = await db.whatsapp_campaigns.find_one({"id": campaign_id}, {"_id": 0})
    if not c:
        raise HTTPException(404, "Campaign not found")
    return c


@api_router.get("/admin/whatsapp/logs")
async def admin_whatsapp_logs(admin=Depends(get_current_admin), limit: int = 100):
    logs = await db.whatsapp_logs.find({}, {"_id": 0}).sort("sent_at", -1).to_list(limit)
    return logs


@api_router.post("/whatsapp/webhook")
async def whatsapp_webhook(data: dict):
    logging.info(f"WhatsApp webhook received: {str(data)[:500]}")
    await db.whatsapp_webhooks.insert_one({
        "id": str(uuid.uuid4()), "data": data, "received_at": now_iso()
    })
    return {"status": "ok"}



# =================== WHATSAPP TEMPLATES CRUD ===================

WA_DEFAULT_TEMPLATES = [
    {
        "key": "membership_submitted", "name": "Membership Submitted",
        "message": "Hello {name},\n\nThank you for applying for IDSEA {membership_type} membership.\n\nYour application has been received and is under review. We will notify you once it is processed.\n\nRegards,\nIDSEA Team",
        "variables": ["name", "membership_type", "email", "phone"],
        "description": "Sent when a new membership application is received",
        "attachment_url": "", "attachment_type": "", "enabled": True,
    },
    {
        "key": "membership_approved", "name": "Membership Approved",
        "message": "Congratulations {name}!\n\nYour IDSEA membership has been approved.\n\nMembership ID: {membership_id}\nType: {membership_type}\n\nWelcome to the IDSEA family!\n\nRegards,\nIDSEA Team",
        "variables": ["name", "membership_id", "membership_type"],
        "description": "Sent when membership is approved (certificate auto-attached)",
        "attachment_url": "", "attachment_type": "", "enabled": True,
    },
    {
        "key": "membership_denied", "name": "Membership Denied",
        "message": "Dear {name},\n\nWe regret to inform you that your IDSEA membership application has been denied.\n\nPlease contact us at info@idsea.org for more details.\n\nRegards,\nIDSEA Team",
        "variables": ["name", "membership_type"],
        "description": "Sent when membership is denied by admin",
        "attachment_url": "", "attachment_type": "", "enabled": True,
    },
    {
        "key": "event_registered", "name": "Event Registration Confirmed",
        "message": "Hello {name},\n\nYou have been successfully registered for:\n\n*{event_title}*\nDate: {event_date}\nVenue: {event_venue}\n{venue_map_link}\nTotal Amount: Rs. {total_amount}\n\nPayment Status: {payment_status}\n\nRegards,\nIDSEA Team",
        "variables": ["name", "event_title", "event_date", "event_venue", "venue_map_link", "total_amount", "payment_status"],
        "description": "Sent after successful event registration",
        "attachment_url": "", "attachment_type": "", "enabled": True,
    },
    {
        "key": "room_allotment", "name": "Room Allotment",
        "message": "Hello {name},\n\nYour accommodation details for *{event_title}*:\n\nRoom No: {room_no}\nLocation: {location}\n{map_link}\n\nRegards,\nIDSEA Team",
        "variables": ["name", "event_title", "room_no", "location", "map_link"],
        "description": "Sent when room is allotted for an event",
        "attachment_url": "", "attachment_type": "", "enabled": True,
    },
    {
        "key": "payment_received", "name": "Payment Received",
        "message": "Hello {name},\n\nWe have received your payment of Rs. {amount}.\n\nTransaction Reference: {reference}\n\nThank you!\nIDSEA Team",
        "variables": ["name", "amount", "reference"],
        "description": "Sent when membership payment is confirmed",
        "attachment_url": "", "attachment_type": "", "enabled": True,
    },
    {
        "key": "payment_reminder", "name": "Payment Reminder",
        "message": "Dear {name},\n\nThis is a friendly reminder that your IDSEA {membership_type} membership payment of Rs. {amount} is pending.\n\nPlease complete your payment at your earliest convenience.\n\nRegards,\nIDSEA Team",
        "variables": ["name", "membership_type", "amount", "membership_id"],
        "description": "Sent as a reminder for pending membership payments",
        "attachment_url": "", "attachment_type": "", "enabled": True,
    },
    {
        "key": "event_invite", "name": "Event Invitation",
        "message": "Dear {name},\n\nWe are pleased to invite you to:\n\n*{event_title}*\nDate: {event_date}\nVenue: {event_venue}\n\n{event_description}\n\nRegister now to secure your spot!\n\nRegards,\nIDSEA Team",
        "variables": ["name", "event_title", "event_date", "event_venue", "event_description"],
        "description": "Sent when admin broadcasts a new event to members",
        "attachment_url": "", "attachment_type": "", "enabled": True,
    },
    {
        "key": "event_certificate", "name": "Event Participation Certificate",
        "message": "Dear {name},\n\nThank you for participating in *{event_title}* held on {event_date} at {event_venue}.\n\nPlease find your participation certificate attached.\n\nWe look forward to seeing you at future IDSEA events!\n\nRegards,\nIDSEA Team",
        "variables": ["name", "event_title", "event_date", "event_venue"],
        "description": "Sent with participation certificate when event is closed",
        "attachment_url": "", "attachment_type": "", "enabled": True,
    },
    {
        "key": "membership_renewal", "name": "Membership Renewal Reminder",
        "message": "Dear {name},\n\nYour IDSEA {membership_type} membership (ID: {membership_id}) is due for renewal.\n\nPlease renew your membership to continue enjoying all IDSEA benefits.\n\nRegards,\nIDSEA Team",
        "variables": ["name", "membership_type", "membership_id"],
        "description": "Sent as a reminder before membership expiry",
        "attachment_url": "", "attachment_type": "", "enabled": True,
    },
    {
        "key": "event_payment_confirmed", "name": "Event Payment Confirmed",
        "message": "Hello {name},\n\nYour payment of Rs. {amount} for *{event_title}* has been confirmed.\n\nTransaction ID: {transaction_id}\nRegistration ID: {registration_id}\n\nSee you at the event!\n\nRegards,\nIDSEA Team",
        "variables": ["name", "event_title", "amount", "transaction_id", "registration_id"],
        "description": "Sent when event registration payment is verified",
        "attachment_url": "", "attachment_type": "", "enabled": True,
    },
    {
        "key": "certificate_issued", "name": "Certificate Issued",
        "message": "Dear {name},\n\nYour {certificate_type} certificate has been issued by IDSEA.\n\nCertificate ID: {certificate_id}\n\nPlease find the certificate attached.\n\nRegards,\nIDSEA Team",
        "variables": ["name", "certificate_type", "certificate_id"],
        "description": "Sent when any certificate is manually generated for a member",
        "attachment_url": "", "attachment_type": "", "enabled": True,
    },
    {
        "key": "custom_message", "name": "Custom Admin Message",
        "message": "Dear {name},\n\n{message}\n\nRegards,\nIDSEA Team",
        "variables": ["name", "message"],
        "description": "Sent when admin sends a direct message to a member",
        "attachment_url": "", "attachment_type": "", "enabled": True,
    },
]


@api_router.get("/admin/whatsapp-templates")
async def admin_get_whatsapp_templates(admin=Depends(get_current_admin)):
    templates = await db.whatsapp_templates.find({}, {"_id": 0}).to_list(50)
    # Merge defaults with DB entries
    db_keys = {t["key"] for t in templates}
    result = list(templates)
    for d in WA_DEFAULT_TEMPLATES:
        if d["key"] not in db_keys:
            result.append(d)
    result.sort(key=lambda t: next((i for i, d in enumerate(WA_DEFAULT_TEMPLATES) if d["key"] == t["key"]), 99))
    return result


@api_router.get("/admin/whatsapp-templates/{template_key}")
async def admin_get_whatsapp_template(template_key: str, admin=Depends(get_current_admin)):
    template = await db.whatsapp_templates.find_one({"key": template_key}, {"_id": 0})
    if not template:
        default = next((d for d in WA_DEFAULT_TEMPLATES if d["key"] == template_key), None)
        if default:
            return default
        raise HTTPException(404, "Template not found")
    return template


@api_router.put("/admin/whatsapp-templates/{template_key}")
async def admin_update_whatsapp_template(template_key: str, data: dict, admin=Depends(get_current_admin)):
    update = {
        "key": template_key,
        "name": data.get("name", template_key),
        "message": data.get("message", ""),
        "description": data.get("description", ""),
        "attachment_url": data.get("attachment_url", ""),
        "attachment_type": data.get("attachment_type", ""),
        "enabled": data.get("enabled", True),
        "updated_at": now_iso(),
    }
    # Preserve variables from default if not provided
    default = next((d for d in WA_DEFAULT_TEMPLATES if d["key"] == template_key), None)
    update["variables"] = data.get("variables", default["variables"] if default else [])
    await db.whatsapp_templates.update_one({"key": template_key}, {"$set": update}, upsert=True)
    return {"message": f"WhatsApp template '{template_key}' updated"}


@api_router.post("/admin/whatsapp-templates/{template_key}/reset")
async def admin_reset_whatsapp_template(template_key: str, admin=Depends(get_current_admin)):
    await db.whatsapp_templates.delete_one({"key": template_key})
    return {"message": f"Template '{template_key}' reset to default"}


@api_router.post("/admin/whatsapp-templates/{template_key}/preview")
async def admin_preview_whatsapp_template(template_key: str, admin=Depends(get_current_admin)):
    template = await db.whatsapp_templates.find_one({"key": template_key}, {"_id": 0})
    if not template:
        default = next((d for d in WA_DEFAULT_TEMPLATES if d["key"] == template_key), None)
        if not default:
            raise HTTPException(404, "Template not found")
        template = default
    sample_vars = {
        "name": "Dr. Sample Person", "membership_type": "Academic",
        "membership_id": "ACD/IDSEA/0001", "email": "sample@idsea.org",
        "phone": "919876543210", "event_title": "IDSEA Conference 2026",
        "event_date": "15 March 2026", "event_venue": "VCRI Namakkal",
        "venue_map_link": "https://maps.google.com", "total_amount": "3,100",
        "payment_status": "Paid", "room_no": "A-101", "location": "Guest House Block A",
        "map_link": "https://maps.google.com", "amount": "3,100", "reference": "TXN-123456",
        "event_description": "Join us for the annual IDSEA conference featuring keynote speakers and workshops.",
        "transaction_id": "PAY-RZP-ABC123", "registration_id": "REG-2026-0001",
        "certificate_type": "Membership", "certificate_id": "IDSEA-MEM-A3K7X9",
        "message": "This is a custom message from the IDSEA admin team.",
    }
    message = template.get("message", "")
    try:
        preview = message.format(**sample_vars)
    except KeyError:
        preview = message
        for k, v in sample_vars.items():
            preview = preview.replace("{" + k + "}", v)
    return {"preview": preview, "attachment_url": template.get("attachment_url", ""), "attachment_type": template.get("attachment_type", "")}




# =================== BACKUP, RESTORE & FACTORY RESET ===================

import zipfile
import shutil
import tempfile
import json as json_lib
from bson import json_util


# Backup archives are sensitive. Never store them under UPLOAD_DIR.
def require_backup_admin(admin=Depends(get_current_admin)):
    if admin.get("role") != "super_admin":
        raise HTTPException(403, "Only super administrators can access backup and recovery")
    return admin


async def backup_collection_names():
    return sorted(n for n in await db.list_collection_names(filter={"type": "collection"})
                  if not n.startswith("system."))


def backup_file_response(path, kind):
    return FileResponse(path, media_type="application/zip",
                        filename=f"idsea_{kind}_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip",
                        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
                        background=BackgroundTask(lambda: os.remove(path)))


@api_router.get("/admin/backup/database")
async def admin_backup_database(admin=Depends(require_backup_admin)):
    """Export every current application collection, without truncation."""
    fd, path = tempfile.mkstemp(suffix=".zip")
    os.close(fd)
    try:
        manifest = {}
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
            for name in await backup_collection_names():
                digest = hashlib.sha256()
                count = 0
                with zf.open(f"{name}.json", "w", force_zip64=True) as out:
                    def write(chunk):
                        out.write(chunk)
                        digest.update(chunk)
                    write(b"[")
                    async for doc in db[name].find({}):
                        if count:
                            write(b",\n")
                        write(json_util.dumps(doc).encode("utf-8"))
                        count += 1
                    write(b"]")
                manifest[name] = {"count": count, "sha256": digest.hexdigest()}
            zf.writestr("_backup_info.json", json_lib.dumps({
                "format_version": 2, "kind": "database", "backup_date": now_iso(),
                "db_name": db.name, "collections": list(manifest), "manifest": manifest,
                "consistent_snapshot": False
            }))
        return backup_file_response(path, "db")
    except Exception:
        os.unlink(path)
        logging.exception("Database backup failed")
        raise HTTPException(500, "Database backup failed; no partial backup was returned")


def backup_upload_paths():
    if UPLOAD_DIR.exists():
        for path in UPLOAD_DIR.rglob("*"):
            if path.is_symlink():
                raise ValueError("Symbolic links are not supported in uploads backups")
            if path.is_file():
                yield path


def create_upload_backup(path):
    manifest = {}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        for source in backup_upload_paths():
            name = source.relative_to(UPLOAD_DIR).as_posix()
            if name == "_backup_info.json":
                raise ValueError("Reserved backup filename")
            digest = hashlib.sha256()
            size = 0
            with source.open("rb") as inp, zf.open(name, "w", force_zip64=True) as out:
                for chunk in iter(lambda: inp.read(1024 * 1024), b""):
                    out.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
            manifest[name] = {"size": size, "sha256": digest.hexdigest()}
        zf.writestr("_backup_info.json", json_lib.dumps({
            "format_version": 2, "kind": "uploads", "backup_date": now_iso(),
            "file_count": len(manifest), "manifest": manifest
        }))


@api_router.get("/admin/backup/uploads")
async def admin_backup_uploads(admin=Depends(require_backup_admin)):
    fd, path = tempfile.mkstemp(suffix=".zip")
    os.close(fd)
    try:
        await asyncio.to_thread(create_upload_backup, path)
        return backup_file_response(path, "uploads")
    except Exception:
        os.unlink(path)
        logging.exception("Uploads backup failed")
        raise HTTPException(500, "Uploads backup failed; no partial backup was returned")


@api_router.get("/admin/backup/info")
async def admin_backup_info(admin=Depends(require_backup_admin)):
    collections = {name: await db[name].count_documents({}) for name in await backup_collection_names()}
    paths = list(backup_upload_paths())
    return {
        "database": {"name": db.name, "collections": collections, "total_documents": sum(collections.values())},
        "uploads": {"file_count": len(paths), "size_mb": round(sum(p.stat().st_size for p in paths) / 1048576, 2),
                    "path": str(UPLOAD_DIR), "restore_path": str(UPLOAD_DIR)},
        "restore_instructions": {
            "database": "Validate ZIP here. Production restoration requires an offline maintenance window.",
            "uploads": "Validate ZIP here. Production files are not overwritten through the browser."
        }
    }


# Bounded read-only validation. Production restoration is deliberately an offline operation.
BACKUP_MAX_BYTES = int(os.environ.get("IDSEA_BACKUP_MAX_BYTES", str(512 * 1024 * 1024)))
BACKUP_MAX_EXPANDED = int(os.environ.get("IDSEA_BACKUP_MAX_EXPANDED", str(2 * 1024 * 1024 * 1024)))


def inspect_backup_archive(path, kind):
    from pathlib import PurePosixPath
    import stat
    with zipfile.ZipFile(path) as zf:
        entries = zf.infolist()
        if len(entries) > 100000 or sum(e.file_size for e in entries) > BACKUP_MAX_EXPANDED:
            raise ValueError("Archive exceeds validation limits")
        seen = set()
        for entry in entries:
            name = entry.filename
            parts = PurePosixPath(name).parts
            if (not name or name.startswith("/") or "\\" in name or ":" in name
                    or ".." in parts or name in seen
                    or stat.S_ISLNK(entry.external_attr >> 16)
                    or entry.flag_bits & 1):
                raise ValueError("Unsafe or duplicate archive entry")
            seen.add(name)
        if "_backup_info.json" not in seen:
            raise ValueError("Backup manifest missing")
        if zf.getinfo("_backup_info.json").file_size > 16 * 1024 * 1024:
            raise ValueError("Backup manifest exceeds limit")
        meta = json_lib.loads(zf.read("_backup_info.json"))
        if not isinstance(meta, dict):
            raise ValueError("Invalid manifest")
        version = meta.get("format_version", 1)
        if version not in (1, 2) or (version == 2 and meta.get("kind") != kind):
            raise ValueError("Incorrect backup format or type")
        manifest = meta.get("manifest", {})
        actual = {}
        for entry in entries:
            name = entry.filename
            if name == "_backup_info.json" or entry.is_dir():
                continue
            if kind == "database":
                if not re.fullmatch(r"[A-Za-z0-9_-]+\.json", name):
                    raise ValueError("Invalid collection filename")
                if entry.file_size > 128 * 1024 * 1024:
                    raise ValueError("Collection exceeds browser validation limit; use offline tools")
                raw = zf.read(entry)
                docs = json_util.loads(raw.decode("utf-8"))
                if not isinstance(docs, list) or any(not isinstance(d, dict) for d in docs):
                    raise ValueError("Invalid collection document list")
                ids = [json_util.dumps(d["_id"], sort_keys=True) for d in docs if "_id" in d]
                if len(ids) != len(set(ids)):
                    raise ValueError("Duplicate document identifiers")
                actual[name[:-5]] = {"count": len(docs), "sha256": hashlib.sha256(raw).hexdigest()}
            else:
                digest = hashlib.sha256()
                size = 0
                with zf.open(entry) as inp:
                    for chunk in iter(lambda: inp.read(1024 * 1024), b""):
                        digest.update(chunk)
                        size += len(chunk)
                actual[name] = {"size": size, "sha256": digest.hexdigest()}
        if version == 2 and actual != manifest:
            raise ValueError("Backup manifest does not match archive contents")
        return {"message": "Backup validated. No live data was changed.", "kind": kind,
                "format_version": version, "verified_manifest": version == 2,
                "count": len(actual), "items": actual,
                "warning": "Legacy backups may omit collections." if version == 1 else
                           "Checksums verify consistency, not authenticity. Use only trusted backups."}


async def validate_uploaded_backup(file, kind):
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "Only ZIP files accepted")
    fd, path = tempfile.mkstemp(suffix=".zip")
    try:
        size = 0
        with os.fdopen(fd, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > BACKUP_MAX_BYTES:
                    raise HTTPException(413, "Backup exceeds browser validation limit")
                out.write(chunk)
        return await asyncio.to_thread(inspect_backup_archive, path, kind)
    except HTTPException:
        raise
    except (ValueError, TypeError, KeyError, RuntimeError, OSError, zipfile.BadZipFile):
        logging.warning("Invalid %s backup archive", kind)
        raise HTTPException(400, "Invalid, damaged, unsafe or incompatible backup archive")
    finally:
        os.unlink(path)
        await file.close()


@api_router.post("/admin/restore/database")
async def admin_restore_database(file: UploadFile = File(...), admin=Depends(require_backup_admin)):
    return await validate_uploaded_backup(file, "database")


@api_router.post("/admin/restore/uploads")
async def admin_restore_uploads(file: UploadFile = File(...), admin=Depends(require_backup_admin)):
    return await validate_uploaded_backup(file, "uploads")


@api_router.post("/admin/factory-reset")
async def admin_factory_reset(data: dict, admin=Depends(require_backup_admin)):
    """Factory reset — delete ALL data. Requires confirmation code."""
    if data.get("confirm") != "DELETE_ALL_DATA":
        raise HTTPException(status_code=400, detail="Send {\"confirm\": \"DELETE_ALL_DATA\"} to confirm")

    if os.environ.get("IDSEA_ENABLE_FACTORY_RESET") != "true":
        raise HTTPException(403, "Factory reset is disabled on this server")
    keep_admin = data.get("keep_admin", True)
    collections_cleared = []

    all_collections = ["members", "events", "event_details", "event_registrations",
                       "executive_committee", "cms_settings", "page_contents", "news", "gallery_albums",
                       "publications", "payments", "payment_settings", "email_templates", "email_logs",
                       "email_queue", "smtp_settings", "certificate_records", "certificate_templates",
                       "whatsapp_settings", "whatsapp_campaigns", "slider_settings", "membership_plans"]

    for coll_name in all_collections:
        result = await db[coll_name].delete_many({})
        collections_cleared.append(f"{coll_name}: {result.deleted_count}")

    if not keep_admin:
        await db.admins.delete_many({})
        collections_cleared.append("admins: all deleted")

    # Clear uploads folder
    if data.get("clear_uploads", False):
        if UPLOAD_DIR.exists():
            for f in UPLOAD_DIR.iterdir():
                if f.is_file() and f.name != 'idsea_logo.png':
                    f.unlink()
            collections_cleared.append("uploads: files cleared (kept logo)")

    return {"message": "Factory reset complete. Restart backend to re-seed defaults.", "cleared": collections_cleared}


# =================== APP SETUP ===================

# NOTE: app.include_router(api_router) is moved to the bottom of the file so that
# all routes defined below (public/membership-lookup, membership-upgrade, admin upgrade
# request routes, etc.) get registered with the FastAPI app. include_router copies
# routes at the time of call; routes added after inclusion are not registered.

# Serve uploaded files (images, PDFs, etc.)
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)



async def student_expiry_checker():
    """Background task: check student memberships for expiry and send reminders"""
    from dateutil.relativedelta import relativedelta
    while True:
        try:
            now = datetime.now(timezone.utc)
            three_months_ahead = now + relativedelta(months=3)

            # Auto-expire: find student members past their validity_end
            expired = await db.members.find({
                "status": "approved",
                "validity_end": {"$nin": ["", None], "$exists": True}
            }, {"_id": 0}).to_list(None)

            for m in expired:
                try:
                    vend = datetime.fromisoformat(m["validity_end"].replace("Z", "+00:00"))
                    if vend.tzinfo is None: vend = vend.replace(tzinfo=timezone.utc)
                    if now > vend:
                        await db.members.update_one({"id": m["id"],"status":"approved","validity_end":m["validity_end"]}, {"$set": {"status": "expired", "updated_at": now_iso()}})
                        logging.info(f"Student membership expired: {m.get('name')} ({m.get('membership_id')})")
                except (ValueError, KeyError, TypeError):
                    pass

            # Near-expiry reminders: find students expiring within 3 months, send monthly
            near_expiry = await db.members.find({
                "status": "approved",
                "validity_end": {"$nin": ["", None], "$exists": True}
            }, {"_id": 0}).to_list(None)

            smtp_settings = await db.smtp_settings.find_one({}, {"_id": 0})
            for m in near_expiry:
                try:
                    vend = datetime.fromisoformat(m["validity_end"].replace("Z", "+00:00"))
                    if vend.tzinfo is None: vend = vend.replace(tzinfo=timezone.utc)
                    if now < vend <= three_months_ahead:
                        # Check if reminder already sent this month
                        month_key = now.strftime("%Y-%m")
                        last_reminder = m.get("last_expiry_reminder", "")
                        if last_reminder == month_key and m.get("last_expiry_whatsapp")==month_key:
                            continue
                        # Send expiry reminder email
                        if m.get("email") and smtp_settings and last_reminder != month_key:
                            days_left = (vend - now).days
                            variables = {
                                "member_name": _full_name(m),
                                "membership_id": m.get("membership_id", ""),
                                "expiry_date": vend.strftime("%d %B %Y"),
                                "days_left": str(days_left),
                                "membership_type": await _configured_membership_label(m.get("membership_type", "")),
                            }
                            await send_templated_email("membership_expiry_reminder", [m["email"]], variables, [])
                            await db.members.update_one({"id": m["id"]}, {"$set": {"last_expiry_reminder": month_key}})
                            logging.info(f"Expiry reminder sent to {m.get('name')} - {days_left} days left")
                        # Send WhatsApp reminder
                        if m.get("phone") and (await db.members.update_one({"id":m["id"],"last_expiry_whatsapp":{"$ne":month_key}},{"$set":{"last_expiry_whatsapp":month_key}})).modified_count:
                            await send_whatsapp_notification(m["phone"], "membership_expiry", {
                                "name": _full_name(m),
                                "membership_id": m.get("membership_id", ""),
                                "expiry_date": vend.strftime("%d %B %Y"),
                                "days_left": str((vend - now).days),
                            })
                except (ValueError, KeyError, TypeError):
                    pass
        except Exception as e:
            logging.error(f"Student expiry checker error: {e}")
        # Run once per day
        await asyncio.sleep(86400)


@api_router.put("/admin/members/{member_id}/verify-college-id")
async def verify_college_id(member_id: str, data: dict, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    """Mark student's college ID as verified"""
    member = await db.members.find_one({"id": member_id}, {"_id": 0})
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    if not await is_student_membership(member.get("membership_type")):
        raise HTTPException(status_code=400, detail="Only student members can have college ID verified")
    if member.get("replacement_pending") or not member.get("college_id_url"):
        raise HTTPException(409, "Wait for a current college ID")
    if data.get("reference")!=member.get("college_id_url"):
        raise HTTPException(409,"The document changed. Review the latest version")
    result = await db.members.update_one({"id":member_id,"college_id_url":member["college_id_url"],"replacement_pending":{"$ne":True}},
        {"$set":{"college_id_verified":True,"updated_at":now_iso()}})
    if not result.matched_count:
        raise HTTPException(409,"Document changed")
    await record_member_action(admin,"verify-student-document",member_id)
    logging.info(f"Verify college ID: member_id={member_id}, matched={result.matched_count}, modified={result.modified_count}")
    return {"message": "College ID verified", "member_id": member_id}


async def send_member_link(member):
    import secrets
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(minutes=30)
    await db.member_links.create_index("expires", expireAfterSeconds=0)
    key = event_token_hash(token)
    await db.member_links.insert_one({"_id": key, "member_id": member["id"], "email": member["email"], "expires": expires})
    settings = await db.smtp_settings.find_one({}, {"_id":0})
    url = "https://idsea.in/upgrade#access=" + token
    sent = await asyncio.to_thread(send_email_smtp, [member["email"]], "IDSEA membership access",
        f'<p>Use this link to complete your details, replace a requested ID, review payment or manage membership.</p><p><a href="{url}">Open IDSEA membership</a></p><p>Expires in 30 minutes. Do not forward this message.</p>', settings)
    if not sent:
        await db.member_links.delete_one({"_id":key})
    return sent


@api_router.post("/public/member-access")
async def request_member_access(data: dict, background_tasks: BackgroundTasks, request: Request):
    email = str(data.get("email") or "").strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email)>254:
        raise HTTPException(400, "Enter a valid email")
    response = {"message":"If this email is registered, a private link will arrive shortly. Check spam or contact IDSEA."}
    now = datetime.now(timezone.utc)
    await db.member_link_limits.create_index("expires", expireAfterSeconds=0)
    for raw, maximum in ((request.client.host if request.client else "local", 60), (email, 2)):
        counter = await db.member_link_limits.find_one_and_update(
            {"_id": event_token_hash(raw + str(int(now.timestamp())//300))},
            {"$inc":{"n":1},"$set":{"expires":now+timedelta(minutes=10)}},upsert=True,return_document=True)
        if counter["n"] > maximum:
            return response
    matches = await db.members.find({"email":re.compile("^"+re.escape(email)+"$",re.I)},{"_id":0}).to_list(2)
    if len(matches)==1:
        background_tasks.add_task(send_member_link, matches[0])
    return response


async def authorised_member(token):
    link = await db.member_links.find_one({"_id":event_token_hash(str(token)), "expires":{"$gt":datetime.now(timezone.utc)}})
    if link:
        member = await db.members.find_one({"id":link["member_id"],"email":link["email"]},{"_id":0})
        if member:
            return member
    raise HTTPException(401, "Request a fresh membership link")


@api_router.put("/admin/members/{member_id}/request-reupload-college-id")
async def request_reupload_college_id(member_id: str, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    member = await db.members.find_one({"id":member_id},{"_id":0})
    if not member or not member.get("email"):
        raise HTTPException(404, "Member email missing")
    if not await send_member_link(member):
        raise HTTPException(503, "Email failed. Existing documents retained")
    await db.members.update_one({"id":member_id},{"$set":{"replacement_pending":True,"updated_at":now_iso()}})
    await record_member_action(admin,"completion-link",member_id)
    return {"message":"Completion link emailed. Existing documents retained."}


def renewal_available(member, plan):
    return (member.get("status") in ("expired","approved") and bool(member.get("validity_end"))
            and int(plan.get("validity_months") or 0)>0)


def upgrade_available(member, plan):
    return (member.get("status") in ("approved","expired")
            and membership_student_format(member.get("membership_type"),plan))


@api_router.post("/public/membership-lookup")
async def public_membership_lookup(data: dict):
    m = await authorised_member(data.get("access"))
    plan = await enabled_plan(m["membership_type"])
    academic = resolve_membership_plan("academic",await public_get_membership_plans())
    pending = await db.upgrade_requests.find_one({"member_id":m["id"],"status":{"$in":["pending","processing"]}})
    fields = ("id","name","prefix","email","phone","organization","qualification","specialization","farm_name",
              "permanent_address","contact_address","contact_same_as_permanent","state","country",
              "membership_id","status","validity_end","payment_status","year_of_study","graduation_year","enrollment_number")
    return {**{key:m.get(key) for key in fields if m.get(key) is not None}, "plan":plan,
        "membership_type":m["membership_type"], "academic":academic, "request_pending":bool(pending),
        "can_upgrade":bool(academic) and upgrade_available(m,plan), "can_renew":renewal_available(m,plan),
        "needs_details":bool(m.get("completion_required") or m.get("replacement_pending")
            or (membership_student_format(m["membership_type"],plan) and not m.get("college_id_url"))
            or (international_plan(plan) and not m.get("identity_proof_url"))),
        "event_billing":bool(m.get("source_registration_id"))}


@api_router.post("/public/membership-complete")
async def complete_membership(data: MemberCreate, request: Request):
    member = await authorised_member(request.headers.get("x-member-access"))
    plan = await enabled_plan(member["membership_type"])
    if data.membership_type != plan["key"] or member["email"].lower()!=data.email.strip().lower():
        raise HTTPException(400,"Use the original email and plan")
    required = member.get("completion_required") or member.get("replacement_pending")
    student = membership_student_format(member["membership_type"],plan)
    international = international_plan(plan)
    if not (required or (student and not member.get("college_id_url")) or (international and not member.get("identity_proof_url"))):
        raise HTTPException(409,"Details already submitted")
    if not re.fullmatch(r"/api/uploads/member_[0-9a-f]{12}\.(jpg|jpeg|png|webp)",data.photo_url or "") or not data.name.strip() or not data.phone:
        raise HTTPException(400,"Complete your profile and photo")
    changes = {k:v for k,v in data.model_dump().items() if k in (
        "prefix","name","phone","qualification","specialization","organization","farm_name","permanent_address",
        "contact_address","contact_same_as_permanent","state","country","photo_url")}
    if student:
        validate_student_application(data)
        await claim_student_card(data.college_id_url,member["id"])
        changes.update(college_id_url=data.college_id_url, college_id_verified=False, year_of_study=data.year_of_study,
                       enrollment_number=data.enrollment_number,graduation_year=data.graduation_year)
    if international:
        ref = data.identity_proof_url or ""
        if not re.fullmatch(r"private:[0-9a-f]{32}",ref) or not (data.permanent_address or {}).get("country"):
            raise HTTPException(400,"Upload identity proof and enter your country")
        result = await db.membership_identity_docs.update_one(
            {"_id":ref[8:], "kind":{"$ne":"college"}, "member_id":{"$exists":False},"expires_at":{"$gt":datetime.now(timezone.utc)}},
            {"$set":{"member_id":member["id"]},"$unset":{"expires_at":""}})
        if not result.matched_count:
            raise HTTPException(409,"Upload a fresh PDF")
        changes["identity_proof_url"]=ref
    changes.update(completion_required=False,replacement_pending=False,updated_at=now_iso())
    if member["status"]=="approved":
        changes["status"]="pending"
    result = await db.members.update_one({"id":member["id"],"membership_type":member["membership_type"],
        "updated_at":member.get("updated_at")},{"$set":changes})
    if not result.matched_count:
        raise HTTPException(409,"Application changed. Refresh before continuing.")
    return {"id":member["id"]}


@api_router.post("/public/membership-upgrade")
async def public_membership_upgrade_request(data: dict):
    m = await authorised_member(data.get("access"))
    kind = data.get("kind","upgrade")
    plan = await enabled_plan(m["membership_type"])
    if m.get("replacement_pending") or m.get("completion_required"):
        raise HTTPException(409,"Complete the outstanding documents first")
    if kind=="upgrade" and upgrade_available(m,plan):
        target = await enabled_plan("academic")
    elif kind=="renewal" and renewal_available(m,plan):
        target = plan
    else:
        raise HTTPException(400,"Membership is not eligible")
    utr = str(data.get("utr_number") or "").strip().upper()
    if not utr or len(utr)>100 or not float(target.get("fee_inr") or 0)>0:
        raise HTTPException(400,"Check payment reference and configured INR fee")
    if await db.payments.find_one({"utr_number":utr}) or await db.upgrade_requests.find_one({"member_id":m["id"],"status":{"$in":["pending","processing"]}}):
        raise HTTPException(409,"Reference used or a request is pending")
    req = {"_id":event_token_hash(m["id"]+"|"+str(m.get("membership_id"))+"|"+str(m.get("validity_end"))),
           "id":str(uuid.uuid4()), "member_id":m["id"],"member_name":_full_name(m),"kind":kind,
           "old_membership_id":m.get("membership_id"),"old_type":m["membership_type"],"new_type":target["key"],
           "amount":float(target["fee_inr"]),"utr_number":utr,"status":"pending","created_at":now_iso()}
    try:
        await db.upgrade_requests.insert_one(req)
    except DuplicateKeyError:
        prior = await db.upgrade_requests.replace_one({"_id":req["_id"],"status":"rejected"},req)
        if not prior.matched_count:
            raise HTTPException(409,"Request already recorded")
    return {"message":"Submitted for payment verification"}


@api_router.get("/admin/upgrade-requests")
async def admin_get_upgrade_requests(admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    return await db.upgrade_requests.find({"status":{"$in":["pending","processing"]}},{"_id":0}).sort("created_at",1).to_list(None)


@api_router.post("/admin/upgrade-requests/{req_id}/approve")
async def admin_approve_upgrade(req_id: str, background_tasks: BackgroundTasks, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    check_permission(admin,"payments")
    req = await db.upgrade_requests.find_one({"id":req_id,"status":"pending"})
    if not req:
        raise HTTPException(409,"Request already processed")
    member = await db.members.find_one({"id":req["member_id"],"membership_id":req["old_membership_id"]})
    if not member or member.get("replacement_pending") or member.get("completion_required"):
        raise HTTPException(409,"Check current membership and documents")
    old = await enabled_plan(member["membership_type"])
    renewal = req.get("kind")=="renewal"
    if renewal and membership_student_format(member["membership_type"],old) and not member.get("college_id_verified"):
        raise HTTPException(409,"Verify the student ID before renewal")
    if not (renewal_available(member,old) if renewal else upgrade_available(member,old)):
        raise HTTPException(409,"Member no longer eligible")
    target = old if renewal else await enabled_plan("academic")
    fee = float(target.get("fee_inr") or 0)
    utr = str(req.get("utr_number") or "").strip().upper()
    if not utr or not fee>0 or fee!=req.get("amount",fee) or await db.payments.find_one({"utr_number":utr}):
        raise HTTPException(409,"Review fee or duplicate payment reference")
    start = datetime.now(timezone.utc)
    if renewal:
        end=datetime.fromisoformat(member["validity_end"].replace("Z","+00:00"))
        start=max(start,end if end.tzinfo else end.replace(tzinfo=timezone.utc))
    updates = await membership_validity_fields(target["key"],start)
    if not renewal:
        updates.update(upgraded_from=member["membership_id"],membership_id=await generate_membership_id(target["key"]))
    updates.update(status="approved",membership_type=target["key"],payment_status="paid",amount_paid=fee,
                   payment_currency="INR",updated_at=now_iso(),application_form_profile=membership_form_profile(target))
    claim = await db.upgrade_requests.update_one({"id":req_id,"status":"pending"},{"$set":{"status":"processing","actor":admin.get("id")}})
    if not claim.modified_count:
        raise HTTPException(409,"Already processing")
    receipt = Payment(member_id=member["id"],member_name=_full_name(member),member_email=member["email"],
        membership_type=target["key"],purpose=req.get("kind","upgrade"),amount=fee,payment_method="bank_transfer",utr_number=utr,status="paid").model_dump()
    receipt["_id"]="term:"+event_token_hash(utr)
    try:
        await db.payments.insert_one(receipt)
    except DuplicateKeyError:
        await db.upgrade_requests.update_one({"id":req_id},{"$set":{"status":"pending"}})
        raise HTTPException(409,"Payment reference already used")
    changed = await db.members.update_one({"id":member["id"],"status":member["status"],"membership_id":member["membership_id"],
        "validity_end":member.get("validity_end")},{"$set":updates})
    if not changed.matched_count:
        await db.payments.delete_one({"_id":receipt["_id"],"id":receipt["id"]})
        await db.upgrade_requests.update_one({"id":req_id},{"$set":{"status":"pending"}})
        raise HTTPException(409,"Membership changed during review")
    await db.upgrade_requests.update_one({"id":req_id},{"$set":{"status":"approved","processed_at":now_iso(),"new_membership_id":updates.get("membership_id",member["membership_id"])}})
    await record_member_action(admin,req.get("kind","upgrade"),member["id"])
    if member.get("email"):
        background_tasks.add_task(send_templated_email,"membership_approved",[member["email"]],{"member_name":_full_name(member),"membership_id":updates.get("membership_id",member["membership_id"]),"membership_type":target.get("label",target["key"])},[])
    return {"message":"Payment verified and membership updated"}


@api_router.post("/admin/upgrade-requests/{req_id}/reject")
async def admin_reject_upgrade(req_id: str, admin=Depends(get_current_admin)):
    check_permission(admin,"members")
    result=await db.upgrade_requests.update_one({"id":req_id,"status":"pending"},{"$set":{"status":"rejected","processed_at":now_iso(),"actor":admin.get("id")}})
    if not result.modified_count:
        raise HTTPException(409,"Already processed")
    return {"message":"Rejected"}



@app.on_event("startup")
async def startup_event():
    # Start email queue processor
    asyncio.create_task(process_email_queue())
    logging.info("Email queue scheduler started (batch=50, interval=5min)")

    # Start student membership expiry checker (runs daily)
    asyncio.create_task(student_expiry_checker())
    logging.info("Student membership expiry checker started")

    # Defaults are resolved at read time; do not re-create legacy alias rows on startup.
    # Existing configured prefixes are retained, including historical student sequences.

    if not await db.admins.find_one({"email": "admin@idsea.org"}):
        await db.admins.insert_one(AdminUser(
            username="Super Admin",
            email="admin@idsea.org",
            password_hash=hash_password("Admin@123"),
            role="super_admin"
        ).model_dump())
        logger.info("Default admin created: admin@idsea.org / Admin@123")
    else:
        # Ensure default admin is super_admin
        await db.admins.update_one({"email": "admin@idsea.org"}, {"$set": {"role": "super_admin"}})

    # Seed default CMS page contents (needed for site to render)
    default_pages = {
        "home": {
            "about_title": "About IDSEA",
            "about_subtitle": "A Platform for Dairy Science & Entrepreneurship",
            "about_description": "IDSEA is a national professional and scientific body that bridges the gap between dairy scientists and industry professionals. We bring together academicians, technologists, entrepreneurs, and students under one umbrella.",
            "about_description2": "Headquartered at VCRI, Namakkal, Tamil Nadu, we operate with an all-India mandate to foster innovation, research, and sustainable growth.",
            "about_image": "https://images.unsplash.com/photo-1532094349884-543559059a6d?w=600&q=80",
            "membership_title": "Membership Types",
            "membership_subtitle": "Join IDSEA and be part of India's premier dairy science community",
            "events_title": "Upcoming Events",
            "events_subtitle": "Conferences, workshops, and seminars",
            "news_title": "Latest News",
            "news_subtitle": "Scientific updates and announcements",
            "cta_title": "Join the IDSEA Community Today",
            "cta_description": "Become part of India's premier dairy science and entrepreneurship network. Connect, collaborate, and grow.",
            "cta_button_text": "Apply for Membership",
            "cta_button_link": "/apply",
            "seo_title": "IDSEA - Indian Dairy Scientists and Entrepreneurs Association",
            "seo_description": "IDSEA is India's premier platform for dairy scientists, academicians, technologists and entrepreneurs. Join us for conferences, research and networking.",
            "seo_keywords": "IDSEA, dairy science, dairy entrepreneurs, India dairy, veterinary science, dairy technology, dairy research, membership",
        },
        "about": {
            "hero_title": "About IDSEA",
            "hero_subtitle": "Indian Dairy Scientists and Entrepreneurs Association - bridging dairy science with industry since our founding.",
            "objectives": "Promote advancement and dissemination of knowledge in dairy science and entrepreneurship\nProvide a common national platform for dairy scientists, academicians, and entrepreneurs\nSupport dairy startups, MSMEs, cooperatives, FPOs through knowledge sharing\nOrganize conferences, seminars, workshops, training programs, and exhibitions\nFacilitate academia-industry-startup collaboration for innovation and technology transfer\nPublish journals, proceedings, newsletters, reports, and technical bulletins\nCollaborate with universities, research institutes, and international organizations\nRecognize excellence through awards, fellowships, and professional recognitions",
            "hq_title": "Headquarters",
            "council_title": "IDSEA Executive Council",
            "council_subtitle": "Term: 3 years",
            "founders_title": "Patron / Founders",
            "founders_subtitle": "The visionaries who established IDSEA",
            "cert_title": "Registration Certificate",
            "cert_subtitle": "Officially registered under the Tamil Nadu Societies Registration Act",
            "cert_org_name": "Indian Dairy Scientists and Entrepreneurs Association (IDSEA)",
            "cert_reg_number": "",
            "cert_act": "Tamil Nadu Societies Registration Act, 1975 (Tamil Nadu Act 27 of 1975)",
            "cert_image_url": "",
        },
        "events": {
            "hero_title": "Events & Conferences",
            "hero_subtitle": "Dairy science conferences, workshops, and seminars",
        },
        "gallery": {
            "hero_title": "Photo Gallery",
            "hero_subtitle": "Conferences, field visits, workshops, and research events",
        },
        "publications": {
            "hero_title": "Publications & Research",
            "hero_subtitle": "Research papers, journals, and technical articles by our members",
        },
        "members": {
            "hero_title": "Member Directory",
            "hero_subtitle": "Search and discover IDSEA members across India",
        },
        "contact": {
            "hero_title": "Contact Us",
            "hero_subtitle": "Get in touch with IDSEA",
            "form_title": "Send Message",
            "form_success_title": "Message Sent!",
            "form_success_message": "Thank you for contacting IDSEA. We'll get back to you soon.",
            "membership_cta_title": "Become a Member",
            "membership_cta_description": "Join IDSEA to connect with dairy scientists and entrepreneurs across India.",
        },
        "navbar": {
            "org_name": "Indian Dairy Scientists and Entrepreneurs Association",
            "org_short": "(IDSEA)",
            "registration_number": "",
        },
        "footer": {
            "description": "Bridging dairy science, innovation & entrepreneurship for the sustainable growth of the Indian dairy sector.",
            "copyright_text": "Indian Dairy Scientists and Entrepreneurs Association (IDSEA). All rights reserved.",
        },
    }
    for page_key, content in default_pages.items():
        if await db.page_contents.count_documents({"page": page_key}) == 0:
            await db.page_contents.insert_one({"page": page_key, "content": content, "updated_at": now_iso()})
    logger.info("Page contents seeded")


@app.on_event("shutdown")
async def shutdown_db_client():
    db_client.close()


# =================== ARCHIVE / TIMELINE MODULE ===================

ARCHIVE_CATEGORIES = ["company", "product", "innovation", "event", "achievement", "publication", "partnership", "announcement", "other"]
ARCHIVE_ICONS = ["building", "medicine", "flask", "calendar", "trophy", "document", "handshake", "megaphone", "star", "custom"]
ARCHIVE_STATUSES = ["draft", "published", "scheduled", "archived"]

def _archive_slug(title: str) -> str:
    import re as _r
    slug = _r.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
    return slug[:80]

@api_router.get("/admin/archives")
async def admin_list_archives(year: Optional[str] = None, category: Optional[str] = None, status: Optional[str] = None, search: Optional[str] = None, admin=Depends(get_current_admin)):
    query = {}
    if year and year != "all": query["year"] = int(year)
    if category and category != "all": query["category"] = category
    if status and status != "all": query["status"] = status
    if search:
        query["$or"] = [
            {"heading": {"$regex": search, "$options": "i"}},
            {"short_description": {"$regex": search, "$options": "i"}},
            {"category": {"$regex": search, "$options": "i"}},
        ]
    archives = await db.archives.find(query, {"_id": 0}).sort([("year", -1), ("month", -1), ("date", -1)]).to_list(1000)
    return archives

@api_router.post("/admin/archives")
async def admin_create_archive(data: dict, admin=Depends(get_current_admin)):
    archive = {
        "id": str(uuid.uuid4()),
        "year": int(data.get("year", datetime.now().year)),
        "month": int(data.get("month", datetime.now().month)),
        "date": int(data.get("date", datetime.now().day)),
        "category": data.get("category", "company"),
        "icon": data.get("icon", "building"),
        "heading": data.get("heading", ""),
        "short_description": data.get("short_description", ""),
        "content": data.get("content", ""),
        "featured_image": data.get("featured_image", ""),
        "gallery": data.get("gallery", []),
        "video_url": data.get("video_url", ""),
        "attachments": data.get("attachments", []),
        "buttons": data.get("buttons", []),
        "status": data.get("status", "draft"),
        "featured": data.get("featured", False),
        "show_on_homepage": data.get("show_on_homepage", False),
        "seo_title": data.get("seo_title", ""),
        "meta_description": data.get("meta_description", ""),
        "seo_keywords": data.get("seo_keywords", ""),
        "slug": data.get("slug", "") or _archive_slug(data.get("heading", "")),
        "social_share_image": data.get("social_share_image", ""),
        "publish_date": data.get("publish_date", ""),
        "expiry_date": data.get("expiry_date", ""),
        "created_by": admin.get("username", ""),
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "order": data.get("order", 0),
    }
    await db.archives.insert_one(dict(archive))
    archive.pop("_id", None)
    return archive

@api_router.get("/admin/archives/{archive_id}")
async def admin_get_archive(archive_id: str, admin=Depends(get_current_admin)):
    a = await db.archives.find_one({"id": archive_id}, {"_id": 0})
    if not a: raise HTTPException(404, "Archive not found")
    return a

@api_router.put("/admin/archives/{archive_id}")
async def admin_update_archive(archive_id: str, data: dict, admin=Depends(get_current_admin)):
    update = {k: v for k, v in data.items() if k not in ("id", "_id")}
    update["updated_at"] = now_iso()
    if "heading" in update and not update.get("slug"):
        update["slug"] = _archive_slug(update["heading"])
    await db.archives.update_one({"id": archive_id}, {"$set": update})
    return {"message": "Archive updated"}

@api_router.delete("/admin/archives/{archive_id}")
async def admin_delete_archive(archive_id: str, admin=Depends(get_current_admin)):
    await db.archives.delete_one({"id": archive_id})
    return {"message": "Archive deleted"}

@api_router.post("/admin/archives/{archive_id}/duplicate")
async def admin_duplicate_archive(archive_id: str, admin=Depends(get_current_admin)):
    orig = await db.archives.find_one({"id": archive_id}, {"_id": 0})
    if not orig: raise HTTPException(404, "Archive not found")
    dup = dict(orig)
    dup["id"] = str(uuid.uuid4())
    dup["heading"] = f"{orig['heading']} (Copy)"
    dup["slug"] = _archive_slug(dup["heading"])
    dup["status"] = "draft"
    dup["created_at"] = now_iso()
    dup["updated_at"] = now_iso()
    await db.archives.insert_one(dict(dup))
    dup.pop("_id", None)
    return dup

# Public archive endpoints
@api_router.get("/public/archives")
async def public_list_archives(year: Optional[str] = None, category: Optional[str] = None, search: Optional[str] = None):
    query = {"status": "published"}
    if year and year != "all":
        try: query["year"] = int(year)
        except: pass
    if category and category != "all": query["category"] = category
    if search:
        query["$or"] = [
            {"heading": {"$regex": search, "$options": "i"}},
            {"short_description": {"$regex": search, "$options": "i"}},
            {"category": {"$regex": search, "$options": "i"}},
        ]
    archives = await db.archives.find(query, {"_id": 0, "content": 0}).sort([("year", -1), ("month", -1), ("date", -1)]).to_list(500)
    return archives

@api_router.get("/public/archives/years")
async def public_archive_years():
    """Get distinct years that have published archives"""
    pipeline = [
        {"$match": {"status": "published"}},
        {"$group": {"_id": "$year"}},
        {"$sort": {"_id": -1}}
    ]
    result = await db.archives.aggregate(pipeline).to_list(100)
    return [r["_id"] for r in result]

@api_router.get("/public/archives/{slug_or_id}")
async def public_get_archive(slug_or_id: str):
    a = await db.archives.find_one({"slug": slug_or_id, "status": "published"}, {"_id": 0})
    if not a:
        a = await db.archives.find_one({"id": slug_or_id, "status": "published"}, {"_id": 0})
    if not a: raise HTTPException(404, "Archive not found")
    return a



# Register API router LAST so all routes defined above are included.
app.include_router(api_router)
