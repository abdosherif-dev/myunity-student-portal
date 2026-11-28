# MyUnity Student Portal

A small university portal built with Flask and SQLite. Students, teaching assistants (TAs) and a student affairs office each get their own view of courses, announcements, materials, assignments, grades and attendance.

This is a personal learning project. It is not connected to any real university system.

## Features

- Register and log in with one of three roles: student, TA, or student affairs
- Home page with course sections and a dashboard
- Course pages for lectures and sections, per TA
- Announcements: TAs post them, students read them, with a notifications page
- Materials: TAs upload files, students download them
- Assignments: TAs create them, students submit files
- Grades: TAs enter grades per course, students view theirs
- Attendance: TAs take attendance, students check their record
- QR check-in: a TA starts a timed QR session and students check in with it
- Weekly schedule and search
- Student affairs page to set each student's level and enrolled courses

Three sample courses and a sample schedule are created automatically on the first run.

## Tech

- Python 3
- Flask
- SQLite (created automatically as `myunity.db`)
- HTML templates (Jinja2) and plain CSS

## How to run

```bash
git clone https://github.com/abdosherif-dev/myunity-student-portal.git
cd myunity-student-portal
python -m venv venv
venv\Scripts\activate        # on Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 and register an account.

## Project layout

- `app.py`: routes, database setup and logic
- `templates/`: HTML pages
- `static/`: CSS and images
- `uploads/`: files uploaded by TAs and students

## Before using it for real

`app.secret_key` in `app.py` is a placeholder. Change it before deploying anywhere public.
