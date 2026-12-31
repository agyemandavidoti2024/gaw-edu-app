# G.A.W EDU APP — Database Design

PostgreSQL is the intended database, accessed through the Django ORM with
migrations in each app. SQLite is a local-development fallback only.

Key entities and relationships:

| Model | App | Notes |
|---|---|---|
| User / Profile | auth / accounts | One-to-one; role in SUPER_ADMIN, SCHOOL_ADMIN, TEACHER, STUDENT, PARENT |
| SchoolProfile | core | Singleton: name (default G.A.W EDU APP), motto, public texts, contact details, logo, colours |
| PublicEnquiry | core | Admissions applications (student name, class applying for, guardian contacts) and contact enquiries; status NEW/HANDLED/ENROLLED, handled_by/at, enrolled_student link preventing double enrolment |
| AcademicYear / Term | core | Terms belong to a year; unique term name per year |
| ParentGuardian | accounts | Optional login user; students link to a guardian |
| Student | students | Unique generated admission number, class, guardian, optional login |
| Teacher | teachers | Generated staff ID, optional login |
| SchoolClass / Subject | academics | Classes have stream, level, capacity, class teacher |
| ClassSubject | academics | Teacher assignment; unique class+subject |
| Enrollment | academics | Student + academic year + class |
| AttendanceRecord | attendance | Unique student+date; present/absent/late |
| Examination / Result / GradeRule | examinations | Unique result per student+exam+subject; configurable grade bands |
| FeeStructure / Payment | finance | Unique fee per class+term; payments carry receipt numbers |
| TimetableEntry | timetable | Conflict checks for teacher, class and room |
| Announcement / Notification | communications | Audience, category, published and public flags, event date |
| AuditLog | core | Key administrative actions |

Constraints (unique admission numbers, duplicate attendance prevention,
marks validation, fee and timetable rules) are enforced in models, forms and
views, and covered by the automated test suite.
