from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Response, status
import whisper
import os
import shutil
import requests
import uuid
import concurrent.futures
import unicodedata
import json

app = FastAPI(title="IA Service")

model = whisper.load_model("tiny")

# Modificación en ia_service\main_ia.py
BACKEND_URL = "http://192.168.0.13:8000/api/incidentes/crear-ia"

def normalizar(texto: str) -> str:
    if not texto:
        return ""

    texto = texto.lower().strip()

    texto = ''.join(
        c for c in unicodedata.normalize('NFD', texto)
        if unicodedata.category(c) != 'Mn'
    )

    return texto

def clasificar(texto):
    t = normalizar(texto)

    if "llanta" in t or "pinchada" in t or "neumatico" in t or "rueda" in t:
        return "llanta", "Baja"

    if "bateria" in t or "arranca" in t or "corriente" in t:
        return "bateria", "Media"

    if "grua" in t or "choque" in t or "accidente" in t:
        return "grua", "Alta"

    if "electrico" in t or "electricidad" in t or "luces" in t:
        return "electrico", "Media"

    return "mecanica_general", "Media"


def transcribir_audio(audio_path):
    resultado = model.transcribe(
        audio_path,
        language="es",
        fp16=False
    )
    return resultado.get("text", "").strip()


@app.post("/ia/procesar-auxilio")
async def procesar(
    response: Response, # 🚀 Inyectamos la respuesta para poder alterar los códigos de estado
    cliente_id: str = Form(...),
    lat: float = Form(...),
    lng: float = Form(...),
    descripcion: str = Form("Emergencia"),
    file: UploadFile | None = File(None)
):
    audio_path = None

    try:
        texto = descripcion.strip() if descripcion else "Emergencia"

        if file is not None and file.filename:
            os.makedirs("temp_audio", exist_ok=True)

            audio_path = f"temp_audio/{uuid.uuid4()}.m4a"

            with open(audio_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)

            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(transcribir_audio, audio_path)
                    texto_transcrito = future.result(timeout=25)

                if texto_transcrito:
                    texto = texto_transcrito

            except Exception as e:
                print("ERROR O TIMEOUT TRANSCRIPCION:", e)

            finally:
                if audio_path and os.path.exists(audio_path):
                    os.remove(audio_path)

        categoria, prioridad = clasificar(texto)

        payload = {
            "cliente_id": cliente_id,
            "lat": lat,
            "lng": lng,
            "descripcion": texto,
            "clasificacion": categoria,
            "prioridad": priority if 'priority' in locals() else prioridad
        }

        # Petición a tu backend transaccional (Donde programaste los candados SQL de la base de datos)
        r = requests.post(BACKEND_URL, json=payload, timeout=15)

        # 🚀 REPLICADOR DE INTEGRIDAD: Si el backend rebotó la solicitud (400 o 403),
        # este microservicio adopta el mismo código de error para que Flutter lo cachee en su catch/else.
        if r.status_code != 200:
            response.status_code = r.status_code
            try:
                # Intentamos pasar el mensaje original ("detail") que configuramos en Python
                return r.json()
            except Exception:
                return {"detail": r.text}

        return r.json()

    except Exception as e:
        if audio_path and os.path.exists(audio_path):
            os.remove(audio_path)
        
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {"detail": f"Error crítico en servicio de IA: {str(e)}"}