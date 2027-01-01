# G.A.W EDU APP — Code Structure Guide

This guide explains how the project is organised, in plain language, so
every member of Group Two can explain and defend the system. The public
school is **G.A.W School** (motto: *Learn, Grow, Succeed*); the
management platform is **G.A.W EDU APP**.

## The big idea

The project is a standard Django web application:

- **HTML templates** decide what each page looks like.
- **One CSS file** (`static/css/app.css`) styles every page.
- **One small JavaScript file** (`static/js/app.js`) adds the mobile menu,
  delete confirmations and the attendance "mark all present" helper.
- **Django (Python)** handles logins, permissions, forms and the database.

There is no build step and no CDN: the pages work offline once the
server is running.

## How a request flows

Example: a parent opens the portal dashboard.

1. **URL** — `config/urls.py` sends `/portal/` to the `core` app, and
   `core/urls.py` matches it to the `dashboard` view.
2. **View** — `core/views.py` checks who is logged in, asks the models
   for that user's data, and chooses a template.
3. **Model** — models such as `Student`, `Payment` or `SchoolClass`
   read and write database rows through Django's ORM (no raw SQL).
4. **Template** — an HTML file in `templates/` receives the data and
   renders the page, styled by `static/css/app.css`.

So: **URL → view → model → template**. Almost every feature follows
this same pattern, which makes the code easy to explain.

## Folder structure

```text
gaw-edu-app/
├── manage.py            # Django command entry point
├── requirements.txt     # Python packages (Django, psycopg, Pillow)
├── .env.example         # Example settings; copy to .env
├── config/              # Project settings and the main URL list
├── core/                # Public website, dashboards, school profile,
│                        # enquiries, academic years/terms, audit log
├── accounts/            # Login/logout, user roles, parent portal
├── students/            # Student records
├── teachers/            # Teacher records
├── academics/           # Classes/stages, subjects, teacher assignments
├── attendance/          # Daily attendance marking and records
├── examinations/        # Examinations, marks, grades, report cards
├── finance/             # Fee structures, payments, receipts, balances
├── timetable/           # Weekly timetable with conflict checks
├── communications/      # Announcements and notifications
├── reports/             # Printable and CSV reports
├── templates/           # All HTML pages, grouped by app
│   ├── public/          # Public website pages
│   └── base.html        # Portal layout (sidebar + topbar)
├── static/
│   ├── css/app.css      # All styling, in commented sections
│   ├── js/app.js        # Small vanilla-JavaScript helpers
│   └── img/             # School logo (gaw-school-logo.png)
└── docs/                # This guide and the design documents
```

Each Django app has the same familiar files: `models.py` (database
tables), `views.py` (page logic), `forms.py` (input validation),
`urls.py` (page addresses) and `migrations/` (database changes).

## School structure: Basic 1 to SHS 3

Classes are stored in `academics/models.py` (`SchoolClass`):

- `name` — for example `Basic 1`, `JHS 2` or `SHS 3`.
- `stream` — `A`, `B`, or blank if there is only one class.
- `stage` — Lower Primary (Basic 1-3), Upper Primary (Basic 4-6),
  Junior High School (JHS 1-3) or Senior High School (SHS 1-3).
- `level` — the overall order, 1 for Basic 1 up to 12 for SHS 3, so
  class lists always run in school order.

The model checks that the stage matches the level, so a class cannot
accidentally be saved as "SHS stage, level 2".

## Changing colours, logo and school details

A Super Administrator uses **Portal → School settings**. That edits the
single `SchoolProfile` record (`core/models.py`): school name, motto,
texts, contact details, logo upload, homepage photo, and the primary
and accent colours. The public website and portal read these values on
every page through `core/context_processors.py`.

- Default logo: `static/img/gaw-school-logo.png` (the school crest).
  An uploaded logo in School settings replaces it.
- Homepage photo: upload one in School settings (`hero_image`) to
  replace the illustrative credited Pexels stock photos (see
  `docs/photo-credits.md`). Stock photos are never presented as the
  school's own students or facilities.
- Default colours match the crest: charcoal brown `#3b3230` and warm
  orange/gold `#f0a13c`, defined at the top of `static/css/app.css`.

## Viva-friendly explanations

**Authentication.** Django's built-in user system stores passwords as
secure hashes, never as plain text. Login creates a session; every
portal page requires a logged-in user.

**Permissions.** Each user has a `Profile` with one role: Super
Administrator, School Administrator, Teacher, Student or Parent.
Views check the role on the server (see `core/permissions.py`), and
object-level checks make sure students see only themselves, parents
only their linked children, and teachers only their assigned classes.
Hiding a menu link is never the only protection.

**Database relationships.** Foreign keys link the records: a student
belongs to a class and a guardian; a payment belongs to a student and
a fee structure; a result belongs to a student, subject and
examination. Unique constraints prevent duplicates such as two fee
structures for the same class and term.

**Forms and validation.** Django forms validate every submission
(required fields, email format, mark ranges, fee amounts) before
anything is saved, and CSRF tokens protect every form.

**Money.** Amounts are `Decimal` values, never floats. The helpers in
`core/money.py` round to two decimal places and format values such as
`GH₵ 6,700.79`, so totals never show long decimal tails.

**Testing.** `python manage.py test` runs the automated tests in
the `core/test_*.py` files: logins, role permissions,
record isolation, fee calculations, money formatting, class stages,
the public pages and internal links.


## Learning the system

New to the code? Start with
[learning-and-viva-guide.md](learning-and-viva-guide.md): simple-English
explanations, three traced flows with real file names, likely lecturer
questions and a 7-day practice plan. For putting the system online,
see [deployment.md](deployment.md).
