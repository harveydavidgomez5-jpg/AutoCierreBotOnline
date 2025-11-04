from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import sqlite3, os, datetime, time
from werkzeug.security import generate_password_hash, check_password_hash

# ---------------- CONFIGURACIÓN ----------------
app = Flask(__name__)
app.secret_key = "AutoCierreBot_Fase4_By_Harvey"

DB_FILE = "database.db"

# ------------------------------------------------
def init_db():
    with sqlite3.connect(DB_FILE) as con:
        cur = con.cursor()
        # Tabla usuarios
        cur.execute("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT UNIQUE,
                password TEXT,
                rol TEXT
            )
        """)
        # Tabla guías
        cur.execute("""
            CREATE TABLE IF NOT EXISTS guias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guia TEXT,
                direccion TEXT,
                fecha_ingreso TEXT,
                estado TEXT,
                obs TEXT,
                usuario TEXT
            )
        """)
        con.commit()
    # Crea usuario admin por defecto
    with sqlite3.connect(DB_FILE) as con:
        cur = con.cursor()
        cur.execute("SELECT * FROM usuarios WHERE nombre=?", ("admin",))
        if not cur.fetchone():
            cur.execute(
                "INSERT INTO usuarios (nombre,password,rol) VALUES (?,?,?)",
                ("admin", generate_password_hash("1234"), "admin")
            )
            con.commit()

# ------------------------------------------------
def get_db():
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    return con

# ---------------- RUTAS ----------------

@app.route('/')
def index():
    if 'user' in session:
        return redirect(url_for('dashboard'))
    return render_template('login.html')

@app.route('/login', methods=['POST'])
def login():
    user = request.form['usuario']
    pwd = request.form['password']
    con = get_db()
    cur = con.cursor()
    cur.execute("SELECT * FROM usuarios WHERE nombre=?", (user,))
    u = cur.fetchone()
    if u and check_password_hash(u['password'], pwd):
        session['user'] = user
        session['rol'] = u['rol']
        flash('Bienvenido '+user)
        return redirect(url_for('dashboard'))
    flash('Usuario o contraseña incorrectos')
    return redirect(url_for('index'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return redirect(url_for('index'))
    con = get_db()
    cur = con.cursor()
    cur.execute("SELECT * FROM guias ORDER BY id DESC")
    data = cur.fetchall()

    # Revisar guías viejas (>2 días)
    hoy = datetime.datetime.now()
    alertas = 0
    for r in data:
        try:
            fecha = datetime.datetime.strptime(r['fecha_ingreso'], "%Y-%m-%d %H:%M:%S")
            if (hoy - fecha).days >= 2 and (r['obs'] or "").strip() == "":
                cur.execute("UPDATE guias SET obs=? WHERE id=?",
                            ("🚨 ESTE PAQUETE LO ESTÁ REQUIRIENDO EL SISTEMA!!!!", r['id']))
                alertas += 1
        except:
            pass
    con.commit()
    if alertas > 0:
        flash(f"Hay {alertas} paquetes que superan los 2 días 🚨")

    cur.execute("SELECT * FROM guias ORDER BY id DESC")
    data = cur.fetchall()
    return render_template('dashboard.html', guias=data, usuario=session['user'], rol=session['rol'])

@app.route('/agregar', methods=['POST'])
def agregar():
    if 'user' not in session:
        return redirect(url_for('index'))
    guias_txt = request.form['guias']
    filas = [l.strip() for l in guias_txt.splitlines() if l.strip()]
    con = get_db()
    cur = con.cursor()
    for line in filas:
        parts = line.replace(";", " ").replace(",", " ").split()
        if len(parts) >= 2:
            guia = parts[0]
            direccion = " ".join(parts[1:])
            fecha = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cur.execute("""
                INSERT INTO guias (guia,direccion,fecha_ingreso,estado,obs,usuario)
                VALUES (?,?,?,?,?,?)
            """, (guia, direccion, fecha, "PENDIENTE", "", session['user']))
    con.commit()
    flash("Guías cargadas correctamente.")
    return redirect(url_for('dashboard'))

@app.route('/eliminar/<int:id>')
def eliminar(id):
    if 'user' not in session:
        return redirect(url_for('index'))
    con = get_db()
    cur = con.cursor()
    cur.execute("DELETE FROM guias WHERE id=?", (id,))
    con.commit()
    flash("Guía eliminada correctamente.")
    return redirect(url_for('dashboard'))

@app.route('/cambiar_estado', methods=['POST'])
def cambiar_estado():
    if 'user' not in session:
        return redirect(url_for('index'))
    guia = request.form['guia']
    nuevo = request.form['estado']
    con = get_db()
    cur = con.cursor()
    cur.execute("UPDATE guias SET estado=? WHERE guia=?", (nuevo, guia))
    con.commit()
    flash(f"Estado actualizado para guía {guia}")
    return redirect(url_for('dashboard'))

# ---------------- MAIN ----------------
if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=10000, debug=True)
