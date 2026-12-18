# Inventaris Organisasi (Flask + SQLite)

User (HP Android) scan barcode → ajukan surat → pantau status. Admin (PC) setujui/tolak, proses pengembalian, kelola barang & barcode, unduh Excel.

## Struktur
```
app.py            titik masuk (python app.py)      config.py   path & konfigurasi
db.py             koneksi SQLite, skema, seed       auth.py     login, peran, CSRF
loans.py          logika pinjam + transaksi stok    letters.py  validasi upload surat
barcodes.py       gambar barcode Code128 (SVG)      exports.py  ekspor .xlsx
routes_user.py    antarmuka User (/m)               routes_admin.py  dashboard Admin (/admin)
templates/ static/ (termasuk html5-qrcode, tanpa CDN)   tests/test_flow.py
data/inventaris.db        <- database (dibuat otomatis)
storage/letters/          <- lampiran surat
storage/barcodes/         <- gambar barcode
```
Backup = salin folder `data/` dan `storage/`.

## Menjalankan
```
pip install -r requirements.txt
python app.py                # http://localhost:5000
python -m unittest discover -s tests   # uji alur lengkap
```
Akun demo: **admin / admin123** (PC) · **user / user123** (Android). Ganti segera lewat menu Pengguna.

## Tes dari HP Android
1. PC dan HP harus di Wi-Fi/jaringan yang sama. Terminal menampilkan alamat, mis. `http://192.168.1.10:5000`.
2. Izinkan port 5000 di firewall PC bila HP tidak bisa membuka.
3. **Kamera di Chrome Android hanya jalan di HTTPS/localhost.** Jalankan `HTTPS=1 python app.py` (Windows PowerShell: `$env:HTTPS=1; python app.py`), buka `https://IP:5000`, terima peringatan sertifikat self-signed, lalu izinkan kamera.
4. Tanpa HTTPS, pakai input kode/pencarian manual (selalu tersedia).
5. Cetak label barcode: Admin → Barang → Label, lalu scan dari kertas/layar.

## Aturan stok
| Kejadian | Efek |
|---|---|
| Pengajuan (menunggu) | Stok belum berubah; hanya divalidasi ≤ stok tersedia |
| Admin setujui | Stok tersedia dikurangi, divalidasi ulang dalam transaksi (gagal → rollback semua) |
| Ditolak / dibatalkan user (menunggu) | Stok tidak berubah |
| Admin batalkan yang sudah disetujui | Stok dikembalikan |
| Pengembalian | Baik & Rusak Ringan → stok tersedia; Rusak Berat → `damaged_qty`; Hilang → `lost_qty` |

Invarian: `total = tersedia + dipinjam + rusak berat + hilang`. Terlambat = disetujui, belum kembali, `due_date` < hari ini (zona waktu `INV_TZ`, default Asia/Jakarta).

## Catatan
- Env opsional: `PORT`, `HTTPS=1`, `INV_TZ`, `INV_DB`, `INV_STORAGE`, `INV_SECRET`.
- Server bawaan Flask cukup untuk jaringan lokal organisasi; untuk jangka panjang gunakan `waitress`.
- Belum ada pembatasan percobaan login; pakai hanya di jaringan tepercaya.
