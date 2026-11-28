import os
import sqlite3
import time
from flask import send_from_directory, Flask, render_template, request, redirect, url_for, session, flash, g
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "change-this-secret-key"
DB = "myunity.db"
UPLOADS = "uploads"
os.makedirs(UPLOADS, exist_ok=True)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB)
    db.execute(
        """CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'student'
        )"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            name TEXT NOT NULL,
            doctor TEXT NOT NULL
        )"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            ta_name TEXT NOT NULL,
            tag TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            created TEXT NOT NULL DEFAULT (date('now'))
        )"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS materials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            ta_name TEXT NOT NULL,
            title TEXT NOT NULL,
            filename TEXT NOT NULL,
            created TEXT NOT NULL DEFAULT (date('now'))
        )"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            ta_name TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            due TEXT NOT NULL,
            created TEXT NOT NULL DEFAULT (date('now'))
        )"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            assignment_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            filename TEXT NOT NULL,
            created TEXT NOT NULL DEFAULT (datetime('now'))
        )"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS grades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            item TEXT NOT NULL,
            score REAL NOT NULL,
            max_score REAL NOT NULL,
            created TEXT NOT NULL DEFAULT (date('now'))
        )"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            day TEXT NOT NULL,
            present INTEGER NOT NULL,
            UNIQUE(course_id, user_id, day)
        )"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS enrollments (
            user_id INTEGER NOT NULL,
            course_id INTEGER NOT NULL,
            UNIQUE(user_id, course_id)
        )"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS schedule (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            day TEXT NOT NULL,
            start TEXT NOT NULL,
            end TEXT NOT NULL,
            place TEXT NOT NULL
        )"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS qr_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            token TEXT NOT NULL UNIQUE,
            code TEXT NOT NULL,
            created INTEGER NOT NULL
        )"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS qr_checkins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            day TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            UNIQUE(course_id, user_id, day)
        )"""
    )
    try:
        db.execute("ALTER TABLE users ADD COLUMN level TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE qr_sessions ADD COLUMN minutes INTEGER NOT NULL DEFAULT 5")
    except sqlite3.OperationalError:
        pass
    if db.execute("SELECT COUNT(*) FROM courses").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO courses (code, name, doctor) VALUES (?, ?, ?)",
            [
                ("CS 301", "Operating Systems", "Dr. Mona Hassan"),
                ("CS 305", "Databases", "Dr. Khaled Samir"),
                ("CS 312", "Artificial Intelligence", "Dr. Heba Fathy"),
            ],
        )
        db.executemany(
            "INSERT INTO announcements (course_id, kind, ta_name, tag, title, body, created) VALUES (?,?,?,?,?,?,?)",
            [
                (1, "section", "Mohamed", "Quiz", "Quiz 2 on Thursday", "Chapters 3 and 4. Bring your ID card.", "2026-11-25"),
                (1, "section", "Mohamed", "Cancelled", "Section cancelled this Sunday", "TA Mohamed is away. A make-up will be announced.", "2026-11-24"),
                (1, "section", "Nada", "Discussion", "Discussion: scheduling algorithms", "Post your questions before the next section.", "2026-11-20"),
                (1, "lecture", "Dr. Mona Hassan", "Notice", "Lecture 8 slides are up", "Check Materials for the slides.", "2026-11-22"),
                (3, "lecture", "Dr. Heba Fathy", "Quiz", "Quiz on informed search", "Greedy and A*. Bring a pen.", "2026-11-26"),
            ],
        )
    if db.execute("SELECT COUNT(*) FROM schedule").fetchone()[0] == 0:
        ids = [r[0] for r in db.execute("SELECT id FROM courses ORDER BY id LIMIT 3").fetchall()]
        plan = [
            ("lecture", "Sunday", "10:00", "11:30", "Hall A"),
            ("section", "Tuesday", "12:00", "13:30", "Lab 2"),
        ]
        days = [("Sunday", "Tuesday"), ("Monday", "Wednesday"), ("Tuesday", "Thursday")]
        for i, cid in enumerate(ids):
            db.execute("INSERT INTO schedule (course_id, kind, day, start, end, place) VALUES (?,?,?,?,?,?)",
                       (cid, "lecture", days[i][0], "10:00", "11:30", "Hall A"))
            db.execute("INSERT INTO schedule (course_id, kind, day, start, end, place) VALUES (?,?,?,?,?,?)",
                       (cid, "section", days[i][1], "12:00", "13:30", "Lab " + str(i + 1)))
    db.commit()
    db.close()


