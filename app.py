import io          # store qr in RAM
import base64      # convert qr to HTML readable
import uuid        # create unique id
import mysql.connector as sqltor
import qrcode
from flask import Flask, request, redirect, url_for, session, jsonify, render_template
import re
import os
from dotenv import load_dotenv
import razorpay

load_dotenv()
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET")

razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")

REG_NO_PATTERN = re.compile(r"^[0-9]{2}[A-Za-z]{3}[0-9]{4}$")

sql = {"host": os.getenv("DB_HOST"), "port": os.getenv("DB_PORT",3306), "user": os.getenv("DB_USER"), "password": os.getenv("DB_PWD"), "database": os.getenv("DB")}

def get_database():
    return sqltor.connect(**sql)

def insert_data():
    con = get_database()
    cursor = con.cursor()
    cursor.execute("SELECT COUNT(*) FROM seats")

    # 100 seats
    seat_count = cursor.fetchone()[0]
    if seat_count == 0:
        for number in range(1, 101):
            cursor.execute("INSERT INTO seats (seat_num) VALUES (%s)", (str(number),))

    # organiser id
    cursor.execute("SELECT COUNT(*) FROM users WHERE email='admin@fest.in'")
    admin_count = cursor.fetchone()[0]
    if admin_count == 0:
        cursor.execute(
            "INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, 'ORGANISER')",
            ("Admin", "admin@fest.in", "admin@123")
        )

    con.commit()
    cursor.close()
    con.close()

@app.route("/login", methods=["GET", "POST"])
def login():
    EMAIL_REGEX = r"^[a-zA-Z0-9._%+-]+@(vitstudent|vit)\.ac\.in$"
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"].strip()
        reg_no = request.form.get("reg_no", "").strip().upper()

        if not re.match(EMAIL_REGEX,email):
            return render_template("register.html",error="Please enter valid VIT Email address.")
        con = get_database()
        cursor = con.cursor(dictionary=True)

        if email.startswith("admin@") or "@admin" in email or email.endswith("vit.ac.in"):
            cursor.execute("SELECT * FROM users WHERE email=%s AND password=%s", (email, password))
        else:
            cursor.execute("SELECT * FROM users WHERE email=%s AND password=%s AND reg_no=%s", (email, password, reg_no))



        user = cursor.fetchone()
        cursor.close()
        con.close()
        if user:
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            session["reg_no"] = user.get("reg_no")
            return redirect(url_for("organiser" if user["role"] == "ORGANISER" else "index"))
        return render_template("login.html", error="Incorrect credentials")
    return render_template("login.html")

