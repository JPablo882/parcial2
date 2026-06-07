import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:http/http.dart' as http;
import 'package:web_socket_channel/io.dart'; // 🚀 Conector nativo de red
import 'package:web_socket_channel/web_socket_channel.dart'; // 🚀 Manejo de flujos reactivos
import 'dart:convert';
import 'dart:async';
import '../servicios/ubicacion_servicio.dart';

class TrazabilidadMapaPantalla extends StatefulWidget {
  final String incidenteId;
  final String clienteId;

  const TrazabilidadMapaPantalla({
    Key? key,
    required this.incidenteId,
    required this.clienteId,
  }) : super(key: key);

  @override
  _TrazabilidadMapaPantallaState createState() =>
      _TrazabilidadMapaPantallaState();
}

class _TrazabilidadMapaPantallaState extends State<TrazabilidadMapaPantalla> {
  // Controlador oficial de flutter_map para mover la cámara por código
  final MapController _mapController = MapController();

  // Instancia para el control del canal de WebSocket persistente
  WebSocketChannel? _canalWebSocket;

  final UbicacionServicio _gps = UbicacionServicio();

  // 🚗 🚀 PURIFICACIÓN ARQUITECTÓNICA: Inicializamos en null para forzar la carga dinámica real
  LatLng? _ubicacionCliente;
  LatLng? _ubicacionTecnico;
  LatLng? _coordenadasBaseTaller;

  String _statusIncidente = "en_camino";
  bool _cargandoDatosGeograficos = true; // ⏳ Controla el renderizado asíncrono

   final String _baseUrl = "http://192.168.0.13:8000/api";

  @override
  void initState() {
    super.initState();
    _conectarAlCanalWebSocket();
    _obtenerUbicacionRealTaller(); // 🚀 Llamada inmediata al cargar la pantalla
  }

  // 🚀 INTERCEPTOR: Consumo del endpoint del perfil del taller
  Future<void> _obtenerUbicacionRealTaller() async {
    try {
      final response = await http.get(
        Uri.parse('$_baseUrl/incidentes/detalle/${widget.incidenteId}'),
      );

      if (response.statusCode == 200) {
        final Map<String, dynamic> datosIncidente = json.decode(response.body);

        final double? clienteLat = datosIncidente["lat"] != null
            ? double.tryParse(datosIncidente["lat"].toString())
            : null;
        final double? clienteLng = datosIncidente["lng"] != null
            ? double.tryParse(datosIncidente["lng"].toString())
            : null;

        final taller = datosIncidente["taller"] as Map<String, dynamic>?;
        final double? tallerLat = taller?['latitud'] != null
            ? double.tryParse(taller!['latitud'].toString())
            : null;
        final double? tallerLng = taller?['longitud'] != null
            ? double.tryParse(taller!['longitud'].toString())
            : null;

        if (clienteLat != null && clienteLng != null) {
          _ubicacionCliente = LatLng(clienteLat, clienteLng);
        }

        if (tallerLat != null && tallerLng != null) {
          _coordenadasBaseTaller = LatLng(tallerLat, tallerLng);
        } else {
          print(
            "⚠️ Alerta: El taller asignado no tiene coordenadas válidas en la BD. Aplicando fallback de contingencia.",
          );
          _coordenadasBaseTaller = const LatLng(-17.797119, -63.197341);
        }

        setState(() {
          _cargandoDatosGeograficos = false;
        });

        if (_ubicacionCliente != null && _coordenadasBaseTaller != null) {
          WidgetsBinding.instance.addPostFrameCallback((_) {
            _ajustarMapaATodosLosPuntos();
          });
        }
      } else {
        print(
          "🚨 Error en la respuesta del servidor: Código ${response.statusCode}",
        );
        setState(() => _cargandoDatosGeograficos = false);
      }
    } catch (e) {
      print("🚨 Error al jalar la ubicación dinámica del taller: $e");
      setState(() => _cargandoDatosGeograficos = false);
    }
  }