@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("home"))
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        role = request.form.get("role", "student")
        if not name or not email or len(password) < 6:
            flash("Fill all fields (password at least 6 characters).")
            return render_template("register.html")
        db = get_db()
        try:
            db.execute(
                "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                (name, email, generate_password_hash(password), role),
            )
            db.commit()
        except sqlite3.IntegrityError:
            flash("This email is already registered.")
            return render_template("register.html")
        flash("Account created. You can log in now.")
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        user = get_db().execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            return redirect(url_for("home"))
        flash("Wrong email or password.")
    return render_template("login.html")


@app.route("/home")
def home():
    if "user_id" not in session:
        return redirect(url_for("login"))
    db = get_db()
    uid = session["user_id"]
    news = db.execute(
        """SELECT a.*, c.name AS course FROM announcements a JOIN courses c ON c.id = a.course_id
           ORDER BY a.created DESC, a.id DESC LIMIT 4"""
    ).fetchall()
    tasks = db.execute(
        """SELECT a.*, c.name AS course FROM assignments a JOIN courses c ON c.id = a.course_id
           WHERE a.due >= date('now') ORDER BY a.due ASC LIMIT 4"""
    ).fetchall()
    n_courses = db.execute("SELECT COUNT(*) FROM courses").fetchone()[0]
    n_tasks = db.execute("SELECT COUNT(*) FROM assignments WHERE due >= date('now')").fetchone()[0]
    n_news = db.execute("SELECT COUNT(*) FROM announcements").fetchone()[0]
    g = db.execute("SELECT g.score, g.max_score, g.item, c.name AS course FROM grades g JOIN courses c ON c.id = g.course_id WHERE g.user_id = ? ORDER BY g.id DESC LIMIT 1", (uid,)).fetchone()
    last_grade = "%g / %g" % (g["score"], g["max_score"]) if g else "-"
    grade_of = (g["item"] + " - " + g["course"]) if g else "No grades yet"
    mine = []
    for c in db.execute("SELECT * FROM courses ORDER BY code").fetchall():
        gg = db.execute("SELECT score, max_score, item FROM grades WHERE user_id = ? AND course_id = ? ORDER BY id DESC LIMIT 1", (uid, c["id"])).fetchone()
        aa = db.execute("SELECT COUNT(*) AS t, COALESCE(SUM(present),0) AS p FROM attendance WHERE user_id = ? AND course_id = ?", (uid, c["id"])).fetchone()
        mine.append({
            "id": c["id"], "name": c["name"], "code": c["code"], "doctor": c["doctor"],
            "grade": ("%g / %g (%s)" % (gg["score"], gg["max_score"], gg["item"])) if gg else "No grades yet",
            "att": ("%d%% (%d / %d)" % (round(100 * aa["p"] / aa["t"]), aa["p"], aa["t"])) if aa["t"] else "No records yet",
        })
    a = db.execute("SELECT COUNT(*) AS t, COALESCE(SUM(present),0) AS p FROM attendance WHERE user_id = ?", (uid,)).fetchone()
    att = "%d%%" % round(100 * a["p"] / a["t"]) if a["t"] else "-"
    stats = {"courses": n_courses, "tasks": n_tasks, "news": n_news, "grade": last_grade, "grade_of": grade_of, "att": att}
    return render_template("home.html", news=news, tasks=tasks, stats=stats, mine=mine)


SECTIONS = {
}


@app.route("/section/<name>")
def section(name):
    if "user_id" not in session:
        return redirect(url_for("login"))
    if name not in SECTIONS:
        return redirect(url_for("home"))
    return render_template("section.html", title=SECTIONS[name])


TA_NAMES = ["Mohamed", "Nada", "Sara", "Omar"]


def need_login():
    return "user_id" not in session


@app.route("/announcements")
def announcements():
    if need_login():
        return redirect(url_for("login"))
    rows = get_db().execute(
        """SELECT c.*, (SELECT COUNT(*) FROM announcements a WHERE a.course_id = c.id) AS n
           FROM courses c ORDER BY c.code"""
    ).fetchall()
    return render_template("ann_courses.html", courses=rows)


@app.route("/announcements/<int:cid>")
def ann_options(cid):
    if need_login():
        return redirect(url_for("login"))
    course = get_db().execute("SELECT * FROM courses WHERE id = ?", (cid,)).fetchone()
    if course is None:
        return redirect(url_for("announcements"))
    return render_template("ann_options.html", course=course)


@app.route("/announcements/<int:cid>/section")
def ann_sections(cid):
    if need_login():
        return redirect(url_for("login"))
    course = get_db().execute("SELECT * FROM courses WHERE id = ?", (cid,)).fetchone()
    if course is None:
        return redirect(url_for("announcements"))
    return render_template("ann_tas.html", course=course, tas=TA_NAMES)


@app.route("/announcements/<int:cid>/section/<ta>")
def ann_section_list(cid, ta):
    return show_list(cid, "section", ta)


