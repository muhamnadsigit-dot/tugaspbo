"""Autentikasi (hash password), sesi, pemisahan peran, dan proteksi CSRF."""
import secrets
from flask import Blueprint, render_template, request, redirect, url_for, session, g, flash, abort
from werkzeug.security import check_password_hash
from db import get_db

bp = Blueprint("auth", __name__)


def home_for(role):
    return url_for("admin.dashboard") if role == "admin" else url_for("user.home")


def load_user():
    g.user = None
    uid = session.get("uid")
    if uid:
        u = get_db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if u and u["is_active"]:
            g.user = u
        else:
            session.clear()


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        if not sent or sent != session.get("csrf"):
            abort(400, "Token keamanan tidak valid. Muat ulang halaman.")


def require_role(role):
    def check():
        if g.user is None:
            return redirect(url_for("auth.login"))
        if g.user["role"] != role:
            return redirect(home_for(g.user["role"]))
    return check


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(home_for(g.user["role"]))
    if request.method == "POST":
        u = get_db().execute("SELECT * FROM users WHERE username=?", (request.form.get("username", "").strip(),)).fetchone()
        if not u or not check_password_hash(u["password_hash"], request.form.get("password", "")):
            flash("Username atau password salah.", "err")
        elif not u["is_active"]:
            flash("Akun Anda dinonaktifkan. Hubungi admin.", "err")
        else:
            session.clear(); session["uid"] = u["id"]; session.permanent = bool(request.form.get("remember")); csrf_token()
            return redirect(home_for(u["role"]))
    return render_template("login.html")


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
