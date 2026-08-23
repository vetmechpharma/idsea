# IDSEA Website - Product Requirements Document

## Tech Stack
React + TailwindCSS + Shadcn/UI | FastAPI + Motor (MongoDB) + ReportLab | Ubuntu VPS + Nginx + Supervisor

## Completed Features (Latest)
- **Session Aug 23, 2026 — Bugs + Features**:
  - Footer social icons: white SVGs on dark background, clickable links
  - Footer map: CMS map_embed_url now persists and updates on frontend
  - Certificate download: refreshes ALL member data (name, photo, org, etc.) from latest DB record
  - Event image upload: fixed response field mismatch (file_url)
  - Corporate Members Logo Carousel: auto-scrolling logos on homepage + per-event sponsors (Platinum/Gold/Silver tiers)
  - Admin Sponsors page: CRUD for sponsor logos with tier, event linking, custom headings
  - Advanced Event Editor: ReactQuill rich text for event descriptions (fonts, images, colors, lists)
  - Homepage Popup: admin-managed announcement/event popup with image/video/button, enable/disable toggle
  - Admin Popup page: configure popup title, description, image, video, CTA button
- **Previous Sessions**: Student ID verification, cert & messaging overhaul, T&C, transaction mandatory, PDF flipbook, etc.

## Admin Credentials
- Super Admin: admin@idsea.org / Admin@123

## Key Architecture Notes
- server.py ~6500 lines — all routes ABOVE `app.include_router(api_router)` at bottom
- Reusable components: PDFFlipbook, SponsorCarousel, HomepagePopup
- Collections: sponsors, site_popup, certificate_records, members, cms_settings, etc.

## Key API Endpoints (New)
- `GET/POST/PUT/DELETE /api/admin/sponsors` — Sponsor CRUD
- `GET /api/public/sponsors?event_id=` — Public sponsors (filtered by event)
- `GET/PUT /api/admin/popup` + `GET /api/public/popup` — Homepage popup management

## Pending Tasks
- P2: Server refactor into modules (routes/, models/, services/)
- P2: Student self-renewal payment flow
- P3: Admin activity audit log