@app.route("/announcements/<int:cid>/lecture")
def ann_lecture_list(cid):
    return show_list(cid, "lecture", None)


def show_list(cid, kind, ta):
    if need_login():
        return redirect(url_for("login"))
    db = get_db()
    course = db.execute("SELECT * FROM courses WHERE id = ?", (cid,)).fetchone()
    if course is None:
        return redirect(url_for("announcements"))
    if kind == "section":
        items = db.execute(
            "SELECT * FROM announcements WHERE course_id=? AND kind='section' AND ta_name=? ORDER BY created DESC, id DESC",
            (cid, ta),
        ).fetchall()
        title = "Eng. " + ta
    else:
        items = db.execute(
            "SELECT * FROM announcements WHERE course_id=? AND kind='lecture' ORDER BY created DESC, id DESC",
            (cid,),
        ).fetchall()
        title = "Lecture announcements"
    return render_template("ann_list.html", course=course, kind=kind, ta=ta, items=items, title=title)


@app.route("/announcements/<int:cid>/new", methods=["GET", "POST"])
def ann_new(cid):
    if need_login():
        return redirect(url_for("login"))
    if session.get("role") != "ta":
        flash("Only TAs can post announcements.")
        return redirect(url_for("ann_options", cid=cid))
    db = get_db()
    course = db.execute("SELECT * FROM courses WHERE id = ?", (cid,)).fetchone()
    if course is None:
        return redirect(url_for("announcements"))
    if request.method == "POST":
        title = request.form["title"].strip()
        body = request.form["body"].strip()
        tag = request.form["tag"]
        if not title or not body:
            flash("Fill the title and the text.")
            return render_template("ann_new.html", course=course)
        first = session["name"].split()[0]
        db.execute(
            "INSERT INTO announcements (course_id, kind, ta_name, tag, title, body) VALUES (?,?,?,?,?,?)",
            (cid, "section", first, tag, title, body),
        )
        db.commit()
        return redirect(url_for("ann_section_list", cid=cid, ta=first))
    return render_template("ann_new.html", course=course)


def get_course(cid):
    return get_db().execute("SELECT * FROM courses WHERE id = ?", (cid,)).fetchone()


@app.route("/materials")
def materials():
    if need_login():
        return redirect(url_for("login"))
    rows = get_db().execute(
        """SELECT c.*, (SELECT COUNT(*) FROM materials m WHERE m.course_id = c.id) AS n
           FROM courses c ORDER BY c.code"""
    ).fetchall()
    return render_template("mat_courses.html", courses=rows)


@app.route("/materials/<int:cid>")
def mat_options(cid):
    if need_login():
        return redirect(url_for("login"))
    course = get_course(cid)
    if course is None:
        return redirect(url_for("materials"))
    return render_template("mat_options.html", course=course)


@app.route("/materials/<int:cid>/section")
def mat_sections(cid):
    if need_login():
        return redirect(url_for("login"))
    course = get_course(cid)
    if course is None:
        return redirect(url_for("materials"))
    return render_template("mat_tas.html", course=course, tas=TA_NAMES)


@app.route("/materials/<int:cid>/section/<ta>")
def mat_section_list(cid, ta):
    return show_materials(cid, "section", ta)


@app.route("/materials/<int:cid>/lecture")
def mat_lecture_list(cid):
    return show_materials(cid, "lecture", None)


def show_materials(cid, kind, ta):
    if need_login():
        return redirect(url_for("login"))
    course = get_course(cid)
    if course is None:
        return redirect(url_for("materials"))
    db = get_db()
    if kind == "section":
        items = db.execute(
            "SELECT * FROM materials WHERE course_id=? AND kind='section' AND ta_name=? ORDER BY id DESC",
            (cid, ta),
        ).fetchall()
        title = "Eng. " + ta + " - Materials"
    else:
        items = db.execute(
            "SELECT * FROM materials WHERE course_id=? AND kind='lecture' ORDER BY id DESC",
            (cid,),
        ).fetchall()
        title = "Lecture materials"
    return render_template("mat_list.html", course=course, kind=kind, ta=ta, items=items, title=title)


@app.route("/materials/<int:cid>/upload", methods=["GET", "POST"])
def mat_upload(cid):
    if need_login():
        return redirect(url_for("login"))
    if session.get("role") != "ta":
        flash("Only TAs can upload materials.")
        return redirect(url_for("mat_options", cid=cid))
    course = get_course(cid)
    if course is None:
        return redirect(url_for("materials"))
    if request.method == "POST":
        title = request.form["title"].strip()
        kind = request.form.get("kind", "section")
        f = request.files.get("file")
        if not title or f is None or f.filename == "":
            flash("Add a title and choose a file.")
            return render_template("mat_upload.html", course=course)
        saved = str(int(time.time())) + "_" + secure_filename(f.filename)
        f.save(os.path.join(UPLOADS, saved))
        first = session["name"].split()[0]
        get_db().execute(
            "INSERT INTO materials (course_id, kind, ta_name, title, filename) VALUES (?,?,?,?,?)",
            (cid, kind, first, title, saved),
        )
        get_db().commit()
        if kind == "lecture":
            return redirect(url_for("mat_lecture_list", cid=cid))
        return redirect(url_for("mat_section_list", cid=cid, ta=first))
    return render_template("mat_upload.html", course=course)


