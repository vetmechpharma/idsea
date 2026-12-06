# Conference360 Phase 2F–2H operations tranche

## Scope
- Event, registration-category and verified member-plan quotas; 0 is unlimited. All saved delegates (including pending, complimentary and legacy records) count toward overall capacity. Additional persons are not independent seats. Category quota checks use the stored category; plan quota uses the member category within the member registration category.
- Public waiting list when overall capacity is full, if enabled, with existing rate-limited email OTP verification. Entries are not reservations, do not create payment orders and do not guarantee a seat. Staff manually mark requests waiting/contacted/closed. Category-only waitlists, timed holds, automatic promotion and priorities are not implemented.
- Payment acknowledgement PDF for eligible, explicitly linked paid records; not a tax invoice or settlement receipt. Internal event reconciliation report and CSV flagging mismatches, duplicate active references within the event, refund review and verification pending. No automatic corrections or bank/provider settlement matching.
- Individual delegate email queue and WhatsApp draft with activity history. Not a delivery guarantee. No bulk communications in this tranche.
- Existing group name/member editing with the unique multikey constraint and waiver-reason correction with embedded history. No public group checkout, pooled fees or consolidated payments.

## Deployment
Build in a detached worktree; do not use the production database for tests. Use existing dependencies and correct file permissions. Verify backend syntax and mocked tests before deployment. Back up database using the actual configured database, uploads and current production build. Preserve environment settings and file ownership. Do not use a restrictive global umask for Git checkout. Restart only IDSEA backend, verify local and public APIs and keep rollback available. Do not enable quotas on a live event until tested.

## Staging acceptance tests (isolated database)
1. Existing unlimited event: registration, coupon, member verification, complimentary and manual workflows still work.
2. Configure total capacity 1; race two independent valid submissions for the final seat; only one saved registration. Verify coupon claim rollback for a rejected capacity check.
3. Configure category and member plan quotas; verify other eligible categories remain open and moving a registration into a full bucket is rejected.
4. Full event with waiting list enabled: request OTP, verify, join, try duplicate and invalid token, ensure no payment/seat; manager changes status. Close/disable list, verify new requests rejected. Test existing payment recovery at full capacity.
5. Confirm role restrictions and cross-event isolation for quotas, waiting list, receipts, communications and reconciliation.
6. Create synthetic paid/pending/refunded/mismatched/duplicate transactions; compare report against known expectations; download paid PDF and CSV. No payment records should change.
7. Edit group without moving a delegate into two groups; edit waiver reason without changing the original approver, amount or status.
8. Send test email to a controlled recipient and create WhatsApp draft; confirm queue and history distinguish queued from delivered.
9. Browser test desktop/mobile, refresh and switch events. Verify rollback.
10. Verify existing membership, payment, accommodation and certificate workflows.

## Operational recovery
Capacity uses a durable per-event Mongo lock in event_capacity_locks, released after a write. A crash or DB error may leave a lock and block writes (503). Never blindly clear a lock while a registration/config write is active. During controlled maintenance with IDSEA backend stopped and all other writers verified stopped, inspect the affected event's lock and reconcile any saved registrations and coupon claims before deleting that specific stale lock. Do not delete the lock collection or clear locks while live.
