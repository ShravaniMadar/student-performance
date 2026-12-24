import os, pickle, re, sqlite3, subprocess, sys
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, abort

BASE = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE)
app = Flask(__name__)
app.secret_key = "change-this-secret"
COLORS = {"Pass": "success", "Fail": "danger", "Needs Improvement": "warning"}
FIELDS = ["name", "roll", "attendance", "internal", "assignment", "hours", "previous"]

if not os.path.exists("model.pkl"):
    subprocess.run([sys.executable, "model.py"], check=True)
with open("model.pkl", "rb") as f:
    model = pickle.load(f)

def query(sql, args=()):
    con = sqlite3.connect("db.sqlite")
    con.row_factory = sqlite3.Row
    try:
        with con:
            return con.execute(sql, args).fetchall()
    finally:
        con.close()

query("""CREATE TABLE IF NOT EXISTS students(
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, roll TEXT UNIQUE NOT NULL,
 attendance REAL, internal REAL, assignment TEXT, hours REAL, previous REAL, result TEXT)""")

def get_student(sid):
    rows = query("SELECT * FROM students WHERE id=?", (sid,))
    if not rows:
        abort(404)
    return rows[0]

def validate(form):
    d = {k: form.get(k, "").strip() for k in FIELDS}
    d["roll"] = d["roll"].upper()
    errors = []
    if not re.fullmatch(r"[A-Za-z .']{2,60}", d["name"]):
        errors.append("Name must be 2-60 letters.")
    if not re.fullmatch(r"[A-Z0-9/-]{1,20}", d["roll"]):
        errors.append("Roll number may use letters, digits, - and /.")
    for key, top in [("attendance", 100), ("internal", 100), ("hours", 24), ("previous", 100)]:
        try:
            d[key] = float(d[key])
            if not 0 <= d[key] <= top:
                raise ValueError
        except ValueError:
            errors.append(f"{key.title()} must be between 0 and {top}.")
    if d["assignment"] not in ("Yes", "No"):
        errors.append("Choose Yes or No for assignment completion.")
    return d, errors

def predict(d):
    row = [d["attendance"], d["internal"], int(d["assignment"] == "Yes"), d["hours"], d["previous"]]
    return str(model.predict([row])[0])

def advice(s):
    tips = []
    if s["attendance"] < 75: tips.append("Raise attendance to at least 75%.")
    if s["internal"] < 60: tips.append("Improve internal marks with weekly revision and practice tests.")
    if s["assignment"] == "No": tips.append("Complete and submit all assignments.")
    if s["hours"] < 3: tips.append("Study at least 3 focused hours a day.")
    if s["previous"] < 60: tips.append("Revise weak topics from last semester.")
    return tips or ["Keep up your current routine."]

def stats():
    counts = {k: 0 for k in COLORS}
    for r in query("SELECT result, COUNT(*) n FROM students GROUP BY result"):
        counts[r["result"]] = r["n"]
    return counts

@app.context_processor
def shared():
    return {"colors": COLORS}

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/about")
def about():
    return render_template("about.html")

@app.route("/dashboard")
def dashboard():
    c = stats()
    return render_template("dashboard.html", counts=c, total=sum(c.values()))

def save(template, sid=None):
    s = dict(get_student(sid)) if sid else {}
    if request.method == "POST":
        s, errors = validate(request.form)
        if not errors:
            values = [s[k] for k in FIELDS] + [predict(s)]
            cols = FIELDS + ["result"]
            try:
                if sid:
                    query(f"UPDATE students SET {','.join(c + '=?' for c in cols)} WHERE id=?", values + [sid])
                else:
                    query(f"INSERT INTO students({','.join(cols)}) VALUES({','.join('?' * len(cols))})", values)
                    sid = query("SELECT id FROM students WHERE roll=?", (s["roll"],))[0]["id"]
                flash("Student saved and prediction updated.", "success")
                return redirect(url_for("prediction", sid=sid))
            except sqlite3.IntegrityError:
                errors = ["That roll number already exists."]
        for e in errors:
            flash(e, "danger")
    return render_template(template, s=s)

@app.route("/add", methods=["GET", "POST"])
def add_student():
    return save("add_student.html")

@app.route("/edit/<int:sid>", methods=["GET", "POST"])
def edit_student(sid):
    return save("edit_student.html", sid)

@app.route("/prediction/<int:sid>")
def prediction(sid):
    s = get_student(sid)
    return render_template("prediction.html", s=s, tips=advice(s))

@app.route("/delete/<int:sid>", methods=["POST"])
def delete_student(sid):
    query("DELETE FROM students WHERE id=?", (sid,))
    flash("Student deleted.", "success")
    return redirect(url_for("view_students"))

@app.route("/students")
def view_students():
    q = request.args.get("q", "").strip()
    result = request.args.get("result", "")
    where, args = "WHERE (name LIKE ? OR roll LIKE ?)", [f"%{q}%"] * 2
    if result in COLORS:
        where += " AND result=?"
        args.append(result)
    per = 5
    total = query(f"SELECT COUNT(*) n FROM students {where}", args)[0]["n"]
    pages = max(1, -(-total // per))
    page = min(max(request.args.get("page", 1, type=int), 1), pages)
    rows = query(f"SELECT * FROM students {where} ORDER BY id DESC LIMIT ? OFFSET ?",
                 args + [per, (page - 1) * per])
    return render_template("view_students.html", rows=rows, q=q, result=result, page=page, pages=pages)

@app.route("/chatbot")
def chatbot():
    return render_template("chatbot.html")

@app.route("/chat", methods=["POST"])
def chat():
    text = (request.get_json(silent=True) or {}).get("message", "").lower()
    student = next((s for s in query("SELECT * FROM students")
                    if re.search(rf"(?<!\w){re.escape(s['roll'].lower())}(?!\w)", text)), None)
    if student:
        reply = (f"{student['name']} is predicted: {student['result']}. "
                 f"Suggestions: {' '.join(advice(student))}")
    elif "how many" in text:
        c = stats()
        reply = f"Pass: {c['Pass']}, Fail: {c['Fail']}, Needs Improvement: {c['Needs Improvement']}."
    elif "why" in text:
        reply = "Include the roll number, for example: Why was 101 predicted to fail?"
    elif "attendance" in text:
        reply = "Attend every class, track your percentage weekly and aim for 75% or more."
    elif "internal" in text:
        reply = "Revise after each class, solve old papers and ask teachers about weak topics."
    elif "improve" in text or "performance" in text:
        reply = "Keep a study timetable, finish assignments, attend regularly and test yourself weekly."
    else:
        reply = "Ask about attendance, internal marks, performance, pass counts, or a roll number."
    return jsonify(reply=reply)

if __name__ == "__main__":
    app.run(debug=True)