@app.route("/files/<path:name>")
def download(name):
    if need_login():
        return redirect(url_for("login"))
    return send_from_directory(UPLOADS, name, as_attachment=True)


@app.route("/assignments")
def assignments():
    if need_login():
        return redirect(url_for("login"))
    rows = get_db().execute(
        """SELECT c.*, (SELECT COUNT(*) FROM assignments a WHERE a.course_id = c.id) AS n
           FROM courses c ORDER BY c.code"""
    ).fetchall()
    return render_template("asg_courses.html", courses=rows)


@app.route("/assignments/<int:cid>")
def asg_options(cid):
    if need_login():
        return redirect(url_for("login"))
    course = get_course(cid)
    if course is None:
        return redirect(url_for("assignments"))
    return render_template("asg_options.html", course=course)


@app.route("/assignments/<int:cid>/section")
def asg_sections(cid):
    if need_login():
        return redirect(url_for("login"))
    course = get_course(cid)
    if course is None:
        return redirect(url_for("assignments"))
    return render_template("asg_tas.html", course=course, tas=TA_NAMES)


@app.route("/assignments/<int:cid>/section/<ta>")
def asg_section_list(cid, ta):
    return show_assignments(cid, "section", ta)


@app.route("/assignments/<int:cid>/lecture")
def asg_lecture_list(cid):
    return show_assignments(cid, "lecture", None)


def show_assignments(cid, kind, ta):
    if need_login():
        return redirect(url_for("login"))
    course = get_course(cid)
    if course is None:
        return redirect(url_for("assignments"))
    db = get_db()
    if kind == "section":
        items = db.execute(
            "SELECT * FROM assignments WHERE course_id=? AND kind='section' AND ta_name=? ORDER BY id DESC",
            (cid, ta),
        ).fetchall()
        title = "Eng. " + ta + " - Assignments"
    else:
        items = db.execute(
            "SELECT * FROM assignments WHERE course_id=? AND kind='lecture' ORDER BY id DESC",
            (cid,),
        ).fetchall()
        title = "Lecture assignments"
    return render_template("asg_list.html", course=course, items=items, title=title)


@app.route("/assignments/<int:cid>/new", methods=["GET", "POST"])
def asg_new(cid):
    if need_login():
        return redirect(url_for("login"))
    if session.get("role") != "ta":
        flash("Only TAs can create assignments.")
        return redirect(url_for("asg_options", cid=cid))
    course = get_course(cid)
    if course is None:
        return redirect(url_for("assignments"))
    if request.method == "POST":
        title = request.form["title"].strip()
        desc = request.form["description"].strip()
        due = request.form["due"]
        kind = request.form.get("kind", "section")
        if not title or not desc or not due:
            flash("Fill all fields.")
            return render_template("asg_new.html", course=course)
        first = session["name"].split()[0]
        get_db().execute(
            "INSERT INTO assignments (course_id, kind, ta_name, title, description, due) VALUES (?,?,?,?,?,?)",
            (cid, kind, first, title, desc, due),
        )
        get_db().commit()
        if kind == "lecture":
            return redirect(url_for("asg_lecture_list", cid=cid))
        return redirect(url_for("asg_section_list", cid=cid, ta=first))
    return render_template("asg_new.html", course=course)


@app.route("/assignment/<int:aid>", methods=["GET", "POST"])
def asg_detail(aid):
    if need_login():
        return redirect(url_for("login"))
    db = get_db()
    a = db.execute("SELECT * FROM assignments WHERE id = ?", (aid,)).fetchone()
    if a is None:
        return redirect(url_for("assignments"))
    if request.method == "POST":
        f = request.files.get("file")
        if f is None or f.filename == "":
            flash("Choose a file to submit.")
        else:
            saved = str(int(time.time())) + "_" + secure_filename(f.filename)
            f.save(os.path.join(UPLOADS, saved))
            db.execute(
                "INSERT INTO submissions (assignment_id, user_id, filename) VALUES (?,?,?)",
                (aid, session["user_id"], saved),
            )
            db.commit()
            flash("Submitted.")
        return redirect(url_for("asg_detail", aid=aid))
    course = get_course(a["course_id"])
    if session.get("role") == "ta":
        subs = db.execute(
            """SELECT s.*, u.name FROM submissions s JOIN users u ON u.id = s.user_id
               WHERE s.assignment_id = ? ORDER BY s.id DESC""",
            (aid,),
        ).fetchall()
    else:
        subs = db.execute(
            """SELECT s.*, u.name FROM submissions s JOIN users u ON u.id = s.user_id
               WHERE s.assignment_id = ? AND s.user_id = ? ORDER BY s.id DESC""",
            (aid, session["user_id"]),
        ).fetchall()
    return render_template("asg_detail.html", a=a, course=course, subs=subs)


