"""Uji alur end-to-end: python -m unittest discover -s tests"""
import io, json, os, re, sys, tempfile, unittest
from pathlib import Path
tmp = tempfile.mkdtemp()
os.environ.update(INV_DB=f"{tmp}/t.db", INV_DATA=tmp, INV_STORAGE=f"{tmp}/st")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app as appmod, db as dbm, openpyxl

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50


class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = appmod.app

    def client(self, u, p):
        c = self.app.test_client()
        tok = re.search(r'name="csrf_token" value="(\w+)"', c.get("/login").text).group(1)
        r = c.post("/login", data={"username": u, "password": p, "csrf_token": tok})
        self.assertEqual(r.status_code, 302)
        page = "/m/profile" if u == "user" else r.headers["Location"]
        c.tok = re.search(r'name="csrf_token" value="(\w+)"', c.get(page).text).group(1)
        return c

    def q(self, sql, *a):
        c = dbm.connect(); r = c.execute(sql, a).fetchall(); c.close(); return r

    def stock(self, code="ITM-0002"):
        return self.q("SELECT available_qty,damaged_qty,lost_qty FROM items WHERE code=?", code)[0]

    def submit(self, u, cart, due="2026-12-25", loan="2026-12-18", **kw):
        d = {"purpose": "Rapat", "pic_name": "Budi", "division": "Acara", "loan_date": loan, "due_date": due,
             "letter_text": "Mohon izin pinjam.", "cart_json": json.dumps(cart), "csrf_token": u.tok}
        d.update(kw)
        return u.post("/m/request", data=d, follow_redirects=False)

    def test_full_flow(self):
        u, a = self.client("user", "user123"), self.client("admin", "admin123")
        self.assertEqual(u.get("/admin/").status_code, 302)               # pemisahan peran
        self.assertEqual(u.get("/m/api/item/NOPE").status_code, 404)      # kode tidak ditemukan
        self.assertIn("melebihi stok", self.submit(u, [{"code": "ITM-0002", "qty": 99}]).text)
        self.assertIn("tidak boleh lebih awal", self.submit(u, [{"code": "ITM-0002", "qty": 1}], due="2026-12-01").text)
        self.assertIn("wajib diisi atau diunggah", self.submit(u, [{"code": "ITM-0002", "qty": 1}], letter_text="").text)
        self.assertIn("tidak didukung", self.submit(u, [{"code": "ITM-0002", "qty": 1}], letter_text="", letter_file=(io.BytesIO(b"x"), "a.exe")).text)
        self.assertIn("tidak sesuai", self.submit(u, [{"code": "ITM-0002", "qty": 1}], letter_text="", letter_file=(io.BytesIO(b"nope"), "a.png")).text)
        r = self.submit(u, [{"code": "ITM-0002", "qty": 3}, {"code": "ITM-0001", "qty": 1}], letter_text="", letter_file=(io.BytesIO(PNG), "s.png"))
        self.assertEqual(r.status_code, 302); lid = int(r.headers["Location"].split("/loans/")[1].split("?")[0])
        self.assertEqual(self.stock()[0], 5)                               # pending: stok belum berubah
        self.assertEqual(a.post(f"/admin/loans/{lid}/approve", data={"csrf_token": a.tok}).status_code, 302)
        self.assertEqual(self.stock()[0], 2)                               # disetujui: stok dikurangi
        # dua pengajuan bersaing -> persetujuan kedua gagal & rollback total
        r2 = self.submit(u, [{"code": "ITM-0002", "qty": 2}, {"code": "ITM-0003", "qty": 1}]); lid2 = int(r2.headers["Location"].split("/loans/")[1].split("?")[0])
        self.submit(u, [{"code": "ITM-0002", "qty": 2}])
        a.post(f"/admin/loans/{lid2}/approve", data={"csrf_token": a.tok})
        self.assertEqual(self.stock()[0], 0)
        lid3 = self.q("SELECT MAX(id) m FROM loan_requests")[0]["m"]
        a.post(f"/admin/loans/{lid3}/approve", data={"csrf_token": a.tok})
        self.assertEqual(self.q("SELECT status FROM loan_requests WHERE id=?", lid3)[0][0], "pending")
        self.assertEqual(self.stock()[0], 0)
        # tolak butuh alasan
        a.post(f"/admin/loans/{lid3}/reject", data={"csrf_token": a.tok, "note": ""})
        self.assertEqual(self.q("SELECT status FROM loan_requests WHERE id=?", lid3)[0][0], "pending")
        a.post(f"/admin/loans/{lid3}/reject", data={"csrf_token": a.tok, "note": "stok habis"})
        self.assertEqual(self.q("SELECT status FROM loan_requests WHERE id=?", lid3)[0][0], "rejected")
        # keterlambatan (tenggat sudah lewat) tampil di dashboard
        self.assertIn("Terlambat", a.get("/admin/").text)
        # pengembalian parsial dgn kondisi campuran
        li = self.q("SELECT li.id FROM loan_items li JOIN items i ON i.id=li.item_id WHERE loan_id=? AND code='ITM-0002'", lid)[0][0]
        li1 = self.q("SELECT li.id FROM loan_items li JOIN items i ON i.id=li.item_id WHERE loan_id=? AND code='ITM-0001'", lid)[0][0]
        f = {"csrf_token": a.tok, f"r_{li}_baik": 1, f"r_{li}_rusak_ringan": 1, f"r_{li}_rusak_berat": 1, f"r_{li}_hilang": 0,
             f"r_{li1}_baik": 0, f"r_{li1}_rusak_ringan": 0, f"r_{li1}_rusak_berat": 0, f"r_{li1}_hilang": 1}
        a.post(f"/admin/loans/{lid}/return", data=f)
        self.assertEqual(tuple(self.stock()), (2, 1, 0))                   # 0 + baik1 + ringan1; berat -> rusak
        self.assertEqual(self.q("SELECT status FROM loan_requests WHERE id=?", lid)[0][0], "returned")
        self.assertEqual(self.q("SELECT lost_qty FROM items WHERE code='ITM-0001'")[0][0], 1)
        # kelebihan pengembalian ditolak
        a.post(f"/admin/loans/{lid2}/return", data={"csrf_token": a.tok, f"r_{self.q('SELECT id FROM loan_items WHERE loan_id=? LIMIT 1', lid2)[0][0]}_baik": 99})
        self.assertEqual(self.q("SELECT status FROM loan_requests WHERE id=?", lid2)[0][0], "approved")
        # lampiran: hanya pemilik/admin
        name = self.q("SELECT letter_file FROM loan_requests WHERE id=?", lid)[0][0]
        self.assertEqual(a.get(f"/files/letters/{name}").status_code, 200)
        self.assertEqual(u.get(f"/files/letters/{name}").status_code, 200)
        # CSRF
        self.assertEqual(a.post(f"/admin/loans/{lid2}/cancel", data={"note": "x"}).status_code, 400)
        # batal admin mengembalikan stok
        a.post(f"/admin/loans/{lid2}/cancel", data={"csrf_token": a.tok, "note": "batal"})
        self.assertEqual(self.stock()[0], 4)
        # barcode & excel
        self.assertEqual(a.get("/admin/items/ITM-0001/barcode.svg").mimetype, "image/svg+xml")
        r = a.get("/admin/export.xlsx?status=returned"); ws = openpyxl.load_workbook(io.BytesIO(r.data)).active
        rows = list(ws.iter_rows(values_only=True)); self.assertEqual(len(rows), 3)
        self.assertIn("Baik: 1", rows[1][-1] + rows[2][-1]); print(rows[0]); print(rows[1])

    def test_inactive_and_item_crud(self):
        a = self.client("admin", "admin123")
        a.post("/admin/users", data={"csrf_token": a.tok, "act": "create", "username": "x", "full_name": "X", "password": "secret1", "role": "user"})
        uid = self.q("SELECT id FROM users WHERE username='x'")[0][0]
        a.post("/admin/users", data={"csrf_token": a.tok, "act": "toggle", "uid": uid})
        c = self.app.test_client(); tok = re.search(r'value="(\w+)"', c.get("/login").text).group(1)
        self.assertIn("dinonaktifkan", c.post("/login", data={"username": "x", "password": "secret1", "csrf_token": tok}).text)
        a.post("/admin/items/new", data={"csrf_token": a.tok, "code": "", "name": "Meja", "total_qty": 3, "condition": "Baik"})
        self.assertEqual(len(self.q("SELECT * FROM items WHERE name='Meja'")), 1)
        self.assertTrue(Path(os.environ["INV_STORAGE"], "barcodes", "ITM-0006.svg").exists())


if __name__ == "__main__":
    unittest.main()
