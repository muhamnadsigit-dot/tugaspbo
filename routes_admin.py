"""Dashboard Admin (PC): stok, peminjaman, persetujuan, pengembalian, barang, barcode, Excel, user."""
import sqlite3
from flask import Blueprint, render_template, request, redirect, url_for, g, flash, abort, Response, send_file
from werkzeug.security import generate_password_hash
from db import get_db
import loans, auth, utils, barcodes, exports
from loans import LoanError, CONDS

bp = Blueprint("admin", __name__, url_prefix="/admin")
bp.before_request(auth.require_role("admin"))

BORROWED_SQL = """(SELECT COALESCE(SUM(li.qty-li.returned_qty),0) FROM loan_items li
                   JOIN loan_requests lr ON lr.id=li.loan_id WHERE li.item_id=i.id AND lr.status='approved')"""


@bp.get("/")
def dashboard():
    db, today = get_db(), utils.today_str()
    stats = {
        "jenis": db.execute("SELECT COUNT(*) FROM items WHERE is_active=1").fetchone()[0],
        "tersedia": db.execute("SELECT COALESCE(SUM(available_qty),0) FROM items WHERE is_active=1").fetchone()[0],
        "dipinjam": db.execute("SELECT COALESCE(SUM(li.qty-li.returned_qty),0) FROM loan_items li JOIN loan_requests lr ON lr.id=li.loan_id WHERE lr.status='approved'").fetchone()[0],
        "pending": db.execute("SELECT COUNT(*) FROM loan_requests WHERE status='pending'").fetchone()[0],
        "terlambat": db.execute("SELECT COUNT(*) FROM loan_requests WHERE status='approved' AND due_date<?", (today,)).fetchone()[0],
    }
    stock = db.execute(f"SELECT i.*, {BORROWED_SQL} AS borrowed FROM items i WHERE is_active=1 ORDER BY name").fetchall()
    base = """SELECT lr.*, u.full_name, GROUP_CONCAT(i.name || ' ×' || (li.qty-li.returned_qty), ', ') AS items_txt
              FROM loan_requests lr JOIN users u ON u.id=lr.user_id JOIN loan_items li ON li.loan_id=lr.id
              JOIN items i ON i.id=li.item_id WHERE lr.status=? GROUP BY lr.id ORDER BY """
    active = db.execute(base + "lr.due_date", ("approved",)).fetchall()
    pending = db.execute(base + "lr.id", ("pending",)).fetchall()
    return render_template("admin/dashboard.html", stats=stats, stock=stock, active=active, pending=pending)


