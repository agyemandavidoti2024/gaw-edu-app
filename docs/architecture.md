# G.A.W EDU APP — System Architecture

```text
Public website (/, /about/, /academics/, /admissions/, /news-events/, /contact/)
        │  enquiry forms save to PublicEnquiry
        ▼
Django views ── role/object permission checks ──► Django ORM
        ▲                                            │
Portal (/portal/, login /portal/login/)              ▼
  Super Admin · School Admin · Teacher ·      PostgreSQL (real use)
  Student · Parent/Guardian                   SQLite (local development)
```

| App | Responsibility |
|---|---|
| `core` | Public website, SchoolProfile settings, PublicEnquiry inbox, dashboards, permissions, audit log, academic years/terms, `seed_initial_data`, tests |
| `accounts` | User profiles and roles, parents/guardians, portal login/logout, parent portal |
| `students`, `teachers` | Student and teacher records, IDs, account control |
| `academics` | Classes/streams, subjects, teacher assignments, enrollments |
| `attendance` | Daily attendance marking and records |
| `examinations` | Examinations, marks, grading rules, results, report cards |
| `finance` | Fee structures, payments, balances, receipts |
| `timetable` | Weekly timetable with conflict prevention |
| `communications` | Announcements (portal and public) and notifications |
| `reports` | Printable and CSV reports |

Roles: `SUPER_ADMIN` (system + school settings), `SCHOOL_ADMIN` (day-to-day
operations), `TEACHER`, `STUDENT`, `PARENT`. Every restricted view checks the
role on the server; object-level checks limit students, parents and teachers
to authorised records. The frontend is server-rendered Django templates with
local CSS/JavaScript and a school crest logo, so the core interface works
offline without a CDN. No REST API is included because every workflow is
server-rendered; Django REST Framework can be added if a mobile app is built.
