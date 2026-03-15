"""
Expense Tracker - Flask backend
Full featured: auth, dashboard, expenses, income, budgets, reports, export
Database: PostgreSQL (Supabase) via SQLAlchemy | Deploy: Fly.io
"""

import io
import os
import random
import smtplib
import string
from calendar import monthrange
from datetime import date, datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from dotenv import load_dotenv
from flask import (Flask, flash, redirect, render_template,
                   request, session, url_for, send_file, jsonify)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import extract, func
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()

# ── App ────────────────────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-me-in-production")

# ── Database (Supabase PostgreSQL) ──────────────────────────────────────────────
DATABASE_URL = os.environ.get("DATABASE_URL", "")

# Supabase/Heroku give postgres://, SQLAlchemy needs postgresql://
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URL
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_pre_ping": True,
    "pool_recycle": 300,
}
GMAIL_USER = os.environ.get("GMAIL_USER", "")
GMAIL_PASS = os.environ.get("GMAIL_APP_PASSWORD", "")
OTP_EXPIRY_MINUTES = 10

db = SQLAlchemy(app)

# ── Category config ───────────────────────────────────────────────────────────
CATEGORIES = [
    "Food & Dining", "Transport", "Shopping", "Bills & Utilities",
    "Healthcare", "Entertainment", "Education", "Travel",
    "Groceries", "Personal Care", "Other"
]

CATEGORY_COLORS = {
    "Food & Dining":    "#10b981",
    "Transport":        "#60a5fa",
    "Shopping":         "#f472b6",
    "Bills & Utilities":"#fbbf24",
    "Healthcare":       "#34d399",
    "Entertainment":    "#a78bfa",
    "Education":        "#38bdf8",
    "Travel":           "#fb923c",
    "Groceries":        "#4ade80",
    "Personal Care":    "#f9a8d4",
    "Other":            "#94a3b8",
}

# ── Models ────────────────────────────────────────────────────────────────────
class User(db.Model):
    __tablename__ = "users"
    id            = db.Column(db.Integer, primary_key=True)
    username      = db.Column(db.String(80),  unique=True, nullable=False)
    email         = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    expenses      = db.relationship("Expense", backref="user", lazy=True, cascade="all,delete")
    incomes       = db.relationship("Income",  backref="user", lazy=True, cascade="all,delete")
    budgets       = db.relationship("Budget",  backref="user", lazy=True, cascade="all,delete")

    full_name  = db.Column(db.String(120))
    phone      = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, pw):   self.password_hash = generate_password_hash(pw)
    def check_password(self, pw): return check_password_hash(self.password_hash, pw)


class Expense(db.Model):
    __tablename__ = "expenses"
    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    description = db.Column(db.String(200), nullable=False)
    amount      = db.Column(db.Float, nullable=False)
    category    = db.Column(db.String(50), nullable=False)
    date        = db.Column(db.Date, nullable=False, default=date.today)
    notes       = db.Column(db.String(500))
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)


class Income(db.Model):
    __tablename__ = "incomes"
    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    description = db.Column(db.String(200), nullable=False)
    amount      = db.Column(db.Float, nullable=False)
    category    = db.Column(db.String(50), default="Salary")
    date        = db.Column(db.Date, nullable=False, default=date.today)
    notes       = db.Column(db.String(500))


class Budget(db.Model):
    __tablename__ = "budgets"
    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    category    = db.Column(db.String(50), nullable=False)
    amount      = db.Column(db.Float, nullable=False)
    month       = db.Column(db.Integer, nullable=False)
    year        = db.Column(db.Integer, nullable=False)


class OTPRecord(db.Model):
    __tablename__ = "otp_records"
    id         = db.Column(db.Integer, primary_key=True)
    email      = db.Column(db.String(120), nullable=False, index=True)
    otp        = db.Column(db.String(6),   nullable=False)
    expires_at = db.Column(db.DateTime,    nullable=False)
    used       = db.Column(db.Boolean,     default=False)

    @property
    def is_valid(self): return not self.used and datetime.utcnow() < self.expires_at


with app.app_context():
    db.create_all()


# ── Helpers ───────────────────────────────────────────────────────────────────
def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def current_user():
    return User.query.get(session["user_id"])


def get_month_year():
    now = datetime.now()
    month = request.args.get("month", now.month, type=int)
    year  = request.args.get("year",  now.year,  type=int)
    return month, year


