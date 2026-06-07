import firebase_admin
from firebase_admin import credentials, messaging
from sqlalchemy.orm import Session
import models
import os

# Inicialización segura del SDK de Firebase (Evita duplicidad al recargar Uvicorn)
if not firebase_admin._apps:
    # Debes descargar tu archivo de credenciales (.json) desde la consola de Firebase
    # e incluir la ruta en tu archivo .env o poner el archivo en la raíz de /web
    cred_path = os.getenv("FIREBASE_CREDENTIALS_PATH", "firebase-credentials.json")
    if os.path.exists(cred_path):
        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred)
    else:
        print("⚠️ Firebase Credentials no encontradas. Las push se simularán en consola.")

class NotifierService:
    
    @staticmethod
    def send_push_notification(token_dispositivo: str, titulo: str, cuerpo: str, datos_extra: dict = None):
        """
        Método base y privado encargado de disparar la push real hacia Firebase Cloud Messaging.
        Cualquier nueva funcionalidad de push terminará llamando a este método.
        """
        if not token_dispositivo:
            print("❌ No se puede enviar la Push: El usuario no tiene un token de dispositivo registrado.")
            return False
            
        if not firebase_admin._apps:
            print(f"📡 [SIMULACIÓN PUSH] Hacia Token: {token_dispositivo[:10]}... | Título: {titulo} | Cuerpo: {cuerpo}")
            return True

        try:
            # Construcción del mensaje Firebase nativo
            message = messaging.Message(
                notification=messaging.Notification(
                    title=titulo,
                    body=cuerpo,
                ),
                data=datos_extra or {}, # Aquí viajan IDs de cotizaciones, estados, etc.
                token=token_dispositivo,
            )
            # Envío a los servidores de Google
            response = messaging.send(message)
            print(f"✅ Push enviada con éxito. Message ID: {response}")
            return True
        except Exception as e:
            print(f"❌ Error al enviar Push a Firebase: {e}")
            return False

    # =====================================================================
    # 🚀 FLUJOS ESCALABLES (Aquí irás agregando tus nuevos casos de uso)
    # =====================================================================

    @classmethod
    def send_welcome_push(cls, token_dispositivo: str, nombre_cliente: str):
        """
        CU: Registro Exitoso del Cliente
        """
        titulo = "¡Bienvenido a Auxilio Vehicular! 🎉"
        cuerpo = f"Hola {nombre_cliente}, gracias por registrarte. Estamos listos para asistirte en la ruta."
        datos_extra = {"tipo_notificacion": "bienvenida"}
        return cls.send_push_notification(token_dispositivo, titulo, cuerpo, datos_extra)

    @classmethod
    def send_cotizacion_recibida_push(cls, token_dispositivo: str, nombre_taller: str, monto: float, incidente_id: str):
        """
        CU Futuro: Cotización enviada por un taller (Para tu próxima actualización)
        """
        titulo = "Nueva cotización recibida 🛠️"
        cuerpo = f"El taller '{nombre_taller}' ha enviado una propuesta de cotización por Bs. {monto:.2f}."
        datos_extra = {
            "tipo_notificacion": "nueva_cotizacion",
            "incidente_id": str(incidente_id)
        }
        return cls.send_push_notification(token_dispositivo, titulo, cuerpo, datos_extra)

    @classmethod
    def send_pago_confirmado_push(cls, token_dispositivo: str, monto: float):
        """
        CU Futuro: Reporte de pago aprobado
        """
        titulo = "Pago Confirmado ✅"
        cuerpo = f"Tu pago por el monto de Bs. {monto:.2f} ha sido validado correctamente."
        datos_extra = {"tipo_notificacion": "pago_aprobado"}
        return cls.send_push_notification(token_dispositivo, titulo, cuerpo, datos_extra)
    @classmethod
    def send_login_welcome_push(cls, token_dispositivo: str, nombre_cliente: str):
        """
        CU: Inicio de Sesión Exitoso del Cliente
        """
        titulo = "¡Bienvenido Nuevamente! 👋"
        cuerpo = f"Hola {nombre_cliente}, nos alegra verte de nuevo. ¿En qué ruta necesitas auxilio hoy?"
        datos_extra = {"tipo_notificacion": "login_existente"}
        return cls.send_push_notification(token_dispositivo, titulo, cuerpo, datos_extra)