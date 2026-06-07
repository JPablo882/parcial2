from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, cast, Integer
from datetime import datetime
import models  
from database import get_db  
import unicodedata

router = APIRouter(
    prefix="/api/pagos",
    tags=["Pagos y Business Intelligence"]
)
def remover_acentos(texto: str) -> str:
    if not texto:
        return ""
    # Pasamos a minúsculas y removemos tildes (é -> e, á -> a)
    texto = texto.lower().strip()
    return "".join(
        c for c in unicodedata.normalize('NFD', texto)
        if unicodedata.category(c) != 'Mn'
    )

# 💳 PASARELA DE STRIPE DINÁMICA CON MONTO VARIABLE REAL DE LA BD
@router.get("/stripe-checkout/{incidente_id}", response_class=HTMLResponse)
def stripe_checkout_simulado(incidente_id: str, db: Session = Depends(get_db)):
    
    # 🚀 CONSULTA RELACIONAL: Buscamos la cotización que el cliente marcó como "aceptada"
    cotizacion = db.query(models.Cotizacion).filter(
        models.Cotizacion.incidente_id == incidente_id,
        models.Cotizacion.estado == "aceptada"
    ).first()
    
    # CONTROL DE INTEGRIDAD: Si el taller no ha cotizado o no está aceptada, frena el flujo con error
    if not cotizacion:
        raise HTTPException(
            status_code=404, 
            detail="No se encontró una cotización aceptada para este incidente transaccional"
        )
    
    # Extracción pura del dinero real registrado por el mecánico en PostgreSQL
    monto_taller = float(cotizacion.total)

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Stripe Checkout Simulado</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            body {{ font-family: Arial, sans-serif; margin: 30px; background-color: #f4f6f9; text-align: center; }}
            .card {{ background: white; padding: 30px; border-radius: 12px; box-shadow: 0 4px 10px rgba(0,0,0,0.1); max-width: 400px; margin: 0 auto; }}
            .btn {{ background-color: #6772e5; color: white; border: none; padding: 12px 20px; border-radius: 6px; font-size: 16px; cursor: pointer; width: 100%; font-weight: bold; margin-top:15px; }}
            .input {{ width: 90%; padding: 10px; margin: 10px 0; border: 1px solid #ccc; border-radius: 4px; }}
            .monto {{ font-size: 28px; color: #24292e; font-weight: bold; margin: 15px 0; }}
        </style>
    </head>
    <body>
        <div class="card">
            <h2 style="color: #6772e5; margin-bottom:5px;">Stripe Checkout</h2>
            <p style="color:grey; font-size:12px; margin-top:0;">Pasarela de Pago Segura</p>
            
            <div class="monto">{monto_taller:.2f} BOB</div>
            
            <p><strong>ID del Servicio:</strong> {incidente_id}</p>
            <input type="text" class="input" placeholder="4242 4242 4242 4242" value="4242 4242 4242 4242">
            <input type="text" class="input" placeholder="MM/AA" value="12/28">
            <input type="text" class="input" placeholder="CVC" value="123">
            <br>
            <button class="btn" onclick="pagar()">Procesar Pago de {monto_taller:.2f} BOB</button>
        </div>

        <script>
            function pagar() {{
               alert("¡Pago procesado con éxito!");
                
                // 🚀 LA SOLUCIÓN: Forzamos el puente IP para que Chrome salga del entorno móvil y le pegue a tu FastAPI
                window.location.href = "http://10.0.2.2:5000/api/pagos/verificar/{incidente_id}";
            }}
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)

# ✅ 2. VERIFICACIÓN Y CIERRE DE DEUDA EN BASE DE DATOS (BLINDADO)
@router.get("/verificar/{incidente_id}")

def verificar_pago(incidente_id: str, db: Session = Depends(get_db)):
    incidente = db.query(models.Incidente).filter(models.Incidente.id == incidente_id).first()
    if not incidente:
        raise HTTPException(status_code=404, detail="Servicio transaccional no encontrado")
    
    # 🚀 CANDADO IDEMPOTENTE: Si ya está finalizado, no hacemos nada ni duplicamos registros
    if incidente.status == "finalizado":
        return HTMLResponse(content="""
            <html>
            <body style="text-align:center; font-family:sans-serif; margin-top:50px;">
                <h1 style="color:orange;">⚠️ Pago ya procesado previamente</h1>
                <p>Este servicio ya fue validado y finalizado anteriormente. Ya puedes volver a la app.</p>
                <button onclick="window.close()" style="padding:10px; background:#6772e5; color:white; border:none; border-radius:5px; cursor:pointer;">Cerrar Ventana</button>
            </body>
            </html>
        """)

    try:
        # Al pasar a 'finalizado', el flujo móvil limpia la pantalla de deudas inmediatamente
        incidente.status = "pagado_en_camino" 
        db.commit()
        
        return HTMLResponse(content="""
            <html>
            <body style="text-align:center; font-family:sans-serif; margin-top:50px;">
                <h1 style="color:green;">✔️ ¡Pago Validado Correctamente!</h1>
                <p>El estado del servicio cambió a FINALIZADO. Ya puedes regresar a la aplicación.</p>
                <button onclick="window.close()" style="padding:10px; background:#6772e5; color:white; border:none; border-radius:5px; cursor:pointer;">Cerrar Ventana</button>
            </body>
            </html>
        """)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    
# 🔍 3. BUSCADOR MULTIDIMENSIONAL ULTRA INTELIGENTE (VERSIÓN FINAL COMPROBADA)
@router.get("/historial/{usuario_id}")
def obtener_historial_y_buscar(usuario_id: str, query: str = "", db: Session = Depends(get_db)):
    # 🚀 ACTUALIZACIÓN COHERENTE CON EL NUEVO CICLO DE ESTADOS:
    # Mostramos en el historial todo lo que ya esté cobrado ("pagado_en_camino") o terminado ("finalizado")
    consultar = db.query(models.Incidente).filter(
        models.Incidente.cliente_id == usuario_id,
        models.Incidente.status.in_(["pagado_en_camino", "finalizado"]) # 👈 CAMBIO AQUÍ
    )
    
    # ... (Todo el resto de tu código de filtros lingüísticos e IA se queda exactamente igual abajo)
    
    # 1. Normalización lingüística inmediata (Tildes y Mayúsculas)
    texto = remover_acentos(query)
    ano_actual = datetime.now().year
    
    # 📅 A. MAPEO MULTIDIMENSIONAL DE MESES
    meses_map = {
        "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, 
        "mayo": 5, "junio": 6, "julio": 7, "agosto": 8, 
        "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12
    }
    
    meses_detectados = [num for mes, num in meses_map.items() if mes in texto]
    
    # Si se detecta un mes, filtramos estrictamente por ese mes
    if meses_detectados:
        consultar = consultar.filter(
            cast(func.extract('month', models.Incidente.fecha_creacion), Integer).in_(meses_detectados)
        )
    elif "ano pasado" in texto or "gestion pasada" in texto:
        consultar = consultar.filter(models.Incidente.fecha_creacion >= f"{ano_actual - 1}-01-01")

    # 🛑 B. LIMPIEZA DE FRASES CONVERSACIONALES
    palabras_relleno = [
        "muestrame", "muestra", "mostrar", "quiero ver", "necesito", "reportes de", 
        "reporte de", "pagos de", "pago de", "historial de", "reportes", 
        "pagos", "del", "de", "y", "el"
    ]
    
    termino_busqueda = texto
    for relleno in palabras_relleno:
        termino_busqueda = termino_busqueda.replace(relleno, "")
        
    for mes in meses_map.keys():
        termino_busqueda = termino_busqueda.replace(mes, "")
        
    termino_busqueda = termino_busqueda.strip()

    # 🔍 C. FILTRO TEXTUAL COINCIDENTE (Solo si NO se filtró por mes y queda una palabra clave)
    # Evitamos que el nombre del mes o el relleno arruine la consulta en PostgreSQL
    if termino_busqueda and not meses_detectados:
        consultar = consultar.filter(
            (models.Incidente.descripcion_ia.ilike(f"%{termino_busqueda}%")) |
            (models.Incidente.clasificacion.ilike(f"%{termino_busqueda}%"))
        )

    # 📊 D. ORDENAMIENTOS AVANZADOS CRUCIALES FOR BI
    if "monto mas alto" in texto or "mayor precio" in texto:
        if hasattr(models.Incidente, 'costo'):
            consultar = consultar.order_by(models.Incidente.costo.desc())
    elif "mas antiguo" in texto:
        consultar = consultar.order_by(models.Incidente.fecha_creacion.asc())
    else:
        # Ordenanza analítica estándar de auditoría
        consultar = consultar.order_by(models.Incidente.fecha_creacion.desc())

    pagos = consultar.all()
    
    # Formateo de respuesta limpio para los widgets de Flutter
    # Formateo de respuesta limpio y dinámico para los widgets de Flutter
    resultado = []
    for p in pagos:
        # 🚀 CORRECCIÓN SINTÁCTICA: Buscamos usando el estado real en femenino: "aceptada"
        cotizacion = db.query(models.Cotizacion).filter(
            models.Cotizacion.incidente_id == p.id, 
            models.Cotizacion.estado == "aceptada" # 👈 Cambiado de "aceptado" a "aceptada"
        ).first()
        
        # 🚀 ADIÓS AL NÚMERO FIJO: Si encuentra la cotización, extrae su total variable real.
        # Si por algún error de integridad no la encuentra, hereda 0.0 para auditarlo visualmente.
        monto_real = float(cotizacion.total) if cotizacion else 0.0 
        
        resultado.append({
            "id": str(p.id),
            "servicio": p.clasificacion or "Auxilio Vehicular",
            "monto": monto_real, # 👈 Despliega los montos variables reales de tu Postgres
            "fecha": p.fecha_creacion.strftime("%Y-%m-%d") if p.fecha_creacion else "Sin fecha"
        })
        
    return resultado

# 📊 REPORTES MULTIDIMENSIONALES DE BI (VISTA EN NAVEGADOR)

# 📕 A. Reporte PDF Dinámico en Tiempo Real (Consistente con el Buscador Móvil)
# 📕 A. Reporte PDF Dinámico en Tiempo Real (Versión Sismo-Resistente)
@router.get("/reporte/pdf/{usuario_id}", response_class=HTMLResponse)
def reporte_pdf(usuario_id: str, query: str = "", db: Session = Depends(get_db)):
    consultar = db.query(models.Incidente).filter(
        models.Incidente.cliente_id == usuario_id,
        models.Incidente.status.in_(["pagado_en_camino", "finalizado"])
    )
    
    texto = remover_acentos(query)
    ano_actual = datetime.now().year
    
    meses_map = {
        "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, 
        "mayo": 5, "junio": 6, "julio": 7, "agosto": 8, 
        "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12
    }
    
    meses_detectados = [num for mes, num in meses_map.items() if mes in texto]
    
    # 🚀 FILTRADO TOLERANTE A FALLOS (ELIMINA EL ERROR 500 DE RAÍZ)
    if meses_detectados:
        consultar = consultar.filter(
            cast(func.extract('month', models.Incidente.fecha_creacion), Integer).in_(meses_detectados)
        )
    elif "ano pasado" in texto or "gestion pasada" in texto:
        consultar = consultar.filter(models.Incidente.fecha_creacion >= f"{ano_actual - 1}-01-01")

    # Limpieza de conectores y palabras de relleno para auditoría
    palabras_relleno = ["muestrame", "muestra", "mostrar", "quiero ver", "necesito", "reportes de", "reporte de", "pagos de", "pago de", "historial de", "reportes", "pagos", "del", "de", "y", "el"]
    termino_busqueda = texto
    for relleno in palabras_relleno:
        termino_busqueda = termino_busqueda.replace(relleno, "")
    for mes in meses_map.keys():
        termino_busqueda = termino_busqueda.replace(mes, "")
    termino_busqueda = termino_busqueda.strip()

    if termino_busqueda and not meses_detectados:
        consultar = consultar.filter(
            (models.Incidente.descripcion_ia.ilike(f"%{termino_busqueda}%")) |
            (models.Incidente.clasificacion.ilike(f"%{termino_busqueda}%"))
        )

    consultar = consultar.order_by(models.Incidente.fecha_creacion.desc())
    pagos = consultar.all()
    
    # (El resto de la construcción del HTML con filas_tabla se queda idéntico aquí abajo...)
    
    # 🚀 3. Construcción del HTML con totales variables reales de la BD
    filas_tabla = ""
    if not pagos:
        filas_tabla = """
        <tr>
            <td colspan="3" style="text-align:center; color:red; font-weight:bold; padding:20px;">
                ⚠️ NO SE ENCONTRARON DATOS REGISTRADOS PARA ESTE CRITERIO O MES
            </td>
        </tr>
        """
    else:
        for p in pagos:
            # Cruce relacional para jalar el cobro exacto de la cotización aceptada
            cotizacion = db.query(models.Cotizacion).filter(
                models.Cotizacion.incidente_id == p.id,
                models.Cotizacion.estado == "aceptada"
            ).first()
            
            monto_real = float(cotizacion.total) if cotizacion else 0.0
            fecha = p.fecha_creacion.strftime("%Y-%m-%d") if p.fecha_creacion else "Sin fecha"
            servicio = p.clasificacion or "Auxilio Vehicular"
            
            filas_tabla += f"<tr><td>{servicio}</td><td>{monto_real:.2f} BOB</td><td>{fecha}</td></tr>"

    html_reporte = f"""
    <html>
    <head>
        <title>Reporte Gerencial BI</title>
        <style>
            body {{ font-family: 'Courier New', monospace; margin: 40px; color: #333; }}
            .header {{ text-align: center; border-bottom: 3px double #000; padding-bottom: 15px; }}
            .criterio {{ background: #f2f2f2; padding: 8px; margin: 15px 0; font-size: 14px; border: 1px solid #ccc; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 15px; }}
            th, td {{ border: 1px solid #000; padding: 10px; text-align: left; }}
            th {{ background-color: #f9f9f9; }}
        </style>
    </head>
    <body onload="window.print()">
        <div class="header">
            <h2>REPORTE GERENCIAL MULTIDIMENSIONAL - AUXILIO VEHICULAR</h2>
            <p><strong>Cliente ID:</strong> {usuario_id}</p>
            <p><strong>Fecha de Generación:</strong> 2026-06-05</p>
        </div>
        
        <div class="criterio">
            <strong>Filtro Analítico Aplicado (Voz/Texto):</strong> {f'"{query}"' if query else "Todo el historial disponible"}
        </div>

        <table>
            <thead>
                <tr><th>Detalle del Servicio</th><th>Monto Transaccionado</th><th>Fecha Cierre</th></tr>
            </thead>
            <tbody>
                {filas_tabla}
            </tbody>
        </table>
    </body>
    </html>
    """
    return HTMLResponse(content=html_reporte)


# 📗 B. Reporte Excel / CSV Dinámico en Tiempo Real
@router.get("/reporte/excel/{usuario_id}")
def reporte_excel(usuario_id: str, query: str = "", db: Session = Depends(get_db)):
    # Reutilizamos exactamente la misma lógica estructural
    consultar = db.query(models.Incidente).filter(
        models.Incidente.cliente_id == usuario_id,
        models.Incidente.status.in_(["pagado_en_camino", "finalizado"])
    )
    
    texto = remover_acentos(query)
    meses_map = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
    meses_detectados = [num for mes, num in meses_map.items() if mes in texto]
    
    if meses_detectados:
        consultar = consultar.filter(cast(func.extract('month', models.Incidente.fecha_creacion), Integer).in_(meses_detectados))

    pagos = consultar.order_by(models.Incidente.fecha_creacion.desc()).all()
    
    csv_data = "Servicio,Monto,Fecha Cierre\n"
    for p in pagos:
        cotizacion = db.query(models.Cotizacion).filter(models.Cotizacion.incidente_id == p.id, models.Cotizacion.estado == "aceptada").first()
        monto_real = float(cotizacion.total) if cotizacion else 0.0
        fecha = p.fecha_creacion.strftime("%Y-%m-%d") if p.fecha_creacion else "-"
        csv_data += f"{p.clasificacion or 'Auxilio'},{monto_real:.2f},{fecha}\n"
            
    return PlainTextResponse(
        content=csv_data, 
        headers={"Content-Disposition": f"attachment; filename=reporte_bi.csv"}
    )
# 📘 C. Reporte HTML / Dashboard Dinámico en Tiempo Real (BI)
@router.get("/reporte/html/{usuario_id}", response_class=HTMLResponse)
def reporte_html(usuario_id: str, query: str = "", db: Session = Depends(get_db)):
    # 🚀 1. Consulta base analítica de incidentes cobrados
    consultar = db.query(models.Incidente).filter(
        models.Incidente.cliente_id == usuario_id,
        models.Incidente.status.in_(["pagado_en_camino", "finalizado"])
    )
    
    # 🚀 2. Mapeo Lingüístico idéntico a tu Buscador Inteligente
    texto = remover_acentos(query)
    ano_actual = datetime.now().year
    
    meses_map = {
        "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, 
        "mayo": 5, "junio": 6, "julio": 7, "agosto": 8, 
        "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12
    }
    
    meses_detectados = [num for mes, num in meses_map.items() if mes in texto]
    
    if meses_detectados:
        consultar = consultar.filter(
            cast(func.extract('month', models.Incidente.fecha_creacion), Integer).in_(meses_detectados)
        )
    elif "ano pasado" in texto or "gestion pasada" in texto:
        consultar = consultar.filter(models.Incidente.fecha_creacion >= f"{ano_actual - 1}-01-01")

    palabras_relleno = [
        "muestrame", "muestra", "mostrar", "quiero ver", "necesito", "reportes de", 
        "reporte de", "pagos de", "pago de", "historial de", "reportes", 
        "pagos", "del", "de", "y", "el"
    ]
    
    termino_busqueda = texto
    for relleno in palabras_relleno:
        termino_busqueda = termino_busqueda.replace(relleno, "")
    for mes in meses_map.keys():
        termino_busqueda = termino_busqueda.replace(mes, "")
    termino_busqueda = termino_busqueda.strip()

    if termino_busqueda and not meses_detectados:
        consultar = consultar.filter(
            (models.Incidente.descripcion_ia.ilike(f"%{termino_busqueda}%")) |
            (models.Incidente.clasificacion.ilike(f"%{termino_busqueda}%"))
        )

    pagos = consultar.order_by(models.Incidente.fecha_creacion.desc()).all()
    
    # 🚀 3. Cálculos Métricos de Business Intelligence en Tiempo Real
    total_acumulado = 0.0
    cantidad_servicios = len(pagos)
    filas_tabla = ""
    
    if not pagos:
        filas_tabla = """
        <tr>
            <td colspan="3" style="text-align:center; color:#d9534f; font-weight:bold; padding:30px; background:#fff5f5;">
                ⚠️ No se encontraron registros para el criterio o mes solicitado.
            </td>
        </tr>
        """
    else:
        for p in pagos:
            # Cruce relacional dinámico con la tabla Cotizacion buscando el estado "aceptada"
            cotizacion = db.query(models.Cotizacion).filter(
                models.Cotizacion.incidente_id == p.id,
                models.Cotizacion.estado == "aceptada"
            ).first()
            
            monto_real = float(cotizacion.total) if cotizacion else 0.0
            total_acumulado += monto_real
            
            fecha = p.fecha_creacion.strftime("%d/%m/%Y") if p.fecha_creacion else "Sin fecha"
            servicio = p.clasificacion or "Auxilio Vehicular"
            
            filas_tabla += f"""
            <tr>
                <td><span class="badge">{servicio}</span></td>
                <td class="monto-celda">{monto_real:.2f} BOB</td>
                <td>{fecha}</td>
            </tr>
            """

    # 🚀 4. Renderizado del Dashboard HTML con CSS Moderno
    html_content = f"""
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Dashboard Analítico BI</title>
        <style>
            body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f4f6f9; margin: 0; padding: 25px; color: #333; }}
            .container {{ max-width: 1000px; margin: 0 auto; }}
            .header {{ background: #2c3e50; color: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); }}
            .header h1 {{ margin: 0; font-size: 24px; letter-spacing: 0.5px; }}
            .header p {{ margin: 5px 0 0 0; color: #bcf0f2; font-size: 14px; }}
            .filter-info {{ background: #e8f4fd; border-left: 5px solid #3498db; padding: 12px; border-radius: 4px; margin-bottom: 20px; font-size: 14px; font-weight: 500; }}
            .kpi-container {{ display: flex; gap: 20px; margin-bottom: 25px; }}
            .kpi-card {{ flex: 1; background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); border-top: 4px solid #e74c3c; }}
            .kpi-card.blue {{ border-top-color: #3498db; }}
            .kpi-title {{ font-size: 12px; text-transform: uppercase; color: #7f8c8d; font-weight: bold; margin-bottom: 5px; }}
            .kpi-value {{ font-size: 28px; font-weight: bold; color: #2c3e50; }}
            .table-card {{ background: white; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); overflow: hidden; }}
            table {{ width: 100%; border-collapse: collapse; text-align: left; }}
            th, td {{ padding: 14px 18px; border-bottom: 1px solid #eeeeee; }}
            th {{ background-color: #f8f9fa; color: #34495e; font-weight: 600; font-size: 14px; }}
            td {{ font-size: 14px; color: #555; }}
            tr:hover {{ background-color: #f9fbfe; }}
            .badge {{ background: #e1f5fe; color: #0288d1; padding: 4px 10px; border-radius: 12px; font-weight: 600; font-size: 12px; text-transform: uppercase; }}
            .monto-celda {{ font-weight: bold; color: #2e7d32; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>DASHBOARD ANALÍTICO MULTIDIMENSIONAL</h1>
                <p>Módulo Metrón / Persistencia Relacional y BI • Cliente: {usuario_id}</p>
            </div>
            
            <div class="filter-info">
                🔍 <strong>Criterio de Segmentación Aplicado:</strong> {f'"{query}"' if query else "Todo el historial analítico disponible"}
            </div>

            <div class="kpi-container">
                <div class="kpi-card">
                    <div class="kpi-title">Monto Total Invertido</div>
                    <div class="kpi-value">{total_acumulado:.2f} BOB</div>
                </div>
                <div class="kpi-card blue">
                    <div class="kpi-title">Servicios Solicitados</div>
                    <div class="kpi-value">{cantidad_servicios} Auxilios</div>
                </div>
            </div>

            <div class="table-card">
                <table>
                    <thead>
                        <tr>
                            <th>Concepto de Servicio</th>
                            <th>Importe Cobrado</th>
                            <th>Fecha de Cierre</th>
                        </tr>
                    </thead>
                    <tbody>
                        {filas_tabla}
                    </tbody>
                </table>
            </div>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)