@app.route("/grades")
def grades():
    if need_login():
        return redirect(url_for("login"))
    rows = get_db().execute("SELECT * FROM courses ORDER BY code").fetchall()
    return render_template("grd_courses.html", courses=rows)


@app.route("/grades/<int:cid>", methods=["GET", "POST"])
def grd_course(cid):
    if need_login():
        return redirect(url_for("login"))
    course = get_course(cid)
    if course is None:
        return redirect(url_for("grades"))
    db = get_db()
    if request.method == "POST":
        if session.get("role") != "ta":
            flash("Only TAs can enter grades.")
            return redirect(url_for("grd_course", cid=cid))
        email = request.form["email"].strip().lower()
        item = request.form["item"].strip()
        try:
            score = float(request.form["score"])
            max_score = float(request.form["max_score"])
        except ValueError:
            flash("Score and max must be numbers.")
            return redirect(url_for("grd_course", cid=cid))
        student = db.execute(
            "SELECT * FROM users WHERE email = ? AND role = 'student'", (email,)
        ).fetchone()
        if student is None or not item:
            flash("No student with this email, or the item name is empty.")
            return redirect(url_for("grd_course", cid=cid))
        db.execute(
            "INSERT INTO grades (course_id, user_id, item, score, max_score) VALUES (?,?,?,?,?)",
            (cid, student["id"], item, score, max_score),
        )
        db.commit()
        flash("Grade saved.")
        return redirect(url_for("grd_course", cid=cid))
    if session.get("role") == "ta":
        rows = db.execute(
            """SELECT g.*, u.name, u.email FROM grades g JOIN users u ON u.id = g.user_id
               WHERE g.course_id = ? ORDER BY g.id DESC""",
            (cid,),
        ).fetchall()
    else:
        rows = db.execute(
            "SELECT g.*, '' AS name FROM grades g WHERE g.course_id = ? AND g.user_id = ? ORDER BY g.id DESC",
            (cid, session["user_id"]),
        ).fetchall()
    return render_template("grd_course.html", course=course, rows=rows)


@app.route("/attendance")
def attendance():
    if need_login():
        return redirect(url_for("login"))
    rows = get_db().execute("SELECT * FROM courses ORDER BY code").fetchall()
    return render_template("att_courses.html", courses=rows)


@app.route("/attendance/<int:cid>", methods=["GET", "POST"])
def att_course(cid):
    if need_login():
        return redirect(url_for("login"))
    course = get_course(cid)
    if course is None:
        return redirect(url_for("attendance"))
    db = get_db()
    is_ta = session.get("role") == "ta"
    if is_ta:
        students = db.execute(
            "SELECT id, name, email FROM users WHERE role = 'student' ORDER BY name"
        ).fetchall()
        if request.method == "POST":
            day = request.form["day"]
            if not day:
                flash("Choose the date.")
                return redirect(url_for("att_course", cid=cid))
            present_ids = set(request.form.getlist("present"))
            for st in students:
                db.execute(
                    "INSERT OR REPLACE INTO attendance (course_id, user_id, day, present) VALUES (?,?,?,?)",
                    (cid, st["id"], day, 1 if str(st["id"]) in present_ids else 0),
                )
            db.commit()
            flash("Attendance saved for " + day + ".")
            return redirect(url_for("att_course", cid=cid))
        pending = db.execute(
            """SELECT q.*, u.name, u.email FROM qr_checkins q JOIN users u ON u.id = q.user_id
               WHERE q.course_id = ? AND q.status = 'pending' ORDER BY q.id""", (cid,)).fetchall()
        return render_template("att_course.html", course=course, students=students, rows=[], total=0, present=0, pending=pending)
    rows = db.execute(
        "SELECT * FROM attendance WHERE course_id = ? AND user_id = ? ORDER BY day DESC",
        (cid, session["user_id"]),
    ).fetchall()
    present = sum(1 for r in rows if r["present"])
    waiting = 0 and db.execute("SELECT COUNT(*) FROM qr_checkins WHERE course_id = ? AND user_id = ? AND status = 'pending'", (cid, session["user_id"])).fetchone()[0]
    return render_template("att_course.html", course=course, students=None, rows=rows, total=len(rows), present=present, pending=[], waiting=waiting)


