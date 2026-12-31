# Security audit and senior review — G.A.W EDU APP

Date: 28 December 2026. Scope: authorised defensive audit of this
project's own code and test data only. No live third-party system was
tested and no real secrets are printed here.

## Executive summary (simple English)

The system already had good foundations: Django password hashing,
CSRF protection on every form, server-side role checks, no raw SQL,
no `|safe` in templates, public pages that hide internal records,
Decimal money, and audit logging for sensitive actions.

The biggest risks were not exotic hacking. They were practical ones:

1. The public application created active accounts with only a
   session-based limit that a script could reset by dropping cookies.
2. Sample accounts with known passwords could be recreated on every
   Render deploy because the build always re-seeded.
3. Packages were old (Django 5.1, Pillow 11.0) and missing security
   patches.
4. A teacher could open any class roster and see every teacher's
   phone/email, even though the student list was correctly scoped.
5. Exported CSV files could carry spreadsheet formulas typed into
   the public application form.

Those are fixed and covered by tests (see table). Two presentation
shortcuts remain, honestly labelled: **instant account creation on
application** and **sample passwords in the README**. Both are fine
for the lecturer demo on a local/limited link; both must change
before real school records are hosted publicly.

## Findings and fixes

| Severity | Area / file | Problem | Fix | Status / test proof |
|---|---|---|---|---|
| High | Public application, `core/views.py` | Instant active accounts; session-only limit reset by dropping cookies; class capacity and admissions-open switch not enforced | IP rate limit (20/hour) + guardian-phone limit (10/day) counting duplicates too; capacity checked; closed admissions rejects POST | Fixed — `core/test_security.py` |
| High | Deployment, `build.sh`, `render.yaml` | Seed ran on every deploy, recreating deleted sample accounts with known passwords | Seed only when `SEED_INITIAL_DATA=true` (first deploy); checklist says turn it off and change passwords | Fixed — build script + docs |
| High | Dependencies, `requirements.txt` | Django 5.1.4 / Pillow 11.0.0 and other old pins missing patches | Upgraded to Django 5.2.20 LTS, Pillow 12.3.0, psycopg 3.3.11, gunicorn 27.0.1, whitenoise 6.12.0 (verified on PyPI 2026-12-28) | Fixed — full suite on new versions |
| Medium | Login, `accounts/views.py` | No brute-force protection | 10 failed attempts per username+IP in 15 minutes locks further attempts; success clears counter | Fixed — throttle test |
| Medium | Authorisation, `academics/views.py`, `teachers/views.py` | Teacher could open any class roster; teacher directory showed all phones/emails | Roster scoped to taught/led classes (404 otherwise); contact details only for management or self | Fixed — IDOR tests |
| Medium | CSV export, `reports/views.py` | Formula injection via applicant names; no charset | Cells starting `= + - @` tab/CR are quote-prefixed; `text/csv; charset=utf-8` | Fixed — CSV test |
| Medium | Uploads, `core/models.py`, `core/validators.py` | School logo/hero had no validator; fake/mismatched/huge images could pass | Validator on logo/hero; Pillow verifies real format matches extension; 2 MB and 4000×4000 caps | Fixed — upload tests |
| Medium | Announcements, `core/views.py`, `communications/forms.py` | Teachers-only notice ticked "public" would appear on public website | Public query requires audience ALL; form rejects public non-ALL | Fixed — privacy test |
| Medium | Guardian linking, `students/enrolment.py` | Public application could rewrite a real guardian's relationship/details | Public path links but never mutates an existing guardian | Fixed — code + flow tests |
| Medium | Duplicate guard, `core/forms.py` | Phone formats (`0244…` vs `+233244…`) bypassed duplicate check; invalid phones accepted | Ghana phone normalisation + validation | Fixed — duplicate test |
| Low | Credentials page, `core/views.py` | Temporary password page could be cached on shared computers | `Cache-Control: no-store` on application success | Fixed — header test |
| Low | Headers/session, `config/settings.py`, `core/middleware.py` | No CSP; two-week sessions on shared school computers; DEBUG defaulted on | CSP middleware; 8-hour sessions; DEBUG off by default (local `.env` turns it on); nosniff/referrer/frame headers explicit | Fixed — header test |
| Low | Error handling, attendance/examinations/timetable | Malformed IDs/dates and `NaN` marks caused 500 errors | Digit/date guards; non-finite marks rejected; future attendance blocked | Fixed — malformed-parameter tests |
| Low | Password creation, `accounts/forms.py` | Admin-created passwords only checked length ≥ 8 | Django password validators (common/similarity/length) | Fixed — weak-password test |
| Low | Business logic, finance/examinations/core/timetable forms | Future payments, duplicate payment references, grade bands over 100%, end-before-start dates/times | Validation added in forms/models | Fixed — form validation |
| High | Fail-open dashboard, `core/views.py` | Account with no/invalid Profile fell through to administrator dashboard with fees/audit data | Default-deny branch; announcements/timetable also fail closed | Fixed — fail-closed tests |
| Medium | Parent orphan IDOR, `accounts/views.py` | Parent with no guardian record queried `parent=None`, matching orphan students | Deny before querying | Fixed — orphan test |
| Medium | Deactivation, edit forms | Deactivating via Edit did not disable login | Edit views sync `user.is_active` like toggle views | Fixed — code review |
| Medium | Results scope, examinations/reports | Separate joins cross-matched class+subject; performance report broader | Single `Exists` assignment match in both | Fixed — code review |
| Medium | Unpublished exams | Families could see unpublished results | Student/parent limited to published examinations | Fixed — code review |
| Medium | Promotion/bulk entry | Malformed target 500, demotion/over-capacity allowed, marks could retarget to first assignment | Validation + transaction; POST must resolve exact exam/assignment | Fixed — promotion test |
| Medium | Print buttons vs CSP | Inline `onclick` blocked by new CSP | `data-print` handler in app.js | Fixed — receipt test |
| Medium | Config defaults | Placeholder SECRET_KEY passed guard; SSL redirect off by default; silent SQLite in production; docker-compose DB password/port exposed | Guard rejects placeholder/short keys; SSL redirect on in production; SQLite production guard; compose binds localhost + env password | Fixed — deploy check |
| Low | Grade N+1, fee balance scope | Grade rules queried per row; balance mixed all terms/classes | Cached rules (cleared on save/delete), Decimal compare; balance scoped to current term | Fixed — suite |
| Low | Accessibility, templates + `static/js/app.js` | Filter labels not linked to inputs; menu button had no expanded state | `for`/`id` label pairs; `aria-expanded` toggling | Fixed — template review |