def generate_otp():
    return "".join(random.choices(string.digits, k=6))


def mask_email(email):
    local, _, domain = email.partition("@")
    return f"{local[:2]}{'*'*(len(local)-2)}@{domain}"


def send_otp_email(to_email, otp):
    try:
        html = f"""
        <div style="font-family:sans-serif;max-width:480px;margin:0 auto;
                    background:#050d1a;color:#e2e8f0;border-radius:16px;overflow:hidden;">
          <div style="background:linear-gradient(135deg,#10b981,#059669);padding:28px 32px;">
            <h1 style="margin:0;font-size:1.4rem;color:#050d1a;font-weight:700;">💰 Expense Tracker</h1>
          </div>
          <div style="padding:32px;">
            <p style="margin:0 0 16px;color:#94a3b8;">Your one-time verification code:</p>
            <div style="background:#0a1628;border:2px solid rgba(52,211,153,0.3);border-radius:12px;
                        padding:20px;text-align:center;letter-spacing:0.3em;font-size:2.2rem;
                        font-weight:700;color:#34d399;font-family:'Courier New',monospace;margin:0 0 24px;">
              {otp}
            </div>
            <p style="color:#94a3b8;font-size:0.875rem;">Expires in <strong style="color:#fbbf24;">10 minutes</strong>.</p>
          </div>
        </div>"""
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "Expense Tracker — Password Reset Code"
        msg["From"]    = GMAIL_USER
        msg["To"]      = to_email
        msg.attach(MIMEText(html, "html"))
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
            s.login(GMAIL_USER, GMAIL_PASS)
            s.sendmail(GMAIL_USER, to_email, msg.as_string())
        return True
    except Exception as e:
        app.logger.error("Email failed: %s", e)
        return False


# ── Auth routes ───────────────────────────────────────────────────────────────
@app.route("/", methods=["GET","POST"])
@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(username=request.form.get("username","").strip()).first()
        if user and user.check_password(request.form.get("password","")):
            session["user_id"]  = user.id
            session["username"] = user.username
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Signed out successfully.", "success")
    return redirect(url_for("login"))


