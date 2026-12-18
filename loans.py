"""Logika peminjaman. Semua perubahan status + stok berjalan dalam SATU transaksi atomik.

Aturan stok:
- Pengajuan (pending)  : stok belum berubah; hanya divalidasi (qty <= stok tersedia).
- Disetujui Admin      : stok tersedia DIKURANGI (dikunci) - divalidasi ulang di dalam transaksi.
- Ditolak / dibatalkan user (saat pending): stok tidak berubah (belum pernah dikurangi).
- Dibatalkan Admin (saat sudah disetujui, belum ada pengembalian): stok DIKEMBALIKAN.
- Pengembalian         : Baik & Rusak Ringan menambah stok tersedia; Rusak Berat -> damaged_qty; Hilang -> lost_qty.
"""
from datetime import datetime
from db import transaction
import letters, utils

CONDS = ("baik", "rusak_ringan", "rusak_berat", "hilang")
COND_LABEL = {"baik": "Baik", "rusak_ringan": "Rusak Ringan", "rusak_berat": "Rusak Berat", "hilang": "Hilang"}
STATUS_LABEL = {"pending": "Menunggu", "approved": "Disetujui / Dipinjam", "rejected": "Ditolak",
                "cancelled": "Dibatalkan", "returned": "Dikembalikan"}


class LoanError(Exception):
    pass


def _date(s, label):
    try:
        return datetime.strptime(s or "", "%Y-%m-%d").date()
    except ValueError:
        raise LoanError(f"{label} tidak valid (format YYYY-MM-DD).")


def parse_cart(cart):
    merged = {}
    for r in cart or []:
        code = str(r.get("code", "")).strip().upper()
        try:
            q = int(r.get("qty"))
        except (TypeError, ValueError):
            raise LoanError(f"Jumlah untuk {code or 'barang'} tidak valid.")
        if q <= 0:
            raise LoanError(f"Jumlah untuk {code} harus lebih dari 0.")
        merged[code] = merged.get(code, 0) + q
    if not merged:
        raise LoanError("Daftar barang masih kosong. Scan atau pilih barang terlebih dahulu.")
    return merged


def create_loan(db, user, form, cart, letter_file):
    purpose = form.get("purpose", "").strip()
    pic = form.get("pic_name", "").strip()
    division = form.get("division", "").strip()
    if not purpose:
        raise LoanError("Keperluan/kegiatan wajib diisi.")
    if not pic:
        raise LoanError("Penanggung jawab wajib diisi.")
    ld, dd = _date(form.get("loan_date"), "Tanggal pinjam"), _date(form.get("due_date"), "Rencana tanggal kembali")
    if dd < ld:
        raise LoanError("Tanggal kembali tidak boleh lebih awal dari tanggal pinjam.")
    text = form.get("letter_text", "").strip()
    has_file = bool(letter_file and letter_file.filename)
    if not text and not has_file:
        raise LoanError("Surat peminjaman wajib diisi atau diunggah.")
    merged = parse_cart(cart)
    try:
        stored = letters.save_letter(letter_file) if has_file else None
    except letters.UploadError as e:
        raise LoanError(str(e))
    try:
        with transaction(db):
            rows = []
            for code, q in merged.items():
                it = db.execute("SELECT * FROM items WHERE code=?", (code,)).fetchone()
                if not it or not it["is_active"]:
                    raise LoanError(f"Barang dengan kode {code} tidak ditemukan.")
                if q > it["available_qty"]:
                    raise LoanError(f"Jumlah {it['name']} ({q}) melebihi stok tersedia ({it['available_qty']}).")
                rows.append((it["id"], q))
            lid = db.execute(
                """INSERT INTO loan_requests(ticket_no,user_id,purpose,division,pic_name,loan_date,due_date,
                   letter_text,letter_file,created_at) VALUES('TMP',?,?,?,?,?,?,?,?,?)""",
                (user["id"], purpose, division, pic, ld.isoformat(), dd.isoformat(), text, stored, utils.now_str())).lastrowid
            db.execute("UPDATE loan_requests SET ticket_no=? WHERE id=?",
                       (f"PJM/{utils.now():%Y/%m}/{lid:04d}", lid))
            db.executemany("INSERT INTO loan_items(loan_id,item_id,qty) VALUES(?,?,?)",
                           [(lid, i, q) for i, q in rows])
        return lid
    except BaseException:
        letters.remove(stored)
        raise


def _loan(db, lid, *statuses):
    loan = db.execute("SELECT * FROM loan_requests WHERE id=?", (lid,)).fetchone()
    if not loan:
        raise LoanError("Pengajuan tidak ditemukan.")
    if loan["status"] not in statuses:
        raise LoanError(f"Aksi tidak dapat dilakukan pada status '{STATUS_LABEL[loan['status']]}'.")
    return loan


def approve(db, lid, admin_id, note=""):
    with transaction(db):
        _loan(db, lid, "pending")
        for li in db.execute("SELECT li.*, i.name FROM loan_items li JOIN items i ON i.id=li.item_id WHERE loan_id=?", (lid,)).fetchall():
            cur = db.execute("UPDATE items SET available_qty=available_qty-? WHERE id=? AND is_active=1 AND available_qty>=?",
                             (li["qty"], li["item_id"], li["qty"]))
            if cur.rowcount == 0:     # -> rollback seluruh transaksi
                raise LoanError(f"Stok '{li['name']}' tidak mencukupi atau barang nonaktif. Persetujuan dibatalkan.")
        db.execute("UPDATE loan_requests SET status='approved',admin_note=?,decided_by=?,decided_at=? WHERE id=?",
                   (note.strip(), admin_id, utils.now_str(), lid))


