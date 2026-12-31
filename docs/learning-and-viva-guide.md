# Learning and Viva Guide — G.A.W EDU APP

This guide is for Oti and Group Two. It explains the system in simple
English so every member can understand it, present it and answer
questions. Read it with the project open in VS Code and follow the file
names as you go.

## 1. What each technology does in this project

Think of the system as a school office:

| Part | Simple meaning | Where it lives here |
|---|---|---|
| **HTML** | The words, headings, buttons and forms on a page | `templates/` — e.g. `templates/public/home.html` |
| **CSS** | Colours, spacing, layout — how the page looks | One file: `static/css/app.css`, in commented sections |
| **JavaScript** | Small actions in the browser, like opening the mobile menu | One file: `static/js/app.js` |
| **Django (Python)** | The office staff: checks logins, applies rules, saves records, chooses which page to show | The app folders: `core/`, `students/`, `finance/` and so on |
| **Database** | The filing cabinet: students, teachers, fees, results | SQLite file `db.sqlite3` on your computer; PostgreSQL when hosted |
| **PostgreSQL** | A stronger, professional filing cabinet for many users at once | Used on Render; configured by `DATABASE_URL` in `.env` |

Django templates are HTML with small instructions inside, like
`{{ school_name }}` (print a value) and `{% for ... %}` (repeat a
block). That is why the pages can show real records instead of fixed
text.

## 2. Folder map (what to open when)

```text
manage.py            Start here: python manage.py runserver / test / migrate
requirements.txt     Python packages the project needs
config/              Settings (settings.py) and the main URL list (urls.py)
core/                Public website, dashboards, school settings, enquiries
accounts/            Login, logout, user roles, parent portal
students/ teachers/  Student and teacher records
academics/           Classes Basic 1-SHS 3, stages, subjects, assignments
attendance/          Marking and viewing daily attendance
examinations/        Exams, marks, grades, report cards
finance/             Fees, payments, receipts, balances
timetable/           Class timetables and conflict checks
communications/      Announcements and notifications
reports/             Printable and CSV reports
templates/           Every HTML page (public/ = website, rest = portal)
static/              css/app.css, js/app.js, img/ (logo, landing picture)
docs/                Guides like this one
```

Each Django app follows the same pattern, which makes it easy to
explain:

- `models.py` — what data is stored (the shape of the records).
- `views.py` — what happens when someone opens a page or submits a form.
- `urls.py` — which web address goes to which view.
- `forms.py` — the fields and validation for forms.

## 3. Trace three flows yourself

### Flow A: Opening the homepage

1. The browser asks for `/`.
2. `config/urls.py` sends it to `core/urls.py`, which matches `""` to
   the `home` view.
3. `home()` in `core/views.py` collects **public-safe** data only:
   stage names, subjects taught at each stage, public announcements
   and the school profile. It never loads teacher or student names.
4. Django renders `templates/public/home.html` with that data, styled
   by `static/css/app.css`. The landing picture is
   `static/img/landing-hero.webp`, unless the school uploaded its own
   photo in School settings.

Say it in one sentence: *"The URL goes to a view, the view asks the
models for data, and the template displays it."*

### Flow B: Portal login and dashboard

