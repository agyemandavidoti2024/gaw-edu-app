# G.A.W EDU APP

A professional school management platform built with Django for
**G.A.W School** (motto: *Learn, Grow, Succeed*), running from Basic 1
to SHS 3. It combines a public school website (Home, About, Academics, Admissions, News & Events and
Contact) with a secure role-based portal for Super Administrators, School
Administrators, Teachers, Students and Parents/Guardians.

## What is included

**Public website**

- Home page with real stock photographs (Pexels, credited in
  docs/photo-credits.md; they are illustrative, not G.A.W's own
  students) until the school uploads its own photo in School
  settings, which then replaces the hero image,
  school introduction, the four stages (Lower Primary Basic 1-3, Upper
  Primary Basic 4-6, JHS 1-3, SHS 1-3), latest public news, admissions
  call-to-action and contact section.
- **Public privacy:** the website shows stages, class names and the
  subjects taught at each stage. It never shows teacher/student/parent
  names, teacher assignments, headcounts, fees, attendance or results;
  automated tests guard this.
- About, Academics, Admissions, News & Events and Contact pages.
- Admissions application form (student name, class applying for, and the
  parent/guardian name **typed in** — never chosen from a dropdown) that
  enrols immediately: submitting creates the student, guardian,
  enrollment and student portal login in one step and shows the username
  and temporary password **once** on the success page, so the new student
  can sign in straight away. The application waits in **Portal →
  Enquiries** as a new application for an administrator to review and
  confirm; confirmation is not required before the student logs in.
- News & Events shows only announcements marked **public** and published.
- School name, motto, texts, contact details, logo and colours are editable
  in **Portal → School settings** (Super Administrator). Contact fields start
  empty and are hidden until the school enters real details — no fake phone
  numbers, addresses, facilities or accreditation are claimed.

**School portal** (`/portal/`, login at `/portal/login/`)

- Role dashboards with real database statistics, notifications, recent
  activity (administrators) and working quick actions.
- Students (unique admission numbers), teachers, parents/guardians, classes
  and streams, subjects, teacher assignments, academic years and terms.
- Daily attendance with duplicate prevention, examinations, validated marks
  entry, configurable grading rules, results and printable report cards.
- School fees, payment recording, outstanding balances and printable receipts.
- Timetable with teacher/class/room conflict prevention.
- Announcements, notifications and printable/CSV reports.
- Server-side role and object-level permissions: students see only their own
  records, parents only linked children, teachers only authorised classes.
  School Administrators run day-to-day operations; school-profile settings
  and system administration are reserved for the Super Administrator.

## Understanding the code

See [docs/learning-and-viva-guide.md](docs/learning-and-viva-guide.md)
to learn the system step by step (what HTML, CSS, JavaScript, Django
and the database each do, traced flows, likely lecturer questions and
a 7-day practice plan), [docs/code-structure.md](docs/code-structure.md)
for the folder structure and how a request flows from URL to view to
model to template, and [docs/security-audit.md](docs/security-audit.md)
for the security findings, fixes, include/remove decisions and
before-hosting checklist. Landing-page photos are illustrative stock
photos credited in [docs/photo-credits.md](docs/photo-credits.md);
replace them with real school photos in School settings when available.

## Technology

| Layer | Technology |
|---|---|
| Backend | Python 3.10+, Django 5.2 LTS |
| Frontend | HTML5 templates, one organised local CSS file, small vanilla JavaScript, school crest logo and landing picture (works offline; no CDN required) |
| Hosting | Render-ready: `render.yaml` Blueprint, `build.sh`, Gunicorn + WhiteNoise (see docs/deployment.md) |
| Database | PostgreSQL for real use; SQLite fallback for quick local development |
| Configuration | Environment variables via `.env` |

## Run it in VS Code (Windows)

1. Right-click `gaw-edu-app.zip` → **Extract All**. Windows creates a
   `gaw-edu-app` folder and the project files are directly inside it.
   Open that folder in VS Code (**File → Open Folder**) and confirm
   `manage.py` and `requirements.txt` are visible in the sidebar
   before running anything. If you cannot see them, you are one folder
   level too high or too low — move to the folder that contains them.
2. Open **Terminal → New Terminal** and run:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py seed_initial_data
python manage.py test
python manage.py runserver
```

If PowerShell blocks activation, run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` and activate again.

