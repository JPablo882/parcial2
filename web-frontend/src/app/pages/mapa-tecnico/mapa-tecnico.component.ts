import { Component, OnInit, OnDestroy } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';
import { ChangeDetectorRef } from '@angular/core';
declare var L: any;

@Component({
  selector: 'app-mapa-tecnico',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './mapa-tecnico.component.html',
  styleUrls: []
})
export class MapaTecnicoComponent implements OnInit, OnDestroy {
  solicitudes: any[] = [];
  solicitudSeleccionada: any = null;
  loading = true;
  transmitiendo = false;

  private map!: L.Map;
  private tecnicoMarker!: L.Marker;
  private clienteMarker!: L.Marker;
  private socket!: WebSocket;
  private watchId!: number;
  private API_URL = environment.apiUrl;

  constructor(private http: HttpClient,
    private cdr: ChangeDetectorRef
  ) {}

  ngOnInit(): void {
    setTimeout(() => {
    this.cdr.detectChanges();
  }, 0);

  this.inicializarMapa();
  this.cargarFichasDisponibles();
  }

  inicializarMapa(): void {
    // Centrado inicial en Santa Cruz de la Sierra
    this.map = L.map('mapa-tecnico-leaflet').setView([-17.7833, -63.1821], 13);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors'
    }).addTo(this.map);
  }

  cargarFichasDisponibles(): void {
    const tallerId = localStorage.getItem('taller_id');
    // Consumimos el endpoint elástico que armamos para jalar lo que está listo
    this.http.get<any[]>(`${this.API_URL}/taller/solicitudes-atendiendo/${tallerId}`).subscribe({
      next: (res) => {
        this.solicitudes = res || [];
        this.loading = false;
        this.cdr.detectChanges();
      },
      error: () => {
        this.loading = false;
        this.cdr.detectChanges();
      }
    });
  }
