# app.py
from flask import Flask, request, jsonify, session
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
import os
from chatbot import respuesta  # tu función de IA
import smtplib
from email.message import EmailMessage
import random

# Usa la carpeta instance (no la sirve Live Server)
app = Flask(__name__, instance_relative_config=True)
app.secret_key = 'clave-super-secreta'  # cámbiala en prod

# Cookies de sesión
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = False  # True solo en https

# CORS (front en 127.0.0.1:5500 o localhost:5500)
CORS(
    app,
    supports_credentials=True,
    resources={r"/*": {"origins": ["http://127.0.0.1:5500", "http://localhost:5500", "http://localhost:5173", "http://127.0.0.1:5173"]}},
    allow_headers=["Content-Type"],
    methods=["GET", "POST", "OPTIONS"]
)



os.makedirs(app.instance_path, exist_ok=True)
DB_PATH = os.path.join(app.instance_path, 'usuarios.db')

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + DB_PATH
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# (Opcional) Verifica en consola dónde quedó la BD:
print("DB_PATH:", DB_PATH)


db = SQLAlchemy(app)

class Usuario(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)

class Conversacion(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    usuario_email = db.Column(db.String(120), nullable=False)
    pregunta = db.Column(db.Text, nullable=False)
    respuesta = db.Column(db.Text, nullable=False)
    session_id = db.Column(db.Integer, nullable=False)

# ---------- util ----------
@app.route('/whoami')
def whoami():
    return jsonify({'usuario': session.get('usuario')})

# ---------- auth ----------
@app.route('/login', methods=['POST'])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get('email') or '').strip().lower()
    password = (data.get('password') or '').strip()
    usuario = Usuario.query.filter_by(email=email, password=password).first()
    if usuario:
        session['usuario'] = email
        session.pop('free_uses', None)
        return jsonify({'mensaje': 'Inicio de sesión exitoso'})
    return jsonify({'mensaje': 'Credenciales inválidas'}), 401

@app.route('/logout', methods=['GET'])
def logout():
    session.clear()
    return jsonify({'mensaje': 'Sesión cerrada'}), 200

@app.route('/session')
def verificar_sesion():
    if 'usuario' in session:
        return jsonify({'activo': True, 'username': session['usuario']})
    return jsonify({'activo': False}), 401


# ---------- chat (registrado) ----------
@app.route('/api/chat', methods=['POST'])
def chat():
    if 'usuario' not in session:
        return jsonify({'error': 'No autorizado'}), 401

    data = request.get_json(silent=True) or {}
    user_input = (data.get('message') or '').strip()
    if not user_input:
        return jsonify({'error': 'No message provided'}), 400

    # Control desde el front:
    session_id_frontend = data.get('session_id')            # puede ser None
    new_session = bool(data.get('new_session', False))      # bandera opcional

    # último session_id real del usuario
    ultima_conv = Conversacion.query.filter_by(
        usuario_email=session['usuario']
    ).order_by(Conversacion.id.desc()).first()
    ultimo_session_id = ultima_conv.session_id if ultima_conv else 0

    # Reglas:
    # - new_session True => crea nueva (+1)
    # - session_id_frontend dado => úsalo
    # - nada => continúa última (o 1 si no hay)
    if new_session:
        session_id_actual = (ultimo_session_id or 0) + 1
    elif session_id_frontend is not None:
        session_id_actual = int(session_id_frontend)
    else:
        session_id_actual = ultimo_session_id or 1

    # Respuesta del bot y guardado
    resp = respuesta(user_input)
    registro = Conversacion(
        usuario_email=session['usuario'],
        pregunta=user_input,
        respuesta=resp,
        session_id=session_id_actual
    )
    db.session.add(registro)
    db.session.commit()

    return jsonify({'response': resp, 'session_id': session_id_actual})