def visible_courses(db):
    if session.get("role") == "student":
        rows = db.execute(
            "SELECT c.* FROM courses c JOIN enrollments e ON e.course_id = c.id WHERE e.user_id = ? ORDER BY c.code",
            (session["user_id"],),
        ).fetchall()
        if rows:
            return rows, False
        return db.execute("SELECT * FROM courses ORDER BY code").fetchall(), True
    return db.execute("SELECT * FROM courses ORDER BY code").fetchall(), False


@app.route("/courses")
def my_courses():
    if need_login():
        return redirect(url_for("login"))
    rows, fallback = visible_courses(get_db())
    return render_template("my_courses.html", courses=rows, fallback=fallback)


@app.route("/course/<int:cid>")
def course_hub(cid):
    if need_login():
        return redirect(url_for("login"))
    course = get_course(cid)
    if course is None:
        return redirect(url_for("my_courses"))
    return render_template("course_hub.html", course=course)


@app.route("/course/<int:cid>/section")
def course_tas(cid):
    if need_login():
        return redirect(url_for("login"))
    course = get_course(cid)
    if course is None:
        return redirect(url_for("my_courses"))
    return render_template("course_tas.html", course=course, tas=TA_NAMES)


@app.route("/course/<int:cid>/lecture")
def course_lecture(cid):
    if need_login():
        return redirect(url_for("login"))
    course = get_course(cid)
    if course is None:
        return redirect(url_for("my_courses"))
    return redirect(url_for("mat_lecture_list", cid=cid))


@app.route("/course/<int:cid>/section/<ta>")
def course_section(cid, ta):
    if need_login():
        return redirect(url_for("login"))
    course = get_course(cid)
    if course is None or ta not in TA_NAMES:
        return redirect(url_for("my_courses"))
    return render_template("course_tabs.html", course=course, kind="section", ta=ta)


@app.route("/notifications")
def notifications():
    if need_login():
        return redirect(url_for("login"))
    items = get_db().execute(
        """SELECT a.*, c.name AS course FROM announcements a JOIN courses c ON c.id = a.course_id
           ORDER BY a.created DESC, a.id DESC"""
    ).fetchall()
    return render_template("notifications.html", items=items)


@app.route("/manage", methods=["GET", "POST"])
def manage_courses():
    if need_login():
        return redirect(url_for("login"))
    if session.get("role") != "ta":
        flash("Only TAs can manage courses.")
        return redirect(url_for("my_courses"))
    db = get_db()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            code = request.form["code"].strip()
            name = request.form["name"].strip()
            doctor = request.form["doctor"].strip()
            if not code or not name or not doctor:
                flash("Fill the code, the name and the doctor.")
            else:
                db.execute("INSERT INTO courses (code, name, doctor) VALUES (?,?,?)", (code, name, doctor))
                db.commit()
                flash("Course added.")
        elif action == "delete":
            cid = int(request.form["cid"])
            for t in ["announcements", "materials", "grades", "attendance"]:
                db.execute("DELETE FROM %s WHERE course_id = ?" % t, (cid,))
            db.execute("DELETE FROM submissions WHERE assignment_id IN (SELECT id FROM assignments WHERE course_id = ?)", (cid,))
            db.execute("DELETE FROM assignments WHERE course_id = ?", (cid,))
            db.execute("DELETE FROM courses WHERE id = ?", (cid,))
            db.commit()
            flash("Course deleted.")
        return redirect(url_for("manage_courses"))
    rows = db.execute("SELECT * FROM courses ORDER BY code").fetchall()
    return render_template("manage.html", courses=rows)


DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


@app.route("/schedule", methods=["GET", "POST"])
def schedule():
    if need_login():
        return redirect(url_for("login"))
    db = get_db()
    if request.method == "POST":
        if session.get("role") != "ta":
            flash("Only TAs can edit the schedule.")
            return redirect(url_for("schedule"))
        if request.form.get("action") == "delete":
            db.execute("DELETE FROM schedule WHERE id = ?", (int(request.form["sid"]),))
        else:
            db.execute(
                "INSERT INTO schedule (course_id, kind, day, start, end, place) VALUES (?,?,?,?,?,?)",
                (int(request.form["cid"]), request.form["kind"], request.form["day"],
                 request.form["start"], request.form["end"], request.form["place"].strip() or "-"),
            )
        db.commit()
        return redirect(url_for("schedule"))
    courses, _ = visible_courses(db)
    ids = [c["id"] for c in courses]
    rows = db.execute(
        "SELECT s.*, c.name AS course FROM schedule s JOIN courses c ON c.id = s.course_id"
    ).fetchall()
    rows = [r for r in rows if r["course_id"] in ids]
    by_day = {d: sorted([r for r in rows if r["day"] == d], key=lambda r: r["start"]) for d in DAYS}
    return render_template("schedule.html", by_day=by_day, days=DAYS, courses=db.execute("SELECT * FROM courses ORDER BY code").fetchall())


