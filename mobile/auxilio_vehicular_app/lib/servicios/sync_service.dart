import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:http/http.dart' as http;
import 'dart:convert';
import 'database_helper.dart';
import 'package:flutter/material.dart';
import '../main.dart'; // Importación para acceder al navigatorKey global
import '../pantallas/monitoreo_mapa_pantalla.dart'; // Ajusta la ruta según tu estructura

class SyncService {
   final String _baseUrl = "http://192.168.0.13:8000/api";
  bool _estaSincronizando = false;

  // Inicializa la escucha activa del estado de la red
  // 🚀 NUEVA VERSIÓN COMPATIBLE CON LA LISTA DE CONECTIVIDAD MODERNA
  void escucharConectividad() {
    print("🔄 ECOSISTEMA OFFLINE: Monitoreo de conectividad activado.");

    // 💡 CAMBIO CRUCIAL: Ahora 'results' es una List<ConnectivityResult>
    Connectivity().onConnectivityChanged.listen((
      List<ConnectivityResult> results,
    ) {
      // Si la lista está vacía o el primer elemento dice 'none', es que se cayó el internet
      if (results.isEmpty || results.contains(ConnectivityResult.none)) {
        print(
          "🚨 ECOSISTEMA OFFLINE: Dispositivo sin internet. Modo local activo.",
        );
      } else {
        print(
          "🌐 ECOSISTEMA OFFLINE: ¡Conexión restablecida! Iniciando sincronización... 🚀",
        );
        sincronizarIncidentesPendientes();
      }
    });
  }

  // Función principal de sincronización en lote (Batch Sync)
  Future<void> sincronizarIncidentesPendientes() async {
    if (_estaSincronizando)
      return; // Evita ejecuciones duplicadas si el internet oscila
    _estaSincronizando = true;

    try {
      final pendientes = await DatabaseHelper.instance
          .obtenerPendientesSincronizacion();

      if (pendientes.isEmpty) {
        print("✨ ECOSISTEMA OFFLINE: Cero incidentes pendientes en SQLite.");
        _estaSincronizando = false;
        return;
      }

      print(
        "📦 Se detectaron ${pendientes.length} auxilios sin sincronizar. Despachando a FastAPI...",
      );

      for (var incidente in pendientes) {
        final int localId = incidente['id'];

        // 🚀 EL PAYLOAD PERFECTO: Mapeo exacto para el endpoint dict de tu FastAPI
        final payload = {
          "cliente_id": incidente['cliente_id'], // Mapea con id_crudo
          "lat": incidente['lat'], // 👈 ¡HACE MATCH CON data.get("lat")!
          "lng": incidente['lng'], // 👈 ¡HACE MATCH CON data.get("lng")!
          "descripcion":
              "[OFFLINE] ${incidente['descripcion']}", // 👈 ¡HACE MATCH CON data.get("descripcion")!
        };

        print("🚀 Despachando payload nativo a FastAPI: $payload");
        // ... abajo sigue tu http.post hacia /incidentes/crear-ia ...
        try {
          final response = await http.post(
            Uri.parse('$_baseUrl/incidentes/crear-ia'),
            headers: {"Content-Type": "application/json"},
            body: jsonEncode(payload),
          );

          if (response.statusCode == 200 || response.statusCode == 201) {
            final datosRespuesta = jsonDecode(response.body);
            final String nuevoIncidenteId = datosRespuesta["incidente_id"];

            print(
              "  ✅ Registrado en PostgreSQL de forma exitosa. ID: $nuevoIncidenteId",
            );

            // 1. Limpiamos el auxilio de la cola local en SQLite
            await DatabaseHelper.instance.eliminarSincronizada(localId);

            // 🚀 2. REDIRECCIÓN FLUIDA Y DIRECTA A LA PANTALLA CORRECTA DE ESPERA
            if (navigatorKey.currentContext != null) {
              Navigator.pushAndRemoveUntil(
                navigatorKey.currentContext!,
                MaterialPageRoute(
                  builder: (context) => MonitoreoMapaPantalla(
                    incidenteId: nuevoIncidenteId,
                    clienteId: incidente['cliente_id'],
                    clienteLat:
                        incidente['lat'], // Coordenadas recuperadas para centrar el mapa
                    clienteLng: incidente['lng'],
                  ),
                ),
                (route) =>
                    false, // Barremos la interfaz anterior para evitar congelamientos
              );
            }
          }
          // 🚀 NUEVO CONTROL DE REGLA DE NEGOCIO (EVITA PANTALLA NEGRA):
          else if (response.statusCode == 403) {
            print(
              "  🚫 El backend bloqueó el ID $localId por tener otra solicitud activa (Regla de negocio).",
            );
            // Como infringe las reglas del servidor, lo borramos de la cola para no saturar el emulador
            await DatabaseHelper.instance.eliminarSincronizada(localId);
          } else {
            print(
              "  ⚠️ El backend rechazó la sincronización del ID $localId (Status: ${response.statusCode}).",
            );
          }
        } catch (e) {
          print(
            "  🚨 Error de red al intentar conectar con FastAPI para el registro $localId: $e",
          );
          break; // Si el servidor cayó, frena el ciclo para no gastar recursos
        }
      }
    } catch (e) {
      print("🚨 Error crítico en el servicio de sincronización: $e");
    } finally {
      _estaSincronizando = false;
    }
  }
}
