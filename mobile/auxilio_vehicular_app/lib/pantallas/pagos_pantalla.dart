import 'package:flutter/material.dart';
import 'package:speech_to_text/speech_to_text.dart' as stt;
import 'package:url_launcher/url_launcher.dart';
import 'package:http/http.dart' as http;
import 'dart:convert';
import '../servicios/api_servicio.dart'; // 🚀 Importación segura de tu servicio

class PagosPantalla extends StatefulWidget {
  final String userId;
  const PagosPantalla({super.key, required this.userId});

  @override
  State<PagosPantalla> createState() => _PagosPantallaState();
}

// 🚀 1. Agregamos el WidgetsBindingObserver al State
class _PagosPantallaState extends State<PagosPantalla>
    with WidgetsBindingObserver {
  final TextEditingController _buscadorController = TextEditingController();
  final ApiServicio _api = ApiServicio();
  late stt.SpeechToText _speech;

  bool _estaEscuchando = false;
  bool _cargandoDeuda = true;
  List<dynamic> _historialPagos = [];
  Map<String, dynamic>? _deudaActiva;

  @override
  void initState() {
    super.initState();
    _speech = stt.SpeechToText();
    WidgetsBinding.instance.addObserver(this); // 🚀 Registramos el observador
    _cargarDatos();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this); // 🚀 Limpiamos el observador
    _buscadorController.dispose();
    super.dispose();
  }

  // 🚀 2. ESTE EVENTO SE DISPARA AUTOMÁTICAMENTE AL VOLVER DE CHROME
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      print(
        "📱 El usuario cerró el navegador y regresó a la App. Sincronizando BD...",
      );
      _cargarDatos(); // Trae los datos frescos justo cuando vuelves
    }
  }

  Future<void> _cargarDatos() async {
    if (!mounted) return;
    setState(() => _cargandoDeuda = true);

    try {
      final data = await _api.obtenerSolicitudActiva(widget.userId);

      // Si el incidente ya mutó a "pagado_en_camino", el backend debe enviar activa: false o status: "pagado_en_camino"
      if (data != null &&
          data["activa"] == true &&
          data["status"] != "pagado_en_camino") {
        setState(() {
          _deudaActiva = {
            "id": data["incidente_id"],
            "concepto": "Servicio de Auxilio Vehicular Activo",
            "monto": data["costo"] != null
                ? double.parse(data["costo"].toString())
                : 0.0,
          };
        });
      } else {
        // 🚀 Si ya fue pagado o no hay nada, limpiamos la tarjeta superior de raíz
        setState(() {
          _deudaActiva = null;
        });
      }
    } catch (e) {
      print("Error cargando deuda real: $e");
      setState(() => _deudaActiva = null);
    } finally {
      if (mounted) {
        setState(() => _cargandoDeuda = false);
      }
    }

    _ejecutarBusquedaInteligente(_buscadorController.text);
  }

  Future<void> _ejecutarBusquedaInteligente(String criterio) async {
    try {
      final url = Uri.parse(
        'http://192.168.0.13:8000/api/pagos/historial/${widget.userId}?query=$criterio',
      );
      final res = await http.get(url);
      if (res.statusCode == 200) {
        setState(() {
          _historialPagos = jsonDecode(res.body);
        });
      }
    } catch (e) {
      print("Error cargando historial: $e");
    }
  }

  // 🎙️ ACTIVA EL MICRÓFONO Y TRANSCRIBE AL BUSCADOR (IA FILTROS)
  // 🎙️ ACTIVA EL MICRÓFONO FORZANDO EL IDIOMA ESPAÑOL (IA FILTROS)
  void _escucharVoz() async {
    if (!_estaEscuchando) {
      bool disponible = await _speech.initialize(
        onStatus: (val) => print('Status: $val'),
        onError: (val) => print('Error: $val'),
      );
      if (disponible) {
        setState(() => _estaEscuchando = true);

        // 🚀 SOLUCIÓN: Le obligamos al motor de Google a escuchar en español
        _speech.listen(
          localeId:
              "es_ES", // 👈 Forzar Español (puedes usar "es_BO" si el emulador tiene el paquete local instalado)
          onResult: (val) => setState(() {
            _buscadorController.text = val.recognizedWords;
            // Ejecuta el filtro multidimensional con el texto en español
            _ejecutarBusquedaInteligente(val.recognizedWords);
          }),
        );
      }
    } else {
      setState(() => _estaEscuchando = false);
      _speech.stop();
    }
  }

  // 💳 REDIRECCIÓN DINÁMICA AL NAVEGADOR PARA STRIPE (PASARELA REAL)
  // 💳 REDIRECCIÓN COMPLETA Y DIRECTA A LA PASARELA DE STRIPE (MONTO VARIABLE)
  Future<void> _pagarConStripe() async {
    if (_deudaActiva == null || _deudaActiva!["id"] == null) return;

    final String idReal = _deudaActiva!["id"];
    final url = Uri.parse(
      '192.168.0.13:8000/api/pagos/stripe-checkout/$idReal',
    );

    try {
      print("🚀 Forzando lanzamiento de pasarela para Incidente ID: $idReal");

      // Abrimos la pasarela en Chrome de forma externa
      await launchUrl(url, mode: LaunchMode.externalApplication);
    } catch (e) {
      print("🚨 Error crítico al invocar la pasarela de Stripe: $e");
    }
  }

  // 📊 DISPARADOR DE REPORTES FORMATO MÚLTIPLE (BUSINESS INTELLIGENCE)
  void _exportarReporte(String formato) async {
    final String formatoRuta = formato.toLowerCase();
    final String criterioActual = Uri.encodeComponent(_buscadorController.text);

    // 🚀 UNIFICACIÓN DE URL: Estructura transaccional limpia para FastAPI
    final url = Uri.parse(
      'http://192.168.0.13:8000/api/pagos/reporte/$formatoRuta/${widget.userId}?query=$criterioActual',
    );

    if (await canLaunchUrl(url)) {
      await launchUrl(url, mode: LaunchMode.externalApplication);
    } else {
      print("Error al abrir reporte");
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text("Módulo de Pagos y BI"),
        backgroundColor: Colors.red,
      ),
      // 🚀 EL REFRESCO MANUAL ESTILO INDRIVE / FACEBOOK
      body: RefreshIndicator(
        color: Colors.red, // Color del círculo de carga nativo
        backgroundColor: Colors.white,
        onRefresh:
            _cargarDatos, // 👈 Al arrastrar hacia abajo, ejecuta la sincronización SQL
        child: SingleChildScrollView(
          // Forzamos a que la pantalla siempre sea arrastrable, incluso si está vacía
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(16.0),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // 🟥 SECCIÓN 1: ESTADO DE CUENTAS / DEUDAS
              const Text(
                "⚠️ Estado de Cuentas / Deudas",
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 8),

              // Evitamos bloquear toda la pantalla si es un refresco por arrastre manual
              _deudaActiva == null
                  ? Card(
                      color: Colors.green.shade50,
                      child: const ListTile(
                        leading: Icon(Icons.check_circle, color: Colors.green),
                        title: Text(
                          "Al día",
                          style: TextStyle(
                            fontWeight: FontWeight.bold,
                            color: Colors.green,
                          ),
                        ),
                        subtitle: Text(
                          "No tienes solicitudes ni deudas pendientes. Desplaza hacia abajo para sincronizar.",
                        ),
                      ),
                    )
                  : Card(
                      color: Colors.orange.shade50,
                      child: ListTile(
                        title: Text(
                          _deudaActiva!["concepto"],
                          style: const TextStyle(fontWeight: FontWeight.bold),
                        ),
                        subtitle: Text(
                          "Monto a pagar: ${_deudaActiva!["monto"]} BOB\nID: ${_deudaActiva!["id"]}",
                        ),
                        // 🚀 SOLUCIÓN DEFINITIVA AL CLIC CONGELADO
                        trailing: ElevatedButton(
                          style: ElevatedButton.styleFrom(
                            backgroundColor: Colors.blue,
                            foregroundColor: Colors
                                .white, // Asegura que el texto sea visible
                          ),
                          onPressed: () async {
                            print(
                              "🎯 ¡El botón físico fue presionado en la pantalla!",
                            );
                            await _pagarConStripe(); // 👈 Forzamos la ejecución explícita en el hilo de UI
                          },
                          child: const Text(
                            "Pagar con Stripe",
                            style: TextStyle(fontWeight: FontWeight.bold),
                          ),
                        ),
                      ),
                    ),
              const SizedBox(height: 20),

              // 🔍 SECCIÓN 2: BUSCADOR INTELIGENTE CON MICRÓFONO
              const Text(
                "🔍 Buscador Inteligente (Voz / IA)",
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _buscadorController,
                      decoration: InputDecoration(
                        hintText: "Ej: Filtrar por monto mas alto...",
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(10),
                        ),
                        suffixIcon: IconButton(
                          icon: const Icon(Icons.search, color: Colors.red),
                          onPressed: () => _ejecutarBusquedaInteligente(
                            _buscadorController.text,
                          ),
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  CircleAvatar(
                    backgroundColor: _estaEscuchando
                        ? Colors.green
                        : Colors.red,
                    child: IconButton(
                      icon: Icon(
                        _estaEscuchando ? Icons.mic : Icons.mic_none,
                        color: Colors.white,
                      ),
                      onPressed: _escucharVoz,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 20),

              // 📊 SECCIÓN 3: EXPORTADOR DE REPORTES BI
              const Text(
                "📊 Generador de Reportes Multidimensionales",
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 8),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                children: [
                  ElevatedButton.icon(
                    onPressed: () => _exportarReporte("PDF"),
                    icon: const Icon(Icons.picture_as_pdf),
                    label: const Text("PDF"),
                  ),
                  ElevatedButton.icon(
                    onPressed: () => _exportarReporte("EXCEL"),
                    icon: const Icon(Icons.table_view),
                    label: const Text("Excel"),
                  ),
                  ElevatedButton.icon(
                    onPressed: () => _exportarReporte("HTML"),
                    icon: const Icon(Icons.code),
                    label: const Text("HTML"),
                  ),
                ],
              ),
              const SizedBox(height: 20),

              // 📜 SECCIÓN 4: HISTORIAL DE PAGOS REALIZADOS
              const Text(
                "📜 Historial de Pagos Realizados",
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 8),
              _historialPagos.isEmpty
                  ? const Card(
                      child: Padding(
                        padding: EdgeInsets.all(16.0),
                        child: Center(
                          child: Text(
                            "No se encontraron registros de pagos finalizados.",
                          ),
                        ),
                      ),
                    )
                  : ListView.builder(
                      shrinkWrap: true,
                      physics: const NeverScrollableScrollPhysics(),
                      itemCount: _historialPagos.length,
                      itemBuilder: (context, i) {
                        final item = _historialPagos[i];
                        return Card(
                          child: ListTile(
                            leading: const Icon(
                              Icons.check_circle,
                              color: Colors.green,
                            ),
                            title: Text(item["servicio"]),
                            subtitle: Text("Fecha: ${item["fecha"]}"),
                            trailing: Text(
                              "${item["monto"]} BOB",
                              style: const TextStyle(
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                          ),
                        );
                      },
                    ),
            ],
          ),
        ),
      ),
    );
  }
}