@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username","").strip()
        email    = request.form.get("email","").strip().lower()
        password = request.form.get("password","")
        confirm  = request.form.get("confirm_password","")
        if len(username) < 3:
            flash("Username must be at least 3 characters.", "error")
        elif " " in username:
            flash("Username cannot contain spaces.", "error")
        elif len(password) < 8:
            flash("Password must be at least 8 characters.", "error")
        elif password != confirm:
            flash("Passwords do not match.", "error")
        elif User.query.filter_by(username=username).first():
            flash("Username already taken.", "error")
        elif User.query.filter_by(email=email).first():
            flash("Email already registered.", "error")
        else:
            u = User(username=username, email=email)
            u.set_password(password)
            db.session.add(u)
            db.session.commit()
            flash("Account created! Please sign in.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/forgot-password", methods=["GET","POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email","").strip().lower()
        user  = User.query.filter_by(email=email).first()
        if user:
            OTPRecord.query.filter_by(email=email, used=False).update({"used": True})
            db.session.commit()
            otp    = generate_otp()
            record = OTPRecord(email=email, otp=otp,
                               expires_at=datetime.utcnow()+timedelta(minutes=OTP_EXPIRY_MINUTES))
            db.session.add(record)
            db.session.commit()
            if send_otp_email(email, otp):
                session["reset_email"] = email
                flash("OTP sent! Check your inbox.", "success")
                return redirect(url_for("verify_otp"))
            else:
                db.session.delete(record)
                db.session.commit()
                flash("Failed to send email. Try again.", "error")
        else:
            flash("If that email is registered, an OTP has been sent.", "success")
            return redirect(url_for("forgot_password"))
    return render_template("forgot_password.html")


@app.route("/verify-otp", methods=["GET","POST"])
def verify_otp():
    reset_email = session.get("reset_email")
    if not reset_email:
        flash("Session expired. Start again.", "error")
        return redirect(url_for("forgot_password"))
    if request.method == "POST":
        entered = request.form.get("otp","").strip()
        record  = OTPRecord.query.filter_by(email=reset_email, used=False)\
                                 .order_by(OTPRecord.id.desc()).first()
        if not record or not record.is_valid:
            flash("OTP expired. Request a new one.", "error")
            return redirect(url_for("forgot_password"))
        if record.otp != entered:
            flash("Incorrect OTP. Try again.", "error")
            return render_template("verify_otp.html", email=mask_email(reset_email))
        record.used = True
        db.session.commit()
        session["otp_verified"] = True
        return redirect(url_for("reset_password"))
    return render_template("verify_otp.html", email=mask_email(reset_email))


@app.route("/reset-password", methods=["GET","POST"])
def reset_password():
    if not session.get("otp_verified") or not session.get("reset_email"):
        flash("Unauthorized. Start the reset flow.", "error")
        return redirect(url_for("forgot_password"))
    if request.method == "POST":
        p1 = request.form.get("new_password","")
        p2 = request.form.get("confirm_password","")
        if len(p1) < 8:
            flash("Password must be at least 8 characters.", "error")
            return render_template("reset_password.html")
        if p1 != p2:
            flash("Passwords do not match.", "error")
            return render_template("reset_password.html")
        user = User.query.filter_by(email=session["reset_email"]).first()
        user.set_password(p1)
        db.session.commit()
        session.pop("reset_email", None)
        session.pop("otp_verified", None)
        flash("Password reset! Please sign in.", "success")
        return redirect(url_for("login"))
    return render_template("reset_password.html")


# ── Dashboard ─────────────────────────────────────────────────────────────────
@app.route("/dashboard")
@login_required
def dashboard():
    uid         = session["user_id"]
    month, year = get_month_year()
    now         = datetime.now()

    # Summary
    total_expenses = db.session.query(func.sum(Expense.amount))\
        .filter(Expense.user_id==uid,
                extract("month", Expense.date)==month,
                extract("year",  Expense.date)==year).scalar() or 0

    total_income = db.session.query(func.sum(Income.amount))\
        .filter(Income.user_id==uid,
                extract("month", Income.date)==month,
                extract("year",  Income.date)==year).scalar() or 0

    balance = total_income - total_expenses

    # Budgets
    budgets_this_month = Budget.query.filter_by(user_id=uid, month=month, year=year).all()
    total_budget = sum(b.amount for b in budgets_this_month)
    budget_pct   = round((total_expenses / total_budget * 100)) if total_budget else 0

    # Budget progress per category
    budget_progress = []
    budget_alerts   = []
    for b in budgets_this_month:
        spent = db.session.query(func.sum(Expense.amount))\
            .filter(Expense.user_id==uid,
                    Expense.category==b.category,
                    extract("month", Expense.date)==month,
                    extract("year",  Expense.date)==year).scalar() or 0
        pct       = round(spent / b.amount * 100) if b.amount else 0
        remaining = b.amount - spent
        budget_progress.append({"category": b.category, "limit": b.amount,
                                 "spent": spent, "pct": pct, "remaining": remaining})
        if pct >= 80:
            budget_alerts.append({"category": b.category, "limit": b.amount,
                                   "spent": spent, "pct": pct, "remaining": remaining})

    # Recent expenses (last 10)
    recent_expenses = Expense.query\
        .filter_by(user_id=uid)\
        .filter(extract("month", Expense.date)==month,
                extract("year",  Expense.date)==year)\
        .order_by(Expense.date.desc(), Expense.id.desc())\
        .limit(10).all()

    # Trend chart: daily totals for the month
    days_in_month = monthrange(year, month)[1]
    daily = {d: 0 for d in range(1, days_in_month+1)}
    for e in Expense.query.filter_by(user_id=uid)\
             .filter(extract("month", Expense.date)==month,
                     extract("year",  Expense.date)==year).all():
        daily[e.date.day] += e.amount

    trend_labels = [str(d) for d in range(1, days_in_month+1)]
    trend_data   = [round(daily[d], 2) for d in range(1, days_in_month+1)]

    # Category chart
    cat_rows = db.session.query(Expense.category, func.sum(Expense.amount))\
        .filter(Expense.user_id==uid,
                extract("month", Expense.date)==month,
                extract("year",  Expense.date)==year)\
        .group_by(Expense.category).all()

    cat_labels = [r[0] for r in cat_rows]
    cat_data   = [round(r[1], 2) for r in cat_rows]
    cat_colors = [CATEGORY_COLORS.get(r[0], "#94a3b8") for r in cat_rows]

    # Year list for filter
    years = list(range(now.year - 3, now.year + 2))

    return render_template("dashboard.html",
        total_income=total_income, total_expenses=total_expenses,
        balance=balance, budget_pct=min(budget_pct, 100),
        total_budget=total_budget,
        budget_progress=budget_progress, budget_alerts=budget_alerts,
        recent_expenses=recent_expenses,
        trend_labels=trend_labels, trend_data=trend_data,
        cat_labels=cat_labels, cat_data=cat_data, cat_colors=cat_colors,
        categories=CATEGORIES, category_colors=CATEGORY_COLORS,
        current_month=month, current_year=year, years=years,
    )


# ── Expenses CRUD ─────────────────────────────────────────────────────────────
@app.route("/expenses")
@login_required
def expenses():
    uid         = session["user_id"]
    month, year = get_month_year()
    now         = datetime.now()

    query = Expense.query.filter_by(user_id=uid)

    # Optional category filter
    cat = request.args.get("category","")
    if cat:
        query = query.filter(Expense.category==cat)

    # Search
    search = request.args.get("search","").strip()
    if search:
        query = query.filter(Expense.description.ilike(f"%{search}%"))

    all_expenses = query.filter(
        extract("month", Expense.date)==month,
        extract("year",  Expense.date)==year
    ).order_by(Expense.date.desc(), Expense.id.desc()).all()

    total = sum(e.amount for e in all_expenses)
    years = list(range(now.year - 3, now.year + 2))

    # Find top category by amount
    cat_totals = {}
    for e in all_expenses:
        cat_totals[e.category] = cat_totals.get(e.category, 0) + e.amount
    top_category = max(cat_totals, key=cat_totals.get) if cat_totals else None

    return render_template("expenses.html",
        expenses=all_expenses, total=total,
        categories=CATEGORIES, category_colors=CATEGORY_COLORS,
        current_month=month, current_year=year, years=years,
        selected_cat=cat, search=search,
        top_category=top_category,
    )


@app.route("/expense/add", methods=["POST"])
@login_required
def add_expense():
    try:
        e = Expense(
            user_id     = session["user_id"],
            description = request.form["description"].strip(),
            amount      = float(request.form["amount"]),
            category    = request.form["category"],
            date        = datetime.strptime(request.form["date"], "%Y-%m-%d").date(),
            notes       = request.form.get("notes","").strip() or None,
        )
        db.session.add(e)
        db.session.commit()
        flash("Expense added successfully!", "success")
    except Exception as ex:
        flash(f"Error adding expense: {ex}", "error")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/expense/edit", methods=["POST"])
@login_required
def edit_expense():
    try:
        e = Expense.query.filter_by(id=request.form["expense_id"],
                                    user_id=session["user_id"]).first_or_404()
        e.description = request.form["description"].strip()
        e.amount      = float(request.form["amount"])
        e.category    = request.form["category"]
        e.date        = datetime.strptime(request.form["date"], "%Y-%m-%d").date()
        e.notes       = request.form.get("notes","").strip() or None
        db.session.commit()
        flash("Expense updated!", "success")
    except Exception as ex:
        flash(f"Error: {ex}", "error")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/expense/delete", methods=["POST"])
@login_required
def delete_expense():
    try:
        e = Expense.query.filter_by(id=request.form["expense_id"],
                                    user_id=session["user_id"]).first_or_404()
        db.session.delete(e)
        db.session.commit()
        flash("Expense deleted.", "success")
    except Exception as ex:
        flash(f"Error: {ex}", "error")
    return redirect(request.referrer or url_for("dashboard"))


# ── Income ────────────────────────────────────────────────────────────────────
@app.route("/income", methods=["GET","POST"])
@login_required
def income():
    uid         = session["user_id"]
    month, year = get_month_year()
    now         = datetime.now()

    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            try:
                i = Income(
                    user_id     = uid,
                    description = request.form["description"].strip(),
                    amount      = float(request.form["amount"]),
                    category    = request.form.get("category","Salary"),
                    date        = datetime.strptime(request.form["date"], "%Y-%m-%d").date(),
                    notes       = request.form.get("notes","").strip() or None,
                )
                db.session.add(i)
                db.session.commit()
                flash("Income added!", "success")
            except Exception as ex:
                flash(f"Error: {ex}", "error")
        elif action == "delete":
            i = Income.query.filter_by(id=request.form["income_id"], user_id=uid).first_or_404()
            db.session.delete(i)
            db.session.commit()
            flash("Income deleted.", "success")
        return redirect(url_for("income", month=month, year=year))

    incomes = Income.query.filter_by(user_id=uid)\
        .filter(extract("month", Income.date)==month,
                extract("year",  Income.date)==year)\
        .order_by(Income.date.desc()).all()

    total = sum(i.amount for i in incomes)
    years = list(range(now.year - 3, now.year + 2))
    income_categories = ["Salary","Freelance","Business","Investment","Gift","Other"]

    # Category breakdown for donut chart
    from collections import defaultdict
    by_cat = defaultdict(float)
    for i in incomes:
        by_cat[i.category] += i.amount
    income_by_cat = {
        "labels": list(by_cat.keys()),
        "values": [round(v, 2) for v in by_cat.values()]
    }

    return render_template("income.html",
        incomes=incomes, total=total,
        income_categories=income_categories,
        income_by_cat=income_by_cat,
        current_month=month, current_year=year, years=years,
    )


# ── Budgets ───────────────────────────────────────────────────────────────────
@app.route("/budgets", methods=["GET","POST"])
@login_required
def budgets():
    uid         = session["user_id"]
    month, year = get_month_year()
    now         = datetime.now()

    if request.method == "POST":
        action = request.form.get("action")
        if action == "set":
            category = request.form["category"]
            amount   = float(request.form["amount"])
            existing = Budget.query.filter_by(user_id=uid, category=category,
                                              month=month, year=year).first()
            if existing:
                existing.amount = amount
            else:
                db.session.add(Budget(user_id=uid, category=category,
                                      amount=amount, month=month, year=year))
            db.session.commit()
            flash(f"Budget set for {category}!", "success")
        elif action == "delete":
            b = Budget.query.filter_by(id=request.form["budget_id"], user_id=uid).first_or_404()
            db.session.delete(b)
            db.session.commit()
            flash("Budget removed.", "success")
        return redirect(url_for("budgets", month=month, year=year))

    budget_list = Budget.query.filter_by(user_id=uid, month=month, year=year).all()
    budget_data = []
    for b in budget_list:
        spent = db.session.query(func.sum(Expense.amount))\
            .filter(Expense.user_id==uid, Expense.category==b.category,
                    extract("month", Expense.date)==month,
                    extract("year",  Expense.date)==year).scalar() or 0
        pct = round(spent / b.amount * 100) if b.amount else 0
        budget_data.append({"id": b.id, "category": b.category, "limit": b.amount,
                             "spent": spent, "pct": pct, "remaining": b.amount - spent})

    years = list(range(now.year - 3, now.year + 2))
    return render_template("budgets.html",
        budgets=budget_data, categories=CATEGORIES,
        category_colors=CATEGORY_COLORS,
        current_month=month, current_year=year, years=years,
    )


# ── Reports ───────────────────────────────────────────────────────────────────
@app.route("/reports")
@login_required
def reports():
    uid  = session["user_id"]
    year = request.args.get("year", datetime.now().year, type=int)
    now  = datetime.now()

    # Monthly breakdown for the year
    monthly = []
    for m in range(1, 13):
        exp = db.session.query(func.sum(Expense.amount))\
            .filter(Expense.user_id==uid,
                    extract("month", Expense.date)==m,
                    extract("year",  Expense.date)==year).scalar() or 0
        inc = db.session.query(func.sum(Income.amount))\
            .filter(Income.user_id==uid,
                    extract("month", Income.date)==m,
                    extract("year",  Income.date)==year).scalar() or 0
        monthly.append({"month": m, "expenses": round(exp,2), "income": round(inc,2), "balance": round(inc-exp,2)})

    # Category breakdown for year
    cat_rows = db.session.query(Expense.category, func.sum(Expense.amount))\
        .filter(Expense.user_id==uid, extract("year", Expense.date)==year)\
        .group_by(Expense.category).order_by(func.sum(Expense.amount).desc()).all()

    years = list(range(now.year - 3, now.year + 2))

    return render_template("reports.html",
        monthly=monthly, cat_rows=cat_rows,
        current_year=year, years=years,
        category_colors=CATEGORY_COLORS,
        month_names=["Jan","Feb","Mar","Apr","May","Jun",
                     "Jul","Aug","Sep","Oct","Nov","Dec"],
    )


# ── Export ────────────────────────────────────────────────────────────────────
@app.route("/export/<fmt>")
@login_required
def export_data(fmt):
    uid         = session["user_id"]
    month       = request.args.get("month", datetime.now().month, type=int)
    year        = request.args.get("year",  datetime.now().year,  type=int)

    expenses_list = Expense.query.filter_by(user_id=uid)\
        .filter(extract("month", Expense.date)==month,
                extract("year",  Expense.date)==year)\
        .order_by(Expense.date.asc()).all()

    month_name = datetime(year, month, 1).strftime("%B %Y")

    if fmt == "excel":
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = f"Expenses {month_name}"

            # Header styling
            header_fill = PatternFill("solid", fgColor="10b981")
            header_font = Font(bold=True, color="050d1a")
            headers = ["#","Date","Description","Category","Amount (₹)","Notes"]
            for col, h in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col, value=h)
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center")

            ws.column_dimensions["A"].width = 5
            ws.column_dimensions["B"].width = 14
            ws.column_dimensions["C"].width = 30
            ws.column_dimensions["D"].width = 20
            ws.column_dimensions["E"].width = 16
            ws.column_dimensions["F"].width = 30

            for row, e in enumerate(expenses_list, 2):
                ws.cell(row=row, column=1, value=row-1)
                ws.cell(row=row, column=2, value=e.date.strftime("%d %b %Y"))
                ws.cell(row=row, column=3, value=e.description)
                ws.cell(row=row, column=4, value=e.category)
                ws.cell(row=row, column=5, value=e.amount)
                ws.cell(row=row, column=6, value=e.notes or "")

            # Total row
            total = sum(e.amount for e in expenses_list)
            total_row = len(expenses_list) + 2
            ws.cell(row=total_row, column=4, value="TOTAL").font = Font(bold=True)
            ws.cell(row=total_row, column=5, value=total).font = Font(bold=True)

            buf = io.BytesIO()
            wb.save(buf)
            buf.seek(0)
            return send_file(buf, download_name=f"expenses_{month}_{year}.xlsx",
                             as_attachment=True,
                             mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        except ImportError:
            flash("Install openpyxl: pip install openpyxl", "error")
            return redirect(url_for("dashboard"))

    elif fmt == "pdf":
        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.lib.units import cm
            from reportlab.platypus import (SimpleDocTemplate, Table,
                                            TableStyle, Paragraph, Spacer)
            buf = io.BytesIO()
            doc = SimpleDocTemplate(buf, pagesize=A4,
                                    leftMargin=2*cm, rightMargin=2*cm,
                                    topMargin=2*cm, bottomMargin=2*cm)
            styles = getSampleStyleSheet()
            elements = []

            elements.append(Paragraph(f"Expense Report — {month_name}", styles["Title"]))
            elements.append(Paragraph(f"User: {session['username']}", styles["Normal"]))
            elements.append(Spacer(1, 0.5*cm))

            # Table data
            data = [["#","Date","Description","Category","Amount (₹)"]]
            for i, e in enumerate(expenses_list, 1):
                data.append([str(i), e.date.strftime("%d %b %Y"),
                             e.description[:35], e.category, f"₹{e.amount:.2f}"])
            total = sum(e.amount for e in expenses_list)
            data.append(["","","","Total", f"₹{total:.2f}"])

            tbl = Table(data, colWidths=[1*cm, 3*cm, 7*cm, 4*cm, 3*cm])
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#10b981")),
                ("TEXTCOLOR",  (0,0), (-1,0), colors.HexColor("#050d1a")),
                ("FONTNAME",   (0,0), (-1,0), "Helvetica-Bold"),
                ("ROWBACKGROUNDS", (0,1), (-1,-2), [colors.white, colors.HexColor("#f0fdf4")]),
                ("FONTNAME",   (0,-1),(-1,-1),"Helvetica-Bold"),
                ("LINEBELOW",  (0,0), (-1,0), 1, colors.HexColor("#059669")),
                ("GRID",       (0,0), (-1,-1), 0.5, colors.HexColor("#e2e8f0")),
                ("PADDING",    (0,0), (-1,-1), 6),
            ]))
            elements.append(tbl)
            doc.build(elements)
            buf.seek(0)
            return send_file(buf, download_name=f"expenses_{month}_{year}.pdf",
                             as_attachment=True, mimetype="application/pdf")
        except ImportError:
            flash("Install reportlab: pip install reportlab", "error")
            return redirect(url_for("dashboard"))

    flash("Unknown export format.", "error")
    return redirect(url_for("dashboard"))