@bp.get("/loans")
def loan_list():
    st, df, dt = request.args.get("status", ""), request.args.get("from", ""), request.args.get("to", "")
    where, args = [], []
    if st == "overdue":
        where.append("lr.status='approved' AND lr.due_date<?"); args.append(utils.today_str())
    elif st:
        where.append("lr.status=?"); args.append(st)
    if df: where.append("lr.loan_date>=?"); args.append(df)
    if dt: where.append("lr.loan_date<=?"); args.append(dt)
    rows = get_db().execute("SELECT lr.*, u.full_name FROM loan_requests lr JOIN users u ON u.id=lr.user_id"
                            + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY lr.id DESC", args).fetchall()
    return render_template("admin/loans.html", loans=rows, st=st, df=df, dt=dt)


@bp.get("/export.xlsx")
def export():
    st = request.args.get("status", "")
    buf = exports.build_xlsx(get_db(), "" if st == "overdue" else st, request.args.get("from", ""), request.args.get("to", ""))
    return send_file(buf, as_attachment=True, download_name=f"peminjaman_{utils.now():%Y%m%d_%H%M}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@bp.get("/loans/<int:lid>")
def loan_detail(lid):
    db = get_db()
    l = db.execute("SELECT lr.*, u.full_name, u.username FROM loan_requests lr JOIN users u ON u.id=lr.user_id WHERE lr.id=?", (lid,)).fetchone()
    if not l: abort(404)
    items = db.execute("SELECT li.*, i.name, i.code, i.available_qty FROM loan_items li JOIN items i ON i.id=li.item_id WHERE loan_id=?", (lid,)).fetchall()
    logs = db.execute("SELECT r.*, i.name FROM return_logs r JOIN items i ON i.id=r.item_id WHERE loan_id=? ORDER BY r.id", (lid,)).fetchall()
    return render_template("admin/loan_detail.html", l=l, items=items, logs=logs)


@bp.post("/loans/<int:lid>/<action>")
def loan_action(lid, action):
    db, note = get_db(), request.form.get("note", "")
    try:
        if action == "approve":
            loans.approve(db, lid, g.user["id"], note); flash("Disetujui. Stok barang telah dikurangi.", "ok")
        elif action == "reject":
            loans.reject(db, lid, g.user["id"], note); flash("Pengajuan ditolak.", "ok")
        elif action == "cancel":
            loans.cancel_approved(db, lid, g.user["id"], note); flash("Peminjaman dibatalkan; stok dikembalikan.", "ok")
        elif action == "return":
            entries = {}
            for li in db.execute("SELECT id FROM loan_items WHERE loan_id=?", (lid,)):
                entries[li["id"]] = {c: _int(request.form.get(f"r_{li['id']}_{c}")) for c in CONDS}
            loans.process_return(db, lid, g.user["id"], entries, note); flash("Pengembalian dicatat.", "ok")
        else:
            abort(404)
    except LoanError as e:
        flash(str(e), "err")
    return redirect(url_for("admin.loan_detail", lid=lid))


def _int(v):
    try: return int(v or 0)
    except ValueError: raise LoanError("Jumlah pengembalian harus berupa angka.")


# ---------- Barang & barcode ----------
@bp.get("/items")
def items():
    rows = get_db().execute(f"SELECT i.*, {BORROWED_SQL} AS borrowed FROM items i ORDER BY is_active DESC, name").fetchall()
    return render_template("admin/items.html", items=rows)


def _form_item():
    f = request.form
    try:
        total = int(f.get("total_qty", ""))
    except ValueError:
        raise LoanError("Jumlah total harus berupa angka.")
    if total < 0: raise LoanError("Jumlah total tidak boleh negatif.")
    if not f.get("name", "").strip(): raise LoanError("Nama barang wajib diisi.")
    return {"code": barcodes.normalize(f.get("code")), "name": f["name"].strip(), "category": f.get("category", "").strip(),
            "description": f.get("description", "").strip(), "condition": f.get("condition", "Baik").strip() or "Baik",
            "total_qty": total, "is_active": 1 if f.get("is_active", "1") == "1" else 0}


@bp.route("/items/new", methods=["GET", "POST"])
def item_new():
    db = get_db()
    if request.method == "POST":
        try:
            d = _form_item()
            d["code"] = d["code"] or barcodes.next_code(db)
            if not barcodes.valid(d["code"]):
                raise LoanError("Kode barang 3-32 karakter: huruf/angka/titik/strip/underscore.")
            loans.save_item(db, None, d); barcodes.save(d["code"])
            flash(f"Barang {d['code']} ditambahkan.", "ok")
            return redirect(url_for("admin.items"))
        except sqlite3.IntegrityError:
            flash("Kode barang sudah dipakai.", "err")
        except LoanError as e:
            flash(str(e), "err")
        return render_template("admin/item_form.html", it=request.form, new=True)
    return render_template("admin/item_form.html", it={"code": barcodes.next_code(db), "condition": "Baik", "is_active": 1, "total_qty": 1}, new=True)


@bp.route("/items/<int:iid>/edit", methods=["GET", "POST"])
def item_edit(iid):
    db = get_db()
    it = db.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone()
    if not it: abort(404)
    if request.method == "POST":
        try:
            d = _form_item(); loans.save_item(db, iid, d)
            flash("Barang diperbarui.", "ok"); return redirect(url_for("admin.items"))
        except LoanError as e:
            flash(str(e), "err")
        return render_template("admin/item_form.html", it={**dict(it), **request.form}, new=False, iid=iid)
    return render_template("admin/item_form.html", it=it, new=False, iid=iid)


@bp.post("/items/<int:iid>/delete")
def item_delete(iid):
    db = get_db()
    it = db.execute("SELECT code FROM items WHERE id=?", (iid,)).fetchone()
    if not it: abort(404)
    try:
        db.execute("DELETE FROM items WHERE id=?", (iid,)); barcodes.remove(it["code"]); flash("Barang dihapus.", "ok")
    except sqlite3.IntegrityError:
        flash("Barang sudah punya riwayat peminjaman; nonaktifkan saja lewat Edit.", "err")
    return redirect(url_for("admin.items"))


@bp.get("/items/<code>/barcode.svg")
def barcode_img(code):
    code = barcodes.normalize(code)
    if not get_db().execute("SELECT 1 FROM items WHERE code=?", (code,)).fetchone(): abort(404)
    p = barcodes.path_for(code)
    svg = p.read_bytes() if p.exists() else barcodes.save(code).read_bytes()
    h = {"Content-Disposition": f'attachment; filename="{code}.svg"'} if request.args.get("download") else {}
    return Response(svg, mimetype="image/svg+xml", headers=h)


@bp.get("/labels")
def labels():
    only = request.args.get("code")
    rows = get_db().execute("SELECT code,name FROM items WHERE is_active=1" + (" AND code=?" if only else "") + " ORDER BY name",
                            (barcodes.normalize(only),) if only else ()).fetchall()
    return render_template("admin/labels.html", items=rows)


# ---------- Pengguna ----------
@bp.route("/users", methods=["GET", "POST"])
def users():
    db = get_db()
    if request.method == "POST":
        f, act = request.form, request.form.get("act")
        try:
            if act == "create":
                if len(f.get("password", "")) < 6: raise LoanError("Password minimal 6 karakter.")
                if f.get("role") not in ("admin", "user"): raise LoanError("Peran tidak valid.")
                db.execute("INSERT INTO users(username,full_name,division,password_hash,role,created_at) VALUES(?,?,?,?,?,?)",
                           (f["username"].strip(), f["full_name"].strip(), f.get("division", "").strip(),
                            generate_password_hash(f["password"]), f["role"], utils.now_str()))
            elif act == "toggle":
                uid = int(f["uid"])
                if uid == g.user["id"]: raise LoanError("Tidak bisa menonaktifkan akun sendiri.")
                db.execute("UPDATE users SET is_active=1-is_active WHERE id=?", (uid,))
            elif act == "reset":
                if len(f.get("password", "")) < 6: raise LoanError("Password minimal 6 karakter.")
                db.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(f["password"]), int(f["uid"])))
            flash("Tersimpan.", "ok")
        except sqlite3.IntegrityError:
            flash("Username sudah dipakai.", "err")
        except (LoanError, KeyError, ValueError) as e:
            flash(str(e) if isinstance(e, LoanError) else "Data tidak lengkap.", "err")
        return redirect(url_for("admin.users"))
    return render_template("admin/users.html", users=db.execute("SELECT * FROM users ORDER BY role, username").fetchall())
