# IDSEA Website - Product Requirements Document

## Tech Stack
React + TailwindCSS + Shadcn/UI + ReactQuill | FastAPI + Motor (MongoDB) + ReportLab | Ubuntu VPS + Nginx + Supervisor

## Completed Features (Latest)
- **Session Aug 23, 2026 — Batch 2**:
  - Sponsor Carousel moved below Growing Community, above CTA
  - ScrollToTop on all page navigations (no more landing at bottom)
  - YouTube & Instagram social icons fixed (fields added to CMSSettings model)
  - International Advisory Board: admin tab + public section on EC Members page
  - Homepage Popup: shows every refresh, title+button center-aligned
  - Event editors (create + detail) upgraded to ReactQuill with Google Fonts (Inter, Poppins, Roboto, Playfair Display, Lora, Nunito, Open Sans)
  - Certificate verify page: member data refreshed from latest DB record
- **Session Aug 23, 2026 — Batch 1**: Footer icons white, map URL fix, cert data refresh, event image upload, sponsors CRUD, popup admin, advanced event editor
- **Previous**: Student ID verification, cert & messaging overhaul, T&C, transaction mandatory, PDF flipbook, admin roles, student membership, WhatsApp, etc.

## Admin Credentials
- Super Admin: admin@idsea.org / Admin@123

## Key Architecture Notes
- server.py ~6500 lines — all routes ABOVE `app.include_router(api_router)`
- Reusable: PDFFlipbook, SponsorCarousel, HomepagePopup, ScrollToTop
- Google Fonts loaded in index.html, Quill font CSS in index.css
- Executive committee categories: founder, council, advisory

## Pending Tasks
- P2: Server refactor into modules (routes/, models/, services/)
- P2: Student self-renewal payment flow
- P3: Admin activity audit log