# ── Profile & Settings ────────────────────────────────────────────────────────
@app.route("/profile")
@login_required
def profile():
    uid  = session["user_id"]
    user = current_user()
    now  = datetime.now()

    # All-time stats
    total_spent = db.session.query(func.sum(Expense.amount)).filter_by(user_id=uid).scalar() or 0
    total_income = db.session.query(func.sum(Income.amount)).filter_by(user_id=uid).scalar() or 0
    total_expenses_count = Expense.query.filter_by(user_id=uid).count()

    this_month_spent = db.session.query(func.sum(Expense.amount)).filter(
        Expense.user_id==uid,
        extract("month", Expense.date)==now.month,
        extract("year",  Expense.date)==now.year
    ).scalar() or 0

    # Average monthly spend (last 6 months)
    monthly_totals = []
    for i in range(6):
        m = (now.month - i - 1) % 12 + 1
        y = now.year if now.month - i > 0 else now.year - 1
        t = db.session.query(func.sum(Expense.amount)).filter(
            Expense.user_id==uid,
            extract("month", Expense.date)==m,
            extract("year",  Expense.date)==y
        ).scalar() or 0
        monthly_totals.append(t)
    avg_monthly = sum(monthly_totals) / len(monthly_totals) if monthly_totals else 0

    # Category breakdown
    cat_rows = db.session.query(
        Expense.category,
        func.count(Expense.id),
        func.sum(Expense.amount)
    ).filter_by(user_id=uid).group_by(Expense.category).order_by(func.sum(Expense.amount).desc()).all()

    top_category = cat_rows[0][0] if cat_rows else None
    category_breakdown = []
    for cat, count, total in cat_rows:
        pct = round(total / total_spent * 100) if total_spent else 0
        category_breakdown.append({"category": cat, "count": count, "total": total, "pct": pct})

    stats = {
        "total_spent": total_spent,
        "total_income": total_income,
        "total_expenses_count": total_expenses_count,
        "this_month_spent": this_month_spent,
        "avg_monthly": avg_monthly,
        "top_category": top_category,
        "category_breakdown": category_breakdown,
    }

    return render_template("profile.html",
        user=user, stats=stats,
        category_colors=CATEGORY_COLORS,
    )