@app.route("/register",methods=["GET", "POST"])
def register():
    EMAIL_REGEX = r"^[a-zA-Z0-9._%+-]+@(vitstudent|vit)\.ac\.in$"
    if request.method == "POST":
        name = request.form.get("name","").strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"].strip()
        reg_no = request.form.get("reg_no","").strip().upper()

        if not re.match(EMAIL_REGEX,email):
            return render_template("register.html",error="Please enter valid VIT Email address.")
        con = get_database()
        cursor = con.cursor(dictionary=True)

        if email.startswith("admin@") or "@admin" in email or email.endswith("vit.ac.in"):
            cursor.execute("SELECT * FROM users WHERE email=%s AND password=%s", (email, password))
        else:
            cursor.execute("SELECT * FROM users WHERE email=%s AND password=%s AND reg_no=%s", (email, password, reg_no))
        

        try:
            cursor.execute(
                "INSERT INTO users (name, email, password, role, reg_no) VALUES (%s, %s, %s, 'ATTENDEE',%s)",
                (name, email, password, reg_no)
            )
            con.commit()
            session["user_id"] = cursor.lastrowid
            session["name"] = name
            session["role"] = "ATTENDEE"
            session["reg_no"] = reg_no
            return redirect(url_for("index"))
        except sqltor.IntegrityError:
            return render_template("register.html", error="This email is already registered.")
        finally:
            cursor.close()
            con.close()
    
    return render_template("register.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
def index():
    if "user_id" not in session:
        return redirect(url_for("login"))
    if session.get("role") == "ORGANISER":
        return redirect(url_for("organiser"))
    return render_template("index.html", name=session["name"])

@app.route("/api/seats")
def get_seats():
    con = get_database()
    cursor = con.cursor(dictionary=True)
    cursor.execute("""
        UPDATE seats
        SET status='AVAILABLE', locked_by=NULL, lock_expires_in=NULL
        WHERE status='LOCKED' AND lock_expires_in < NOW()
    """)
    con.commit()

    cursor.execute("SELECT id, seat_num, status FROM seats ORDER BY id")
    seats = cursor.fetchall()
    avail = sum(1 for s in seats if s["status"] == "AVAILABLE")
    cursor.close()
    con.close()
    return jsonify({"seats": seats, "available": avail})

@app.route("/api/lock", methods=["POST"])
def block_seat():
    if "user_id" not in session:
        return jsonify({"error": "Please login to proceed."}), 401

    con = get_database()
    cursor = con.cursor(dictionary=True)
    try:
        con.start_transaction()
        cursor.execute("""
            SELECT * FROM seats
            WHERE status='AVAILABLE' OR (status='LOCKED' AND lock_expires_in < NOW())
            LIMIT 1 FOR UPDATE SKIP LOCKED
        """)
        seat = cursor.fetchone()
        if not seat:
            con.rollback()
            return jsonify({"error": "Sorry, we are sold out."}), 409

        order=razorpay_client.order.create(data={"amount": 19900, "currency": "INR", "receipt":f"pass_{seat['seat_num']}"})
        order_id=order["id"]
        # holding for 5 minutes
        cursor.execute(
            "UPDATE seats SET status='LOCKED', locked_by=%s, lock_expires_in=NOW() + INTERVAL 5 MINUTE WHERE id=%s",
            (session["user_id"], seat["id"])
        )
        cursor.execute(
            "INSERT INTO bookings (user_id, seat_id, razorpay_order_id, status) VALUES (%s, %s, %s, 'PENDING')",
            (session["user_id"], seat["id"], order_id)
        )

        con.commit()
        return jsonify({"seat_id": seat["id"], "seat_num": seat["seat_num"], "order_id": order_id,"key_id":RAZORPAY_KEY_ID})
    except Exception as e:
        con.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        con.close()

@app.route("/api/cancel/<int:seat_id>", methods=["POST"])
def cancel(seat_id):
    if "user_id" not in session:
        return jsonify({"error": "Please login to proceed."}), 401
    con = get_database()
    cursor = con.cursor()
    cursor.execute("""
        UPDATE seats
        SET status='AVAILABLE', locked_by=NULL, lock_expires_in=NULL
        WHERE id=%s AND status='LOCKED' AND locked_by=%s
    """, (seat_id, session["user_id"]))
    con.commit()
    cursor.close()
    con.close()
    return jsonify({"success": True})

@app.route("/api/confirm", methods=["POST"])
def confirm():
    if "user_id" not in session:
        return jsonify({"error": "Please login to proceed."}), 401

    data=request.get_json()
    payment_id=data.get("payment_id")
    signature=data.get("signature")
    order_id=data.get("order_id")

    con = get_database()
    cursor = con.cursor(dictionary=True)
    cursor.execute(
        "SELECT * FROM bookings WHERE razorpay_order_id=%s AND user_id=%s",
        (order_id, session["user_id"])
    )

    booking = cursor.fetchone()
    if not booking:
        cursor.close()
        con.close()
        return jsonify({"error": "Please try again. Order details missing."}), 404
    
    try:
        razorpay_client.utility.verify_payment_signature({
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": signature
        })

    except razorpay.errors.SignatureVerificationError:
        return jsonify({"error": "Payment verification failed."}), 400

    token=str(uuid.uuid4())

    cursor.execute(
        "UPDATE bookings SET status='PAID', razorpay_payment_id=%s, token=%s WHERE id=%s",
        (payment_id, token, booking["id"])
    )
    cursor.execute(
        "UPDATE seats SET status='BOOKED', lock_expires_in=NULL WHERE id=%s",
        (booking["seat_id"],)
    )


    con.commit()
    cursor.close()
    con.close()
    return jsonify({"success": True, "redirect": url_for("tickets")})

@app.route("/ticket")
def tickets():
    if "user_id" not in session:
        return redirect(url_for("login"))
    con = get_database()
    cursor = con.cursor(dictionary=True)

    cursor.execute("""
        SELECT b.*, s.seat_num, u.name FROM bookings b
        JOIN seats s ON b.seat_id=s.id
        JOIN users u ON b.user_id=u.id
        WHERE b.user_id=%s AND b.status='PAID'
        ORDER BY b.id DESC
    """, (session["user_id"],))
    tickets = cursor.fetchall()
    cursor.close()
    con.close()

    for i in tickets:
        img = qrcode.make(i["token"])
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        i["qr_code"] = base64.b64encode(buf.getvalue()).decode("utf-8")
    return render_template("ticket.html", tickets=tickets)

@app.route("/checkedin", methods=["POST"])
def checkedin():
    print("SESSION ON CHECKED IN:",dict(session))
    if session.get("role") != "ORGANISER":
        return jsonify({"ok": False, "message": "Unauthorized"}), 403

    data = request.get_json() or {}
    token = data.get("token")

    con = get_database()
    cursor = con.cursor(dictionary=True)

    cursor.execute("""
        SELECT b.*, s.seat_num, u.name, u.reg_no FROM bookings b
        JOIN seats s ON b.seat_id=s.id
        JOIN users u ON b.user_id=u.id
        WHERE b.token=%s AND b.status='PAID'
    """, (token,))
    booking = cursor.fetchone()

    if not booking:
        cursor.close()
        con.close()
        return jsonify({"ok": False, "message": "INVALID OR UNPAID TICKET"})
    if booking["checked_in"]:
        cursor.close()
        con.close()
        return jsonify({"ok": False, "message": "ALREADY CHECKED-IN"})

    cursor.execute("UPDATE bookings SET checked_in=1 WHERE token=%s AND status='PAID' AND checked_in=0 AND id=%s", (token,booking["id"],))
    con.commit()
    cursor.close()
    con.close()
    return jsonify({"ok": True, "message": f"CHECKED IN - {booking['reg_no']}"})

@app.route("/organiser")
def organiser():
    if session.get("role") != "ORGANISER":
        return redirect(url_for("login"))

    con = get_database()
    cursor = con.cursor(dictionary=True)

    cursor.execute("""
        SELECT b.*, s.seat_num, u.name, u.reg_no FROM bookings b
        JOIN seats s ON b.seat_id = s.id
        JOIN users u ON b.user_id = u.id
        ORDER BY b.id DESC
    """)
    
    bookings = cursor.fetchall()
    sold = sum(1 for b in bookings if b["status"] == "PAID")
    checked_in = sum(1 for b in bookings if b["checked_in"])

    cursor.execute("SELECT COUNT(*) AS c FROM seats WHERE status='LOCKED' AND lock_expires_in > NOW()")
    active_locks = cursor.fetchone()["c"]
    cursor.close()
    con.close()
    return render_template(
        "organiser.html",
        bookings=bookings,
        sold=sold,
        revenue=sold * 199,
        active_locks=active_locks,
        checked_in=checked_in
    )
insert_data()
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