  void _ajustarMapaATodosLosPuntos() {
    final points = <LatLng>[];
    if (_ubicacionCliente != null) points.add(_ubicacionCliente!);
    if (_coordenadasBaseTaller != null) points.add(_coordenadasBaseTaller!);
    if (_ubicacionTecnico != null) points.add(_ubicacionTecnico!);

    if (points.length >= 2) {
      final bounds = LatLngBounds.fromPoints(points);
      _mapController.fitBounds(
        bounds,
        options: const FitBoundsOptions(padding: EdgeInsets.all(50)),
      );
    } else if (points.isNotEmpty) {
      _mapController.move(points.first, 14.5);
    }
  }

  // 🚀 RECEPTOR DE EVENTOS EN TIEMPO REAL (WEBSOCKETS)
  void _conectarAlCanalWebSocket() {
    final String urlWs =
        "ws://10.0.2.2:5000/api/emergencia/trazabilidad/ws/${widget.incidenteId}";
    print("📡 Abriendo canal WebSocket de Tracking en: $urlWs");

    try {
      _canalWebSocket = IOWebSocketChannel.connect(Uri.parse(urlWs));

      _canalWebSocket!.stream.listen(
        (datosRecibidos) {
          try {
            final Map<String, dynamic> data = json.decode(datosRecibidos);
            print("🚗 Ubicación del técnico recibida por WebSocket: $data");

            final double nuevaLat = data["lat"];
            final double nuevaLng = data["lng"];
            final String nuevoStatus = data["status"] ?? "en_camino";

            if (mounted) {
              final bool esPrimeraLectura = _ubicacionTecnico == null;
              setState(() {
                _ubicacionTecnico = LatLng(nuevaLat, nuevaLng);
                _statusIncidente = nuevoStatus;
              });

              if (esPrimeraLectura) {
                _ajustarMapaATodosLosPuntos();
              }
            }
          } catch (e) {
            print("🚨 Error al parsear JSON del WebSocket: $e");
          }
        },
        onError: (error) {
          print("🚨 Error de conexión en el WebSocket: $error");
        },
        onDone: () {
          print("🔒 El WebSocket de tracking se ha cerrado limpiamente.");
        },
      );
    } catch (e) {
      print("🚨 Excepción al inicializar el WebSocket: $e");
    }
  }