# ---------- historial (registrado) ----------
@app.route('/historial', methods=['GET'])
def historial():
    if 'usuario' not in session:
        return jsonify({'error': 'No autorizado'}), 401

    conversaciones = Conversacion.query.filter_by(
        usuario_email=session['usuario']
    ).order_by(Conversacion.id).all()

    sesiones = {}
    for conv in conversaciones:
        sesiones.setdefault(conv.session_id, []).append({
            'pregunta': conv.pregunta,
            'respuesta': conv.respuesta
        })

    historial_ordenado = [
        {'session_id': sid, 'pares': sesiones[sid]}
        for sid in sorted(sesiones)
    ]
    return jsonify({'historial': historial_ordenado})

# ---------- recuperar (igual que tenías) ----------
@app.route('/recuperar', methods=['POST'])
def recuperar():
    data = request.get_json(silent=True) or {}
    email = data.get('email')
    if not email:
        return jsonify({'mensaje': 'Correo no proporcionado'}), 400
    usuario = Usuario.query.filter_by(email=email).first()
    if not usuario:
        return jsonify({'mensaje': 'Correo no registrado'}), 404
    codigo = str(random.randint(100000, 999999))
    try:
        msg = EmailMessage()
        msg['Subject'] = 'Código de recuperación - Matheasy AI'
        msg['From'] = 'tucorreo@gmail.com'
        msg['To'] = email
        msg.set_content(f'Tu código de recuperación es: {codigo}')
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
            smtp.login('tucorreo@gmail.com', 'tu_contraseña_de_aplicación')
            smtp.send_message(msg)
        session['codigo_recuperacion'] = codigo
        session['correo_recuperacion'] = email
        return jsonify({'mensaje': 'Correo enviado con éxito.'})
    except Exception as e:
        print("Error al enviar el correo:", e)
        return jsonify({'mensaje': 'No se pudo enviar el correo.'}), 500

@app.route('/verificar-codigo', methods=['POST'])
def verificar_codigo():
    data = request.get_json(silent=True) or {}
    codigo_ingresado = data.get('codigo')
    nueva_password = data.get('nueva_password')
    codigo_guardado = session.get('codigo_recuperacion')
    correo_objetivo = session.get('correo_recuperacion')
    if not codigo_guardado or not correo_objetivo:
        return jsonify({'mensaje': 'No se ha solicitado recuperación'}), 400
    if codigo_ingresado != codigo_guardado:
        return jsonify({'mensaje': 'Código incorrecto'}), 400
    usuario = Usuario.query.filter_by(email=correo_objetivo).first()
    if not usuario:
        return jsonify({'mensaje': 'Usuario no encontrado'}), 404
    usuario.password = nueva_password
    db.session.commit()
    session.pop('codigo_recuperacion', None)
    session.pop('correo_recuperacion', None)
    return jsonify({'mensaje': 'Contraseña actualizada con éxito'})

# ---------- registro ----------
@app.route('/registrar', methods=['POST'])
def registrar():
    data = request.get_json(silent=True) or {}
    email = (data.get('email') or '').strip().lower()
    password = (data.get('password') or '').strip()
    if not email or not password:
        return jsonify({'mensaje': 'Faltan campos'}), 400
    if Usuario.query.filter_by(email=email).first():
        return jsonify({'mensaje': 'Correo ya registrado'}), 409
    nuevo = Usuario(email=email, password=password)
    db.session.add(nuevo)
    db.session.commit()
    session['usuario'] = email
    session.pop('free_uses', None)
    return jsonify({'mensaje': 'Usuario creado con éxito'}), 201

# ---------- chat público (chatbot.html) ----------
@app.route('/api/chat-publico', methods=['POST'])
def chat_publico():
    free_uses = session.get('free_uses', 0)
    if free_uses >= 2:
        return jsonify({'error': 'Límite alcanzado. Inicia sesión para continuar.'}), 403
    data = request.get_json(silent=True) or {}
    user_input = (data.get('message') or '').strip()
    if not user_input:
        return jsonify({'error': 'No message provided'}), 400
    bot_resp = respuesta(user_input)
    session['free_uses'] = free_uses + 1
    return jsonify({'response': bot_resp})

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)

