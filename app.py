from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3, os, datetime
from werkzeug.security import generate_password_hash, check_password_hash

# ---------------- CONFIG ----------------
app = Flask(__name__)
app.secret_key = "AutoCierreBot_Fase4_By_Harvey_Online"

DB_FILE = "autocierre.db"   # SQLite persistente en el contenedor

# ---------------- DB HELPERS ----------------
def get_db():
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with sqlite3.connect(DB_FILE) as con:
        cur = con.cursor()

        # Usuarios (admin/operador)
        cur.execute("""
        CREATE TABLE IF NOT EXISTS usuarios(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario TEXT UNIQUE,
            password TEXT,
            rol TEXT CHECK(rol IN ('admin','operador')) NOT NULL DEFAULT 'operador'
        )""")

        # Guías
        cur.execute("""
        CREATE TABLE IF NOT EXISTS guias(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guia TEXT,
            direccion TEXT,
            fecha_ingreso TEXT,
            estado TEXT,            -- PENDIENTE / EXITOSA / DEVOLUCION
            obs TEXT,
            creado_por TEXT
        )""")

        # Índices útiles
        cur.execute("CREATE INDEX IF NOT EXISTS idx_guias_guia ON guias(guia)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_guias_estado ON guias(estado)")
        con.commit()

    # Crea o verifica admins sin borrar datos existentes
    try:
        with sqlite3.connect(DB_FILE) as con:
            cur = con.cursor()

            # Verificar HARVEY
            cur.execute("SELECT 1 FROM usuarios WHERE usuario=?", ("harvey",))
            if not cur.fetchone():
                cur.execute(
                    "INSERT INTO usuarios(usuario,password,rol) VALUES(?,?,?)",
                    ("harvey", generate_password_hash("95062016206"), "admin")
                )

            # Verificar JILDER
            cur.execute("SELECT 1 FROM usuarios WHERE usuario=?", ("jilder",))
            if not cur.fetchone():
                cur.execute(
                    "INSERT INTO usuarios(usuario,password,rol) VALUES(?,?,?)",
                    ("jilder", generate_password_hash("1005177002"), "admin")
                )

            con.commit()
            print("✅ Admins verificados o creados correctamente.")
    except Exception as e:
        print("⚠️ Error verificando usuarios admin:", e)

# ---------------- UTILS ----------------
def require_login():
    if 'user' not in session:
        return False
    return True

def is_admin():
    return session.get('rol') == 'admin'

def add_aging_alerts():
    """Pone la alerta en obs si la guía supera 2 días y no tiene obs."""
    con = get_db()
    cur = con.cursor()
    hoy = datetime.datetime.now()
    cur.execute("SELECT id, fecha_ingreso, obs FROM guias WHERE estado='PENDIENTE'")
    rows = cur.fetchall()
    updated = 0
    for r in rows:
        try:
            f = datetime.datetime.strptime(r['fecha_ingreso'], "%Y-%m-%d %H:%M:%S")
            if (hoy - f).days >= 2 and (r['obs'] or "").strip() == "":
                cur.execute("UPDATE guias SET obs=? WHERE id=?",
                            ("🚨 ESTE PAQUETE LO ESTÁ REQUIRIENDO EL SISTEMA!!!!", r['id']))
                updated += 1
        except:
            pass
    con.commit()
    return updated

# ---------------- ROUTES ----------------
@app.route("/")
def index():
    if 'user' in session:
        return redirect(url_for("dashboard"))
    return render_template("login.html")

@app.route("/login", methods=["POST"])
def login():
    user = request.form.get("usuario","").strip().lower()
    pwd  = request.form.get("password","").strip()

    con = get_db()
    cur = con.cursor()
    cur.execute("SELECT * FROM usuarios WHERE usuario=?", (user,))
    u = cur.fetchone()
    if u and check_password_hash(u['password'], pwd):
        session['user'] = u['usuario']
        session['rol']  = u['rol']
        flash("Bienvenido, " + u['usuario'])
        return redirect(url_for("dashboard"))
    flash("Usuario o contraseña inválidos.")
    return redirect(url_for("index"))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/dashboard")