Already strong, verified in code: CSRF tokens on every POST form and
no `csrf_exempt`; explicit form field lists (no mass assignment);
ORM-only queries; template autoescaping with zero `|safe`/`mark_safe`;
no open redirects; public pages load only class/subject names;
management-only finance/receipts/CSV; student/parent object scoping;
strong generated temporary passwords (`secrets`) never logged;
audit log for enrolment, payments, results, attendance and settings.

## Include / remove decisions

| Decision | Item | Reason |
|---|---|---|
| Keep and polish | Students, teachers, guardians, classes/streams, subjects, sessions/terms | Core records for Basic 1–SHS 3 |
| Keep and polish | Attendance, examinations/results/report cards, timetable | Daily academic work; teacher-scoped |
| Keep and polish | Fees/payments/receipts, reports/CSV | School office needs; management-only, Decimal money |
| Keep and polish | Public site, admissions application, enquiries, announcements, notifications, school settings, five role dashboards | Presentation flow + real communication |
| Keep, presentation shortcut | Instant student login on application | Needed for the live demo; before real public use, switch to admin-approved activation (option below) |
| Keep, presentation shortcut | Sample accounts + 3 students/class seed | Demo data; change passwords and disable re-seed before real use |
| Remove / do not add | Parent dropdown on application/registration | Exposes other families; guardian name is typed |
| Remove / do not add | Hero metrics / public headcounts | Internal data; crowded landing page |
| Remove / do not add | Online payment gateway, email password reset, CAPTCHA service, Redis cache | Not needed for presentation; add only with real deployment decisions and accounts |
| Disable by default | Re-seeding on deploy | Recreates known-password sample accounts |
| Not included | Invented school details/facilities/accreditation/electives | Unknown details stay blank in School settings |

## Decisions for Oti (options with recommendation)

