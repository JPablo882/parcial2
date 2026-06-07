# =============================================================================
# main_fusionado.py
# Fusión limpia: main_original + main (tuyo) + main_colega
# =============================================================================

# --- IMPORTS ---
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import func, text
from fastapi.middleware.cors import CORSMiddleware
import models, auth
import uuid
import os
import math
import unicodedata
from uuid import UUID
from dotenv import load_dotenv
from database import get_db, engine
import schemas
from notifier_service import NotifierService
from pagos_router import router as pagos_router
from pagos_router import router as pagos_router
from tracking_router import router as tracking_router
from datetime import datetime, timedelta
from fastapi.responses import FileResponse, JSONResponse
from openpyxl import Workbook
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
import stripe
import json

stripe.api_key = os.getenv("STRIPE_SECRET_KEY")

# --- CONFIGURACIÓN DE ENTORNO ---
from google import genai
from dotenv import load_dotenv

load_dotenv()   # ← PRIMERO esto

# Recién DESPUÉS el cliente
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# --- CONSTANTES DE SEGURIDAD ---
MAX_INTENTOS = 3
BLOQUEO_MINUTOS = 3
intentos_login = {}  # { email: { "intentos": int, "bloqueado_hasta": datetime } }


# =============================================================================
# FUNCIONES AUXILIARES
# =============================================================================

def normalizar(texto: str) -> str:
    if not texto:
        return ""
    texto = texto.lower().strip()
    texto = ''.join(
        c for c in unicodedata.normalize('NFD', texto)
        if unicodedata.category(c) != 'Mn'
    )
    return texto


def calcular_distancia_km(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2 +
        math.cos(math.radians(lat1)) *
        math.cos(math.radians(lat2)) *
        math.sin(dlon / 2) ** 2
    )
    c = 4 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def clasificar_emergencia(texto: str):
    t = normalizar(texto)
    if "llanta" in t or "pinchada" in t:
        return "llanta", "Baja"
    if "bateria" in t or "arranca" in t:
        return "bateria", "Media"
    if "grua" in t or "choque" in t or "accidente" in t:
        return "grua", "Alta"
    if "electrico" in t or "electricidad" in t or "luces" in t:
        return "electrico", "Media"
    return "mecanica_general", "Baja"


def verificar_bloqueo(email: str):
    data = intentos_login.get(email)
    if data:
        bloqueado_hasta = data.get("bloqueado_hasta")
        if bloqueado_hasta and datetime.utcnow() < bloqueado_hasta:
            minutos_restantes = int((bloqueado_hasta - datetime.utcnow()).total_seconds() / 60)
            raise HTTPException(
                status_code=403,
                detail=f"Cuenta bloqueada. Intenta en {minutos_restantes} min"
            )


def registrar_fallo(email: str):
    data = intentos_login.get(email, {"intentos": 0, "bloqueado_hasta": None})
    data["intentos"] += 1
    if data["intentos"] >= MAX_INTENTOS:
        data["bloqueado_hasta"] = datetime.utcnow() + timedelta(minutes=BLOQUEO_MINUTOS)
        data["intentos"] = 0
    intentos_login[email] = data


def resetear_intentos(email: str):
    if email in intentos_login:
        del intentos_login[email]


# =============================================================================
# INICIALIZACIÓN DE LA APP
# =============================================================================

app = FastAPI(title="Auxilio Vehicular API")
app.include_router(pagos_router) 
app.include_router(tracking_router) #