@app.route("/profile")
def profile():
    if need_login():
        return redirect(url_for("login"))
    db = get_db()
    me = db.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    courses, fallback = visible_courses(db)
    a = db.execute("SELECT COUNT(*) AS t, COALESCE(SUM(present),0) AS p FROM attendance WHERE user_id = ?", (me["id"],)).fetchone()
    att = "%d%%" % round(100 * a["p"] / a["t"]) if a["t"] else "-"
    return render_template("profile.html", me=me, courses=courses, fallback=fallback, att=att)


@app.route("/search")
def search():
    if need_login():
        return redirect(url_for("login"))
    q = request.args.get("q", "").strip()
    res = {"courses": [], "news": [], "mats": [], "tasks": []}
    if q:
        like = "%" + q + "%"
        db = get_db()
        res["courses"] = db.execute("SELECT * FROM courses WHERE name LIKE ? OR code LIKE ? OR doctor LIKE ?", (like, like, like)).fetchall()
        res["news"] = db.execute("SELECT a.*, c.name AS course FROM announcements a JOIN courses c ON c.id = a.course_id WHERE a.title LIKE ? OR a.body LIKE ?", (like, like)).fetchall()
        res["mats"] = db.execute("SELECT m.*, c.name AS course FROM materials m JOIN courses c ON c.id = m.course_id WHERE m.title LIKE ?", (like,)).fetchall()
        res["tasks"] = db.execute("SELECT a.*, c.name AS course FROM assignments a JOIN courses c ON c.id = a.course_id WHERE a.title LIKE ? OR a.description LIKE ?", (like, like)).fetchall()
    return render_template("search.html", q=q, res=res)


@app.route("/dashboard")
def dashboard():
    if need_login():
        return redirect(url_for("login"))
    if session.get("role") != "ta":
        flash("Only TAs can open the dashboard.")
        return redirect(url_for("home"))
    db = get_db()
    rows = []
    for c in db.execute("SELECT * FROM courses ORDER BY code").fetchall():
        cid = c["id"]
        att = db.execute("SELECT COUNT(*) AS t, COALESCE(SUM(present),0) AS p FROM attendance WHERE course_id = ?", (cid,)).fetchone()
        n_asg = db.execute("SELECT COUNT(*) FROM assignments WHERE course_id = ?", (cid,)).fetchone()[0]
        n_sub = db.execute("SELECT COUNT(*) FROM submissions WHERE assignment_id IN (SELECT id FROM assignments WHERE course_id = ?)", (cid,)).fetchone()[0]
        n_mat = db.execute("SELECT COUNT(*) FROM materials WHERE course_id = ?", (cid,)).fetchone()[0]
        n_std = db.execute("SELECT COUNT(*) FROM enrollments WHERE course_id = ?", (cid,)).fetchone()[0]
        avg = db.execute("SELECT AVG(100.0 * score / max_score) FROM grades WHERE course_id = ? AND max_score > 0", (cid,)).fetchone()[0]
        rows.append({
            "id": cid, "name": c["name"], "code": c["code"], "students": n_std, "mats": n_mat,
            "asg": n_asg, "subs": n_sub,
            "att": ("%d%%" % round(100 * att["p"] / att["t"])) if att["t"] else "-",
            "avg": ("%d%%" % round(avg)) if avg is not None else "-",
        })
    return render_template("dashboard.html", rows=rows)


@app.route("/affairs", methods=["GET", "POST"])
def affairs():
    if need_login():
        return redirect(url_for("login"))
    if session.get("role") != "affairs":
        flash("Only Student Affairs can open this page.")
        return redirect(url_for("home"))
    db = get_db()
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        st = db.execute("SELECT * FROM users WHERE email = ? AND role = 'student'", (email,)).fetchone()
        if st is None:
            flash("No student with this email.")
            return redirect(url_for("affairs"))
        ids = [int(x) for x in request.form.getlist("course")]
        db.execute("DELETE FROM enrollments WHERE user_id = ?", (st["id"],))
        for cid in ids:
            db.execute("INSERT OR IGNORE INTO enrollments (user_id, course_id) VALUES (?,?)", (st["id"], cid))
        db.execute("UPDATE users SET level = ? WHERE id = ?", (request.form.get("level", ""), st["id"]))
        db.commit()
        flash("Saved courses for " + st["name"] + ".")
        return redirect(url_for("affairs"))
    courses = db.execute("SELECT * FROM courses ORDER BY code").fetchall()
    students = db.execute("SELECT * FROM users WHERE role = 'student' ORDER BY name").fetchall()
    data = []
    for s in students:
        names = [r[0] for r in db.execute("SELECT c.name FROM enrollments e JOIN courses c ON c.id = e.course_id WHERE e.user_id = ?", (s["id"],)).fetchall()]
        data.append({"name": s["name"], "email": s["email"], "level": s["level"] or "-", "courses": ", ".join(names) or "none yet"})
    return render_template("affairs.html", courses=courses, students=data)