def reject(db, lid, admin_id, note):
    if not note.strip():
        raise LoanError("Catatan alasan penolakan wajib diisi.")
    with transaction(db):
        _loan(db, lid, "pending")
        db.execute("UPDATE loan_requests SET status='rejected',admin_note=?,decided_by=?,decided_at=? WHERE id=?",
                   (note.strip(), admin_id, utils.now_str(), lid))


def cancel_by_user(db, lid, user_id):
    with transaction(db):
        loan = _loan(db, lid, "pending")
        if loan["user_id"] != user_id:
            raise LoanError("Anda tidak berhak membatalkan pengajuan ini.")
        db.execute("UPDATE loan_requests SET status='cancelled',admin_note='Dibatalkan oleh peminjam',decided_at=? WHERE id=?",
                   (utils.now_str(), lid))


def cancel_approved(db, lid, admin_id, note):
    """Admin membatalkan peminjaman yang sudah disetujui -> stok dikembalikan."""
    if not note.strip():
        raise LoanError("Catatan alasan pembatalan wajib diisi.")
    with transaction(db):
        _loan(db, lid, "approved")
        if db.execute("SELECT 1 FROM loan_items WHERE loan_id=? AND returned_qty>0", (lid,)).fetchone():
            raise LoanError("Sudah ada barang yang dikembalikan; selesaikan lewat proses pengembalian.")
        for li in db.execute("SELECT * FROM loan_items WHERE loan_id=?", (lid,)).fetchall():
            db.execute("UPDATE items SET available_qty=available_qty+? WHERE id=?", (li["qty"], li["item_id"]))
        db.execute("UPDATE loan_requests SET status='cancelled',admin_note=?,decided_by=?,decided_at=? WHERE id=?",
                   (note.strip(), admin_id, utils.now_str(), lid))


def process_return(db, lid, admin_id, entries, note=""):
    """entries: {loan_item_id: {'baik':n,'rusak_ringan':n,'rusak_berat':n,'hilang':n}} (boleh sebagian)."""
    with transaction(db):
        _loan(db, lid, "approved")
        total = 0
        for li in db.execute("SELECT * FROM loan_items WHERE loan_id=?", (lid,)).fetchall():
            e = entries.get(li["id"], {})
            if any(e.get(c, 0) < 0 for c in CONDS):
                raise LoanError("Jumlah pengembalian tidak boleh negatif.")
            s = sum(e.get(c, 0) for c in CONDS)
            if s > li["qty"] - li["returned_qty"]:
                raise LoanError("Jumlah pengembalian melebihi sisa yang dipinjam.")
            if s == 0:
                continue
            total += s
            db.execute("UPDATE items SET available_qty=available_qty+?, damaged_qty=damaged_qty+?, lost_qty=lost_qty+? WHERE id=?",
                       (e.get("baik", 0) + e.get("rusak_ringan", 0), e.get("rusak_berat", 0), e.get("hilang", 0), li["item_id"]))
            db.execute("UPDATE loan_items SET returned_qty=returned_qty+? WHERE id=?", (s, li["id"]))
            for c in CONDS:
                if e.get(c, 0) > 0:
                    db.execute("INSERT INTO return_logs(loan_id,loan_item_id,item_id,qty,condition,note,processed_by,returned_at) VALUES(?,?,?,?,?,?,?,?)",
                               (lid, li["id"], li["item_id"], e[c], c, note.strip(), admin_id, utils.now_str()))
        if total == 0:
            raise LoanError("Isi jumlah pengembalian minimal untuk satu barang.")
        if db.execute("SELECT COUNT(*) FROM loan_items WHERE loan_id=? AND returned_qty<qty", (lid,)).fetchone()[0] == 0:
            db.execute("UPDATE loan_requests SET status='returned',returned_at=? WHERE id=?", (utils.today_str(), lid))


def save_item(db, item_id, data):
    """Tambah (item_id None) / ubah barang. total_qty = tersedia + dipinjam + rusak berat + hilang."""
    with transaction(db):
        if item_id is None:
            db.execute("""INSERT INTO items(code,name,category,description,condition,total_qty,available_qty,created_at)
                          VALUES(?,?,?,?,?,?,?,?)""",
                       (data["code"], data["name"], data["category"], data["description"], data["condition"],
                        data["total_qty"], data["total_qty"], utils.now_str()))
            return
        it = db.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        borrowed = db.execute("""SELECT COALESCE(SUM(li.qty-li.returned_qty),0) FROM loan_items li
                                 JOIN loan_requests lr ON lr.id=li.loan_id WHERE li.item_id=? AND lr.status='approved'""",
                              (item_id,)).fetchone()[0]
        avail = data["total_qty"] - borrowed - it["damaged_qty"] - it["lost_qty"]
        if avail < 0:
            raise LoanError(f"Total tidak boleh kurang dari {borrowed + it['damaged_qty'] + it['lost_qty']} "
                            f"(sedang dipinjam {borrowed}, rusak berat {it['damaged_qty']}, hilang {it['lost_qty']}).")
        db.execute("""UPDATE items SET name=?,category=?,description=?,condition=?,total_qty=?,available_qty=?,is_active=? WHERE id=?""",
                   (data["name"], data["category"], data["description"], data["condition"], data["total_qty"], avail,
                    data["is_active"], item_id))