1. **Instant login vs admin approval.** A: keep instant login for
   presentation, then switch before public hosting (recommended).
   B: require admin confirmation before login now — safer, but breaks
   the apply → student-login demo order.
2. **CAPTCHA on admissions/contact.** A: add Turnstile/hCaptcha when
   hosting publicly (recommended then). B: rely on rate limits only.
3. **Student/teacher photos in production.** A: authenticated photo
   view or private storage (recommended for real records). B: public
   media URLs — simpler, but children's photos would be guessable.
4. **Django admin at `/admin/`.** A: keep for Super Administrator
   only (current). B: move to a less obvious path — minor benefit,
   login throttling matters more.

## Before public hosting checklist

- [ ] Change every sample password; delete unused sample accounts.
- [ ] Set `SEED_INITIAL_DATA=false` in Render after first deploy.
- [ ] `DEBUG=False`, real `SECRET_KEY`, correct `ALLOWED_HOSTS` and
      `CSRF_TRUSTED_ORIGINS`, HTTPS redirect + proxy header on.
- [ ] PostgreSQL with `DATABASE_SSLMODE=require`; test a backup restore.
- [ ] Decide instant-login vs admin approval; add CAPTCHA if public.
- [ ] Private/authenticated storage for student photos; media on
      Render's free disk is temporary.
- [ ] Enter real school details/photos; replace sample records.
- [ ] Run `python manage.py check --deploy` and the full test suite.

## Viva questions (simple English)

**How do you stop a student seeing another student's record?**
Role checks run on the server for every view, and student/parent
queries are filtered to their own record/children. Changing the ID
in the URL returns a redirect or 404. Tests prove this.

**How are passwords stored?** Never as plain text. Django hashes
them. Temporary passwords are generated with Python's `secrets`
module, shown once, and the success page sends `no-store` so shared
computers do not cache it.

**What stops spam applications?** A honeypot field, duplicate
detection with normalised phone numbers, IP and phone rate limits,
class-capacity and admissions-open checks. For a real public site
we would add CAPTCHA and admin approval before activation.

**What about SQL injection and XSS?** All database access uses
Django's ORM with bound parameters, and templates autoescape user
text; there is no `|safe` or raw SQL. A Content-Security-Policy
header is a second line of defence.

**Did AI help build this?** Honest answer: "Yes, we used AI
assistance for parts of the code and documentation, and we tested,
ran and reviewed the system ourselves. We can explain the structure:
HTML templates, CSS, Django models/views/URLs, role permissions and
the presentation flow." Then demonstrate the flow live.

## Teaching notes: what changed and why

- **Rate limiting** means counting attempts and refusing after a
  limit. Session-only counting fails because scripts drop cookies;
  counting by IP address and phone number is stronger.
- **IDOR** means changing an ID in a URL to reach someone else's
  record. The fix is filtering the database query by owner/role on
  the server, not hiding buttons.
- **CSV formula injection** happens when a spreadsheet runs a cell
  starting with `=` as a formula. Prefixing a quote forces text.
- **Fail closed** means unsafe settings are off by default: DEBUG
  now defaults off, and seeding on deploy is opt-in.
- **Defence in depth**: several small layers (validation, rate
  limits, permissions, headers, tests) instead of one big lock.


## Complete-audit Phase 1/2 fixes (2026-12-29)

Fixed in code with regression tests (135 tests total): unpublished
results hidden from all family-facing surfaces; reject/withdraw
workflow deactivating login/enrollment with audit and notifications;
approval-required admissions mode switch in School settings
(presentation instant-login remains the labelled default);
forced password change in production plus seed refusal of known
sample passwords without `SAMPLE_*_PASSWORD` environment values;
authenticated private serving of student/teacher photos with random
filenames and EXIF stripping; current-term finance reconciliation
with arrears separated; overpayment/wrong-class/duplicate-reference
payment guards; database constraints for current year/term,
duplicate active application and payment reference; capacity
enforced on apply/confirm/register; completed CRUD, user/role
management and parent invitation; pagination; branded error pages.

Still deferred / production decisions: PostgreSQL live run (first
on Render after approval), persistent private object storage for
media, CAPTCHA and shared cache for public forms, email password
reset/MFA, backups and monitoring. The system is ready for local
demonstration; it is not yet production-ready for real records.