# =====================================================================
# CORS: LOCAL + PRODUCCIÓN
# =====================================================================
origins = [
    "http://localhost:4200",
    "http://127.0.0.1:4200",
    "http://localhost:3000",
    "https://auxilio-vehicular-frontend.onrender.com"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# =====================================================================
# STARTUP: inicialización de BD y directorios
# =====================================================================
@app.on_event("startup")
def startup_event():
    # Directorios necesarios
    for directorio in ["uploads/audios", "archivos/imagenes", "archivos"]:
        os.makedirs(directorio, exist_ok=True)

    # Tablas ORM
    models.Base.metadata.create_all(bind=engine)

    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS servicios (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                nombre VARCHAR(100) UNIQUE NOT NULL
            )
        """))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS taller_servicios (
                taller_id UUID NOT NULL,
                servicio_id UUID NOT NULL,
                PRIMARY KEY (taller_id, servicio_id)
            )
        """))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS taller_encargados (
                taller_id UUID NOT NULL,
                user_id UUID NOT NULL,
                tipo_encargado VARCHAR(50) DEFAULT 'administrador',
                PRIMARY KEY (taller_id, user_id),
                FOREIGN KEY (taller_id) REFERENCES talleres(id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """))

        conn.execute(text("""
            ALTER TABLE incidentes
            ADD COLUMN IF NOT EXISTS clasificacion VARCHAR(100)
        """))

        conn.execute(text("""
            ALTER TABLE incidentes
            ADD COLUMN IF NOT EXISTS prioridad VARCHAR(50)
        """))

        # Tablas de cotizaciones (del colega)
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS cotizaciones (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                incidente_id UUID,
                taller_id UUID,
                cliente_id UUID,
                descripcion_problema TEXT,
                tiempo_entrega_dias INT,
                total NUMERIC,
                estado VARCHAR(50) DEFAULT 'pendiente',
                fecha_creacion TIMESTAMP DEFAULT NOW()
            )
        """))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS detalle_cotizaciones (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                cotizacion_id UUID REFERENCES cotizaciones(id),
                descripcion_servicio TEXT,
                costo NUMERIC
            )
        """))


# Archivos estáticos (una sola vez, después del startup)
app.mount("/archivos", StaticFiles(directory="archivos"), name="archivos")


# =============================================================================
# USUARIOS (CU1, CU2, CU4, CU16)
# =============================================================================

@app.post("/api/registrar")
def registrar_usuario(user_data: dict, db: Session = Depends(get_db)):
    try:
        email = user_data.get("email", "").strip().lower()
        password = str(user_data.get("password", ""))
        full_name = (
            user_data.get("full_name")
            or user_data.get("nombre")
            or user_data.get("name")
            or ""
        )
        phone = (
            user_data.get("phone")
            or user_data.get("telefono")
            or "00000000"
        )

        if not email or not password or not full_name:
            raise HTTPException(status_code=400, detail="Faltan datos obligatorios: email, password o nombre")

        if db.query(models.User).filter(models.User.email == email).first():
            raise HTTPException(status_code=400, detail="El correo ya existe")

        nuevo_usuario = models.User(
            id=uuid.uuid4(),
            email=email,
            password=auth.get_password_hash(password),
            role="cliente",
            full_name=full_name,
            phone=phone
        )
        db.add(nuevo_usuario)
        db.commit()
        db.refresh(nuevo_usuario)

        # Push de bienvenida (tuyo)
        token_fcm = user_data.get("token_notificacion")
        if token_fcm:
            NotifierService.send_welcome_push(
                token_dispositivo=token_fcm,
                nombre_cliente=nuevo_usuario.full_name
            )
        else:
            print("ℹ️ No se envió push de bienvenida: falta token_notificacion.")

        return {
            "status": "ok",
            "message": "Usuario registrado",
            "user_id": str(nuevo_usuario.id)
        }

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        print("ERROR REGISTRO:", e)
        raise HTTPException(status_code=500, detail="Error interno al registrar usuario")


@app.post("/api/login")
def login(data: dict, db: Session = Depends(get_db)):
    try:
        email = (
            data.get("email") or data.get("correo") or data.get("username") or ""
        ).strip().lower()
        password = str(
            data.get("password") or data.get("clave") or data.get("contrasena") or ""
        )

        if not email or not password:
            raise HTTPException(status_code=400, detail="Faltan email o password")

        verificar_bloqueo(email)

        user = db.query(models.User).filter(models.User.email == email).first()
        if not user or not auth.verify_password(password, user.password):
            registrar_fallo(email)
            raise HTTPException(status_code=400, detail="Credenciales incorrectas")

        if user.role != "cliente":
            raise HTTPException(status_code=403, detail="Solo app móvil")

        resetear_intentos(email)

        # Push login (tuyo)
        token_fcm = data.get("token_notificacion")
        if token_fcm:
            NotifierService.send_login_welcome_push(
                token_dispositivo=token_fcm,
                nombre_cliente=user.full_name
            )

        token = auth.create_access_token({"sub": str(user.id), "role": user.role})
        return {"token": token, "user_id": str(user.id), "name": user.full_name, "role": user.role}

    except HTTPException:
        raise
    except Exception as e:
        print("ERROR LOGIN:", e)
        raise HTTPException(status_code=500, detail="Error interno en login")


@app.post("/api/login-movil")
def login_movil(data: dict, db: Session = Depends(get_db)):
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    verificar_bloqueo(email)

    user = db.query(models.User).filter(models.User.email == email).first()
    if not user or not auth.verify_password(password, user.password):
        registrar_fallo(email)
        raise HTTPException(status_code=400, detail="Credenciales incorrectas")

    if user.role != "cliente":
        raise HTTPException(status_code=403, detail="Solo clientes en app móvil")

    resetear_intentos(email)

    # Push login-movil (tuyo)
    token_fcm = data.get("token_notificacion")
    if token_fcm:
        NotifierService.send_login_welcome_push(
            token_dispositivo=token_fcm,
            nombre_cliente=user.full_name
        )

    token = auth.create_access_token({"sub": str(user.id), "role": user.role})
    return {"token": token, "user_id": str(user.id), "role": user.role, "name": user.full_name}


@app.post("/api/login-web")
def login_web(data: dict, db: Session = Depends(get_db)):
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    verificar_bloqueo(email)

    user = db.query(models.User).filter(models.User.email == email).first()
    if not user or not auth.verify_password(password, user.password):
        registrar_fallo(email)
        raise HTTPException(status_code=400, detail="Credenciales incorrectas")

    if user.role not in ["taller", "admin"]:
        raise HTTPException(status_code=403, detail="Acceso solo panel web")

    resetear_intentos(email)

    token = auth.create_access_token({"sub": str(user.id), "role": user.role})

    taller = db.query(models.Taller).filter(models.Taller.usuario_id == user.id).first()
    taller_id = None
    tipo_encargado = "dueno"  # 🚀 Por defecto, si es el creador del taller, es el dueño total

    if taller:
        taller_id = str(taller.id)
    else:
        # 🚀 MODIFICADO: Seleccionamos también la columna tipo_encargado de la tabla intermedia
        result = db.execute(
            text("SELECT taller_id, tipo_encargado FROM taller_encargados WHERE user_id = :user_id LIMIT 1"),
            {"user_id": str(user.id)}
        ).fetchone()
        if result:
            taller_id = str(result[0])
            tipo_encargado = str(result[1])  # 🚀 Rescatamos si es 'administrador' o 'tecnico'

    if not taller_id and user.role == "taller":
        raise HTTPException(status_code=404, detail="Este usuario no está asociado a ningún taller")

    # 🚀 RETORNAMOS EL TIPO DE ENCARGADO PARA QUE ANGULAR LO GUARDE Y COMANDE LAS VISTAS
    return {
        "token": token,
        "user_id": str(user.id),
        "taller_id": taller_id,
        "role": user.role,
        "tipo_encargado": tipo_encargado,
        "name": user.full_name
    }


@app.put("/api/usuarios/token-notificacion")
def actualizar_token(usuario_id: str, token: str, db: Session = Depends(get_db)):
    usuario = db.query(models.User).filter(models.User.id == usuario_id).first()
    if not usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    usuario.token_notificacion = token
    db.commit()
    return {"mensaje": "Token de notificación actualizado"}


@app.delete("/api/usuarios/{usuario_id}")
def eliminar_cuenta_usuario(usuario_id: str, db: Session = Depends(get_db)):
    """Elimina cuenta del cliente con borrado en cascada manual (tuyo)."""
    try:
        usuario = db.query(models.User).filter(models.User.id == usuario_id).first()
        if not usuario:
            raise HTTPException(status_code=404, detail="Usuario no encontrado")

        if hasattr(models, 'Vehiculo'):
            db.query(models.Vehiculo).filter(models.Vehiculo.usuario_id == usuario_id).delete()
        if hasattr(models, 'Incidente'):
            db.query(models.Incidente).filter(models.Incidente.cliente_id == usuario_id).delete()

        db.delete(usuario)
        db.commit()
        return {"status": "ok", "message": "Cuenta borrada con éxito"}

    except Exception as e:
        db.rollback()
        print("❌ ERROR AL ELIMINAR CUENTA:", e)
        raise HTTPException(status_code=500, detail=f"Error en base de datos: {str(e)}")


# =============================================================================
# VEHÍCULOS (CU5, CU6)
# =============================================================================

@app.post("/api/vehiculos")
def registrar_vehiculo(data: dict, db: Session = Depends(get_db)):
    nuevo_v = models.Vehicle(
        id=uuid.uuid4(),
        user_id=data['user_id'],
        plate=data['plate'],
        brand=data['brand'],
        model=data['model']
    )
    db.add(nuevo_v)
    db.commit()
    return {"status": "ok", "id": str(nuevo_v.id)}


@app.get("/api/vehiculos/usuario/{usuario_id}")
def listar_vehiculos(usuario_id: str, db: Session = Depends(get_db)):
    return db.query(models.Vehicle).filter(models.Vehicle.user_id == usuario_id).all()


# =============================================================================
# EMERGENCIAS (CU7 - CU13)
# =============================================================================

@app.post("/api/emergencia")
async def crear_emergencia(
    cliente_id: str = Form(...),
    lat: float = Form(...),
    lng: float = Form(...),
    descripcion: str = Form("Emergencia"),
    audio: UploadFile = File(None),
    db: Session = Depends(get_db)
):
    try:
        try:
            cliente_uuid = UUID(cliente_id)
        except Exception:
            raise HTTPException(status_code=400, detail="cliente_id inválido")

        ruta_audio = None
        if audio:
            os.makedirs("uploads/audios", exist_ok=True)
            nombre_archivo = f"{uuid.uuid4()}_{audio.filename}"
            ruta_audio = f"uploads/audios/{nombre_archivo}"
            with open(ruta_audio, "wb") as buffer:
                buffer.write(await audio.read())

        clasificacion, prioridad = clasificar_emergencia(descripcion)

        nuevo_incidente = models.Incidente(
            id=uuid.uuid4(),
            cliente_id=cliente_uuid,
            lat=lat,
            lng=lng,
            descripcion_ia=descripcion,
            clasificacion=clasificacion,
            prioridad=prioridad,
            audio_path=ruta_audio,
            status="pendiente"
        )
        db.add(nuevo_incidente)
        db.commit()
        db.refresh(nuevo_incidente)

        return {
            "status": "ok",
            "incidente_id": str(nuevo_incidente.id),
            "message": "Emergencia registrada"
        }

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        print("ERROR:", e)
        raise HTTPException(status_code=500, detail="Error al registrar emergencia")


@app.post("/api/emergencia/subir-imagen")
async def subir_imagen(
    incidente_id: str = Form(...),
    es_complementaria: bool = Form(False),
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    nombre_archivo = f"{incidente_id}_{archivo.filename}"
    ruta_final = os.path.join("archivos/imagenes", nombre_archivo)
    with open(ruta_final, "wb") as buffer:
        buffer.write(await archivo.read())
    nueva_imagen = models.ImagenIncidente(
        id=uuid.uuid4(),
        incidente_id=incidente_id,
        ruta_imagen=ruta_final,
        es_complementaria=es_complementaria
    )
    db.add(nueva_imagen)
    db.commit()
    return {"mensaje": "Imagen guardada", "ruta": ruta_final}


@app.post("/api/incidentes/crear-ia")
def crear_incidente_ia(data: dict, db: Session = Depends(get_db)):
    # 🚀 RE-ASEGURAMOS EL PARSEO DE DATOS ATÓMICO
    id_crudo = data.get("cliente_id") or data.get("usuario_id")
    latitud = data.get("lat")
    longitud = data.get("lng")
    descripcion = data.get("descripcion", "Emergencia")

    if not id_crudo:
        raise HTTPException(status_code=400, detail="El cliente_id es requerido")

    # Forzamos la conversión a UUID nativo para que PostgreSQL haga el match exacto en el index
    try:
        cliente_uuid = UUID(str(id_crudo))
    except Exception:
        raise HTTPException(status_code=400, detail="El formato del cliente_id no es un UUID válido")

    # 🛑 CANDADO 1: COMPROBACIÓN DE SOLICITUD SIMULTÁNEA ACTIVA
    incidente_activo = db.query(models.Incidente).filter(
        models.Incidente.cliente_id == cliente_uuid, # 👈 Usamos el UUID nativo validado
        models.Incidente.status.in_(["pendiente", "en_camino", "atendiendo", "pagado_en_camino"])
    ).first()

    if incidente_activo:
        raise HTTPException(
            status_code=400,
            detail=f"⚠️ Ya tienes un auxilio vehicular en curso (ID: {incidente_activo.id}, Estado: {incidente_activo.status}). Debes finalizar o cancelar el servicio actual."
        )

    # 🛑 CANDADO 2: CONTROL DE ABUSO POR EXCESO DE CANCELACIONES (MÁX 2 POR DÍA)
    fecha_hoy = datetime.utcnow().date()
    
    cancelaciones_hoy = db.query(models.Incidente).filter(
        models.Incidente.cliente_id == cliente_uuid, # 👈 Usamos el UUID nativo validado
        models.Incidente.status == "cancelado",
        func.date(models.Incidente.fecha_creacion) == fecha_hoy
    ).count()

    if cancelaciones_hoy >= 2:
        raise HTTPException(
            status_code=403,
            detail="🚫 Cuenta suspendida temporalmente por hoy. Has excedido el límite de 2 cancelaciones de servicios. No podrás solicitar más auxilios hasta mañana."
        )

    # 🚀 SI PASA AMBOS CANDADOS, SE PROCEDE A LA INSERCIÓN LIMPIA
    try:
        clasificacion, prioridad = clasificar_emergencia(descripcion)

        nuevo = models.Incidente(
            id=uuid.uuid4(),
            cliente_id=cliente_uuid, # Persistencia limpia
            lat=latitud,
            lng=longitud,
            descripcion_ia=descripcion,
            clasificacion=clasificacion,
            prioridad=prioridad,
            status="pendiente",
            fecha_creacion=datetime.utcnow()
        )
        db.add(nuevo)
        db.commit()
        db.refresh(nuevo)

        return {
            "status": "ok",
            "incidente_id": str(nuevo.id),
            "descripcion": descripcion,
            "clasificacion": clasificacion,
            "prioridad": prioridad
        }
    except Exception as e:
        db.rollback()
        print("❌ ERROR EN INTEGRIDAD SOS:", e)
        raise HTTPException(status_code=500, detail="Error interno al registrar el SOS")

@app.get("/api/incidentes/activa/cliente/{cliente_id}")
def obtener_solicitud_activa_cliente(cliente_id: str, db: Session = Depends(get_db)):
    # 🚀 LA SOLUCIÓN: Buscamos únicamente incidentes que estén en el ciclo transaccional activo
    incidente = db.query(models.Incidente).filter(
        models.Incidente.cliente_id == cliente_id,
        # 🛡️ EXCLUIMOS "cancelado" y "finalizado" para que el SOS se libere al instante
        models.Incidente.status.in_(["pendiente", "en_camino", "atendiendo", "pagado_en_camino"])
    ).first()
    
    if incidente:
        # Buscamos la cotización aceptada si es que el flujo ya avanzó
        cotizacion = db.query(models.Cotizacion).filter(
            models.Cotizacion.incidente_id == incidente.id,
            models.Cotizacion.estado == "aceptada"
        ).first()
        
        monto_real = float(cotizacion.total) if cotizacion else 0.0
        
        return {
            "activa": True,
            "incidente_id": str(incidente.id),
            "status": incidente.status,
            "costo": monto_real
        }
    
    # Si no hay incidentes en esos 4 estatus, el cliente está libre de pedir SOS
    return {"activa": False}


@app.get("/api/incidentes/detalle/{incidente_id}")
def detalle_incidente(incidente_id: str, db: Session = Depends(get_db)):
    incidente = db.query(models.Incidente).filter(
        models.Incidente.id == incidente_id
    ).first()

    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado")

    taller = None
    oferta = None

    if incidente.taller_asignado_id:
        taller = db.query(models.Taller).filter(
            models.Taller.id == incidente.taller_asignado_id
        ).first()
        oferta = db.query(models.OfertaTaller).filter(
            models.OfertaTaller.incidente_id == incidente.id,
            models.OfertaTaller.taller_id == incidente.taller_asignado_id
        ).order_by(models.OfertaTaller.fecha_oferta.desc()).first()

    # 🌟 RETORNO ORIGINAL PROTEGIDO: Restablecemos "lat" y "lng" para el cliente en la raíz
    return {
        "id": str(incidente.id),
        "cliente_id": str(incidente.cliente_id),
        "lat": incidente.lat,  # 🚗 Esto recupera al cliente de inmediato en tu frontend
        "lng": incidente.lng,
        "descripcion": incidente.descripcion_ia,
        "status": incidente.status,
        "taller": {
            "id": str(taller.id),
            "nombre_taller": taller.nombre_taller,
            "especialidad": taller.especialidad,
            "direccion": taller.direccion,
            # 🚀 DINÁMICO: Aseguramos que viajen los flotantes reales si existen, si no None
            "latitud": float(taller.latitud) if (taller and taller.latitud is not None) else None,
            "longitud": float(taller.longitud) if (taller and taller.longitud is not None) else None,
            "rating": float(taller.rating or 0)
        } if taller else None,
        "oferta": {
            "id": str(oferta.id),
            "precio_estimado": float(oferta.precio_estimado),
            "tiempo_llegada_minutos": oferta.tiempo_llegada_minutos,
            "estado_oferta": oferta.estado_oferta
        } if oferta else None
    }


@app.get("/api/emergencia/trazabilidad/{incidente_id}")
def obtener_trazabilidad(incidente_id: str, db: Session = Depends(get_db)):
    incidente = db.query(models.Incidente).filter(
        models.Incidente.id == UUID(incidente_id)
    ).first()

    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no localizado")

    # -------------------------------------------------------------------------
    # 📴 CONTROL DINÁMICO 1: Si todavía no tiene taller asignado
    # -------------------------------------------------------------------------
    if not incidente.taller_asignado_id:
        return {
            "lat": None,        
            "lng": None,       
            "status": incidente.status,
            "message": "Esperando asignación de taller mecánico."
        }

    taller = db.query(models.Taller).filter(models.Taller.id == incidente.taller_asignado_id).first()
    
    # -------------------------------------------------------------------------
    # 🌐 CONTROL DINÁMICO 2: Extracción estricta de la Base de Datos
    # -------------------------------------------------------------------------
    # Convertimos a float si el valor existe, si no, viaja como None de forma segura
    lat_final = float(taller.latitud) if (taller and taller.latitud is not None) else None
    lng_final = float(taller.longitud) if (taller and taller.longitud is not None) else None

    return {
        "lat": lat_final,
        "lng": lng_final,
        "status": incidente.status
    }

@app.put("/api/incidentes/finalizar/{incidente_id}")
def finalizar_incidente(incidente_id: str, db: Session = Depends(get_db)):
    incidente = db.query(models.Incidente).filter(
        models.Incidente.id == incidente_id
    ).first()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado")
    incidente.status = "finalizado"
    db.commit()
    return {"status": "ok", "mensaje": "Servicio finalizado"}


@app.put("/api/incidentes/cancelar/{incidente_id}")
def cancelar_incidente(incidente_id: str, db: Session = Depends(get_db)):
    incidente = db.query(models.Incidente).filter(
        models.Incidente.id == incidente_id
    ).first()
    
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado")
        
    # 🚀 CORRECCIÓN SÍSMO-RESISTENTE: 
    # Permitimos cancelar si está "pendiente", "ofertado" o "en_camino" (aquí es donde ya comprometió al taller).
    # Solo prohibimos la cancelación si el servicio ya fue totalmente "finalizado".
    if incidente.status == "finalizado":
        raise HTTPException(status_code=400, detail="No se puede cancelar un servicio que ya fue finalizado y cobrado")
        
    # Cambiamos el estado de forma limpia en PostgreSQL
    incidente.status = "cancelado"
    db.commit()
    
    return {
        "status": "ok", 
        "mensaje": "Solicitud cancelada correctamente. Se registrará en el historial de control de abuso."
    }

@app.put("/api/incidentes/cancelar-no-llego/{incidente_id}")
def cancelar_no_llego(incidente_id: str, db: Session = Depends(get_db)):
    incidente = db.query(models.Incidente).filter(
        models.Incidente.id == incidente_id
    ).first()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado")
    if incidente.status != "en_camino":
        raise HTTPException(status_code=400, detail="Solo se puede cancelar si está en camino")
    incidente.status = "cancelado_no_llego"
    db.commit()
    return {"status": "ok", "mensaje": "Solicitud cancelada porque el auxilio no llegó"}


# =============================================================================
# FLUJO TALLERES (CU15, CU21, CU23, CU24, CU26)
# =============================================================================

@app.get("/api/incidentes/pendientes")
def obtener_incidentes_pendientes(db: Session = Depends(get_db)):
    return db.query(models.Incidente).filter(
        models.Incidente.status == "pendiente"
    ).all()


@app.get("/api/incidentes/pendientes/{taller_id}")
def incidentes_filtrados(taller_id: str, db: Session = Depends(get_db)):
    servicios = db.execute(
        text(
            "SELECT s.nombre FROM servicios s "
            "JOIN taller_servicios ts ON ts.servicio_id = s.id "
            "WHERE ts.taller_id = :taller_id"
        ),
        {"taller_id": taller_id}
    ).fetchall()

    if not servicios:
        return []

    taller = db.query(models.Taller).filter(models.Taller.id == taller_id).first()

    def servicio_a_clasificacion(nombre: str) -> str:
        n = normalizar(nombre)
        if "llanta" in n: return "llanta"
        if "grua" in n: return "grua"
        if "bateria" in n: return "bateria"
        if "electrico" in n: return "electrico"
        if "aceite" in n: return "aceite"
        if "mecanica" in n: return "mecanica_general"
        return n

    clasificaciones = {servicio_a_clasificacion(row[0]) for row in servicios}

    incidentes = db.query(models.Incidente).filter(
        models.Incidente.status == "pendiente"
    ).all()

    resultado = []
    for inc in incidentes:
        if normalizar(inc.clasificacion) not in clasificaciones:
            continue

        imagen = db.query(models.ImagenIncidente).filter(
            models.ImagenIncidente.incidente_id == inc.id
        ).first()
        imagen_url = None
        if imagen:
            base_url = os.getenv("BASE_URL", "https://auxilio-vehicular.onrender.com",)
            imagen_url = f"{base_url}/{imagen.ruta_imagen.replace(chr(92), '/')}"

        distancia_km = None
        tiempo_estimado_minutos = None
        if taller and taller.latitud and taller.longitud and inc.lat and inc.lng:
            distancia_km = calcular_distancia_km(taller.latitud, taller.longitud, inc.lat, inc.lng)
            tiempo_estimado_minutos = max(1, int((distancia_km / 40) * 60))

        resultado.append({
            "id": str(inc.id),
            "cliente_id": str(inc.cliente_id),
            "descripcion_ia": inc.descripcion_ia,
            "clasificacion": inc.clasificacion,
            "prioridad": inc.prioridad,
            "status": inc.status,
            "lat": inc.lat,
            "lng": inc.lng,
            "fecha_creacion": inc.fecha_creacion,
            "imagen_url": imagen_url,
            "distancia_km": round(distancia_km, 2) if distancia_km is not None else None,
            "tiempo_estimado_minutos": tiempo_estimado_minutos
        })

    def prioridad_valor(p):
        p = (p or "").lower()
        if "alta" in p: return 1
        if "media" in p: return 2
        if "baja" in p: return 3
        return 4

    resultado.sort(key=lambda x: (prioridad_valor(x["prioridad"]), x["fecha_creacion"]))
    return resultado


@app.post("/api/taller/enviar-oferta")
def enviar_oferta(datos: dict, db: Session = Depends(get_db)):
    incidente = db.query(models.Incidente).filter(
        models.Incidente.id == datos["incidente_id"]
    ).first()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado")

    taller = db.query(models.Taller).filter(models.Taller.id == datos["taller_id"]).first()
    if not taller:
        raise HTTPException(status_code=404, detail="Taller no encontrado")

    distancia = calcular_distancia_km(taller.latitud, taller.longitud, incidente.lat, incidente.lng)
    tiempo_min = int((distancia / 40) * 60)

    nueva_oferta = models.OfertaTaller(
        id=uuid.uuid4(),
        incidente_id=datos["incidente_id"],
        taller_id=datos["taller_id"],
        precio_estimado=datos["precio"],
        tiempo_llegada_minutos=tiempo_min,
        mensaje_taller=datos.get("mensaje", "Oferta enviada por el taller"),
        estado_oferta="pendiente"
    )
    incidente.status = "ofertado"

    nueva_notificacion = models.Notificacion(
        id=uuid.uuid4(),
        usuario_id=incidente.cliente_id,
        titulo="Nueva oferta recibida",
        mensaje=f"{taller.nombre_taller} envió una oferta de Bs. {datos['precio']}",
        leido=False
    )
    db.add(nueva_oferta)
    db.add(nueva_notificacion)
    db.commit()
    db.refresh(nueva_oferta)

    return {
        "status": "oferta_enviada",
        "oferta_id": str(nueva_oferta.id),
        "mensaje": "Oferta registrada y notificación creada"
    }


@app.post("/api/emergencia/confirmar-taller")
def confirmar_taller(datos: dict, db: Session = Depends(get_db)):
    incidente = db.query(models.Incidente).filter(
        models.Incidente.id == datos['incidente_id']
    ).first()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado")
    incidente.taller_asignado_id = datos['taller_id']
    incidente.status = "en_camino"
    db.commit()
    return {"status": "Taller confirmado, técnico en camino"}


@app.post("/api/taller/aceptar-solicitud")
def aceptar_solicitud(datos: dict, db: Session = Depends(get_db)):
    incidente = db.query(models.Incidente).filter(
        models.Incidente.id == datos["incidente_id"]
    ).first()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado")
    if incidente.status not in ["pendiente", "ofertado"]:
        raise HTTPException(status_code=400, detail="La solicitud ya fue atendida o cancelada")

    taller = db.query(models.Taller).filter(models.Taller.id == datos["taller_id"]).first()
    if not taller:
        raise HTTPException(status_code=404, detail="Taller no encontrado")

    precio = float(datos["precio"])
    comision = precio * 0.10
    distancia = calcular_distancia_km(taller.latitud, taller.longitud, incidente.lat, incidente.lng)
    tiempo_min = max(1, int((distancia / 40) * 60))
    saldo_actual = float(taller.saldo or 0)

    if saldo_actual < comision:
        raise HTTPException(
            status_code=400,
            detail=f"Saldo insuficiente. Comisión requerida: Bs. {comision:.2f}"
        )

    taller.saldo = saldo_actual - comision

    nueva_oferta = models.OfertaTaller(
        id=uuid.uuid4(),
        incidente_id=incidente.id,
        taller_id=taller.id,
        precio_estimado=precio,
        tiempo_llegada_minutos=tiempo_min,
        mensaje_taller=datos.get("mensaje", "Solicitud aceptada por el taller"),
        estado_oferta="aceptada"
    )
    incidente.taller_asignado_id = taller.id
    incidente.status = "en_camino"

    notificacion = models.Notificacion(
        id=uuid.uuid4(),
        usuario_id=incidente.cliente_id,
        titulo="Solicitud aceptada",
        mensaje=f"{taller.nombre_taller} aceptó tu solicitud de auxilio.",
        leido=False
    )
    db.add(nueva_oferta)
    db.add(notificacion)
    db.commit()
    db.refresh(nueva_oferta)

    return {
        "status": "ok",
        "mensaje": "Solicitud aceptada correctamente",
        "incidente_id": str(incidente.id),
        "oferta_id": str(nueva_oferta.id)
    }


@app.get("/api/ofertas/incidente/{incidente_id}")
def obtener_ofertas_incidente(incidente_id: str, db: Session = Depends(get_db)):
    ofertas = db.query(models.OfertaTaller).filter(
        models.OfertaTaller.incidente_id == incidente_id
    ).all()

    resultado = []
    for oferta in ofertas:
        taller = db.query(models.Taller).filter(models.Taller.id == oferta.taller_id).first()
        resultado.append({
            "id": str(oferta.id),
            "incidente_id": str(oferta.incidente_id),
            "taller_id": str(oferta.taller_id),
            "nombre_taller": taller.nombre_taller if taller else "Taller",
            "precio_estimado": oferta.precio_estimado,
            "tiempo_llegada_minutos": oferta.tiempo_llegada_minutos,
            "mensaje_taller": oferta.mensaje_taller,
            "estado_oferta": oferta.estado_oferta,
            "fecha_oferta": oferta.fecha_oferta
        })
    return resultado


@app.get("/api/taller/solicitudes-atendiendo/{taller_id}")
def solicitudes_atendiendo(taller_id: str, db: Session = Depends(get_db)):
    """Versión blindada: Jala incidentes basados en las cotizaciones del taller."""
    
    # 🚀 CONSULTA COMPENSATORIA: En lugar de mirar 'taller_asignado_id' (que la app no guardó),
    # buscamos todos los incidentes donde NUESTRO taller haya enviado una cotización 
    # y que sigan activos (que no estén finalizados).
    query = text("""
        SELECT DISTINCT i.* FROM incidentes i
        JOIN cotizaciones c ON c.incidente_id = i.id
        WHERE c.taller_id = :taller_id 
          AND i.status != 'finalizado'
    """)
    
    incidentes = db.execute(query, {"taller_id": taller_id}).fetchall()

    resultado = []
    for inc in incidentes:
        # Buscamos la imagen si existe
        imagen = db.query(models.ImagenIncidente).filter(
            models.ImagenIncidente.incidente_id == inc.id
        ).first()
        imagen_url = None
        if imagen:
            base_url = os.getenv("BASE_URL", "http://localhost:5000")
            imagen_url = f"{base_url}/{imagen.ruta_imagen.replace(chr(92), '/')}"

        # Jalamo el precio directo de la cotización que envió tu taller
        cotizacion = db.query(models.Cotizacion).filter(
            models.Cotizacion.incidente_id == inc.id,
            models.Cotizacion.taller_id == taller_id
        ).first()
        
        precio_final = getattr(cotizacion, 'costo', 0) if cotizacion else 0.0

        resultado.append({
            "id": str(inc.id),
            "descripcion": inc.descripcion_ia if getattr(inc, 'descripcion_ia', None) else "Auxilio Vehicular Activo",
            "lat": inc.lat,
            "lng": inc.lng,
            "status": inc.status,
            "precio": float(precio_final),
            "tiempo": 15, # Simulación de tiempo estimado en minutos
            "fecha": inc.fecha_creacion,
            "imagen_url": imagen_url
        })
    return resultado


# =============================================================================
# COTIZACIONES (del colega — panel cliente ve cotizaciones recibidas)
# =============================================================================

@app.post("/api/cotizaciones")
def crear_cotizacion(
    data: schemas.CotizacionCreate,
    db: Session = Depends(get_db)
):
    """El taller crea una cotización para un incidente."""
    total = sum(item.costo for item in data.items)

    cotizacion = models.Cotizacion(
        id=uuid.uuid4(),
        incidente_id=data.incidente_id,
        taller_id=data.taller_id,
        cliente_id=data.cliente_id,
        descripcion_problema=data.descripcion_problema,
        tiempo_entrega_dias=data.tiempo_entrega_dias,
        total=total
    )
    db.add(cotizacion)
    db.commit()
    db.refresh(cotizacion)

    for item in data.items:
        detalle = models.DetalleCotizacion(
            id=uuid.uuid4(),
            cotizacion_id=cotizacion.id,
            descripcion_servicio=item.descripcion_servicio,
            costo=item.costo
        )
        db.add(detalle)
    db.commit()

    return {
        "mensaje": "Cotización creada",
        "cotizacion_id": str(cotizacion.id),
        "total": total
    }


@app.get("/api/cotizacion/{incidente_id}")
def obtener_cotizacion(incidente_id: str, db: Session = Depends(get_db)):
    """Devuelve la cotización de un incidente con su detalle de ítems."""
    cotizacion = db.query(models.Cotizacion).filter(
        models.Cotizacion.incidente_id == incidente_id
    ).first()

    if not cotizacion:
        raise HTTPException(status_code=404, detail="Cotización no encontrada")

    detalles = db.query(models.DetalleCotizacion).filter(
        models.DetalleCotizacion.cotizacion_id == cotizacion.id
    ).all()

    return {"cotizacion": cotizacion, "items": detalles}

@app.get("/api/cotizaciones/cliente/{cliente_id}")
def obtener_cotizaciones_cliente(cliente_id: str, db: Session = Depends(get_db)):
    """
    Panel del CLIENTE: Mapea de forma relacional y enriquecida las cotizaciones
    recibidas para que Flutter pueda estructurar las tarjetas de servicios.
    """
    # 🚀 CONTROL DE SEGURIDAD: Si Flutter envía "null" o "undefined" por delay en el Storage,
    # retornamos un arreglo vacío de inmediato de forma segura sin romper el hilo.
    if not cliente_id or cliente_id in ["null", "undefined"]:
        return []

    try:
        cotizaciones = db.query(models.Cotizacion).filter(
            models.Cotizacion.cliente_id == UUID(cliente_id),
            models.Cotizacion.estado == "pendiente"
        ).all()
    except ValueError:
        # En caso de que llegue cualquier otra cadena mal formada que no sea un UUID válido
        return []
    
    resultado = []
    for c in cotizaciones:
        taller = db.query(models.Taller).filter(models.Taller.id == c.taller_id).first()
        
        # Recuperamos el desglose de repuestos vinculados
        detalles = db.execute(
            text("SELECT descripcion_servicio, costo FROM detalle_cotizaciones WHERE cotizacion_id = :cid"),
            {"cid": str(c.id)}
        ).fetchall()
        
        resultado.append({
            "cotizacion_id": str(c.id),
            "incidente_id": str(c.incidente_id),
            "taller_id": str(c.taller_id),
            "nombre_taller": taller.nombre_taller if taller else "Taller Mecánico",
            "rating": float(taller.rating or 4.8) if taller else 4.8,
            "descripcion_problema": c.descripcion_problema or "Diagnóstico Estructurado",
            "tiempo_entrega_dias": c.tiempo_entrega_dias or 1,
            "total": float(c.total or 0.00),
            "items": [{"detalle": row[0], "costo": float(row[1])} for row in detalles]
        })
        
    return resultado


@app.put("/api/cotizacion/aceptar/{cotizacion_id}")
def aceptar_cotizacion(cotizacion_id: str, db: Session = Depends(get_db)):
    """
    El cliente acepta una cotización.
    → cotizacion.estado = 'aceptada'
    → incidente.status = 'atendiendo'  (el taller lo verá en 🚗 En atención)
    """
    cotizacion = db.query(models.Cotizacion).filter(
        models.Cotizacion.id == cotizacion_id
    ).first()
    if not cotizacion:
        raise HTTPException(status_code=404, detail="Cotización no encontrada")

    cotizacion.estado = "aceptada"

    incidente = db.query(models.Incidente).filter(
        models.Incidente.id == cotizacion.incidente_id
    ).first()
    if incidente:
        incidente.status = "atendiendo"

    db.commit()
    return {"mensaje": "Cotización aceptada"}


@app.put("/api/cotizacion/rechazar/{cotizacion_id}")
def rechazar_cotizacion(cotizacion_id: str, db: Session = Depends(get_db)):
    """
    El cliente rechaza una cotización.
    → cotizacion.estado = 'rechazada'
    → incidente.status vuelve a 'pendiente'
    """
    cotizacion = db.query(models.Cotizacion).filter(
        models.Cotizacion.id == cotizacion_id
    ).first()
    if not cotizacion:
        raise HTTPException(status_code=404, detail="Cotización no encontrada")

    cotizacion.estado = "rechazada"

    incidente = db.query(models.Incidente).filter(
        models.Incidente.id == cotizacion.incidente_id
    ).first()
    if incidente:
        incidente.status = "pendiente"

    db.commit()
    return {"mensaje": "Cotización rechazada"}


@app.get("/api/cotizaciones/taller/{taller_id}")
def obtener_cotizaciones_taller(taller_id: str, db: Session = Depends(get_db)):
    """Panel del TALLER: todas las cotizaciones enviadas por ese taller."""
    return db.query(models.Cotizacion).filter(
        models.Cotizacion.taller_id == taller_id
    ).all()


# =============================================================================
# REGISTRAR TALLER
# =============================================================================

@app.post("/api/registrar-taller")
def registrar_taller(data: dict, db: Session = Depends(get_db)):
    try:
        email = data["email"].strip().lower()
        if db.query(models.User).filter(models.User.email == email).first():
            raise HTTPException(status_code=400, detail="El correo ya existe")

        nuevo_user = models.User(
            id=uuid.uuid4(),
            email=email,
            password=auth.get_password_hash(data["password"]),
            role="taller",
            full_name=data["nombre"],
            phone=data.get("telefono", "")
        )
        db.add(nuevo_user)
        db.commit()
        db.refresh(nuevo_user)

        nuevo_taller = models.Taller(
            id=uuid.uuid4(),
            usuario_id=nuevo_user.id,
            nombre_taller=data["nombre_taller"],
            especialidad=data.get("especialidad", ""),
            direccion=data.get("direccion", ""),
            # 🚀 PURIFICACIÓN: Si no envían latitud/longitud al registrarse, nacen como None en la BD
            latitud=data.get("latitud") if data.get("latitud") is not None else None,
            longitud=data.get("longitud") if data.get("longitud") is not None else None,
            rating=0,
            disponible=True,
            saldo=0
        )
        db.add(nuevo_taller)
        db.commit()
        db.refresh(nuevo_taller)
        return {
            "status": "ok",
            "user_id": str(nuevo_user.id),
            "taller_id": str(nuevo_taller.id)
        }

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        print("ERROR REGISTRAR TALLER:", e)
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# PERFIL TALLER
# =============================================================================

@app.get("/api/taller/perfil/{user_id}")
def obtener_perfil_taller(user_id: str, db: Session = Depends(get_db)):
    taller = db.query(models.Taller).filter(models.Taller.usuario_id == user_id).first()
    es_dueno = True

    if not taller:
        result = db.execute(
            text("SELECT taller_id FROM taller_encargados WHERE user_id = :user_id LIMIT 1"),
            {"user_id": user_id}
        ).fetchone()
        if not result:
            raise HTTPException(status_code=404, detail="Taller no encontrado")
        taller = db.query(models.Taller).filter(models.Taller.id == result[0]).first()
        es_dueno = False

    return {
        "id": str(taller.id),
        "usuario_id": str(taller.usuario_id),
        "nombre_taller": taller.nombre_taller,
        "especialidad": taller.especialidad,
        "direccion": taller.direccion,
        "latitud": taller.latitud,
        "longitud": taller.longitud,
        "rating": float(taller.rating or 0),
        "disponible": taller.disponible,
        "es_dueno": es_dueno
    }


@app.put("/api/taller/perfil/{taller_id}")
def actualizar_perfil_taller(taller_id: str, data: dict, db: Session = Depends(get_db)):
    taller = db.query(models.Taller).filter(models.Taller.id == taller_id).first()
    if not taller:
        raise HTTPException(status_code=404, detail="Taller no encontrado")

    taller.nombre_taller = data.get("nombre_taller", taller.nombre_taller)
    taller.especialidad = data.get("especialidad", taller.especialidad)
    taller.direccion = data.get("direccion", taller.direccion)
    taller.latitud = data.get("latitud", taller.latitud)
    taller.longitud = data.get("longitud", taller.longitud)
    taller.disponible = data.get("disponible", taller.disponible)

    db.commit()
    db.refresh(taller)
    return {"status": "ok", "mensaje": "Perfil actualizado correctamente"}


@app.get("/api/taller/saldo/{taller_id}")
def saldo_taller(taller_id: str, db: Session = Depends(get_db)):
    taller = db.query(models.Taller).filter(models.Taller.id == taller_id).first()
    if not taller:
        raise HTTPException(status_code=404, detail="Taller no encontrado")

    ofertas = db.query(models.OfertaTaller).filter(
        models.OfertaTaller.taller_id == taller_id,
        models.OfertaTaller.estado_oferta == "aceptada"
    ).all()

    total_servicios = sum(float(o.precio_estimado or 0) for o in ofertas)
    comision = total_servicios * 0.10

    return {
        "saldo": float(taller.saldo or 0),
        "total_servicios": total_servicios,
        "comision": comision
    }


@app.post("/api/taller/recargar-saldo")
def recargar_saldo(data: dict, db: Session = Depends(get_db)):
    taller = db.query(models.Taller).filter(models.Taller.id == data["taller_id"]).first()
    if not taller:
        raise HTTPException(status_code=404, detail="Taller no encontrado")
    monto = float(data["monto"])
    if monto <= 0:
        raise HTTPException(status_code=400, detail="Monto inválido")
    taller.saldo = float(taller.saldo or 0) + monto
    db.commit()
    return {"status": "ok", "saldo": taller.saldo}

@app.post("/api/taller/encargados")
def registrar_encargado(data: dict, db: Session = Depends(get_db)):
    creador_id = data.get("creador_id")
    email_limpio = data.get("email", "").strip().lower()
    tipo_solicitado = data.get("tipo_encargado", "tecnico")
    taller_id_final = data.get("taller_id")

    # 1. Validar correo duplicado
    if db.query(models.User).filter(models.User.email == email_limpio).first():
        raise HTTPException(status_code=400, detail="El correo ya existe.")

    # 2. Verificar si el creador es el Dueño Directo
    taller = db.query(models.Taller).filter(models.Taller.usuario_id == creador_id).first()
    
    if taller:
        # Si es el dueño, tiene poder absoluto (puede crear admin o técnico)
        taller_id_final = str(taller.id)
    else:
        # Si NO es el dueño, verificamos si es un encargado administrador
        es_admin = db.execute(
            text("SELECT 1 FROM taller_encargados WHERE user_id = :user_id AND tipo_encargado = 'administrador'"),
            {"user_id": creador_id}
        ).fetchone()
        
        if not es_admin:
            raise HTTPException(status_code=403, detail="No tienes permisos para registrar personal.")
        
        # 🚨 RESTRICCIÓN CLAVE: Si es administrador, NO puede crear otro administrador
        if tipo_solicitado == "administrador":
            raise HTTPException(status_code=403, detail="Los administradores solo pueden registrar técnicos.")

    # 3. Crear el usuario en la tabla 'users'
    nuevo_user = models.User(
        id=uuid.uuid4(),
        email=email_limpio,
        password=auth.get_password_hash(data.get("password", "")),
        role="taller", 
        full_name=data.get("nombre", "").strip(),
        phone=data.get("telefono", "")
    )
    db.add(nuevo_user)
    db.commit()

    # 4. Insertar en la tabla relacional
    db.execute(
        text("INSERT INTO taller_encargados (taller_id, user_id, tipo_encargado) VALUES (:taller_id, :user_id, :tipo)"),
        {"taller_id": str(taller_id_final), "user_id": str(nuevo_user.id), "tipo": tipo_solicitado}
    )
    db.commit()

    return {"status": "ok", "user_id": str(nuevo_user.id), "taller_id": str(taller_id_final)}

@app.get("/api/taller/encargados/{taller_id}")
def listar_encargados(taller_id: str, db: Session = Depends(get_db)):
    filas = db.execute(
        text("""
            SELECT u.id, u.full_name, u.email, u.phone
            FROM taller_encargados te
            JOIN users u ON u.id = te.user_id
            WHERE te.taller_id = :taller_id
        """),
        {"taller_id": taller_id}
    ).fetchall()

    return [{"id": str(f[0]), "nombre": f[1], "email": f[2], "telefono": f[3]} for f in filas]


# =============================================================================
# SERVICIOS
# =============================================================================

@app.get("/api/servicios")
def obtener_servicios(db: Session = Depends(get_db)):
    servicios_base = ["Llanta", "Batería", "Grúa", "Mecánica general", "Cambio de aceite", "Auxilio eléctrico"]
    for nombre in servicios_base:
        existe = db.execute(
            text("SELECT id FROM servicios WHERE nombre = :nombre"),
            {"nombre": nombre}
        ).fetchone()
        if not existe:
            db.execute(text("INSERT INTO servicios (nombre) VALUES (:nombre)"), {"nombre": nombre})
    db.commit()

    filas = db.execute(text("SELECT id, nombre FROM servicios ORDER BY nombre")).fetchall()
    return [{"id": str(f[0]), "nombre": f[1]} for f in filas]


@app.post("/api/taller/servicios")
def guardar_servicios(data: dict, db: Session = Depends(get_db)):
    taller_id = data.get("taller_id")
    servicios = data.get("servicios", [])
    try:
        db.execute(text("DELETE FROM taller_servicios WHERE taller_id = :tid"), {"tid": taller_id})
        for sid in servicios:
            db.execute(
                text("INSERT INTO taller_servicios (taller_id, servicio_id) VALUES (:taller_id, :servicio_id)"),
                {"taller_id": taller_id, "servicio_id": sid}
            )
        db.commit()
        return {"status": "ok", "mensaje": "Servicios actualizados correctamente"}
    except Exception as e:
        db.rollback()
        print("ERROR AL GUARDAR SERVICIOS:", e)
        raise HTTPException(status_code=500, detail="Error interno al asignar servicios")


@app.get("/api/taller/servicios/{taller_id}")
def obtener_servicios_taller(taller_id: str, db: Session = Depends(get_db)):
    filas = db.execute(
        text("SELECT servicio_id FROM taller_servicios WHERE taller_id = :taller_id"),
        {"taller_id": taller_id}
    ).fetchall()
    return [str(f[0]) for f in filas]


# =============================================================================
# NOTIFICACIONES (CU16)
# =============================================================================

@app.get("/api/notificaciones/{usuario_id}")
def obtener_notificaciones(usuario_id: str, db: Session = Depends(get_db)):
    try:
        val_id = UUID(usuario_id)
        return db.query(models.Notificacion).filter(
            models.Notificacion.usuario_id == val_id,
            models.Notificacion.leido == False
        ).all()
    except Exception:
        return []


@app.put("/api/notificaciones/leer/{notificacion_id}")
def marcar_leida(notificacion_id: str, db: Session = Depends(get_db)):
    notif = db.query(models.Notificacion).filter(models.Notificacion.id == notificacion_id).first()
    if notif:
        notif.leido = True
        db.commit()
    return {"status": "ok"}


# =============================================================================
# PERFIL USUARIO
# =============================================================================

@app.get("/api/perfil/{user_id}")
def obtener_perfil(user_id: str, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return {"id": str(user.id), "name": user.full_name, "email": user.email, "phone": user.phone}


@app.put("/api/perfil/{user_id}")
def actualizar_perfil(user_id: str, data: dict, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    user.full_name = data["name"]
    user.phone = data["phone"]
    db.commit()
    return {"status": "ok"}


# =============================================================================
# REPORTES Y ADMIN (CU25, CU28)
# =============================================================================

@app.get("/api/historial/{usuario_id}")
def obtener_historial(usuario_id: str, db: Session = Depends(get_db)):
    return db.query(models.HistorialServicio).filter(
        (models.HistorialServicio.cliente_id == usuario_id) |
        (models.HistorialServicio.taller_id == usuario_id)
    ).all()


@app.get("/api/admin/reportes")
def reportes_generales(db: Session = Depends(get_db)):
    total = db.query(models.HistorialServicio).count()
    ingresos = db.query(func.sum(models.HistorialServicio.monto_final)).scalar()
    return {"servicios_realizados": total, "recaudacion": ingresos or 0}


# =============================================================================
# MAPAS DE FRECUENCIA (del colega — panel admin/web)
# =============================================================================

@app.get("/api/mapa-frecuencia")
def mapa_frecuencia(db: Session = Depends(get_db)):
    incidentes = db.query(models.Incidente).all()
    return [
        {"lat": i.lat, "lng": i.lng, "prioridad": i.prioridad, "clasificacion": i.clasificacion}
        for i in incidentes if i.lat and i.lng
    ]


@app.get("/api/frecuencia-accidentes")
def frecuencia_accidentes(db: Session = Depends(get_db)):
    incidentes = db.query(models.Incidente).all()
    return [
        {"lat": i.lat, "lng": i.lng, "prioridad": i.prioridad, "status": i.status}
        for i in incidentes if i.lat and i.lng
    ]


@app.get("/api/frecuencia-zonas")
def frecuencia_zonas(db: Session = Depends(get_db)):
    incidentes = db.query(models.Incidente).all()
    zonas = {}
    for i in incidentes:
        if not i.lat or not i.lng:
            continue
        clave = (round(i.lat, 3), round(i.lng, 3))
        zonas[clave] = zonas.get(clave, 0) + 1
    return [{"lat": lat, "lng": lng, "cantidad": cantidad} for (lat, lng), cantidad in zonas.items()]


# =============================================================================
# CHAT IA con GEMINI (del colega)
# =============================================================================

@app.post("/api/chat-ia")
def chat_ia(data: schemas.PreguntaIA, db: Session = Depends(get_db)):
    total_incidentes = db.query(models.Incidente).count()
    total_talleres = db.query(models.Taller).count()
    total_cotizaciones = db.query(models.Cotizacion).count()
    total_usuarios = db.query(models.User).count()
    incidentes_pendientes = db.query(models.Incidente).filter(models.Incidente.status == "pendiente").count()
    incidentes_atendiendo = db.query(models.Incidente).filter(models.Incidente.status == "atendiendo").count()

    contexto = f"""
    Base de datos Auxilio Vehicular

    Total usuarios: {total_usuarios}
    Total talleres: {total_talleres}
    Total incidentes: {total_incidentes}
    Total cotizaciones: {total_cotizaciones}
    Incidentes pendientes: {incidentes_pendientes}
    Incidentes atendiendo: {incidentes_atendiendo}

    Responde usando solamente esta información.
    """

    respuesta = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=contexto + "\n\nPregunta: " + data.pregunta
    )
    return {"respuesta": respuesta.text}

@app.get("/api/modelos")
def listar_modelos():
    return [m.name for m in client.models.list()]


# =============================================================================
# ENDPOINTS NUEVOS DEL COLEGA (no existían en el archivo base)
# =============================================================================

@app.get("/api/taller/solicitudes-atendiendo-colega/{taller_id}")
# NOTA: Este endpoint es equivalente a /api/taller/solicitudes-atendiendo/{taller_id} del archivo base
# pero filtra por status="atendiendo" en lugar de "en_camino". Se añade con ruta distinta
# para no pisar tu lógica. Revisa cuál de las dos necesita el panel web del colega.
def solicitudes_atendiendo_colega(taller_id: str, db: Session = Depends(get_db)):
    incidentes = db.query(models.Incidente).filter(
        models.Incidente.taller_asignado_id == taller_id,
        models.Incidente.status == "atendiendo"
    ).all()
    resultado = []
    for inc in incidentes:
        resultado.append({
            "id": str(inc.id),
            "descripcion": inc.descripcion_ia,
            "lat": inc.lat,
            "lng": inc.lng,
            "status": inc.status,
            "precio": 0,
            "tiempo": 0,
            "fecha": str(inc.fecha_creacion),
            "imagen_url": None
        })
    return resultado


@app.put("/api/incidentes/finalizar-con-cotizacion/{incidente_id}")
# NOTA: Este endpoint es diferente a tu /api/incidentes/finalizar/{incidente_id}.
# El del colega exige una cotización aceptada y descuenta comisión del saldo del taller.
# El tuyo simplemente cambia el status. Se añade con ruta distinta para no afectarte.
def finalizar_incidente_con_cotizacion(incidente_id: str, db: Session = Depends(get_db)):
    incidente = db.query(models.Incidente).filter(
        models.Incidente.id == incidente_id
    ).first()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado")

    cotizacion = db.query(models.Cotizacion).filter(
        models.Cotizacion.incidente_id == incidente.id,
        models.Cotizacion.estado == "aceptada"
    ).first()
    if not cotizacion:
        raise HTTPException(status_code=404, detail="No existe una cotización aceptada")

    taller = db.query(models.Taller).filter(
        models.Taller.id == incidente.taller_asignado_id
    ).first()
    if not taller:
        raise HTTPException(status_code=404, detail="Taller no encontrado")

    monto_servicio = float(cotizacion.total or 0)
    comision = monto_servicio * 0.10
    saldo_actual = float(taller.saldo or 0)
    taller.saldo = max(0, saldo_actual - comision)
    incidente.status = "finalizado"
    db.commit()

    return {
        "status": "ok",
        "mensaje": "Servicio finalizado",
        "monto_servicio": monto_servicio,
        "comision_cobrada": comision,
        "saldo_restante": taller.saldo
    }


@app.get("/api/kpi-negocio")
def kpi_negocio(db: Session = Depends(get_db)):
    total_incidentes = db.query(models.Incidente).count()
    incidentes_finalizados = db.query(models.Incidente).filter(models.Incidente.status == "finalizado").count()
    pendientes = db.query(models.Incidente).filter(models.Incidente.status == "pendiente").count()
    atendiendo = db.query(models.Incidente).filter(models.Incidente.status == "atendiendo").count()
    cancelados = db.query(models.Incidente).filter(models.Incidente.status == "cancelado").count()
    total_cotizaciones = db.query(models.Cotizacion).count()
    cotizaciones_aceptadas = db.query(models.Cotizacion).filter(models.Cotizacion.estado == "aceptada").count()
    cotizaciones_pendientes = db.query(models.Cotizacion).filter(models.Cotizacion.estado == "pendiente").count()
    cotizaciones_rechazadas = db.query(models.Cotizacion).filter(models.Cotizacion.estado == "rechazada").count()
    ingresos = db.query(func.sum(models.Cotizacion.total)).filter(models.Cotizacion.estado == "aceptada").scalar() or 0
    comisiones = ingresos * 0.10
    porcentaje_aceptacion = round((cotizaciones_aceptadas / total_cotizaciones) * 100, 2) if total_cotizaciones > 0 else 0

    return {
        "incidentes": total_incidentes,
        "finalizados": incidentes_finalizados,
        "pendientes": pendientes,
        "atendiendo": atendiendo,
        "cancelados": cancelados,
        "cotizaciones": total_cotizaciones,
        "aceptadas": cotizaciones_aceptadas,
        "cotizaciones_pendientes": cotizaciones_pendientes,
        "cotizaciones_rechazadas": cotizaciones_rechazadas,
        "ingresos": round(ingresos, 2),
        "comisiones": round(comisiones, 2),
        "porcentaje_aceptacion": porcentaje_aceptacion
    }

#//////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////primer cambio//////////////////////////////////////////////////
#//////////////////////////////////////////////////////////////////////////////////////////////
@app.get("/api/reporte-pdf")
def generar_reporte_pdf(db: Session = Depends(get_db)):

    total_usuarios = db.query(models.User).count()
    total_talleres = db.query(models.Taller).count()
    total_vehiculos = db.query(models.Vehicle).count()
    total_incidentes = db.query(models.Incidente).count()
    total_cotizaciones = db.query(models.Cotizacion).count()

    incidentes_pendientes = db.query(models.Incidente)\
        .filter(models.Incidente.status == "pendiente")\
        .count()

    incidentes_finalizados = db.query(models.Incidente)\
        .filter(models.Incidente.status == "finalizado")\
        .count()

    talleres_disponibles = db.query(models.Taller)\
        .filter(models.Taller.disponible == True)\
        .count()

    cotizaciones_pendientes = db.query(models.Cotizacion)\
        .filter(models.Cotizacion.estado == "pendiente")\
        .count()

    cotizaciones_aceptadas = db.query(models.Cotizacion)\
        .filter(models.Cotizacion.estado == "aceptada")\
        .count()

    saldo_total_talleres = sum(
        t.saldo or 0
        for t in db.query(models.Taller).all()
    )

    archivo = "reporte_auxilio.pdf"

    doc = SimpleDocTemplate(archivo)
    estilos = getSampleStyleSheet()

    contenido = [

        Paragraph("SISTEMA DE AUXILIO VEHICULAR", estilos["Title"]),
        Paragraph("Reporte Ejecutivo", estilos["Heading2"]),
        Paragraph(
            f"Fecha de generación: {datetime.now().strftime('%d/%m/%Y %H:%M')}",
            estilos["Normal"]
        ),

        Spacer(1, 20),

        Paragraph("RESUMEN GENERAL", estilos["Heading2"]),
        Spacer(1, 10),

        Paragraph(f"Total Usuarios Registrados: {total_usuarios}", estilos["Normal"]),
        Paragraph(f"Total Talleres Registrados: {total_talleres}", estilos["Normal"]),
        Paragraph(f"Total Vehículos Registrados: {total_vehiculos}", estilos["Normal"]),
        Paragraph(f"Total Incidentes Registrados: {total_incidentes}", estilos["Normal"]),
        Paragraph(f"Total Cotizaciones Registradas: {total_cotizaciones}", estilos["Normal"]),

        Spacer(1, 20),

        Paragraph("INDICADORES DE INCIDENTES", estilos["Heading2"]),
        Spacer(1, 10),

        Paragraph(
            f"Incidentes Pendientes de Atención: {incidentes_pendientes}",
            estilos["Normal"]
        ),

        Paragraph(
            f"Incidentes Finalizados: {incidentes_finalizados}",
            estilos["Normal"]
        ),

        Spacer(1, 20),

        Paragraph("INDICADORES DE TALLERES", estilos["Heading2"]),
        Spacer(1, 10),

        Paragraph(
            f"Talleres Disponibles para Atención: {talleres_disponibles}",
            estilos["Normal"]
        ),

        Paragraph(
            f"Saldo Acumulado de Talleres: Bs. {saldo_total_talleres:.2f}",
            estilos["Normal"]
        ),
    ]

    # Últimos talleres
    talleres = db.query(models.Taller).limit(5).all()

    contenido.append(Spacer(1, 20))
    contenido.append(
        Paragraph("TALLERES REGISTRADOS", estilos["Heading2"])
    )

    for t in talleres:
        contenido.append(
            Paragraph(
                f"• {t.nombre_taller} | Especialidad: {t.especialidad} | Rating: {t.rating}",
                estilos["Normal"]
            )
        )

    # Últimos incidentes
    incidentes = db.query(models.Incidente)\
        .order_by(models.Incidente.fecha_creacion.desc())\
        .limit(5)\
        .all()

    contenido.append(Spacer(1, 20))
    contenido.append(
        Paragraph("ULTIMOS INCIDENTES REGISTRADOS", estilos["Heading2"])
    )

    for i in incidentes:
        contenido.append(
            Paragraph(
                f"• ID: {str(i.id)[:8]} | Clasificación: {i.clasificacion} | Prioridad: {i.prioridad} | Estado: {i.status}",
                estilos["Normal"]
            )
        )

    # Últimas cotizaciones
    cotizaciones = db.query(models.Cotizacion)\
        .order_by(models.Cotizacion.fecha_creacion.desc())\
        .limit(5)\
        .all()

    contenido.append(Spacer(1, 20))
    contenido.append(
        Paragraph("ULTIMAS COTIZACIONES REGISTRADAS", estilos["Heading2"])
    )

    for c in cotizaciones:
        contenido.append(
            Paragraph(
                f"• Cotización: {str(c.id)[:8]} | Monto: Bs. {c.total} | Tiempo: {c.tiempo_entrega_dias} días | Estado: {c.estado}",
                estilos["Normal"]
            )
        )

    contenido.append(Spacer(1, 20))

    contenido.append(
        Paragraph("INDICADORES DE COTIZACIONES", estilos["Heading2"])
    )

    contenido.append(
        Paragraph(
            f"Cotizaciones Pendientes: {cotizaciones_pendientes}",
            estilos["Normal"]
        )
    )

    contenido.append(
        Paragraph(
            f"Cotizaciones Aceptadas: {cotizaciones_aceptadas}",
            estilos["Normal"]
        )
    )

    doc.build(contenido)

    return FileResponse(
        archivo,
        filename="Reporte_Auxilio_Vehicular.pdf",
        media_type="application/pdf"
    )
#//////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////primer cambio//////////////////////////////////////////////////
#//////////////////////////////////////////////////////////////////////////////////////////////
#//////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////2 cambio//////////////////////////////////////////////////
#//////////////////////////////////////////////////////////////////////////////////////////////
@app.get("/api/reporte-excel")
def generar_reporte_excel(db: Session = Depends(get_db)):

    total_incidentes = db.query(models.Incidente).count()
    total_talleres = db.query(models.Taller).count()
    total_usuarios = db.query(models.User).count()
    total_vehiculos = db.query(models.Vehicle).count()
    total_cotizaciones = db.query(models.Cotizacion).count()

    archivo = "reporte_auxilio.xlsx"

    wb = Workbook()

    # =========================
    # HOJA 1 - RESUMEN GENERAL
    # =========================
    ws = wb.active
    ws.title = "Resumen"

    ws.append(["SISTEMA DE AUXILIO VEHICULAR"])
    ws.append([])
    ws.append(["Indicador", "Cantidad"])

    ws.append(["Usuarios", total_usuarios])
    ws.append(["Talleres", total_talleres])
    ws.append(["Vehículos", total_vehiculos])
    ws.append(["Incidentes", total_incidentes])
    ws.append(["Cotizaciones", total_cotizaciones])

    # =========================
    # HOJA 2 - COTIZACIONES
    # =========================
    ws2 = wb.create_sheet("Cotizaciones")

    ws2.append([
        "ID Cotización",
        "Monto Total",
        "Días Entrega",
        "Estado"
    ])

    cotizaciones = db.query(models.Cotizacion)\
        .order_by(models.Cotizacion.fecha_creacion.desc())\
        .all()

    for c in cotizaciones:
        ws2.append([
            str(c.id),
            c.total,
            c.tiempo_entrega_dias,
            c.estado
        ])

    # =========================
    # HOJA 3 - INCIDENTES
    # =========================
    ws3 = wb.create_sheet("Incidentes")

    ws3.append([
        "ID",
        "Clasificación",
        "Prioridad",
        "Estado"
    ])

    incidentes = db.query(models.Incidente)\
        .order_by(models.Incidente.fecha_creacion.desc())\
        .all()

    for i in incidentes:
        ws3.append([
            str(i.id),
            i.clasificacion,
            i.prioridad,
            i.status
        ])

    # =========================
    # HOJA 4 - TALLERES
    # =========================
    ws4 = wb.create_sheet("Talleres")

    ws4.append([
        "Nombre Taller",
        "Especialidad",
        "Rating",
        "Disponible"
    ])

    talleres = db.query(models.Taller).all()

    for t in talleres:
        ws4.append([
            t.nombre_taller,
            t.especialidad,
            t.rating,
            "Sí" if t.disponible else "No"
        ])

    wb.save(archivo)

    return FileResponse(
        archivo,
        filename="Reporte_Auxilio_Vehicular.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

#//////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////2 cambio//////////////////////////////////////////////////
#//////////////////////////////////////////////////////////////////////////////////////////////
@app.get("/api/reporte-inteligente")
def reporte_inteligente(db: Session = Depends(get_db)):
    total_incidentes = db.query(models.Incidente).count()
    total_talleres = db.query(models.Taller).count()
    total_usuarios = db.query(models.User).count()
    total_cotizaciones = db.query(models.Cotizacion).count()

    prompt = f"""
    Genera un reporte ejecutivo profesional.
    Datos:
    Usuarios: {total_usuarios}
    Talleres: {total_talleres}
    Incidentes: {total_incidentes}
    Cotizaciones: {total_cotizaciones}
    El reporte debe contener:
    - Resumen general
    - Situación actual
    - Indicadores
    - Recomendaciones
    """
    respuesta = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
    return {"reporte": respuesta.text}


@app.get("/api/backup")
def generar_backup(db: Session = Depends(get_db)):
    backup = {
        "usuarios": [
            {"id": str(u.id), "nombre": u.full_name, "email": u.email, "telefono": u.phone, "rol": u.role}
            for u in db.query(models.User).all()
        ],
        "incidentes": [
            {"id": str(i.id), "cliente_id": str(i.cliente_id), "status": i.status, "prioridad": i.prioridad}
            for i in db.query(models.Incidente).all()
        ],
        "cotizaciones": [
            {"id": str(c.id), "estado": c.estado, "total": c.total}
            for c in db.query(models.Cotizacion).all()
        ]
    }
    archivo = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(archivo, "w", encoding="utf-8") as f:
        json.dump(backup, f, ensure_ascii=False, indent=4)
    return FileResponse(archivo, filename=archivo, media_type="application/json")


@app.post("/api/restaurar-backup")
async def restaurar_backup(archivo: UploadFile = File(...), db: Session = Depends(get_db)):
    contenido = await archivo.read()
    data = json.loads(contenido.decode("utf-8"))
    return {
        "mensaje": "Backup leído correctamente",
        "usuarios": len(data.get("usuarios", [])),
        "incidentes": len(data.get("incidentes", [])),
        "cotizaciones": len(data.get("cotizaciones", []))
    }


@app.post("/api/stripe/create-checkout")
def create_checkout(data: dict):
    monto = float(data["monto"])
    if monto <= 0:
        raise HTTPException(status_code=400, detail="Monto inválido")
    session = stripe.checkout.Session.create(
        payment_method_types=["card"],
        mode="payment",
        line_items=[{
            "price_data": {
                "currency": "usd",
                "product_data": {"name": "Recarga de saldo Auxilio Vehicular"},
                "unit_amount": int(monto * 100)
            },
            "quantity": 1
        }],
        success_url=f"http://localhost:4200/saldo?success=true&monto={monto}",
        cancel_url="http://localhost:4200/saldo?cancel=true"
    )
    return {"url": session.url}

@app.put("/api/incidentes/en-camino/{incidente_id}")
def iniciar_camino_incidente(incidente_id: str, data: dict, db: Session = Depends(get_db)):
    encargado_id = data.get("encargado_id")

    # 1. IDENTIFICACIÓN: Buscamos a qué taller pertenece el encargado
    taller = db.query(models.Taller).filter(models.Taller.usuario_id == encargado_id).first()
    
    if not taller:
        raise HTTPException(
            status_code=404, 
            detail="El usuario o encargado no tiene un taller asociado en el sistema."
        )

    # 2. 🚀 REGLA DE NEGOCIO ESCALABLE (Multi-Técnico): 
    # Buscamos si ESTE encargado específico ya tiene una oferta en un incidente que sigue 'en_servicio'
    empleado_ocupado = db.execute(
        text("""
            SELECT 1 FROM incidentes i
            JOIN ofertas_taller o ON i.id = o.incidente_id
            WHERE o.taller_id = :taller_id 
              AND i.status = 'en_servicio'
              AND o.mensaje_taller = :encargado_id
        """),
        {"taller_id": taller.id, "encargado_id": str(encargado_id)}
    ).fetchone()

    if empleado_ocupado:
        raise HTTPException(
            status_code=400, 
            detail="Tú ya tienes un auxilio asignado en camino. Finalízalo antes de tomar uno nuevo."
        )

    # 3. ACTUALIZACIÓN: Marcamos la oferta de este técnico como la activa y cambiamos el estado del auxilio
    db.execute(
        text("""
            UPDATE incidentes 
            SET status = 'en_servicio', taller_asignado_id = :taller_id 
            WHERE id = :incidente_id
        """),
        {"taller_id": taller.id, "incidente_id": incidente_id}
    )
    
    # Registramos de forma dinámica en la oferta qué técnico específico se está haciendo cargo de la ruta
    db.execute(
        text("""
            UPDATE ofertas_taller 
            SET mensaje_taller = :encargado_id, estado_oferta = 'aceptada'
            WHERE incidente_id = :incidente_id AND taller_id = :taller_id
        """),
        {"encargado_id": str(encargado_id), "incidente_id": incidente_id, "taller_id": taller.id}
    )
    
    db.commit()
    return {"status": "ok", "message": "Ficha asignada al técnico en movimiento con éxito"}