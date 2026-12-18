"""Konfigurasi terpusat. Semua path bisa di-override lewat environment variable."""
import os, secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STORAGE = Path(os.environ.get("INV_STORAGE", BASE_DIR / "storage"))
DATA_DIR = Path(os.environ.get("INV_DATA", BASE_DIR / "data"))
DB_PATH = Path(os.environ.get("INV_DB", DATA_DIR / "inventaris.db"))   # file database
LETTER_DIR = STORAGE / "letters"                                       # lampiran surat
BARCODE_DIR = STORAGE / "barcodes"                                     # gambar barcode (.svg)
TIMEZONE = os.environ.get("INV_TZ", "Asia/Jakarta")                    # acuan waktu lokal
MAX_UPLOAD_MB = 5
ALLOWED_EXT = {"pdf", "jpg", "jpeg", "png", "webp"}


def ensure_dirs():
    for d in (DATA_DIR, DB_PATH.parent, LETTER_DIR, BARCODE_DIR):
        d.mkdir(parents=True, exist_ok=True)


def get_secret():
    if os.environ.get("INV_SECRET"):
        return os.environ["INV_SECRET"]
    ensure_dirs()
    f = DATA_DIR / "secret.key"
    if not f.exists():
        f.write_text(secrets.token_hex(32))
    return f.read_text().strip()
