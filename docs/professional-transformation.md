# G.A.W EDU APP — Professional Transformation (2027-01-01)

Work was done on Muse's Linux copy, not Oti's Windows PC. A backup
checkpoint was made before editing. The presentation flow is preserved:
Basic 1 to SHS 3, exactly 3 seeded students per class (36 total),
public application with a typed parent/guardian name, credentials shown
once for immediate student login, approval-required mode available,
"New student added" banner, five roles, public pages hiding internal
names/counts/fees, and explainable standard HTML/CSS with Django.

## Design system
- Charcoal brown `#3b3230`, dark charcoal `#2e2725`, warm orange/gold
  `#f0a13c`, text-safe orange `#9a4a12`, cream `#f7f4f1`, gold tint
  `#fff3e4`; success `#137333`, warning `#8a5a00`, danger `#b3261e`,
  info `#174ea6` with matching tinted backgrounds. Status is shown with
  text labels, never colour alone.
- Consistent buttons (44px touch target), cards, tables (zebra rows,
  sticky headers, horizontal scroll on phones, tabular numbers),
  forms (two-column grid, required markers, error alerts), pills,
  alerts/messages, pagination, list rows and empty states.
- Active navigation highlighting with `aria-current`, stronger focus
  ring, menu Escape-to-close, no-JavaScript navigation fallback,
  small-phone breakpoint, print rules for report cards/receipts.

## Workflow and safety fixes
- Pagination was rendered inside the page `<title>` and invisible;
  it now renders below tables and preserves search/filter parameters.
  Enquiries, notifications and reports are paginated instead of
  silently truncated.
- Admissions state machine: a rejected/withdrawn/handled application
  can no longer be confirmed or reactivated; "mark handled" cannot
  overwrite a decision; legacy enrolment checks class capacity and
  duplicates; enquiry filters/pills cover Rejected/Withdrawn; detail
  page wording matches approval mode.
- New examinations default to unpublished (seeded demo exam remains
  published); maximum marks cannot drop below marks already entered.
- Draft announcements now notify recipients when published; draft
  saves no longer claim notifications were sent.
- Attendance gains an Excused status. Profile page is editable
  (name/email/phone; role remains office-controlled). The last active
  Super Administrator cannot be deactivated. Inactive teacher/parent
  records no longer create active logins. Reactivating a student
  respects class capacity and syncs enrollment.
- Historical fee balance on receipts is correct after promotion.
  Performance report averages percentages, not raw marks across
  different maximums. CSV exports are audit-logged. Private photos
  are served `no-store`. Upcoming events exclude past events.
  A `/healthz/` endpoint supports deployment health checks.

## Migrations
- `attendance.0002` — Excused attendance status.
- `examinations.0003` — new examinations default unpublished.
Both are safe, additive/default-only migrations; existing records
and published results are unchanged. Deploy with seeding OFF to
preserve the live database and passwords.

## Multi-school assessment
The system is single-school by design (one SchoolProfile, global
uniqueness, no tenant key). Do not retrofit multi-tenancy into this
codebase; for several schools use one deployment and database per
school. True SaaS multi-tenancy is a separate architecture phase.

## Remaining production items (honest)
Persistent private object storage for uploads, backups/restore tests,
CAPTCHA + shared cache, email password reset/MFA, fee-charge ledger
with arrears/void-reversal, student status/rollover history, multiple
guardians, and replacing sample accounts/records before real records.
Payments remain manually recorded; no online gateway is claimed.
