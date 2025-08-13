# app.py
from flask import Flask, render_template, request, redirect, url_for, send_file, flash
import sqlite3
import os
import csv
import io
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
import zipfile

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data.db")

app = Flask(__name__)
app.secret_key = "dev_secret_change_this"  # change in production


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT UNIQUE,
            name TEXT,
            course TEXT
        );
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS exams (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject TEXT,
            date TEXT,
            time TEXT,
            duration TEXT
        );
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS halls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            capacity INTEGER
        );
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            hall_id INTEGER,
            seat_no INTEGER,
            FOREIGN KEY(student_id) REFERENCES students(id),
            FOREIGN KEY(hall_id) REFERENCES halls(id)
        );
    ''')
    conn.commit()
    conn.close()


@app.route('/')
def index():
    conn = get_db_connection()
    cur = conn.cursor()
    counts = {}
    counts['students'] = cur.execute('SELECT COUNT(*) FROM students').fetchone()[0]
    counts['exams'] = cur.execute('SELECT COUNT(*) FROM exams').fetchone()[0]
    counts['halls'] = cur.execute('SELECT COUNT(*) FROM halls').fetchone()[0]
    counts['assigned'] = cur.execute('SELECT COUNT(*) FROM assignments').fetchone()[0]
    conn.close()
    return render_template('index.html', counts=counts)


@app.route('/students', methods=['GET', 'POST'])
def students():
    conn = get_db_connection()
    cur = conn.cursor()
    if request.method == 'POST':
        # CSV upload
        if 'file' in request.files and request.files['file'].filename != '':
            f = request.files['file']
            if f and f.filename.endswith('.csv'):
                stream = io.StringIO(f.stream.read().decode("utf-8"))
                reader = csv.DictReader(stream)
                added = 0
                for row in reader:
                    sid = row.get('student_id') or row.get('id') or ''
                    name = row.get('name') or ''
                    course = row.get('course') or ''
                    if sid and name:
                        try:
                            cur.execute('INSERT INTO students (student_id, name, course) VALUES (?, ?, ?)', (sid.strip(), name.strip(), course.strip()))
                            added += 1
                        except Exception:
                            pass
                conn.commit()
                flash(f'Added {added} students from CSV.','success')
                return redirect(url_for('students'))
            else:
                flash('Please upload a CSV file with columns: student_id,name,course','danger')
        else:
            # manual add
            sid = request.form.get('student_id')
            name = request.form.get('name')
            course = request.form.get('course')
            if sid and name:
                try:
                    cur.execute('INSERT INTO students (student_id, name, course) VALUES (?, ?, ?)', (sid.strip(), name.strip(), course.strip()))
                    conn.commit()
                    flash('Student added.','success')
                    return redirect(url_for('students'))
                except Exception as e:
                    flash('Error adding student: ' + str(e),'danger')
            else:
                flash('Student ID and name are required.','danger')

    students = cur.execute('SELECT * FROM students ORDER BY id DESC').fetchall()
    conn.close()
    return render_template('students.html', students=students)


@app.route('/exams', methods=['GET', 'POST'])
def exams():
    conn = get_db_connection()
    cur = conn.cursor()
    if request.method == 'POST':
        subject = request.form.get('subject')
        date = request.form.get('date')
        time = request.form.get('time')
        duration = request.form.get('duration')
        if subject and date and time:
            cur.execute('INSERT INTO exams (subject, date, time, duration) VALUES (?, ?, ?, ?)', (subject.strip(), date.strip(), time.strip(), duration.strip()))
            conn.commit()
            flash('Exam added.','success')
            return redirect(url_for('exams'))
        else:
            flash('Subject, date and time are required.', 'danger')
    exams = cur.execute('SELECT * FROM exams ORDER BY date, time').fetchall()
    conn.close()
    return render_template('exams.html', exams=exams)


@app.route('/halls', methods=['GET', 'POST'])
def halls():
    conn = get_db_connection()
    cur = conn.cursor()
    if request.method == 'POST':
        name = request.form.get('name')
        capacity = request.form.get('capacity')
        try:
            capacity = int(capacity)
        except:
            capacity = 0
        if name and capacity > 0:
            cur.execute('INSERT INTO halls (name, capacity) VALUES (?, ?)', (name.strip(), capacity))
            conn.commit()
            flash('Hall added.','success')
            return redirect(url_for('halls'))
        else:
            flash('Please provide hall name and positive capacity.','danger')
    halls = cur.execute('SELECT * FROM halls ORDER BY id').fetchall()
    conn.close()
    return render_template('halls.html', halls=halls)


@app.route('/assign', methods=['POST'])
def assign():
    conn = get_db_connection()
    cur = conn.cursor()
    # Delete previous assignments
    cur.execute('DELETE FROM assignments')
    students = cur.execute('SELECT * FROM students ORDER BY id').fetchall()
    halls = cur.execute('SELECT * FROM halls ORDER BY id').fetchall()
    assigned = 0
    idx = 0
    total_students = len(students)
    for h in halls:
        cap = h['capacity']
        for seat in range(1, cap+1):
            if idx >= total_students:
                break
            s = students[idx]
            cur.execute('INSERT INTO assignments (student_id, hall_id, seat_no) VALUES (?, ?, ?)', (s['id'], h['id'], seat))
            idx += 1
            assigned += 1
        if idx >= total_students:
            break
    conn.commit()
    conn.close()
    if assigned < total_students:
        flash(f'Assigned {assigned} students. NOTE: Not enough hall capacity for all students ({total_students}).', 'warning')
    else:
        flash(f'Assigned all {assigned} students to halls.', 'success')
    return redirect(url_for('assignments'))


@app.route('/assignments')
def assignments():
    conn = get_db_connection()
    cur = conn.cursor()
    rows = cur.execute('''
        SELECT a.id, s.student_id as sid, s.name as name, s.course as course, h.name as hall_name, a.seat_no, s.id as student_db_id
        FROM assignments a
        JOIN students s ON a.student_id = s.id
        JOIN halls h ON a.hall_id = h.id
        ORDER BY h.id, a.seat_no
    ''').fetchall()
    conn.close()
    return render_template('assignments.html', rows=rows)


def generate_ticket_pdf_bytes(student, hall_name, seat_no, exams_list):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=18)
    styles = getSampleStyleSheet()
    elements = []
    elements.append(Paragraph("SNS Institute of Technology", styles['Title']))
    elements.append(Spacer(1, 8))
    elements.append(Paragraph("Hall Ticket", styles['Heading2']))
    elements.append(Spacer(1, 12))
    info_html = f"<b>Name:</b> {student['name']}<br/><b>Student ID:</b> {student['student_id']}<br/><b>Course:</b> {student['course']}<br/><b>Hall:</b> {hall_name} &nbsp;&nbsp; <b>Seat No:</b> {seat_no}"
    elements.append(Paragraph(info_html, styles['Normal']))
    elements.append(Spacer(1, 12))
    data = [['Subject', 'Date', 'Time', 'Duration']]
    for ex in exams_list:
        data.append([ex['subject'], ex['date'], ex['time'], ex['duration']])
    table = Table(data, colWidths=[180, 100, 80, 80])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#4B9CD3")),
        ('TEXTCOLOR',(0,0),(-1,0),colors.white),
        ('GRID', (0,0), (-1,-1), 0.5, colors.black),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('ALIGN',(0,0),(-1,-1),'CENTER'),
    ]))
    elements.append(table)
    elements.append(Paragraph("Note:Please carry a valid photo ID and this hall ticket to the exam hall.", styles['Italic']))
    doc.build(elements)
    buffer.seek(0)
    return buffer


@app.route('/download_ticket/<int:student_db_id>')
def download_ticket(student_db_id):
    conn = get_db_connection()
    cur = conn.cursor()
    s = cur.execute('SELECT * FROM students WHERE id = ?', (student_db_id,)).fetchone()
    a = cur.execute('SELECT a.seat_no, h.name as hall_name FROM assignments a JOIN halls h ON a.hall_id = h.id WHERE a.student_id = ?', (student_db_id,)).fetchone()
    exams = cur.execute('SELECT * FROM exams ORDER BY date, time').fetchall()
    conn.close()
    if not s:
        flash('Student not found', 'danger')
        return redirect(url_for('assignments'))
    if not a:
        flash('Student not assigned to any hall yet.', 'warning')
        return redirect(url_for('assignments'))
    pdf_buffer = generate_ticket_pdf_bytes(s, a['hall_name'], a['seat_no'], exams)
    return send_file(pdf_buffer, as_attachment=True, download_name=f"{s['student_id']}_hall_ticket.pdf", mimetype='application/pdf')


@app.route('/download_all')
def download_all():
    conn = get_db_connection()
    cur = conn.cursor()
    rows = cur.execute('''
        SELECT s.*, h.name as hall_name, a.seat_no
        FROM assignments a
        JOIN students s ON a.student_id = s.id
        JOIN halls h ON a.hall_id = h.id
    ''').fetchall()
    exams = cur.execute('SELECT * FROM exams ORDER BY date, time').fetchall()
    conn.close()
    if not rows:
        flash('No assignments found to download.', 'warning')
        return redirect(url_for('assignments'))

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        for r in rows:
            pdf_buf = generate_ticket_pdf_bytes(r, r['hall_name'], r['seat_no'], exams)
            zf.writestr(f"{r['student_id']}_hall_ticket.pdf", pdf_buf.getvalue())
    zip_buffer.seek(0)
    return send_file(zip_buffer, as_attachment=True, download_name="all_hall_tickets.zip", mimetype='application/zip')


if __name__ == '__main__':
    init_db()
    app.run(debug=True)
