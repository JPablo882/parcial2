import os
import sys
import bcrypt
import jwt
from datetime import datetime, timedelta
from passlib.context import CryptContext

# =====================================================================
# 🔥 PARCHE DE COMPATIBILIDAD OBLIGATORIO PARA PYTHON 3.14 + BCRYPT 🔥
# Engañamos a passlib creando el atributo que busca en versiones viejas
# por si alguna otra sección de la app llega a invocar pwd_context.
# =====================================================================
if not hasattr(bcrypt, "__about__"):
    class DummyAbout:
        __version__ = getattr(bcrypt, "__version__", "4.0.1")
    bcrypt.__about__ = DummyAbout()
    sys.modules["bcrypt.__about__"] = DummyAbout()

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

SECRET_KEY = os.getenv("SECRET_KEY", "fallback-secret-key-change-in-production")
ALGORITHM = os.getenv("ALGORITHM", "HS256")

# =====================================================================
# 🛠️ FUNCIONES DE ENCRIPTACIÓN NATIVAS (EVITAN EL ERROR DE 72 BYTES)
# =====================================================================

def get_password_hash(password: str) -> str:
    """
    Genera el hash de la contraseña usando métodos nativos de bcrypt
    para evitar conflictos de versión con passlib en Python moderno.
    """
    if not password:
        return ""
    try:
        # Codificamos la cadena de texto a bytes
        bytes_password = password.encode('utf-8')
        # Generamos el salt y el hash correspondiente
        salt = bcrypt.gensalt()
        hashed = bcrypt.hashpw(bytes_password, salt)
        # Retornamos el hash formateado como string para la Base de Datos
        return hashed.decode('utf-8')
    except Exception:
        # Fallback de respaldo por si acaso
        return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verifica si una contraseña en texto plano coincide con el hash
    almacenado utilizando el verificador seguro de bcrypt.
    """
    if not plain_password or not hashed_password:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode('utf-8'), 
            hashed_password.encode('utf-8')
        )
    except Exception:
        # Fallback de respaldo
        return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict) -> str:
    """
    Genera un token JWT firmado válido por 24 horas para la autenticación de la app.
    """
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(hours=24)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)