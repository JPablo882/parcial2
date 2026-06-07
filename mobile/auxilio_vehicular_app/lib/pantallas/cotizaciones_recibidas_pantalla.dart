import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'dart:convert';
import 'dart:async';
import 'trazabilidad_mapa_pantalla.dart';

class CotizacionesRecibidasPantalla extends StatefulWidget {
  final String incidenteId;
  final String clienteId;

  const CotizacionesRecibidasPantalla({
    Key? key,
    required this.incidenteId,
    required this.clienteId,
  }) : super(key: key);

  @override
  _CotizacionesRecibidasPantallaState createState() =>
      _CotizacionesRecibidasPantallaState();
}

class _CotizacionesRecibidasPantallaState
    extends State<CotizacionesRecibidasPantalla> {
  List<dynamic> _cotizaciones = [];
  bool _cargando = true;
  Timer? _timerRefresco;

  final String _baseUrl = "http://192.168.0.13:8000/api";

  @override
  void initState() {
    super.initState();
    _obtenerCotizaciones();
    _timerRefresco = Timer.periodic(
      const Duration(seconds: 3),
      (timer) => _obtenerCotizaciones(),
    );
  }

  @override
  void dispose() {
    _timerRefresco?.cancel();
    super.dispose();
  }

  Future<void> _obtenerCotizaciones() async {
    try {
      final response = await http.get(
        Uri.parse('$_baseUrl/cotizaciones/cliente/${widget.clienteId}'),
      );
      if (response.statusCode == 200) {
        final List<dynamic> datos = json.decode(response.body);
        if (mounted) {
          setState(() {
            _cotizaciones = datos
                .where((c) => c['incidente_id'] == widget.incidenteId)
                .toList();
            _cargando = false;
          });
        }
      }
    } catch (e) {
      print("Error en el pull asíncrono de cotizaciones: $e");
    }
  }

  Future<void> _aceptarCotizacion(String cotizacionId) async {
    try {
      if (_timerRefresco != null) {
        _timerRefresco!.cancel();
        _timerRefresco = null;
      } // Frenamos el Timer para evitar fugas de memoria

      final urlDestino = '$_baseUrl/cotizacion/aceptar/$cotizacionId';
      print("Enviando aceptación formal a la URL: $urlDestino");

      final response = await http.put(Uri.parse(urlDestino));

      if (response.statusCode == 200) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text("¡Cotización Aceptada! Auxilio en camino."),
          ),
        );

        if (!mounted) return;

        // 🚀 LA SOLUCIÓN: Agregamos el parámetro clienteId que te exige el constructor del mapa final
        Navigator.pushReplacement(
          context,
          MaterialPageRoute(
            builder: (context) => TrazabilidadMapaPantalla(
              incidenteId: widget.incidenteId,
              clienteId:
                  widget.clienteId, // 👈 Inyectamos esta línea clave aquí
            ),
          ),
        );
      } else {
        print("Fallo en el backend con código: ${response.statusCode}");
      }
    } catch (e) {
      print("Error al impactar aceptación: $e");
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.grey[100],
      appBar: AppBar(
        title: const Text(
          "Cotizaciones Recibidas",
          style: TextStyle(fontWeight: FontWeight.bold, color: Colors.white),
        ),
        backgroundColor: Colors.amber[700],
        leading: IconButton(
          icon: const Icon(Icons.arrow_back, color: Colors.white),
          onPressed: () {
            _timerRefresco?.cancel();
            Navigator.pop(context);
          },
        ),
      ),
      body: _cargando
          ? const Center(child: CircularProgressIndicator())
          : _cotizaciones.isEmpty
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(24.0),
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    const SizedBox(
                      width: 40,
                      height: 40,
                      child: CircularProgressIndicator(
                        strokeWidth: 3,
                        color: Colors.amber,
                      ),
                    ),
                    const SizedBox(height: 20),
                    Text(
                      "Esperando propuestas de los talleres más cercanos...",
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontSize: 15,
                        color: Colors.grey[600],
                        fontStyle: FontStyle.italic,
                      ),
                    ),
                  ],
                ),
              ),
            )
          : ListView.builder(
              padding: const EdgeInsets.all(16),
              itemCount: _cotizaciones.length,
              itemBuilder: (context, index) {
                final cot = _cotizaciones[index];

                // 🚀 LEEMOS LA LISTA DE ÍTEMS ENVIADA POR EL BACKEND (FALLBACK A LISTA VACÍA SI NO HAY)
                final List<dynamic> itemsDesglose =
                    cot['items'] ?? cot['detalles'] ?? [];

                return Card(
                  elevation: 6,
                  margin: const EdgeInsets.symmetric(vertical: 10),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Expanded(
                              child: Text(
                                cot['nombre_taller'] ?? "Taller Mecánico",
                                style: const TextStyle(
                                  fontSize: 18,
                                  fontWeight: FontWeight.bold,
                                  color: Colors.blueGrey,
                                ),
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                            Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 12,
                                vertical: 6,
                              ),
                              decoration: BoxDecoration(
                                color: Colors.green[100],
                                borderRadius: BorderRadius.circular(20),
                              ),
                              child: Text(
                                "Bs. ${cot['total']}",
                                style: const TextStyle(
                                  fontWeight: FontWeight.bold,
                                  color: Colors.green,
                                  fontSize: 15,
                                ),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        Wrap(
                          spacing: 15,
                          runSpacing: 5,
                          children: [
                            Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                const Icon(
                                  Icons.star,
                                  color: Colors.amber,
                                  size: 20,
                                ),
                                const SizedBox(width: 4),
                                Text(
                                  "${cot['rating'] ?? '5.0'}",
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ],
                            ),
                            Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                const Icon(
                                  Icons.build_circle,
                                  color: Colors.grey,
                                  size: 20,
                                ),
                                const SizedBox(width: 4),
                                Text(
                                  "${cot['tiempo_entrega_dias'] ?? '1'} días est.",
                                  style: const TextStyle(color: Colors.grey),
                                ),
                              ],
                            ),
                          ],
                        ),
                        const Divider(height: 24),

                        // 🚀 1. DESCRIPCIÓN DEL PROBLEMA DEL CLIENTE (Mapeo dinámico)
                        const Text(
                          "PROBLEMA REPORTADO:",
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.bold,
                            color: Colors.grey,
                            letterSpacing: 0.5,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          cot['descripcion_problema'] ??
                              "Arreglo de motor", // Fallback por si acaso
                          style: const TextStyle(
                            fontSize: 14,
                            fontStyle: FontStyle.italic,
                            color: Colors.black87,
                          ),
                        ),

                        const SizedBox(height: 16),

                        // 🚀 2. LISTA DINÁMICA DE ÍTEMS DE LA COTIZACIÓN (Desglose de Angular)
                        const Text(
                          "DESGLOSE DE SERVICIOS:",
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.bold,
                            color: Colors.grey,
                            letterSpacing: 0.5,
                          ),
                        ),
                        const SizedBox(height: 6),

                        itemsDesglose.isEmpty
                            ? const Text(
                                "• Reparación general de la unidad",
                                style: TextStyle(
                                  fontSize: 13,
                                  color: Colors.black54,
                                ),
                              )
                            : Column(
                                children: itemsDesglose.map((item) {
                                  return Padding(
                                    padding: const EdgeInsets.symmetric(
                                      vertical: 3.0,
                                    ),
                                    child: Row(
                                      mainAxisAlignment:
                                          MainAxisAlignment.spaceBetween,
                                      children: [
                                        Expanded(
                                          child: Text(
                                            // 🚀 CORRECCIÓN CLAVE 1: Usamos 'detalle' tal como viene de FastAPI
                                            "• ${item['detalle'] ?? 'Servicio técnico'}",
                                            style: const TextStyle(
                                              fontSize: 13,
                                              color: Colors.black87,
                                            ),
                                            overflow: TextOverflow.ellipsis,
                                          ),
                                        ),
                                        Text(
                                          // 🚀 CORRECCIÓN CLAVE 2: Usamos 'costo' en lugar de precio
                                          "Bs. ${item['costo'] ?? '0'}",
                                          style: const TextStyle(
                                            fontSize: 13,
                                            fontWeight: FontWeight.w600,
                                            color: Colors.blueGrey,
                                          ),
                                        ),
                                      ],
                                    ),
                                  );
                                }).toList(),
                              ),
                        const SizedBox(height: 20),
                        ElevatedButton(
                          onPressed: () =>
                              _aceptarCotizacion(cot['cotizacion_id']),
                          style: ElevatedButton.styleFrom(
                            backgroundColor: Colors.orange[600],
                            minimumSize: const Size(double.infinity, 48),
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(10),
                            ),
                          ),
                          child: const Text(
                            "Aceptar Servicio",
                            style: TextStyle(
                              fontSize: 16,
                              fontWeight: FontWeight.bold,
                              color: Colors.white,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                );
              },
            ),
    );
  }
}