  Future<void> _capturarUbicacionGPS() async {
    try {
      final posicion = await _gps.determinarPosicion().timeout(
        const Duration(seconds: 7),
      );

      setState(() {
        _ubicacionCliente = LatLng(posicion.latitude, posicion.longitude);
      });

      _ajustarMapaATodosLosPuntos();

      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text("📍 Ubicación GPS del cliente actualizada con éxito."),
          backgroundColor: Colors.teal,
        ),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            "No se pudo capturar la ubicación GPS. Verifica permisos y señal.",
          ),
          backgroundColor: Colors.red,
        ),
      );
      print("🚨 Error al capturar GPS del cliente: $e");
    }
  }

  void _mostrarDialogoCalificacion() {
    int estrellasSeleccionadas = 5;

    showDialog(
      context: context,
      builder: (context) {
        return StatefulBuilder(
          builder: (context, setDialogState) {
            return AlertDialog(
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(16),
              ),
              title: const Text(
                "Calificar Servicio",
                style: TextStyle(fontWeight: FontWeight.bold),
              ),
              content: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Text(
                    "¿Cómo evaluarías la atención del taller mecánico?",
                  ),
                  const SizedBox(height: 15),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: List.generate(5, (index) {
                      return IconButton(
                        icon: Icon(
                          index < estrellasSeleccionadas
                              ? Icons.star
                              : Icons.star_border,
                          color: Colors.amber,
                          size: 36,
                        ),
                        onPressed: () {
                          setDialogState(
                            () => estrellasSeleccionadas = index + 1,
                          );
                        },
                      );
                    }),
                  ),
                ],
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(context),
                  child: const Text(
                    "Omitir",
                    style: TextStyle(color: Colors.grey),
                  ),
                ),
                ElevatedButton(
                  style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.amber,
                  ),
                  onPressed: () async {
                    print(
                      "Enviando $estrellasSeleccionadas estrellas a la BD.",
                    );
                    Navigator.pop(context);
                    _ejecutarCierreDefinitivoServicio();
                  },
                  child: const Text(
                    "Guardar",
                    style: TextStyle(color: Colors.white),
                  ),
                ),
              ],
            );
          },
        );
      },
    );
  }

  Future<void> _ejecutarCierreDefinitivoServicio() async {
    try {
      final response = await http.put(
        Uri.parse('$_baseUrl/incidentes/finalizar/${widget.incidenteId}'),
      );
      if (response.statusCode == 200) {
        _canalWebSocket?.sink.close();
        if (!mounted) return;

        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              "Servicio finalizado de forma conforme por el cliente.",
            ),
          ),
        );

        Navigator.pushNamedAndRemoveUntil(
          context,
          '/home',
          (route) => false,
          arguments: {"user_id": widget.clienteId, "name": "Cliente"},
        );
      }
    } catch (e) {
      print("Error al finalizar servicio: $e");
    }
  }

  Future<void> _cancelarSolicitud() async {
    try {
      final response = await http.put(
        Uri.parse('$_baseUrl/incidentes/cancelar/${widget.incidenteId}'),
      );
      if (response.statusCode == 200) {
        _canalWebSocket?.sink.close();

        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              "Solicitud dada de baja. Retornando al panel principal.",
            ),
          ),
        );

        if (!mounted) return;

        Navigator.pushNamedAndRemoveUntil(
          context,
          '/home',
          (route) => false,
          arguments: {"user_id": widget.clienteId, "name": "Cliente"},
        );
      }
    } catch (e) {
      print("Error al cancelar auxilio activo: $e");
    }
  }

  @override
  void dispose() {
    _canalWebSocket?.sink.close();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    // 🛡️ COMPUERTA ASÍNCRONA: Si la geografía real no ha cargado, mostramos una transición limpia
    if (_cargandoDatosGeograficos ||
        _ubicacionCliente == null ||
        _coordenadasBaseTaller == null) {
      return const Scaffold(
        body: Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              CircularProgressIndicator(color: Colors.orange),
              SizedBox(height: 15),
              Text(
                "Sincronizando coordenadas del taller...",
                style: TextStyle(fontWeight: FontWeight.bold),
              ),
            ],
          ),
        ),
      );
    }

    // 🚀 La UI original se dibuja de forma segura únicamente cuando existen datos reales
    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          icon: const Icon(Icons.arrow_back, color: Colors.white),
          onPressed: () {
            _canalWebSocket?.sink.close();
            print(
              "📌 Saliendo del mapa de trazabilidad sin cancelar el servicio en BD.",
            );

            Navigator.pushNamedAndRemoveUntil(
              context,
              '/home',
              (route) => false,
              arguments: {"user_id": widget.clienteId, "name": "Cliente"},
            );
          },
        ),
        title: const Text(
          "Técnico en Camino",
          style: TextStyle(fontWeight: FontWeight.bold, color: Colors.white),
        ),
        backgroundColor: Colors.blueGrey[900],
      ),
      body: Stack(
        children: [
          FlutterMap(
            mapController: _mapController,
            options: MapOptions(
              initialCenter: _ubicacionCliente ?? _coordenadasBaseTaller!,
              initialZoom: 14.5,
            ),
            children: [
              TileLayer(
                urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
                userAgentPackageName: 'com.example.auxilio_vehicular',
              ),
              if (_ubicacionCliente != null && _coordenadasBaseTaller != null)
                PolylineLayer(
                  polylines: [
                    Polyline(
                      points: [_ubicacionCliente!, _coordenadasBaseTaller!],
                      strokeWidth: 5,
                      color: Colors.red.withOpacity(0.7),
                    ),
                  ],
                ),
              MarkerLayer(
                markers: [
                  // 🧰 MARCADOR 1: El Cliente / Incidente
                  if (_ubicacionCliente != null)
                    Marker(
                      point: _ubicacionCliente!,
                      width: 60,
                      height: 60,
                      child: const Icon(
                        Icons.person_pin_circle,
                        color: Colors.blue,
                        size: 40,
                      ),
                    ),

                  // 🧰 MARCADOR 2: El Taller Mecánico — ¡100% DINÁMICO DESDE LA BD!
                  Marker(
                    point: _coordenadasBaseTaller!,
                    width: 60,
                    height: 60,
                    child: const Icon(
                      Icons.home_repair_service,
                      color: Colors.orange,
                      size: 38,
                    ),
                  ),

                  // 🚗 MARCADOR 3: El Técnico en movimiento (Recibido por WebSocket)
                  if (_ubicacionTecnico != null)
                    Marker(
                      point: _ubicacionTecnico!,
                      width: 50,
                      height: 50,
                      child: const Icon(
                        Icons.car_repair,
                        color: Colors.red,
                        size: 40,
                      ),
                    ),
                ],
              ),
            ],
          ),

          // CUADRO DE MANDO INFERIOR
          Positioned(
            bottom: 0,
            left: 0,
            right: 0,
            child: Container(
              padding: const EdgeInsets.all(20),
              decoration: const BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
                boxShadow: [
                  BoxShadow(
                    color: Colors.black26,
                    blurRadius: 10,
                    offset: Offset(0, -2),
                  ),
                ],
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Row(
                        children: [
                          const CircleAvatar(
                            backgroundColor: Colors.amber,
                            radius: 24,
                            child: Icon(Icons.build, color: Colors.white),
                          ),
                          const SizedBox(width: 15),
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text(
                                "ESTADO DEL AUXILIO",
                                style: TextStyle(
                                  fontSize: 12,
                                  fontWeight: FontWeight.bold,
                                  color: Colors.grey,
                                ),
                              ),
                              Text(
                                _statusIncidente == "atendiendo"
                                    ? "Mecánico en Posición"
                                    : "Unidad en Ruta",
                                style: const TextStyle(
                                  fontSize: 18,
                                  fontWeight: FontWeight.bold,
                                  color: Colors.black,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                      CircleAvatar(
                        backgroundColor: Colors.teal.shade50,
                        child: IconButton(
                          icon: const Icon(Icons.gps_fixed, color: Colors.teal),
                          onPressed: _capturarUbicacionGPS,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 20),
                  Row(
                    children: [
                      Expanded(
                        child: ElevatedButton.icon(
                          onPressed: _mostrarDialogoCalificacion,
                          icon: const Icon(Icons.star, color: Colors.white),
                          label: const Text("Calificar Taller"),
                          style: ElevatedButton.styleFrom(
                            backgroundColor: Colors.amber[700],
                            minimumSize: const Size(double.infinity, 45),
                          ),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: ElevatedButton.icon(
                          onPressed: _ejecutarCierreDefinitivoServicio,
                          icon: const Icon(
                            Icons.check_circle,
                            color: Colors.white,
                          ),
                          label: const Text("Finalizar"),
                          style: ElevatedButton.styleFrom(
                            backgroundColor: Colors.green[700],
                            minimumSize: const Size(double.infinity, 45),
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  TextButton(
                    onPressed: _cancelarSolicitud,
                    child: const Text(
                      "Cancelar Auxilio",
                      style: TextStyle(
                        color: Colors.red,
                        fontWeight: FontWeight.bold,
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
