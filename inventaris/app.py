"""Titik masuk aplikasi. Jalankan: python app.py"""
import os, socket
from flask import Flask, redirect, url_for, g, abort, send_from_directory, render_template
import config, db, auth, utils
from loans import COND_LABEL, STATUS_LABEL


def create_app():
    app = Flask(__name__)
    app.config.update(SECRET_KEY=config.get_secret(), MAX_CONTENT_LENGTH=(config.MAX_UPLOAD_MB + 1) * 1024 * 1024,
                      SESSION_COOKIE_HTTPONLY=True, PERMANENT_SESSION_LIFETIME=60*60*24*30, SESSION_COOKIE_SAMESITE="Lax")
    db.init_db()
    app.teardown_appcontext(db.close_db)

    from routes_user import bp as user_bp
    from routes_admin import bp as admin_bp
    for b in (auth.bp, user_bp, admin_bp):
        app.register_blueprint(b)

    @app.before_request
    def _guard():
        auth.load_user(); auth.check_csrf()

    @app.after_request
    def _headers(r):
        r.headers["X-Content-Type-Options"] = "nosniff"
        return r

    app.jinja_env.globals.update(csrf_token=auth.csrf_token, today=utils.today_str, COND=COND_LABEL, STATUS=STATUS_LABEL)

    MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
    ICONS = {"elektronik": "💻", "audio": "🔊", "perabot": "🪑", "perlengkapan": "⛺", "kamera": "📷"}

    @app.template_filter("dmy")
    def dmy(s):
        try:
            y, m, d = (s or "")[:10].split("-"); return f"{int(d)} {MONTHS[int(m) - 1]} {y}"
        except (ValueError, IndexError):
            return s or ""

    @app.template_filter("cat_icon")
    def cat_icon(c):
        return ICONS.get((c or "").strip().lower(), "📦")

    @app.get("/")
    def index():
        return redirect(auth.home_for(g.user["role"]) if g.user else url_for("auth.login"))

    @app.get("/files/letters/<name>")
    def letter_file(name):
        if not g.user: abort(401)
        l = db.get_db().execute("SELECT user_id FROM loan_requests WHERE letter_file=?", (name,)).fetchone()
        if not l or (g.user["role"] != "admin" and l["user_id"] != g.user["id"]): abort(404)
        return send_from_directory(config.LETTER_DIR, name)

    @app.errorhandler(413)
    def too_big(_):
        return render_template("error.html", msg=f"Ukuran file melebihi {config.MAX_UPLOAD_MB} MB."), 413

    @app.errorhandler(400)
    @app.errorhandler(404)
    def err(e):
        return render_template("error.html", msg=getattr(e, "description", "Terjadi kesalahan.")), e.code

    return app


app = create_app()

if __name__ == "__main__":
    port, https = int(os.environ.get("PORT", 5000)), os.environ.get("HTTPS") == "1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("10.255.255.255", 1)); ip = s.getsockname()[0]; s.close()
    except OSError:
        ip = "127.0.0.1"
    proto = "https" if https else "http"
    print(f"\n  PC     : {proto}://localhost:{port}\n  Android: {proto}://{ip}:{port}   (satu Wi-Fi/jaringan yang sama)\n"
          f"  Demo   : admin/admin123 (PC)  |  user/user123 (Android)\n")
    app.run(host="0.0.0.0", port=port, ssl_context="adhoc" if https else None, debug=False)
