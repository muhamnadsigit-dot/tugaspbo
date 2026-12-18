"""Ekspor data peminjaman ke Excel (.xlsx) dengan filter status & rentang tanggal pinjam."""
from io import BytesIO
from collections import defaultdict
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
import utils
from loans import COND_LABEL, STATUS_LABEL

HEAD = ["No", "Nomor Surat", "Peminjam", "Divisi", "Keperluan", "Kode Barang", "Nama Barang", "Jumlah",
        "Tanggal Pinjam", "Tenggat Kembali", "Tanggal Kembali Aktual", "Status", "Keterlambatan (hari)", "Kondisi Pengembalian"]


def build_xlsx(db, status="", date_from="", date_to=""):
    where, args = [], []
    if status:
        where.append("lr.status=?"); args.append(status)
    if date_from:
        where.append("lr.loan_date>=?"); args.append(date_from)
    if date_to:
        where.append("lr.loan_date<=?"); args.append(date_to)
    sql = """SELECT lr.*, u.full_name, li.id AS li_id, li.qty, i.code, i.name AS item_name
             FROM loan_requests lr JOIN users u ON u.id=lr.user_id
             JOIN loan_items li ON li.loan_id=lr.id JOIN items i ON i.id=li.item_id""" \
          + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY lr.loan_date DESC, lr.id DESC, i.name"
    rows = db.execute(sql, args).fetchall()
    conds = defaultdict(list)
    for r in db.execute("SELECT loan_item_id, condition, SUM(qty) q FROM return_logs GROUP BY loan_item_id, condition"):
        conds[r["loan_item_id"]].append(f"{COND_LABEL[r['condition']]}: {r['q']}")
    today = utils.now().date()

    wb = Workbook(); ws = wb.active; ws.title = "Data Peminjaman"
    ws.append(HEAD)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E78")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for n, r in enumerate(rows, 1):
        from datetime import datetime as _dt
        due = _dt.strptime(r["due_date"], "%Y-%m-%d").date()
        late_days, label = 0, STATUS_LABEL[r["status"]]
        if r["status"] == "approved" and due < today:
            late_days, label = (today - due).days, "Terlambat"
        elif r["status"] == "returned" and r["returned_at"] and r["returned_at"] > r["due_date"]:
            late_days = (_dt.strptime(r["returned_at"], "%Y-%m-%d").date() - due).days
            label = "Dikembalikan (Terlambat)"
        ws.append([n, r["ticket_no"], r["full_name"], r["division"], r["purpose"], r["code"], r["item_name"], r["qty"],
                   r["loan_date"], r["due_date"], r["returned_at"] or "", label, late_days, "; ".join(conds.get(r["li_id"], []))])
    for i, w in enumerate([5, 20, 20, 18, 30, 12, 26, 8, 14, 14, 18, 24, 12, 34], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
    buf = BytesIO(); wb.save(buf); buf.seek(0)
    return buf