def dashboard():
    if not require_login():
        return redirect(url_for("index"))

    # Añade alertas > 2 días
    n = add_aging_alerts()
    if n > 0:
        flash(f"Se marcaron {n} paquetes con alerta (>2 días).")

    con = get_db()
    cur = con.cursor()

    # Admin ve todo; operador solo lo que cargó
    if is_admin():
        cur.execute("SELECT * FROM guias ORDER BY id DESC")
    else:
        cur.execute("SELECT * FROM guias WHERE creado_por=? ORDER BY id DESC", (session['user'],))
    data = cur.fetchall()

    # Totales simples
    if is_admin():
        cur.execute("SELECT COUNT(*), SUM(CASE WHEN estado='PENDIENTE' THEN 1 ELSE 0 END), SUM(CASE WHEN estado='EXITOSA' THEN 1 ELSE 0 END), SUM(CASE WHEN estado='DEVOLUCION' THEN 1 ELSE 0 END) FROM guias")
    else:
        cur.execute("SELECT COUNT(*), SUM(CASE WHEN estado='PENDIENTE' THEN 1 ELSE 0 END), SUM(CASE WHEN estado='EXITOSA' THEN 1 ELSE 0 END), SUM(CASE WHEN estado='DEVOLUCION' THEN 1 ELSE 0 END) FROM guias WHERE creado_por=?", (session['user'],))
    tot = cur.fetchone()
    tot_guias     = tot[0] or 0
    tot_pend      = tot[1] or 0
    tot_exitosa   = tot[2] or 0
    tot_devol     = tot[3] or 0

    return render_template("dashboard.html",
                           guias=data,
                           usuario=session['user'],
                           rol=session['rol'],
                           tot_guias=tot_guias,
                           tot_pend=tot_pend,
                           tot_exitosa=tot_exitosa,
                           tot_devol=tot_devol)

@app.route("/agregar", methods=["POST"])
def agregar():
    if not require_login():
        return redirect(url_for("index"))
    txt = request.form.get("guias","").strip()
    if not txt:
        flash("No recibí datos.")
        return redirect(url_for("dashboard"))

    filas = [l.strip() for l in txt.splitlines() if l.strip()]
    con = get_db()
    cur = con.cursor()
    nuevos = 0

    for line in filas:
        parts = line.replace("\t"," ").replace(";", " ").replace(",", " ").split()
        if len(parts) >= 2:
            guia = parts[0]
            direccion = " ".join(parts[1:])
            fecha = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cur.execute("""
                INSERT INTO guias(guia, direccion, fecha_ingreso, estado, obs, creado_por)
                VALUES (?,?,?,?,?,?)
            """, (guia, direccion, fecha, "PENDIENTE", "", session['user']))
            nuevos += 1

    con.commit()
    flash(f"Se cargaron {nuevos} guías.")
    return redirect(url_for("dashboard"))

@app.route("/cambiar_estado", methods=["POST"])
def cambiar_estado():
    if not require_login():
        return redirect(url_for("index"))
    guia = request.form.get("guia","").strip()
    nuevo = request.form.get("estado","").strip().upper()
    if nuevo not in ("PENDIENTE","EXITOSA","DEVOLUCION"):
        flash("Estado inválido.")
        return redirect(url_for("dashboard"))

    con = get_db()
    cur = con.cursor()

    if is_admin():
        cur.execute("UPDATE guias SET estado=? WHERE guia=?", (nuevo, guia))
    else:
        cur.execute("UPDATE guias SET estado=? WHERE guia=? AND creado_por=?", (nuevo, guia, session['user']))
    con.commit()
    flash(f"Actualizado estado de {guia} → {nuevo}")
    return redirect(url_for("dashboard"))

@app.route("/eliminar/<int:gid>")
def eliminar(gid):
    if not require_login():
        return redirect(url_for("index"))
    if not is_admin():
        flash("Solo administradores pueden eliminar.")
        return redirect(url_for("dashboard"))

    con = get_db()
    cur = con.cursor()
    cur.execute("DELETE FROM guias WHERE id=?", (gid,))
    con.commit()
    flash("Guía eliminada.")
    return redirect(url_for("dashboard"))

# --------- Arranque ---------
if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port, debug=True)