// Declara una propiedad arriba en la clase para controlar el marcador del taller
  private tallerMarker!: L.Marker;

  seleccionarFicha(solicitud: any): void {
    this.solicitudSeleccionada = solicitud;
    console.log("Ficha seleccionada en Angular:", solicitud); // Para que verifiques las llaves en consola

    // 1. Limpiamos marcadores previos si existen
    if (this.clienteMarker) this.map.removeLayer(this.clienteMarker);
    if (this.tallerMarker) this.map.removeLayer(this.tallerMarker);

    // 2. 🚀 TALLER 100% DINÁMICO (Sincronizado con Flutter)
    // Extraemos la ubicación configurada o usamos Urbari solo si la BD no la tiene
    const latTaller = solicitud.taller_lat ? parseFloat(solicitud.taller_lat) : -17.797119;
    const lngTaller = solicitud.taller_lng ? parseFloat(solicitud.taller_lng) : -63.197341;
    
    // Validamos que existan rutas válidas o usamos marcadores estandar de Leaflet para evitar el 404
    this.tallerMarker = L.marker([latTaller, lngTaller], {
      icon: L.icon({
        iconUrl: 'https://raw.githubusercontent.com/pointhi/leaflet-color-markers/master/img/marker-icon-2x-orange.png', // URL remota segura para pruebas anti-404
        shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/0.7.7/images/marker-shadow.png',
        iconSize: [25, 41],
        iconAnchor: [12, 41],
        popupAnchor: [1, -34],
        shadowSize: [41, 41]
      })
    }).addTo(this.map).bindPopup(`<b>Nuestro Taller</b><br>${solicitud.nombre_taller || ''}`);

    // 3. 🚗 CLIENTE 100% DINÁMICO (Usa lat y lng que vienen en la ficha)
    const latCliente = solicitud.lat ? parseFloat(solicitud.lat) : null;
    const lngCliente = solicitud.lng ? parseFloat(solicitud.lng) : null;

    if (latCliente && lngCliente) {
      this.clienteMarker = L.marker([latCliente, lngCliente], {
        icon: L.icon({
          iconUrl: 'https://raw.githubusercontent.com/pointhi/leaflet-color-markers/master/img/marker-icon-2x-blue.png',
          shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/0.7.7/images/marker-shadow.png',
          iconSize: [25, 41],
          iconAnchor: [12, 41],
          popupAnchor: [1, -34],
          shadowSize: [41, 41]
        })
      }).addTo(this.map).bindPopup('<b>Ubicación del Cliente</b>').openPopup();

      // 🎥 Ajustamos la vista dinámicamente para encuadrar ambos puntos reales
      const bounds = L.latLngBounds([
        [latTaller, lngTaller],
        [latCliente, lngCliente]
      ]);
      this.map.fitBounds(bounds, { padding: [50, 50] });
      this.cdr.detectChanges();
    } else {
      console.warn("🚨 Coordenadas del cliente inválidas o ausentes en la ficha.");
      this.map.setView([latTaller, lngTaller], 14);
      this.cdr.detectChanges();
    }
  }

  iniciarRutaTecnico(incidenteId: string): void {
    const idDelTaller = localStorage.getItem('taller_id');

    // 🚀 REGLA DE ORO: Validar que este técnico en específico no tenga otra activa
    if (this.transmitiendo) {
      alert('Ya estás atendiendo un auxilio en camino.');
      return;
    }

    this.http.put(`${this.API_URL}/incidentes/en-camino/${incidenteId}`, { 
    taller_id: idDelTaller // 👈 Enviamos taller_id en lugar de encargado_id
    }).subscribe({
      next: () => {
        alert('¡Iniciando viaje! Tu ubicación se transmitirá al cliente en tiempo real.');
        this.transmitiendo = true;
        this.cdr.detectChanges();
        this.conectarWebSocketEmisor(incidenteId);
      },
      error: (err) => {
        alert(err.error?.detail || 'Esta ficha ya fue tomada por otro técnico.');
        this.cdr.detectChanges();
      }
      
    });
  }

  conectarWebSocketEmisor(incidenteId: string): void {
    // Reemplaza el http:// o https:// por ws:// o wss:// de forma automática
    const wsUrl = this.API_URL.replace(/^http/, 'ws');
    
    // 🚀 CORRECCIÓN DE LA RUTA: Agregamos '/emergencia/trazabilidad/ws/'
    this.socket = new WebSocket(`${wsUrl}/emergencia/trazabilidad/ws/${incidenteId}`);

    this.socket.onopen = () => {
      console.log('📡 Broker conectado con éxito. Emitiendo coordenadas del técnico...');
      this.comenzarRastreoGPS(incidenteId);
    };

    this.socket.onerror = (error) => {
      console.error('🚨 Error en el canal WebSocket:', error);
    };

    this.socket.onclose = () => {
      console.log('🔒 Canal WebSocket cerrado limpiamente.');
    };
  }

  comenzarRastreoGPS(incidenteId: string): void {
    if (!navigator.geolocation) return;

    this.watchId = navigator.geolocation.watchPosition((position) => {
      const lat = position.coords.latitude;
      const lng = position.coords.longitude;

      // Actualizamos el marcador del técnico en NUESTRO propio mapa
      // 🚀 CORRECCIÓN EN LA LÍNEA 166 (Aproximadamente):
if (this.tecnicoMarker) this.map.removeLayer(this.tecnicoMarker);

this.tecnicoMarker = L.marker([lat, lng], {
  icon: L.icon({ 
    // 🎯 Reemplazamos la ruta local rota por un pin verde remoto con sombra estándar
    iconUrl: 'https://raw.githubusercontent.com/pointhi/leaflet-color-markers/master/img/marker-icon-2x-green.png', 
    shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/0.7.7/images/marker-shadow.png',
    iconSize: [25, 41],
    iconAnchor: [12, 41],
    popupAnchor: [1, -34],
    shadowSize: [41, 41]
  })
}).addTo(this.map).bindPopup('<b>Tu Posición (Técnico)</b>');
 this.cdr.detectChanges();

      // 📡 EMISIÓN AL WEBSOCKET: Lo mandamos para que el cliente lo vea en Flutter
      const payload = { incidente_id: incidenteId, latitud: lat, longitud: lng, tipo: 'tecnico_movimiento' };
      if (this.socket && this.socket.readyState === WebSocket.OPEN) {
        this.socket.send(JSON.stringify(payload));
      }
    }, (err) => console.error(err), { enableHighAccuracy: true });
  }

  ngOnDestroy(): void {
    if (this.watchId) navigator.geolocation.clearWatch(this.watchId);
    if (this.socket) this.socket.close();
  }
}