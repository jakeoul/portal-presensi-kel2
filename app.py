import hashlib
import hmac
import html
import os
from contextlib import asynccontextmanager
from urllib.parse import urlparse

import pymysql
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

SECRET_KEY = os.getenv("SECRET_KEY", "portal-presensi-kel2-secret-2026")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")


def get_db_config():
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url:
        parsed = urlparse(database_url)
        return {
            "host": parsed.hostname or "localhost",
            "port": parsed.port or 3306,
            "user": parsed.username or "root",
            "password": parsed.password or "",
            "database": parsed.path.lstrip("/") or "portal_presensi",
        }
    return {
        "host": os.getenv("MYSQL_HOST", "localhost"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
        "user": os.getenv("MYSQL_USER", "root"),
        "password": os.getenv("MYSQL_PASSWORD", ""),
        "database": os.getenv("MYSQL_DATABASE", "portal_presensi"),
    }


def get_connection():
    cfg = get_db_config()
    return pymysql.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        database=cfg["database"],
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
    )


def hash_password(password: str) -> str:
    return hashlib.sha256((SECRET_KEY + ":" + password).encode("utf-8")).hexdigest()


def sign_token(value: str) -> str:
    sig = hmac.new(SECRET_KEY.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{value}.{sig}"


def verify_token(token: str) -> str | None:
    if not token or "." not in token:
        return None
    val, sig = token.rsplit(".", 1)
    expected = hmac.new(SECRET_KEY.encode("utf-8"), val.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    if hmac.compare_digest(sig, expected):
        return val
    return None


def get_current_member(request: Request):
    raw = verify_token(request.cookies.get("member_session", ""))
    if not raw or not raw.isdigit():
        return None
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, username, nama_lengkap, divisi FROM anggota WHERE id = %s", (int(raw),))
            return cur.fetchone()


def is_admin_logged_in(request: Request) -> bool:
    return verify_token(request.cookies.get("admin_session", "")) == "admin"


def init_db():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS anggota (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(60) NOT NULL UNIQUE,
                    password_hash VARCHAR(128) NOT NULL,
                    nama_lengkap VARCHAR(120) NOT NULL,
                    divisi VARCHAR(100) NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS kegiatan (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    judul VARCHAR(150) NOT NULL,
                    tanggal VARCHAR(60) NOT NULL,
                    lokasi VARCHAR(150) NOT NULL,
                    deskripsi TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS presensi (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    kegiatan_id INT NOT NULL,
                    nama_anggota VARCHAR(120) NOT NULL,
                    divisi VARCHAR(100) NOT NULL,
                    status ENUM('Hadir', 'Izin') NOT NULL DEFAULT 'Hadir',
                    catatan VARCHAR(255) DEFAULT '',
                    waktu_absen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT fk_kegiatan
                        FOREIGN KEY (kegiatan_id) REFERENCES kegiatan(id)
                        ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                """
            )
            cur.execute("SELECT COUNT(*) AS total FROM kegiatan")
            if cur.fetchone()["total"] == 0:
                cur.execute(
                    """
                    INSERT INTO kegiatan (judul, tanggal, lokasi, deskripsi) VALUES
                    ('Rapat Koordinasi Program Kerja', 'Sabtu, 21 Nov 2026 • 09:00 WIB', 'Aula Sekretariat / Ruang OSIS', 'Pembahasan agenda kegiatan bulanan dan pembagian panitia.'),
                    ('Kerja Bakti & Bakti Sosial Lingkungan', 'Minggu, 29 Nov 2026 • 07:30 WIB', 'Balai Warga RW 04', 'Kegiatan bersih lingkungan bersama anggota Karang Taruna dan warga.');
                    """
                )
            cur.execute("SELECT COUNT(*) AS total FROM anggota")
            if cur.fetchone()["total"] == 0:
                cur.execute(
                    """
                    INSERT INTO anggota (username, password_hash, nama_lengkap, divisi)
                    VALUES (%s, %s, %s, %s)
                    """,
                    ("zaki", hash_password("zaki1234"), "Zaki Rojabi", "Koordinator Sekbid 10"),
                )


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Portal Presensi & Kegiatan Organisasi", lifespan=lifespan)


def base_layout(title: str, subtitle: str, nav_html: str, body_html: str, accent: str = "bg-slate-900") -> str:
    return f"""<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{html.escape(title)}</title>
    <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="bg-slate-50 text-slate-800 min-h-screen">
    <header class="{accent} text-white py-5 px-4 shadow-sm">
        <div class="max-w-2xl mx-auto flex items-center justify-between gap-3">
            <div>
                <p class="text-[11px] uppercase tracking-wider text-blue-300 font-semibold">Kelompok 2 • Dokploy PaaS</p>
                <h1 class="text-lg font-bold mt-0.5">{html.escape(title)}</h1>
                <p class="text-xs text-slate-300 mt-0.5">{html.escape(subtitle)}</p>
            </div>
            <div class="flex items-center gap-2 text-xs">{nav_html}</div>
        </div>
    </header>
    <main class="max-w-2xl mx-auto px-4 py-5 space-y-5">
        {body_html}
    </main>
</body>
</html>"""


def alert_box(msg: str, err: str = "") -> str:
    out = ""
    if msg:
        out += f'<div class="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-3 text-sm text-emerald-800 font-medium">{html.escape(msg)}</div>'
    if err:
        out += f'<div class="rounded-xl bg-rose-50 border border-rose-200 px-4 py-3 text-sm text-rose-800 font-medium">{html.escape(err)}</div>'
    return out


# ==============================================================================
# WEB 1: PORTAL ANGGOTA (LOGIN, DAFTAR, JADWAL KEGIATAN, ISI PRESENSI)
# ==============================================================================

@app.get("/login", response_class=HTMLResponse)
def member_login_page(msg: str = "", err: str = ""):
    nav = '<a href="/admin/login" class="rounded-lg bg-white/10 hover:bg-white/20 px-3 py-1.5 font-medium">Portal Admin</a>'
    body = f"""
    {alert_box(msg, err)}
    <div class="grid md:grid-cols-2 gap-4">
        <section class="rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
            <h2 class="text-base font-bold text-slate-900 mb-1">Login Anggota</h2>
            <p class="text-xs text-slate-500 mb-4">Masuk untuk melihat jadwal dan mengisi presensi kegiatan.</p>
            <form method="post" action="/login" class="space-y-3">
                <div>
                    <label class="block text-xs font-semibold text-slate-600 mb-1">Username</label>
                    <input type="text" name="username" required placeholder="Contoh: zaki" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
                </div>
                <div>
                    <label class="block text-xs font-semibold text-slate-600 mb-1">Password</label>
                    <input type="password" name="password" required placeholder="••••••••" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
                </div>
                <button type="submit" class="w-full rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold py-2.5 text-sm">Masuk</button>
            </form>
        </section>

        <section class="rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
            <h2 class="text-base font-bold text-slate-900 mb-1">Daftar Akun Anggota</h2>
            <p class="text-xs text-slate-500 mb-4">Belum punya akun? Buat akun anggota baru di sini.</p>
            <form method="post" action="/register" class="space-y-3">
                <input type="text" name="nama_lengkap" required placeholder="Nama Lengkap" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
                <input type="text" name="divisi" required placeholder="Divisi / Kelas (mis: XII SIJA A)" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
                <input type="text" name="username" required placeholder="Username baru (tanpa spasi)" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
                <input type="password" name="password" required placeholder="Password baru" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
                <button type="submit" class="w-full rounded-xl bg-slate-800 hover:bg-slate-900 text-white font-semibold py-2.5 text-sm">Daftar Anggota</button>
            </form>
        </section>
    </div>
    """
    return base_layout("Portal Anggota • Presensi Organisasi", "OSIS / Karang Taruna — Login & Presensi Anggota", nav, body)


@app.post("/login")
def member_login(username: str = Form(...), password: str = Form(...)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, password_hash FROM anggota WHERE username = %s", (username.strip().lower(),))
            user = cur.fetchone()
    if not user or user["password_hash"] != hash_password(password):
        return RedirectResponse(url="/login?err=Username+atau+password+salah!", status_code=303)
    resp = RedirectResponse(url="/?msg=Berhasil+login!", status_code=303)
    resp.set_cookie("member_session", sign_token(str(user["id"])), httponly=True, max_age=86400 * 7)
    return resp


@app.post("/register")
def member_register(
    nama_lengkap: str = Form(...),
    divisi: str = Form(...),
    username: str = Form(...),
    password: str = Form(...),
):
    uname = username.strip().lower().replace(" ", "")
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO anggota (username, password_hash, nama_lengkap, divisi) VALUES (%s, %s, %s, %s)",
                    (uname, hash_password(password), nama_lengkap.strip(), divisi.strip()),
                )
    except pymysql.err.IntegrityError:
        return RedirectResponse(url="/login?err=Username+sudah+terdaftar!", status_code=303)
    return RedirectResponse(url="/login?msg=Akun+berhasil+dibuat,+silakan+login!", status_code=303)


@app.get("/logout")
def member_logout():
    resp = RedirectResponse(url="/login?msg=Anda+telah+logout.", status_code=303)
    resp.delete_cookie("member_session")
    return resp


@app.get("/", response_class=HTMLResponse)
def member_home(request: Request, msg: str = "", err: str = ""):
    member = get_current_member(request)
    if not member:
        return RedirectResponse(url="/login", status_code=303)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT k.*, SUM(CASE WHEN p.status = 'Hadir' THEN 1 ELSE 0 END) AS total_hadir
                FROM kegiatan k
                LEFT JOIN presensi p ON p.kegiatan_id = k.id
                GROUP BY k.id
                ORDER BY k.id DESC
                """
            )
            kegiatan_list = cur.fetchall()
            cur.execute(
                """
                SELECT p.*, k.judul AS judul_kegiatan
                FROM presensi p
                JOIN kegiatan k ON k.id = p.kegiatan_id
                WHERE p.nama_anggota = %s
                ORDER BY p.id DESC
                LIMIT 15
                """,
                (member["nama_lengkap"],),
            )
            my_history = cur.fetchall()

    options_html = "".join(
        f'<option value="{k["id"]}">{html.escape(k["judul"])} ({html.escape(k["tanggal"])})</option>'
        for k in kegiatan_list
    )
    cards_html = "".join(
        f"""
        <div class="rounded-2xl bg-white p-4 shadow-sm border border-slate-200">
            <div class="flex items-start justify-between gap-2">
                <h3 class="font-semibold text-slate-900 text-sm">{html.escape(k["judul"])}</h3>
                <span class="shrink-0 rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-700">{k.get("total_hadir") or 0} Hadir</span>
            </div>
            <p class="mt-1 text-xs text-slate-500">Waktu: {html.escape(k["tanggal"])} • Lokasi: {html.escape(k["lokasi"])}</p>
            {f'<p class="mt-1.5 text-xs text-slate-600">{html.escape(k["deskripsi"])}</p>' if k.get("deskripsi") else ""}
        </div>
        """
        for k in kegiatan_list
    ) or '<p class="text-sm text-slate-500">Belum ada jadwal kegiatan dari pengurus.</p>'

    hist_rows = "".join(
        f"""
        <tr class="border-b border-slate-100 last:border-0">
            <td class="py-2 pr-2 font-medium text-slate-800">{html.escape(r["judul_kegiatan"])}</td>
            <td class="py-2 text-right">
                <span class="rounded-full px-2.5 py-0.5 text-xs font-semibold {'bg-emerald-100 text-emerald-800' if r['status']=='Hadir' else 'bg-amber-100 text-amber-800'}">{html.escape(r["status"])}</span>
                <div class="text-[11px] text-slate-400">{html.escape(str(r["waktu_absen"]))[:16]}</div>
            </td>
        </tr>
        """
        for r in my_history
    ) or '<tr><td class="py-3 text-center text-xs text-slate-500">Belum ada riwayat presensi.</td></tr>'

    nav = f"""
    <span class="hidden sm:inline text-slate-300">{html.escape(member["nama_lengkap"])}</span>
    <a href="/admin/login" class="rounded-lg bg-white/10 hover:bg-white/20 px-2.5 py-1.5">Admin</a>
    <a href="/logout" class="rounded-lg bg-rose-600 hover:bg-rose-700 px-2.5 py-1.5 font-medium">Logout</a>
    """
    body = f"""
    {alert_box(msg, err)}
    <section class="rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
        <div class="flex items-center justify-between mb-3">
            <div>
                <h2 class="text-base font-bold text-slate-900">Isi Presensi Kehadiran</h2>
                <p class="text-xs text-slate-500">Login sebagai <b>{html.escape(member["nama_lengkap"])}</b> ({html.escape(member["divisi"])})</p>
            </div>
        </div>
        <form method="post" action="/presensi" class="space-y-3">
            <div>
                <label class="block text-xs font-semibold text-slate-600 mb-1">Pilih Kegiatan</label>
                <select name="kegiatan_id" required class="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm bg-white">{options_html}</select>
            </div>
            <div class="grid grid-cols-2 gap-3">
                <div>
                    <label class="block text-xs font-semibold text-slate-600 mb-1">Status</label>
                    <select name="status" class="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm bg-white">
                        <option value="Hadir">Hadir</option>
                        <option value="Izin">Izin</option>
                    </select>
                </div>
                <div>
                    <label class="block text-xs font-semibold text-slate-600 mb-1">Catatan (Opsional)</label>
                    <input type="text" name="catatan" placeholder="Keterangan tambahan" class="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm" />
                </div>
            </div>
            <button type="submit" class="w-full rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold py-2.5 text-sm">Kirim Presensi</button>
        </form>
    </section>

    <section class="space-y-3">
        <h2 class="text-base font-bold text-slate-900">Jadwal Kegiatan Organisasi</h2>
        {cards_html}
    </section>

    <section class="rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
        <h2 class="text-base font-bold text-slate-900 mb-3">Riwayat Presensi Saya</h2>
        <table class="w-full text-sm"><tbody>{hist_rows}</tbody></table>
    </section>
    """
    return base_layout("Portal Anggota • Presensi", "OSIS / Karang Taruna — Akses Anggota", nav, body)


@app.post("/presensi")
def submit_presensi(
    request: Request,
    kegiatan_id: int = Form(...),
    status: str = Form("Hadir"),
    catatan: str = Form(""),
):
    member = get_current_member(request)
    if not member:
        return RedirectResponse(url="/login?err=Silakan+login+terlebih+dahulu.", status_code=303)
    safe_status = "Izin" if status == "Izin" else "Hadir"
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO presensi (kegiatan_id, nama_anggota, divisi, status, catatan) VALUES (%s, %s, %s, %s, %s)",
                (kegiatan_id, member["nama_lengkap"], member["divisi"], safe_status, catatan.strip()),
            )
    return RedirectResponse(url="/?msg=Presensi+berhasil+dicatat!", status_code=303)


# ==============================================================================
# WEB 2: PANEL ADMIN / PENGURUS (KELOLA KEGIATAN & LIHAT SELURUH DATA PRESENSI)
# ==============================================================================

@app.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(msg: str = "", err: str = ""):
    nav = '<a href="/login" class="rounded-lg bg-white/10 hover:bg-white/20 px-3 py-1.5 font-medium">Portal Anggota</a>'
    body = f"""
    {alert_box(msg, err)}
    <section class="max-w-md mx-auto rounded-2xl bg-white p-6 shadow-sm border border-slate-200">
        <h2 class="text-base font-bold text-slate-900 mb-1">Login Admin / Pengurus</h2>
        <p class="text-xs text-slate-500 mb-4">Khusus pengurus untuk mengelola jadwal kegiatan dan memantau rekap data presensi.</p>
        <form method="post" action="/admin/login" class="space-y-3">
            <div>
                <label class="block text-xs font-semibold text-slate-600 mb-1">Username Admin</label>
                <input type="text" name="username" required placeholder="admin" class="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm" />
            </div>
            <div>
                <label class="block text-xs font-semibold text-slate-600 mb-1">Password Admin</label>
                <input type="password" name="password" required placeholder="••••••••" class="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm" />
            </div>
            <button type="submit" class="w-full rounded-xl bg-indigo-700 hover:bg-indigo-800 text-white font-semibold py-2.5 text-sm">Masuk Panel Admin</button>
        </form>
    </section>
    """
    return base_layout("Panel Admin • Manajemen Organisasi", "Khusus Pengurus OSIS / Karang Taruna", nav, body, accent="bg-indigo-950")


@app.post("/admin/login")
def admin_login(username: str = Form(...), password: str = Form(...)):
    if username.strip() != ADMIN_USERNAME or password != ADMIN_PASSWORD:
        return RedirectResponse(url="/admin/login?err=Kredensial+admin+salah!", status_code=303)
    resp = RedirectResponse(url="/admin?msg=Selamat+datang,+Admin!", status_code=303)
    resp.set_cookie("admin_session", sign_token("admin"), httponly=True, max_age=86400 * 7)
    return resp


@app.get("/admin/logout")
def admin_logout():
    resp = RedirectResponse(url="/admin/login?msg=Admin+telah+logout.", status_code=303)
    resp.delete_cookie("admin_session")
    return resp


@app.get("/admin", response_class=HTMLResponse)
def admin_dashboard(request: Request, msg: str = "", err: str = ""):
    if not is_admin_logged_in(request):
        return RedirectResponse(url="/admin/login", status_code=303)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT k.*, SUM(CASE WHEN p.status = 'Hadir' THEN 1 ELSE 0 END) AS total_hadir,
                       SUM(CASE WHEN p.status = 'Izin' THEN 1 ELSE 0 END) AS total_izin
                FROM kegiatan k
                LEFT JOIN presensi p ON p.kegiatan_id = k.id
                GROUP BY k.id
                ORDER BY k.id DESC
                """
            )
            kegiatan_list = cur.fetchall()
            cur.execute(
                """
                SELECT p.*, k.judul AS judul_kegiatan
                FROM presensi p
                JOIN kegiatan k ON k.id = p.kegiatan_id
                ORDER BY p.id DESC
                LIMIT 50
                """
            )
            presensi_list = cur.fetchall()
            cur.execute("SELECT id, username, nama_lengkap, divisi, created_at FROM anggota ORDER BY id DESC")
            anggota_list = cur.fetchall()

    keg_rows = "".join(
        f"""
        <div class="rounded-xl border border-slate-200 p-3.5 flex items-start justify-between gap-3">
            <div>
                <div class="font-semibold text-sm text-slate-900">{html.escape(k["judul"])}</div>
                <div class="text-xs text-slate-500">{html.escape(k["tanggal"])} • {html.escape(k["lokasi"])}</div>
                <div class="mt-1 text-xs">
                    <span class="rounded-full bg-emerald-100 text-emerald-800 px-2 py-0.5 font-semibold">{k.get("total_hadir") or 0} Hadir</span>
                    <span class="rounded-full bg-amber-100 text-amber-800 px-2 py-0.5 font-semibold ml-1">{k.get("total_izin") or 0} Izin</span>
                </div>
            </div>
            <form method="post" action="/admin/kegiatan/hapus" onsubmit="return confirm('Hapus kegiatan ini?')">
                <input type="hidden" name="kegiatan_id" value="{k['id']}" />
                <button class="rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 px-2.5 py-1 text-xs font-semibold">Hapus</button>
            </form>
        </div>
        """
        for k in kegiatan_list
    ) or '<p class="text-xs text-slate-500">Belum ada kegiatan.</p>'

    presensi_rows = "".join(
        f"""
        <tr class="border-b border-slate-100 last:border-0">
            <td class="py-2 pr-2">
                <div class="font-medium text-slate-900">{html.escape(p["nama_anggota"])}</div>
                <div class="text-xs text-slate-500">{html.escape(p["divisi"])} • {html.escape(p["judul_kegiatan"])}</div>
                {f'<div class="text-[11px] text-slate-400">Catatan: {html.escape(p["catatan"])}</div>' if p.get("catatan") else ""}
            </td>
            <td class="py-2 text-right">
                <span class="rounded-full px-2.5 py-0.5 text-xs font-semibold {'bg-emerald-100 text-emerald-800' if p['status']=='Hadir' else 'bg-amber-100 text-amber-800'}">{html.escape(p["status"])}</span>
                <div class="text-[11px] text-slate-400 mt-0.5">{html.escape(str(p["waktu_absen"]))[:16]}</div>
            </td>
        </tr>
        """
        for p in presensi_list
    ) or '<tr><td class="py-4 text-center text-xs text-slate-500">Belum ada data presensi.</td></tr>'

    anggota_rows = "".join(
        f"""
        <tr class="border-b border-slate-100 last:border-0">
            <td class="py-2 font-medium text-slate-900">{html.escape(a["nama_lengkap"])}</td>
            <td class="py-2 text-xs text-slate-600">{html.escape(a["divisi"])}</td>
            <td class="py-2 text-xs text-slate-500 text-right">@{html.escape(a["username"])}</td>
        </tr>
        """
        for a in anggota_list
    ) or '<tr><td colspan="3" class="py-3 text-center text-xs text-slate-500">Belum ada anggota terdaftar.</td></tr>'

    nav = """
    <a href="/" class="rounded-lg bg-white/10 hover:bg-white/20 px-2.5 py-1.5">Portal Anggota</a>
    <a href="/admin/logout" class="rounded-lg bg-rose-600 hover:bg-rose-700 px-2.5 py-1.5 font-medium">Logout</a>
    """
    body = f"""
    {alert_box(msg, err)}
    <div class="grid grid-cols-3 gap-3 text-center">
        <div class="rounded-2xl bg-white p-4 border border-slate-200 shadow-sm">
            <div class="text-2xl font-bold text-indigo-700">{len(kegiatan_list)}</div>
            <div class="text-xs text-slate-500 mt-0.5">Total Kegiatan</div>
        </div>
        <div class="rounded-2xl bg-white p-4 border border-slate-200 shadow-sm">
            <div class="text-2xl font-bold text-emerald-700">{len(presensi_list)}</div>
            <div class="text-xs text-slate-500 mt-0.5">Log Presensi</div>
        </div>
        <div class="rounded-2xl bg-white p-4 border border-slate-200 shadow-sm">
            <div class="text-2xl font-bold text-slate-800">{len(anggota_list)}</div>
            <div class="text-xs text-slate-500 mt-0.5">Akun Anggota</div>
        </div>
    </div>

    <section class="rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
        <h2 class="text-base font-bold text-slate-900 mb-3">Tambah Jadwal Kegiatan Baru</h2>
        <form method="post" action="/admin/kegiatan" class="space-y-3">
            <input type="text" name="judul" required placeholder="Judul Kegiatan" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
            <div class="grid sm:grid-cols-2 gap-3">
                <input type="text" name="tanggal" required placeholder="Hari, Tanggal & Jam (mis: Sabtu, 5 Des 2026 • 09:00 WIB)" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
                <input type="text" name="lokasi" required placeholder="Lokasi Kegiatan" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
            </div>
            <textarea name="deskripsi" rows="2" placeholder="Deskripsi singkat kegiatan" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"></textarea>
            <button type="submit" class="w-full rounded-xl bg-indigo-700 hover:bg-indigo-800 text-white font-semibold py-2.5 text-sm">Simpan Jadwal Kegiatan</button>
        </form>
    </section>

    <section class="rounded-2xl bg-white p-5 shadow-sm border border-slate-200 space-y-3">
        <h2 class="text-base font-bold text-slate-900">Kelola Daftar Kegiatan</h2>
        {keg_rows}
    </section>

    <section class="rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
        <h2 class="text-base font-bold text-slate-900 mb-3">Rekap Data Presensi Masuk</h2>
        <table class="w-full text-sm"><tbody>{presensi_rows}</tbody></table>
    </section>

    <section class="rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
        <h2 class="text-base font-bold text-slate-900 mb-3">Daftar Akun Anggota Terdaftar</h2>
        <table class="w-full text-sm"><tbody>{anggota_rows}</tbody></table>
    </section>
    """
    return base_layout("Panel Admin • Portal Presensi", "Manajemen Kegiatan & Rekap Data Kehadiran", nav, body, accent="bg-indigo-950")


@app.post("/admin/kegiatan")
def admin_create_kegiatan(
    request: Request,
    judul: str = Form(...),
    tanggal: str = Form(...),
    lokasi: str = Form(...),
    deskripsi: str = Form(""),
):
    if not is_admin_logged_in(request):
        return RedirectResponse(url="/admin/login", status_code=303)
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO kegiatan (judul, tanggal, lokasi, deskripsi) VALUES (%s, %s, %s, %s)",
                (judul.strip(), tanggal.strip(), lokasi.strip(), deskripsi.strip()),
            )
    return RedirectResponse(url="/admin?msg=Kegiatan+baru+berhasil+ditambahkan!", status_code=303)


@app.post("/admin/kegiatan/hapus")
def admin_delete_kegiatan(request: Request, kegiatan_id: int = Form(...)):
    if not is_admin_logged_in(request):
        return RedirectResponse(url="/admin/login", status_code=303)
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM kegiatan WHERE id = %s", (kegiatan_id,))
    return RedirectResponse(url="/admin?msg=Kegiatan+berhasil+dihapus.", status_code=303)


@app.get("/health")
def health():
    return {"status": "ok"}
