# =============================================================================
# tracking_router.py
# Controlador Modular para el Tracking y WebSockets de Incidentes
# =============================================================================

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session
from database import get_db
import models
from uuid import UUID

# Inicializamos el router con su prefijo correspondiente para agrupar las rutas
router = APIRouter(prefix="/api/emergencia", tags=["Tracking Tiempo Real"])

class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, WebSocket] = {}

    async def connect(self, incidente_id: str, websocket: WebSocket):
        await websocket.accept()
        self.active_connections[incidente_id] = websocket
        print(f"📡 ECOSISTEMA WS: Cliente móvil conectado al Incidente: {incidente_id}")

    def disconnect(self, incidente_id: str):
        if incidente_id in self.active_connections:
            del self.active_connections[incidente_id]
            print(f"🔒 ECOSISTEMA WS: Cliente móvil desconectado del Incidente: {incidente_id}")

    async def send_coordenadas(self, incidente_id: str, data: dict):
        if incidente_id in self.active_connections:
            await self.active_connections[incidente_id].send_json(data)

manager = ConnectionManager()


# 🚀 RECEPTOR 1: EL CANAL PERSISTENTE PARA TU APP EN FLUTTER
# 🚀 RECEPTOR 1: EL CANAL PERSISTENTE PARA TU APP EN FLUTTER
@router.websocket("/trazabilidad/ws/{incidente_id}")
async def websocket_endpoint(websocket: WebSocket, incidente_id: str):
    await manager.connect(incidente_id, websocket)
    try:
        while True:
            # Mantenemos viva la conexión TCP/IP
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(incidente_id)

# 🚀 EMISOR 2: EL ENDPOINT DE EMPUJE DESDE EL PANEL WEB
# 🚀 NUEVA VERSIÓN RECTORA PARA TU ROUTER APARTE
@router.put("/trazabilidad/actualizar/{incidente_id}")
async def actualizar_ubicacion_tecnico(incidente_id: str, data: dict, db: Session = Depends(get_db)):
    lat = data.get("lat")
    lng = data.get("lng")
    
    if lat is None or lng is None:
        raise HTTPException(status_code=400, detail="Coordenadas lat y lng son obligatorias")

    # Validamos en PostgreSQL el incidente
    try:
        incidente_uuid = UUID(str(incidente_id))
    except Exception:
        raise HTTPException(status_code=400, detail="ID de incidente inválido")

    incidente = db.query(models.Incidente).filter(models.Incidente.id == incidente_uuid).first()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente de auxilio no localizado")
        
    payload_tracking = {
        "lat": float(lat),
        "lng": float(lng),
        "status": incidente.status
    }
    
    # Despacho inmediato al WebSocket activo
    await manager.send_coordenadas(str(incidente.id), payload_tracking)
    
    return {"status": "ok", "mensaje": "Coordenadas distribuidas en tiempo real por WebSocket"}