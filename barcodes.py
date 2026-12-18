"""Pembuatan gambar barcode Code128 (SVG, tanpa dependensi Pillow)."""
import re
from io import BytesIO
import barcode
from barcode.writer import SVGWriter
import config

CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9._-]{2,31}$")


def normalize(code):
    return (code or "").strip().upper()


def valid(code):
    return bool(CODE_RE.match(code))


def render_svg(code):
    b = barcode.get("code128", code, writer=SVGWriter())
    buf = BytesIO()
    b.write(buf, options={"module_width": 0.35, "module_height": 14, "font_size": 9,
                          "text_distance": 4, "quiet_zone": 4})
    return buf.getvalue()


def path_for(code):
    return config.BARCODE_DIR / f"{code}.svg"


def save(code):
    config.BARCODE_DIR.mkdir(parents=True, exist_ok=True)
    p = path_for(code)
    p.write_bytes(render_svg(code))
    return p


def remove(code):
    path_for(code).unlink(missing_ok=True)


def next_code(conn):
    n = conn.execute("SELECT COALESCE(MAX(CAST(SUBSTR(code,5) AS INTEGER)),0) FROM items WHERE code GLOB 'ITM-[0-9]*'").fetchone()[0]
    return f"ITM-{n + 1:04d}"
