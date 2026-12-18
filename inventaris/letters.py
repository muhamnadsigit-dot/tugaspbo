"""Validasi & penyimpanan lampiran surat (cek ekstensi, magic bytes, ukuran)."""
import uuid
import config

MAGIC = {"pdf": [b"%PDF"], "jpg": [b"\xff\xd8\xff"], "jpeg": [b"\xff\xd8\xff"],
         "png": [b"\x89PNG\r\n\x1a\n"], "webp": [b"RIFF"]}


class UploadError(ValueError):
    pass


def save_letter(f):
    name = f.filename or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in config.ALLOWED_EXT:
        raise UploadError("Format lampiran tidak didukung. Gunakan PDF, JPG, PNG, atau WEBP.")
    head = f.stream.read(12)
    f.stream.seek(0, 2); size = f.stream.tell(); f.stream.seek(0)
    if size == 0:
        raise UploadError("File lampiran kosong.")
    if size > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise UploadError(f"Ukuran lampiran maksimal {config.MAX_UPLOAD_MB} MB.")
    if not any(head.startswith(m) for m in MAGIC[ext]) or (ext == "webp" and head[8:12] != b"WEBP"):
        raise UploadError("Isi file tidak sesuai dengan ekstensinya.")
    config.LETTER_DIR.mkdir(parents=True, exist_ok=True)
    stored = f"{uuid.uuid4().hex}.{ext}"
    f.save(config.LETTER_DIR / stored)
    return stored


def remove(stored):
    if stored:
        (config.LETTER_DIR / stored).unlink(missing_ok=True)