@app.route("/qr/start/<int:cid>", methods=["POST"])
def qr_start(cid):
    if need_login():
        return redirect(url_for("login"))
    if session.get("role") != "ta":
        return redirect(url_for("att_course", cid=cid))
    import secrets
    token = secrets.token_urlsafe(8)
    code = "%06d" % secrets.randbelow(1000000)
    db = get_db()
    try:
        minutes = max(1, min(240, int(request.form.get("minutes", "5"))))
    except ValueError:
        minutes = 5
    db.execute("INSERT INTO qr_sessions (course_id, token, code, created, minutes) VALUES (?,?,?,?,?)", (cid, token, code, int(time.time()), minutes))
    db.commit()
    return redirect(url_for("qr_show", token=token))


@app.route("/qr/<token>")
def qr_show(token):
    if need_login():
        return redirect(url_for("login"))
    if session.get("role") != "ta":
        return redirect(url_for("home"))
    s = get_db().execute("SELECT * FROM qr_sessions WHERE token = ?", (token,)).fetchone()
    if s is None:
        return redirect(url_for("my_courses"))
    course = get_course(s["course_id"])
    link = request.host_url.rstrip("/") + url_for("checkin_link", token=token)
    left = max(0, s["minutes"] * 60 - (int(time.time()) - s["created"]))
    return render_template("qr_show.html", course=course, s=s, link=link, left=left)


def mark_present(db, s):
    day = time.strftime("%Y-%m-%d")
    db.execute("INSERT OR IGNORE INTO qr_checkins (course_id, user_id, day, status) VALUES (?,?,?,'pending')",
               (s["course_id"], session["user_id"], day))
    db.execute("INSERT OR IGNORE INTO attendance (course_id, user_id, day, present) VALUES (?,?,?,1)",
               (s["course_id"], session["user_id"], day))
    db.commit()


@app.route("/qr/approve/<int:cid>", methods=["POST"])
def qr_approve(cid):
    if need_login():
        return redirect(url_for("login"))
    if session.get("role") != "ta":
        return redirect(url_for("att_course", cid=cid))
    db = get_db()
    ids = [int(x) for x in request.form.getlist("chk")]
    approve = request.form.get("action") == "approve"
    for i in ids:
        row = db.execute("SELECT * FROM qr_checkins WHERE id = ? AND course_id = ?", (i, cid)).fetchone()
        if row is None:
            continue
        if approve:
            db.execute("UPDATE qr_checkins SET status = 'approved' WHERE id = ?", (i,))
        else:
            db.execute("UPDATE attendance SET present = 0 WHERE course_id = ? AND user_id = ? AND day = ?",
                       (cid, row["user_id"], row["day"]))
            db.execute("UPDATE qr_checkins SET status = 'rejected' WHERE id = ?", (i,))
    db.commit()
    flash("Confirmed." if approve else "Removed from attendance.")
    return redirect(url_for("att_course", cid=cid))


def valid_session(s):
    return s is not None and int(time.time()) - s["created"] <= s["minutes"] * 60


@app.route("/checkin", methods=["GET", "POST"])
def checkin():
    if need_login():
        return redirect(url_for("login"))
    if request.method == "POST":
        code = request.form["code"].strip()
        db = get_db()
        s = db.execute("SELECT * FROM qr_sessions WHERE code = ? ORDER BY id DESC LIMIT 1", (code,)).fetchone()
        if session.get("role") != "student":
            flash("Only students can check in.")
        elif not valid_session(s):
            flash("This code is wrong or expired.")
        else:
            mark_present(db, s)
            flash("You are marked present in " + get_course(s["course_id"])["name"] + ". Your TA will review it.")
            return redirect(url_for("home"))
    return render_template("checkin.html")


@app.route("/checkin/<token>")
def checkin_link(token):
    if need_login():
        return redirect(url_for("login"))
    db = get_db()
    s = db.execute("SELECT * FROM qr_sessions WHERE token = ?", (token,)).fetchone()
    if session.get("role") != "student":
        flash("Only students can check in.")
    elif not valid_session(s):
        flash("This QR code is expired.")
    else:
        mark_present(db, s)
        flash("You are marked present in " + get_course(s["course_id"])["name"] + ". Your TA will review it.")
    return redirect(url_for("home"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
