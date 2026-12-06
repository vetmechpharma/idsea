# IDSEA dynamic-content policy

All editable business data must be managed through the existing admin panel and stored in MongoDB. Extend existing CMS and master records before adding new modules. Do not duplicate membership categories, fees, contacts, templates or published content in individual React components or API handlers.

## Shared sources

- Membership plans: existing membership_plans collection and shared catalogue API. Use stable plan keys for relationships; current labels for display and historical snapshots for issued documents and recorded transactions. Never use a hard-coded plan list for eligibility or reporting. Disabled plans are excluded from new applications according to business rules; historical records remain accessible.
- Event master: event-specific registration categories, fee tiers, INR/USD rates, capacities, dates, venues, modules, branding and settings. New event pricing must come from server-side configuration; membership fees and event fees are independent.
- CMS: public page text, contact details, logos, banners, menus, footer, social links, images, downloadable documents, SEO and publication settings.
- Communications: existing template records, event variables and configured SMTP/WhatsApp settings. No inline business-specific message bodies in future modules.
- Certificates and badges: stored templates, rules, signatures and configurable sizes; issued records remain immutable except authorized reissue/revocation.
- Reports: derive counts, totals, filters and categories from actual records and masters. Never substitute demonstration counts or stale prices.

## Safeguards

- No fabricated live business data when an API fails. Distinguish loading, empty, and unavailable states.
- Defaults are allowed only for explicit first-install seed data and safe UI presentation. Never silently restore disabled plans or override intentionally empty settings.
- Keep technical identifiers, security and validation invariants, supported field types, route names and state transitions in source code. Do not make authorization or executable code editable by ordinary CMS users.
- Validate admin configuration server-side. Use event scope and role checks on the API, not only UI controls. Prevent accidental destructive deletes and protect private data.
- Add optional fields compatibly. Preserve existing IDs, registrations, payments, uploaded files, certificate records and other historical data.
- Do not embed secrets in public content or source code.

## Release checklist

1. Add a test membership plan and confirm it is listed in applicable membership and event screens without code changes.
2. Rename and disable a test plan; confirm new forms, filters and historical records behave correctly.
3. Configure event settings, fees, forms and content via the admin UI; verify actual API enforcement.
4. Test empty catalogues, failed API responses and legacy records.
5. Check mobile and desktop layouts, frontend production compilation, Python syntax and functional authorization/payment tests on staging.
6. Deploy only after backup and approved staging verification.

## Current audit status

Homepage had hard-coded fallback plan prices and category counters; the Phase 2 branch now uses the shared catalogue and real category counts. Event membership eligibility and labels are linked to the plan catalogue. Remaining audit: membership pricing defaults and plan lifecycle, per-plan event fees, CMS fallback content, contact/footer defaults, configurable forms and messages, certificates, reports, and all new modules. This policy is not evidence that every page has been migrated or tested.
