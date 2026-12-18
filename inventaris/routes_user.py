"""Antarmuka User (mobile Android): beranda, daftar barang, scan, ajukan, riwayat, profil."""
import json
from flask import Blueprint, render_template, request, redirect, url_for, g, flash, jsonify, abort
from werkzeug.security import check_password_hash, generate_password_hash
from db import get_db
import loans, auth, utils
from loans import LoanError

bp = Blueprint("user", __name__, url_prefix="/m")
bp.before_request(auth.require_role("user"))


def _item_json(it):
    return {"code": it["code"], "name": it["name"], "category": it["category"], "description": it["description"],
            "condition": it["condition"], "available": it["available_qty"], "total": it["total_qty"]}


@bp.get("/")
def home():
    db, uid = get_db(), g.user["id"]
    st = {"total": db.execute("SELECT COUNT(*) FROM items WHERE is_active=1").fetchone()[0],
          "aktif": db.execute("SELECT COUNT(*) FROM loan_requests WHERE user_id=? AND status='approved'", (uid,)).fetchone()[0],
          "bulan": db.execute("SELECT COUNT(*) FROM loan_requests WHERE user_id=? AND created_at LIKE ?", (uid, utils.today_str()[:7] + "%")).fetchone()[0]}
    popular = db.execute("""SELECT i.*, COALESCE(SUM(CASE WHEN lr.id IS NOT NULL THEN li.qty ELSE 0 END),0) n FROM items i
        LEFT JOIN loan_items li ON li.item_id=i.id LEFT JOIN loan_requests lr ON lr.id=li.loan_id AND lr.status IN ('approved','returned')
        WHERE i.is_active=1 GROUP BY i.id ORDER BY n DESC, i.name LIMIT 3""").fetchall()
    return render_template("user/home.html", st=st, popular=popular)


@bp.get("/items")
def items():
    q = request.args.get("q", "").strip()
    like = f"%{q}%"
    rows = get_db().execute("SELECT * FROM items WHERE is_active=1 AND (name LIKE ? OR code LIKE ? OR category LIKE ?) ORDER BY name",
                            (like, like, like)).fetchall()
    return render_template("user/items.html", items=rows, q=q)


@bp.get("/items/<code>")
def item_detail(code):
    it = get_db().execute("SELECT * FROM items WHERE code=? AND is_active=1", (code.strip().upper(),)).fetchone()
    if not it:
        abort(404, "Barang tidak ditemukan.")
    return render_template("user/item.html", i=it)


@bp.get("/scan")
def scan():
    return render_template("user/scan.html")


@bp.get("/api/item/<code>")
def api_item(code):
    it = get_db().execute("SELECT * FROM items WHERE code=? AND is_active=1", (code.strip().upper(),)).fetchone()
    if not it:
        return jsonify(ok=False, error=f"Barang dengan kode '{code.strip()}' tidak ditemukan."), 404
    return jsonify(ok=True, item=_item_json(it))


@bp.get("/api/items")
def api_items():
    q = f"%{request.args.get('q', '').strip()}%"
    rows = get_db().execute("SELECT * FROM items WHERE is_active=1 AND (name LIKE ? OR code LIKE ? OR category LIKE ?) ORDER BY name LIMIT 15",
                            (q, q, q)).fetchall()
    return jsonify(ok=True, items=[_item_json(r) for r in rows])


@bp.route("/request", methods=["GET", "POST"])
def request_loan():
    if request.method == "POST":
        try:
            cart = json.loads(request.form.get("cart_json") or "[]")
            if not isinstance(cart, list):
                raise ValueError
        except ValueError:
            cart = []
        try:
            lid = loans.create_loan(get_db(), g.user, request.form, cart, request.files.get("letter_file"))
            flash("Pengajuan terkirim ke admin.", "ok")
            return redirect(url_for("user.detail", lid=lid, new=1))
        except LoanError as e:
            flash(str(e), "err")
        return render_template("user/request.html", form=request.form, today=utils.today_str())
    return render_template("user/request.html", form={}, today=utils.today_str())


@bp.get("/loans")
def my_loans():
    rows = get_db().execute("""SELECT lr.*, GROUP_CONCAT(i.name || ' ×' || li.qty, ', ') AS items_txt, MIN(i.category) AS cat
        FROM loan_requests lr JOIN loan_items li ON li.loan_id=lr.id JOIN items i ON i.id=li.item_id
        WHERE lr.user_id=? GROUP BY lr.id ORDER BY lr.id DESC""", (g.user["id"],)).fetchall()
    return render_template("user/loans.html", loans=rows)


def _own(lid):
    db = get_db()
    loan = db.execute("SELECT * FROM loan_requests WHERE id=? AND user_id=?", (lid, g.user["id"])).fetchone()
    if not loan:
        abort(404)
    items = db.execute("SELECT li.*, i.name, i.code, i.category FROM loan_items li JOIN items i ON i.id=li.item_id WHERE loan_id=?", (lid,)).fetchall()
    return loan, items


@bp.get("/loans/<int:lid>")
def detail(lid):
    loan, items = _own(lid)
    return render_template("user/detail.html", l=loan, items=items)


@bp.post("/loans/<int:lid>/cancel")
def cancel(lid):
    _own(lid)
    try:
        loans.cancel_by_user(get_db(), lid, g.user["id"]); flash("Pengajuan dibatalkan.", "ok")
    except LoanError as e:
        flash(str(e), "err")
    return redirect(url_for("user.detail", lid=lid))


@bp.route("/profile", methods=["GET", "POST"])
def profile():
    if request.method == "POST":
        f = request.form
        if not check_password_hash(g.user["password_hash"], f.get("old", "")):
            flash("Password lama salah.", "err")
        elif len(f.get("new", "")) < 6:
            flash("Password baru minimal 6 karakter.", "err")
        elif f.get("new") != f.get("new2"):
            flash("Konfirmasi password tidak sama.", "err")
        else:
            get_db().execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(f["new"]), g.user["id"]))
            flash("Password berhasil diganti.", "ok")
        return redirect(url_for("user.profile"))
    return render_template("user/profile.html")
