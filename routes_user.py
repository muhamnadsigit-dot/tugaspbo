"""Antarmuka User (mobile Android): scan barcode, ajukan surat, pantau status."""
import json
from flask import Blueprint, render_template, request, redirect, url_for, g, flash, jsonify, abort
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
    rows = get_db().execute("SELECT * FROM loan_requests WHERE user_id=? ORDER BY id DESC LIMIT 5", (g.user["id"],)).fetchall()
    return render_template("user/home.html", loans=rows)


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
    rows = get_db().execute("SELECT * FROM loan_requests WHERE user_id=? ORDER BY id DESC", (g.user["id"],)).fetchall()
    return render_template("user/loans.html", loans=rows)


def _own(lid):
    db = get_db()
    loan = db.execute("SELECT * FROM loan_requests WHERE id=? AND user_id=?", (lid, g.user["id"])).fetchone()
    if not loan:
        abort(404)
    items = db.execute("SELECT li.*, i.name, i.code FROM loan_items li JOIN items i ON i.id=li.item_id WHERE loan_id=?", (lid,)).fetchall()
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