@app.route("/profile/update", methods=["POST"])
@login_required
def update_profile():
    uid    = session["user_id"]
    user   = current_user()
    action = request.form.get("action")

    if action == "update_info":
        username  = request.form.get("username","").strip()
        email     = request.form.get("email","").strip().lower()
        full_name = request.form.get("full_name","").strip()
        phone     = request.form.get("phone","").strip()

        if len(username) < 3 or " " in username:
            flash("Username must be 3+ characters with no spaces.", "error")
            return redirect(url_for("profile"))

        # Check duplicates (exclude self)
        if User.query.filter(User.username==username, User.id!=uid).first():
            flash("Username already taken.", "error")
            return redirect(url_for("profile"))
        if User.query.filter(User.email==email, User.id!=uid).first():
            flash("Email already in use.", "error")
            return redirect(url_for("profile"))

        user.username  = username
        user.email     = email
        user.full_name = full_name or None
        user.phone     = phone or None
        db.session.commit()

        session["username"] = username
        flash("Profile updated successfully!", "success")

    elif action == "change_password":
        current  = request.form.get("current_password","")
        new_pwd  = request.form.get("new_password","")
        confirm  = request.form.get("confirm_password","")

        if not user.check_password(current):
            flash("Current password is incorrect.", "error")
            return redirect(url_for("profile"))
        if len(new_pwd) < 8:
            flash("New password must be at least 8 characters.", "error")
            return redirect(url_for("profile"))
        if new_pwd != confirm:
            flash("New passwords do not match.", "error")
            return redirect(url_for("profile"))

        user.set_password(new_pwd)
        db.session.commit()
        flash("Password changed successfully!", "success")

    elif action == "clear_expenses":
        Expense.query.filter_by(user_id=uid).delete()
        db.session.commit()
        flash("All expenses cleared.", "success")

    elif action == "delete_account":
        db.session.delete(user)
        db.session.commit()
        session.clear()
        flash("Account deleted.", "success")
        return redirect(url_for("login"))

    return redirect(url_for("profile"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_ENV", "production") != "production"
    app.run(host="0.0.0.0", port=port, debug=debug)
