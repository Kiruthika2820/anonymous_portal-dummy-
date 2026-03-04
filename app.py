from flask import Flask, render_template, request, redirect, session
import mysql.connector
import random
import string
from flask_mail import Mail, Message
from flask_bcrypt import Bcrypt
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = "supersecretkey"

bcrypt = Bcrypt(app)

# ------------------ DATABASE CONNECTION ------------------
db = mysql.connector.connect(
    host="localhost",
    user="root",
    password="Admin@123",
    database="grievance_portal"
)
cursor = db.cursor(dictionary=True)

# ------------------ MAIL CONFIG ------------------
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USERNAME'] = os.getenv("EMAIL_USER")
app.config['MAIL_PASSWORD'] = os.getenv("EMAIL_PASS")
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USE_SSL'] = False

mail = Mail(app)

# ------------------ HOME PAGE ------------------
@app.route("/")
def home():
    return render_template("index.html")  # Student/Admin buttons page

# -------- REGISTER --------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form['email']
        password = bcrypt.generate_password_hash(
            request.form['password']).decode('utf-8')

        cursor.execute("SELECT * FROM approved_students WHERE email=%s", (email,))
        student = cursor.fetchone()

        if not student:
            return "Email not approved by college!"

        otp = str(random.randint(100000, 999999))
        session['otp'] = otp
        session['email'] = email
        session['password'] = password

        try:
            msg = Message("Your OTP Code",
                          sender=app.config['MAIL_USERNAME'],
                          recipients=[email])
            msg.body = f"Your OTP is {otp}"
            mail.send(msg)
        except Exception as e:
            return f"Mail Error: {e}"

        return redirect('/verify')

    return render_template('register.html')

# -------- OTP VERIFY --------
@app.route('/verify', methods=['GET', 'POST'])
def verify():
    if request.method == 'POST':
        entered_otp = request.form['otp']

        if entered_otp == session.get('otp'):

            cursor.execute("SELECT * FROM users WHERE email=%s", (session['email'],))
            existing_user = cursor.fetchone()

            if existing_user:
                return "Account already exists. Please login."

            cursor.execute(
                "INSERT INTO users (email, password, is_verified) VALUES (%s,%s,TRUE)",
                (session['email'], session['password'])
            )
            db.commit()
            return redirect('/login')

        else:
            return "Invalid OTP!"

    return render_template('verify_otp.html')

# -------- LOGIN --------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        cursor.execute("SELECT * FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()

        if user and bcrypt.check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            return redirect('/dashboard')
        else:
            return "Invalid Login!"

    return render_template('login.html')

# -------- ADMIN LOGIN --------
@app.route('/admin', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        cursor.execute("SELECT * FROM admin_users WHERE username=%s", (username,))
        admin = cursor.fetchone()

        if admin and bcrypt.check_password_hash(admin['password'], password):
            session['admin'] = True
            return redirect('/admin/dashboard')
        else:
            return "Invalid Admin Login"

    return render_template("admin_login.html")

# -------- USER DASHBOARD --------
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect('/login')
    return render_template('dashboard.html')

# -------- ADMIN DASHBOARD --------
@app.route('/admin/dashboard')
def admin_dashboard():
    if 'admin' not in session:
        return redirect('/admin')

    cursor.execute("SELECT * FROM grievances")
    complaints = cursor.fetchall()

    return render_template('admin_dashboard.html', complaints=complaints)

# -------- RAISE GRIEVANCE --------
@app.route('/raise', methods=['GET', 'POST'])
def raise_grievance():

    if 'user_id' not in session:
        return redirect('/login')

    if request.method == 'POST':
        tracking_id = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
        category = request.form['category']
        target_id = request.form['target_id']
        title = request.form['title']
        description = request.form['description']

        cursor.execute("""
            INSERT INTO grievances 
            (tracking_id, user_id, category, target_type, target_id, title, description)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (tracking_id, session['user_id'], category, "department",
              target_id, title, description))

        db.commit()

        cursor.execute("SELECT * FROM departments WHERE id=%s", (target_id,))
        dept = cursor.fetchone()

        try:
            msg = Message("New Complaint Received",
                          sender=app.config['MAIL_USERNAME'],
                          recipients=[dept['hod_email']])
            msg.body = f"""
New {category} Complaint

Title: {title}
Description: {description}
Tracking ID: {tracking_id}
"""
            mail.send(msg)
        except Exception as e:
            print("Mail Error:", e)

        return f"Complaint Submitted Successfully! Tracking ID: {tracking_id}"

    cursor.execute("SELECT * FROM departments")
    departments = cursor.fetchall()

    return render_template('raise.html', departments=departments)
# -------- TRACK GRIEVANCE --------
@app.route('/track', methods=['GET', 'POST'])
def track():
    grievance = None
    error = None

    if request.method == 'POST':
        tracking_id = request.form['tracking_id'].strip().upper()

        cursor.execute("SELECT * FROM grievances WHERE tracking_id=%s", (tracking_id,))
        grievance = cursor.fetchone()

        if not grievance:
            error = "Invalid Tracking ID!"

    return render_template('track.html', grievance=grievance, error=error)

# -------- RESPOND TO GRIEVANCE --------
@app.route('/respond/<tracking_id>', methods=['GET', 'POST'])
def respond(tracking_id):

    if 'admin' not in session:
        return redirect('/admin')

    if request.method == 'POST':
        response_text = request.form['response']

        cursor.execute("""
            UPDATE grievances 
            SET response=%s, status='Resolved'
            WHERE tracking_id=%s
        """, (response_text, tracking_id))

        db.commit()

        return redirect('/admin/dashboard')

    return render_template('respond.html', tracking_id=tracking_id)

# -------- LOGOUT --------
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')

if __name__ == '__main__':
    app.run(debug=True)