3. Open <http://127.0.0.1:8000/> for the public website.
   Sign in at <http://127.0.0.1:8000/portal/login/>.
   Press `Ctrl + C` in the terminal to stop the server.

macOS/Linux: use `python3 -m venv .venv`, `source .venv/bin/activate` and
`cp .env.example .env`; the remaining commands are the same.

Open `.env` and set a long random `SECRET_KEY` before real use. Never commit
or share `.env`.

## First-login accounts (sample data)

`seed_initial_data` is idempotent — running it again does not duplicate,
move or delete records (on an older database with two sample students per
class it simply adds the third). It creates the Basic 1 to SHS 3 class
structure (one stream per level), Ghana-appropriate subjects by stage,
exactly **three sample students per class (36 total)**, teachers,
attendance, results, fees, timetable entries and public announcements, plus:

| Role | Username | Password |
|---|---|---|
| Super Administrator | `admin` | `Admin@12345` |
| School Administrator | `schooladmin` | `SchoolAdmin@12345` |
| Teacher | `teacher1` | `Teacher@12345` |
| Student | `student1` | `Student@12345` |
| Parent/Guardian | `parent1` | `Parent@12345` |

Additional sample teachers (`teacher2`–`teacher8`) use the teacher password.

## Presentation demo: apply → student login → admin confirms

Exactly three sample students sit in each class (36 total), so a new
name stands out clearly.

1. Open the system **not logged in**. Click **Apply / Enquire** and apply
   as a new student with your own details: your name, the class applying
   for (e.g. JHS 1), and **type** your parent/guardian's name,
   relationship and phone.
2. On the success page, note the generated **username** (from the
   admission number, e.g. `stu-2026-0037`) and **temporary password** —
   shown only once. Click **Log in to the student portal** and sign in
   as the new student: class, subjects, timetable, attendance, fees and
   results are there. Log out.
3. Log in as `schooladmin`. A banner at the **top of the dashboard**
   announces **"New student added: <name> (<class>)"** with links to the
   student record and the application (administrators and the class
   teacher also get an in-app notification). Open the application and
   click **Confirm admission**.
4. Open **Students** or the class roster: the new name is in the records
   (that class goes from 3 to 4 students), with the typed guardian name
   on the student record.
5. Direct path: **Portal → Students → Register student** (typed guardian
   details, "Create a student portal login" ticked) does the same in one
   form. Applying twice with the same name, class and guardian phone is
   blocked with a clear message instead of creating a duplicate account.

## Teacher platform (try `teacher1`)

A teacher sees only their own work: **My classes & subjects** and
classes in their charge on the dashboard, a **"New student added"**
banner when a student applies into one of their classes, students in
their classes only (3 per class in the sample data), **Mark
attendance** and **Enter marks** for assigned classes/subjects,
results and report cards for their students, their timetable
(Timetable → mine), announcements and notifications. Teachers cannot
enrol/confirm students, register students, see fees/finance, or change
school settings — those controls are hidden and the pages themselves
refuse teacher accounts.

## PostgreSQL

Option A — Docker (easiest):

```powershell
docker compose up -d
```

Then uncomment/set this line in `.env` (change the password in both
`docker-compose.yml` and `.env` first):

```text
DATABASE_URL=postgresql://gaw_user:change-this-password@127.0.0.1:5432/gaw_edu_app
```

Option B — an installed PostgreSQL server: create a database and user, then
set `DATABASE_URL` (or the separate `POSTGRES_DB`, `POSTGRES_USER`,
`POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT` values) in `.env`.

After changing database settings, run `python manage.py migrate` and
`python manage.py seed_initial_data` again. If no PostgreSQL variables are
set, the project uses a local SQLite file (`db.sqlite3`) for development.

## Main routes

| Route | Purpose |
|---|---|
| `/` | Public home page |
| `/about/`, `/academics/` | Public school information |
| `/admissions/`, `/contact/` | Public enquiry forms (saved to database) |
| `/news-events/` | Public announcements and events |
| `/portal/login/` | Portal login (old `/accounts/login/` redirects here) |
| `/portal/` | Role dashboard after login |
| `/portal/enquiries/` | Enquiry inbox (administrators) |
| `/portal/school-settings/` | School profile settings (Super Administrator) |
| `/admin/` | Django system administration (Super Administrator) |

## Testing

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

