import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:http/http.dart' as http;
import 'dart:convert';
import 'dart:async';
import 'cotizaciones_recibidas_pantalla.dart'; // Importación clave
import 'boton_panico_pantalla.dart';

class MonitoreoMapaPantalla extends StatefulWidget {
  final double clienteLat;
  final double clienteLng;
  final String incidenteId;
  final String clienteId; // 🚀 REQUISITO DE INTEGRIDAD ADICIONADO

  const MonitoreoMapaPantalla({
    Key? key,
    required this.clienteLat,
    required this.clienteLng,
    required this.incidenteId,
    required this.clienteId, // 🚀 SE INCLUYE EN EL CONSTRUCTOR
  }) : super(key: key);

  @override
  State<MonitoreoMapaPantalla> createState() => _MonitoreoMapaPantallaState();
}

class _MonitoreoMapaPantallaState extends State<MonitoreoMapaPantalla> {
  Timer? _escuchaTimer;
   final String _baseUrl = "http://192.168.0.13:8000/api";

  @override
  void initState() {
    super.initState();
    _escuchaTimer = Timer.periodic(const Duration(seconds: 3), (timer) {
      _verificarSiHayCotizaciones();
    });
  }

  @override
  void dispose() {
    _escuchaTimer?.cancel();
    super.dispose();
  }

  Future<void> _verificarSiHayCotizaciones() async {
    try {
      final response = await http.get(
        Uri.parse('$_baseUrl/cotizacion/${widget.incidenteId}'),
      );

      print(
        "Monitoreo de Cotización - Código de respuesta: ${response.statusCode}",
      );

      if (response.statusCode == 200) {
        // 🚀 CORRECCIÓN CRUCIAL: Cancelamos el temporizador INMEDIATAMENTE
        // antes de hacer cualquier decodificación o navegación para liberar el hilo.
        if (_escuchaTimer != null) {
          _escuchaTimer!.cancel();
          _escuchaTimer = null;
          print(
            "🔒 Temporizador de MonitoreoMapaPantalla apagado de forma segura.",
          );
        }

        final Map<String, dynamic> datos = json.decode(response.body);
        final cot = datos['cotizacion'] ?? datos;
        final String clienteIdReal = cot['cliente_id'].toString();

        if (!mounted) return;
        print(
          "¡Cotización detectada! Redirigiendo a las ofertas del cliente: $clienteIdReal",
        );

        Navigator.pushReplacement(
          context,
          MaterialPageRoute(
            builder: (context) => CotizacionesRecibidasPantalla(
              incidenteId: widget.incidenteId,
              clienteId: clienteIdReal,
            ),
          ),
        );
      }
    } catch (e) {
      print("Buscando cotización activa en segundo plano...");
    }
  }

  Future<void> _cancelarDesdeEspera() async {
    try {
      final response = await http.put(
        Uri.parse('$_baseUrl/incidentes/cancelar/${widget.incidenteId}'),
      );
      if (response.statusCode == 200) {
        _escuchaTimer?.cancel();
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text("Solicitud cancelada. Volviendo al inicio."),
          ),
        );

        if (!mounted) return;

        // 🚀 SOLUCIÓN COMPLETA: Volvemos a la ruta '/home' inyectando los argumentos requeridos
        // 🚀 NUEVA ESTRUCTURA NOMBRADA Y LIMPIA:
        Navigator.pushNamedAndRemoveUntil(
          context,
          '/home', // 1. Buscamos la ruta string en tu main.dart
          (route) =>
              false, // 2. Borramos TODAS las pantallas viejas (cero pantallas negras)
          arguments: {
            // 3. Inyectamos los argumentos que exige tu PantallaPrincipal
            "user_id": widget.clienteId,
            "name": "Cliente",
          },
        );
      }
    } catch (e) {
      print("Error al cancelar: $e");
    }
  }

  // El resto del método Build se queda exactamente igual como lo tenés...

  @override
  Widget build(BuildContext context) {
    LatLng ubicacionCliente = LatLng(widget.clienteLat, widget.clienteLng);

    return Scaffold(
      appBar: AppBar(
        title: const Text(
          "Trazabilidad en tiempo real",
          style: TextStyle(fontWeight: FontWeight.bold),
        ),
        backgroundColor: Colors.red[400],
        automaticallyImplyLeading: false,
      ),
      body: Stack(
        children: [
          FlutterMap(
            options: MapOptions(
              initialCenter: ubicacionCliente,
              initialZoom: 15.0,
            ),
            children: [
              TileLayer(
                urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
                userAgentPackageName: 'com.example.auxilio_vehicular',
              ),
              MarkerLayer(
                markers: [
                  Marker(
                    point: ubicacionCliente,
                    width: 50,
                    height: 50,
                    child: const Icon(
                      Icons.location_on,
                      color: Colors.blue,
                      size: 40,
                    ),
                  ),
                ],
              ),
            ],
          ),
          Positioned(
            bottom: 0,
            left: 0,
            right: 0,
            child: Container(
              padding: const EdgeInsets.all(20),
              decoration: const BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Row(
                    children: [
                      SizedBox(
                        width: 25,
                        height: 25,
                        child: CircularProgressIndicator(
                          strokeWidth: 2.5,
                          color: Colors.purple,
                        ),
                      ),
                      SizedBox(width: 15),
                      Expanded(
                        child: Text(
                          "Esperando asignación del taller...",
                          style: TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 20),
                  ElevatedButton.icon(
                    onPressed: _cancelarDesdeEspera,
                    icon: const Icon(Icons.cancel, color: Colors.white),
                    label: const Text(
                      "Cancelar solicitud",
                      style: TextStyle(
                        fontWeight: FontWeight.bold,
                        color: Colors.white,
                      ),
                    ),
                    style: ElevatedButton.styleFrom(
                      backgroundColor: Colors.red,
                      minimumSize: const Size(double.infinity, 45),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(20),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
