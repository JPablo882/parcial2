import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';

class TrazabilidadPantalla extends StatelessWidget {
  final double lat; // Latitud del incidente/técnico
  final double lng; // Longitud del incidente/técnico

  // 🚀 EVOLUCIÓN DINÁMICA: Ahora el taller también requiere sus coordenadas reales de la BD
  final double tallerLat;
  final double tallerLng;

  const TrazabilidadPantalla({
    super.key,
    required this.lat,
    required this.lng,
    required this.tallerLat, // 👈 Obligatorio al instanciar la pantalla
    required this.tallerLng, // 👈 Obligatorio al instanciar la pantalla
  });

  @override
  Widget build(BuildContext context) {
    // 🎯 REGLA DE NEGOCIO: La ubicación se genera con los parámetros reales recibidos
    final LatLng coordenadasTaller = LatLng(tallerLat, tallerLng);

    return Scaffold(
      appBar: AppBar(title: const Text("Técnico en camino")),
      body: FlutterMap(
        options: MapOptions(initialCenter: LatLng(lat, lng), initialZoom: 14.0),
        children: [
          TileLayer(
            urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
            userAgentPackageName: 'com.tuapp.auxilio',
          ),
          MarkerLayer(
            markers: [
              // 🧰 MARCADOR 1: El Taller Mecánico — ¡AHORA 100% DINÁMICO!
              Marker(
                point: coordenadasTaller,
                width: 80,
                height: 80,
                child: const Icon(
                  Icons.home_repair_service,
                  color: Colors.orange,
                  size: 40,
                ),
              ),

              // 🚗 MARCADOR 2: El Técnico / Posición del Incidente
              Marker(
                point: LatLng(lat, lng),
                width: 80,
                height: 80,
                child: const Icon(
                  Icons.location_on,
                  color: Colors.red,
                  size: 45,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
