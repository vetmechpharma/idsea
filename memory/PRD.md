# IDSEA Website - Product Requirements Document

## Tech Stack
React + TailwindCSS + Shadcn/UI + ReactQuill | FastAPI + Motor (MongoDB) + ReportLab | Ubuntu VPS + Nginx + Supervisor

## Completed Features (Latest)
- **Archive & Timeline Module (Aug 2026)**:
  - Public /archive page: vertical alternating timeline, year badges, category pills, SVG icons, search+year+category filters, detail modal
  - Admin /admin/archives: full CMS with ReactQuill editor, featured image, gallery, video, attachments, custom action buttons, SEO, publishing status
  - Categories: company, product, innovation, event, achievement, publication, partnership, announcement
  - Status: draft, published, scheduled, archived
  - Added to public nav menu and admin sidebar
- **Session Aug 23 Fixes**: Footer icons, map URL, cert data refresh, event image upload, sponsors, popup, advisory board, event editors, scroll-to-top, YouTube/Instagram CMS fields
- **Previous**: Student ID verification, cert & messaging overhaul, T&C, PDF flipbook, admin roles, student membership, WhatsApp, etc.

## Admin Credentials
- Super Admin: admin@idsea.org / Admin@123

## Key Architecture Notes
- server.py ~6600 lines — all routes ABOVE `app.include_router(api_router)`
- Reusable: PDFFlipbook, SponsorCarousel, HomepagePopup, ScrollToTop
- Collections: archives, sponsors, site_popup, certificate_records, members, cms_settings, executive_committee
- Archive slugs auto-generated from heading

## Key API Endpoints
- `GET/POST/PUT/DELETE /api/admin/archives` — Archive CRUD
- `POST /api/admin/archives/{id}/duplicate` — Duplicate archive entry
- `GET /api/public/archives` — Public list (published only, filterable)
- `GET /api/public/archives/years` — Distinct years
- `GET /api/public/archives/{slug_or_id}` — Full detail

## Pending Tasks
- P2: Server refactor into modules (routes/, models/, services/)
- P2: Student self-renewal payment flow
- P3: Admin activity audit log