The automated suite covers authentication, role permissions (including the
School Administrator), student/parent record isolation, registration and ID
generation, attendance duplicate prevention, grading calculations, fee
balances, timetable conflicts, notifications, CSV reports, the public pages,
admissions application → immediate student login → admin confirmation
(including duplicate-application and double-enrolment prevention), school settings, portal routing and internal
link checks.

## Project structure

```text
(ZIP root — extract into a folder named gaw-edu-app)
├── manage.py
├── requirements.txt
├── .env.example
├── render.yaml        # Render Blueprint (web service + PostgreSQL)
├── build.sh           # Render build: install, collectstatic, migrate, seed
├── Procfile           # Gunicorn start command
├── docker-compose.yml
├── config/            # settings, root URLs, WSGI/ASGI
├── accounts/          # profiles/roles, parents, portal login
├── core/              # public website, school profile, enquiries,
│                      # dashboards, permissions, seed command, tests
├── students/  teachers/  academics/  attendance/
├── examinations/  finance/  timetable/  communications/  reports/
├── templates/         # public/ and portal templates
├── static/            # local CSS, JavaScript and school crest logo
└── docs/              # code structure guide, architecture, database design,
                      # use cases, workflows
```

## Security notes

- Django password hashing, CSRF protection, ORM-only queries, server-side
  authorisation and object-level checks.
- Secrets live in `.env`; secure cookie flags switch on when `DEBUG=False`.
- Photo uploads are restricted to JPG/PNG/WebP images up to 2 MB.
- Public enquiry forms include a honeypot field and a per-session limit.

## Honest limitations and deployment checklist

- Fee payments are **recorded**; no online/mobile-money payment gateway is
  integrated yet.
- Report cards and receipts are printed or saved as PDF through the browser;
  server-side PDF generation is future work.
- Password reset by email is not configured; the school office resets
  accounts. Configure an email backend before offering self-service reset.
- The package is **Render-ready but not yet hosted**: a public link
  needs the school's own GitHub repository and Render account. Follow
  [docs/deployment.md](docs/deployment.md) — the Blueprint creates the
  web service and PostgreSQL, and the guide covers environment
  variables, changing every sample password immediately, free-tier
  sleep/expiry warnings to confirm on Render, and the uploaded-media
  limitation on free hosting.


## Phase 1/2 audit fixes (2026-12-29)

After the complete independent audit, these fixes were added and
covered by regression tests (`core/test_phase1_phase2.py`, 135 tests
total):

- **Unpublished results stay private:** student/parent dashboards,
  child detail, averages and report cards show only published
  examinations. Staff still see all results.
- **Reject / withdraw admissions:** administrators can reject a new
  application or withdraw a confirmed admission (with a reason,
  confirmation screen, audit log and notifications). The student
  record and history are kept, but the login and enrollment are
  deactivated. A confirmed admission cannot be "rejected" by
  mistake; it must be withdrawn.
- **Admissions approval mode:** School settings has "Admissions
  require approval". Off (default) keeps the presentation flow:
  apply, credentials shown once, immediate student login. On is the
  production mode: the application is pending, no credentials are
  shown, and the login stays inactive until an administrator
  confirms.
- **Sample-password safeguards:** seeded/sample and office-created
  accounts must change their password at first login when
  `FORCE_PASSWORD_CHANGE` is on (default in production). In
  production the seed refuses the known sample passwords unless
  strong `SAMPLE_*_PASSWORD` environment variables are set.
- **Private student/teacher photos:** photos are stored with random
  filenames, EXIF/GPS metadata is stripped, and files are served
  only to authorised users (management, the student/parent, or the
  teacher of that class). In production use persistent private
  object storage; a free host's temporary disk is not enough.
- **Finance totals reconcile:** dashboard charged/collected/
  outstanding are current-term figures; earlier-term arrears are
  shown separately. Overpayments, wrong-class payments and duplicate
  payment references are rejected (database constraint included).
- **Database constraints:** one current academic year, one current
  term, no duplicate active application, unique payment reference.
  Class capacity is enforced on application, confirmation and admin
  registration.
- **Complete CRUD and user management:** edit/delete for
  examinations, grade rules, fee structures, payments, announcements,
  timetable entries and assignments; Super Administrator user list
  with create School Administrator, activate/deactivate and office
  password reset (temporary password shown once, audited); parent
  login invitation from Parents/Guardians. Student and payment lists
  are paginated. Branded 404/500 pages included.