1. `/portal/login/` matches `accounts/urls.py` → `LoginView` in
   `accounts/views.py` (Django's built-in login, customised).
2. Django checks the username and password against the database.
   Passwords are stored **hashed** (scrambled), never as plain text.
3. After login, `/portal/` runs `dashboard()` in `core/views.py`. It
   reads the user's role from their `Profile` (`accounts/models.py`)
   and shows the right dashboard: Super Administrator, School
   Administrator, Teacher, Student or Parent.

### Flow C: Apply → student login → admin confirms (presentation demo)

This is the flow to demonstrate live, in this order. Sample data is
light — exactly **three students in each class** from Basic 1 to
SHS 3 — so when a Group Two member applies, the lecturer clearly
sees their name appear and the class roster goes from 3 to 4.

1. **Apply (not logged in):** On the homepage, click **Apply /
   Enquire**. The form (`AdmissionsApplicationForm` in
   `core/forms.py`, page `templates/public/admissions.html`) asks for
   the student's name, the class applying for, and the
   parent/guardian's name **typed in** with relationship and phone —
   never a dropdown of existing parents, which would expose other
   families' names.
2. **Account created immediately:** `admissions()` in
   `core/views.py` runs one database transaction: it creates the
   guardian (`get_or_create_guardian()` in `students/enrolment.py`),
   the `Student` with a generated admission number, the current-year
   `Enrollment`, a student portal login
   (`create_student_login()`), and the application record
   (`PublicEnquiry`) marked as a **new application** for the office
   to confirm later. Applying again with the same name, class and
   guardian phone is blocked with a clear message.
3. **Credentials shown once:** The success page
   (`templates/public/application_success.html`) shows the username
   (from the admission number, e.g. `stu-2026-0037`) and a temporary
   password generated with Python's `secrets` module. Django stores
   only a hashed password — the plain text is never saved in the
   database or logs. Save the details, then change the password
   after first login.
4. **Student logs in:** Click **Log in to the student portal** and
   sign in with those details. `dashboard()` in `core/views.py`
   sees the STUDENT role and shows that student's own class,
   subjects, timetable, attendance, fees and results
   (`templates/core/student_dashboard.html`), with friendly empty
   states until records exist. No admin approval is needed first.
5. **Admin confirms:** Log out, sign in as `schooladmin`. The new
   student is at the top of the dashboard under **New applications**
   and **Recent registrations** (`templates/core/admin_dashboard.html`)
   — no scrolling or searching. Open the application and click
   **Confirm admission** (`enquiry_confirm()` in `core/views.py`;
   only Super/School Administrators, enforced by
   `@management_required` in `core/permissions.py`).
6. **Prove it:** Open **Students** (recent registrations and a "New"
   badge are at the top) and the class roster — the member's name is
   there, the class now has 4 students, and the typed guardian name
   shows on the student record.

Direct path: **Students → Register student** with typed guardian
details and "Create a student portal login" ticked
(`student_create()` in `students/views.py`, form in
`students/forms.py`) does the same without the public application.
Editing a student also uses typed guardian fields, prefilled.

### Flow D: Adding a student / marking attendance

1. **Add student:** Portal → Students → Add. The address `/students/new/`
   runs `student_create()` in `students/views.py`. The form
   (`students/forms.py`) validates the input; saving creates a
   `Student` row (`students/models.py`) with a generated admission
   number and links the student to a class and a parent/guardian.
2. **Mark attendance:** Portal → Mark attendance. `/attendance/mark/`
   runs `mark_attendance()` in `attendance/views.py`. It lists the
   students in the chosen class; saving writes one
   `AttendanceRecord` per student for that date. Marking the same
   class and date again **updates** the register instead of creating
   duplicates — that rule is in the model and the view.

## 4. How permissions protect records

Hiding a menu item is not security. This system checks on the server:

- Decorators in `core/permissions.py` (for example
  `@management_required`) run before a view. If your role is not
  allowed, you are redirected — even if you type the address directly.
- Students only ever query their own record; parents only their linked
  children; teachers only their assigned classes and subjects. The
  filtering happens in the views, so changing a number in the address
  bar does not show another person's records.
- The public website is separate from the portal. Public views load
  only public information (stages, subjects, public announcements,
  school profile). Teacher names, student records and fees are never
  sent to public pages — there are automated tests that prove this
  (`core/test_public.py`).

## 5. Money and Decimal (the fees bug, explained)

Computers store decimal numbers like `6700.79` approximately when using
"float" numbers, which once made the dashboard print
`6700.790000000000`. Money must never use floats.

- Amounts are stored as `Decimal` fields in `finance/models.py`.
- `core/money.py` rounds every amount to two decimal places and
  formats it like `6,700.79`.
- Templates print money through the `|money` filter
  (`core/templatetags/money_tags.py`), so dashboards, receipts and
  reports all look the same.

## 6. Likely lecturer questions (honest short answers)

- **Why Django?** It gives authentication, forms, an ORM and security
  protections in one framework, so we could focus on school workflows.
- **Where is your HTML/CSS?** In `templates/` and
  `static/css/app.css`. The CSS is one organised file with commented
  sections; templates are plain HTML with Django tags for real data.
- **How do you stop a parent seeing another child?** Server-side
  checks: the parent portal only queries children linked to that
  parent, and permission decorators block other roles.
- **What database and why?** PostgreSQL for real/hosted use; SQLite
  locally so the project runs with zero setup. Django's ORM means the
  same code works on both.
- **How did you test it?** Automated tests (`python manage.py test`)
  cover logins, permissions, record isolation, attendance duplicates,
  grading, fee balances, public-page privacy and link checks, plus
  manual testing of each role.
- **What is not finished?** Payments are recorded, not collected
  online; report cards print through the browser; email password
  reset needs an email service. These are listed in the README.
- **Did AI help you?** Answer honestly, for example: *"We used AI as a
  development tool to help generate and review code, the same way
  developers use documentation and libraries. We then ran, tested,
  customised and studied the system, and we can explain how each part
  works."* Then actually be able to explain it — this guide and the
  practice plan below are how.

Never claim you typed every line by hand if you did not. Lecturers
respect honesty plus understanding far more than pretending.

## 7. Seven-day practice plan (30-45 minutes a day)

1. **Day 1 — Run it.** Start the server, open every public page, log
   in as each of the five roles. Write down one thing each role can do
   that the others cannot.
2. **Day 2 — HTML.** Open `templates/public/home.html`. Change a
   heading, save, refresh the browser. Find the landing picture tag
   and the Apply / Portal Login buttons.
3. **Day 3 — CSS.** Open `static/css/app.css`. Find the colour
   variables at the top, change `--accent` to another colour, refresh,
   then change it back. Notice every page updates from one file.
4. **Day 4 — Trace a URL.** Pick `/academics/`. Follow it:
   `config/urls.py` → `core/urls.py` → `academics()` in
   `core/views.py` → `templates/public/academics.html`. Say each step
   out loud.
5. **Day 5 — Data.** In the portal, add a class (e.g. Basic 2B) and a
   subject, assign the subject to the class, then check the public
   Academics page shows the subject but **not** the teacher's name.
6. **Day 6 — Workflows.** Rehearse the apply → student-login → admin-confirm
   demo above with a friend's name, then mark attendance for their
   class, record a fee payment, print the receipt, enter a mark and
   open the report card. Note which app folder handled each step.
7. **Day 7 — Rehearse.** Run `python manage.py test`, then present the
   system to a friend in 5 minutes: public website, login, one admin
   task, one teacher task, one parent view, and how permissions work.

## 8. Words to know

- **View** — Python function that handles one page or action.
- **Model** — Python class describing one type of record (a table).
- **Template** — HTML file with placeholders for real data.
- **Migration** — A recorded change to the database structure;
  `python manage.py migrate` applies it.
- **Seed data** — Sample records loaded by
  `python manage.py seed_initial_data` so the system is not empty.
- **ORM** — Django's way of querying the database with Python instead
  of writing SQL by hand.
- **Environment variables (.env)** — Settings like the secret key and
  database address, kept out of the code for safety.

See also [code-structure.md](code-structure.md) for the folder guide
and [deployment.md](deployment.md) for putting the system online.


## Audit fixes you should be able to explain

- **Published results:** `Result` rows belong to an `Examination`
  with `is_published`. Family-facing views filter
  `examination__is_published=True`, so entering marks does not leak
  them before the school publishes. Staff pass
  `published_only=False` to preview.
- **Reject vs withdraw:** rejecting a new application and
  withdrawing a confirmed admission both keep the record for audit
  but deactivate the student, login and enrollment. History is
  never deleted.
- **Two admissions modes:** presentation mode (default) gives
  instant login for the lecturer demo; approval mode (School
  settings) is the real-school mode where the office confirms first.
  Be honest about which mode is on.
- **Private photos:** templates never link directly to `/media/`
  for student/teacher photos. The `private_media` view checks the
  user's role and relationship first and returns 404 otherwise.
- **Constraints:** the database itself enforces one current term,
  unique payment references and no duplicate active application,
  so even two simultaneous requests cannot break those rules.
- **Sample passwords:** known passwords exist only for local
  presentation. Production seeding needs environment passwords and
  forces a change at first login.
