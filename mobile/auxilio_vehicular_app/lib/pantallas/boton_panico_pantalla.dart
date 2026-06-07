import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import 'package:speech_to_text/speech_to_text.dart' as stt;
import 'dart:io';
import 'package:image_picker/image_picker.dart';

import '../servicios/api_servicio.dart';
import '../servicios/ubicacion_servicio.dart';
import 'monitoreo_mapa_pantalla.dart';
import 'cotizaciones_recibidas_pantalla.dart';
import 'trazabilidad_mapa_pantalla.dart';
import 'package:connectivity_plus/connectivity_plus.dart';
// Apunta a la carpeta exacta donde creaste el archivo del database_helper:
import '../servicios/database_helper.dart';

class BotonPanicoPantalla extends StatefulWidget {
  final String userId;

  const BotonPanicoPantalla({super.key, required this.userId});

  @override
  State<BotonPanicoPantalla> createState() => _BotonPanicoPantallaState();
}

class _BotonPanicoPantallaState extends State<BotonPanicoPantalla> {
  final ApiServicio _api = ApiServicio();
  final UbicacionServicio _gps = UbicacionServicio();

  final TextEditingController _descripcion = TextEditingController();
  final stt.SpeechToText _speech = stt.SpeechToText();

  bool _enviando = false;
  bool _escuchando = false;

  File? _imagenProblema;
  final ImagePicker _picker = ImagePicker();

  Future<void> _escucharVoz() async {
    try {
      final disponible = await _speech.initialize(
        onStatus: (status) {
          if (status == 'done' || status == 'notListening') {
            if (mounted) {
              setState(() => _escuchando = false);
            }
          }
        },
        onError: (error) {
          if (mounted) {
            setState(() => _escuchando = false);
          }
          _mensaje("Error al escuchar audio", Colors.red);
        },
      );

      if (!disponible) {
        _mensaje("Micrófono no disponible", Colors.red);
        return;
      }

      setState(() => _escuchando = true);

      await _speech.listen(
        localeId: 'es_BO',
        listenMode: stt.ListenMode.dictation,
        onResult: (result) {
          setState(() {
            _descripcion.text = result.recognizedWords;
          });
        },
      );
    } catch (e) {
      setState(() => _escuchando = false);
      _mensaje("No se pudo iniciar el micrófono", Colors.red);
    }
  }

  Future<void> _detenerVoz() async {
    await _speech.stop();
    setState(() => _escuchando = false);
  }

  Future<void> _tomarFoto() async {
    try {
      final XFile? foto = await _picker.pickImage(
        source: ImageSource.camera,
        imageQuality: 70,
      );

      if (foto == null) return;

      setState(() {
        _imagenProblema = File(foto.path);
      });

      _mensaje("Fotografía agregada", Colors.green);
    } catch (e) {
      _mensaje("No se pudo tomar la fotografía", Colors.red);
    }
  }

  Future<void> _enviarSolicitud() async {
    setState(() => _enviando = true);

    try {
      // 🌐 CORRECCIÓN CRUCIAL: Capturamos la lista de redes activas del teléfono
      List<ConnectivityResult> resultadosConexion = await Connectivity()
          .checkConnectivity();

      // Si la lista viene vacía o contiene 'none', el dispositivo está 100% aislado
      bool estaOffline =
          resultadosConexion.isEmpty ||
          resultadosConexion.contains(ConnectivityResult.none);

      print("📡 Intentando leer coordenadas GPS del dispositivo real...");

      // 🎯 MODIFICACIÓN DE SEGURIDAD: Declaramos las variables sin valores hardcoded.
      double latitudFinal;
      double longitudFinal;

      try {
        Position posicion = await _gps.determinarPosicion().timeout(
          const Duration(seconds: 5),
        );
        latitudFinal = posicion.latitude;
        longitudFinal = posicion.longitude;
        print("✅ GPS leído con éxito: $latitudFinal, $longitudFinal");
      } catch (e) {
        print("🚨 El hardware GPS no respondió o está desactivado: $e");

        if (!mounted) return;
        setState(() => _enviando = false);

        // 🛑 BLOQUEO DE INTEGRIDAD: Notificamos al usuario y cancelamos el envío.
        showDialog(
          context: context,
          barrierDismissible: false,
          builder: (context) => AlertDialog(
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(15),
            ),
            title: const Row(
              children: [
                Icon(
                  Icons.location_off_rounded,
                  color: Colors.orange,
                  size: 28,
                ),
                SizedBox(width: 10),
                Text(
                  "Señal GPS requerida",
                  style: TextStyle(fontWeight: FontWeight.bold),
                ),
              ],
            ),
            content: const Text(
              "No se pudo determinar tu ubicación actual de forma precisa. "
              "Por favor, asegúrate de tener activada la ubicación por GPS en tu dispositivo e intenta de nuevo.",
              style: TextStyle(fontSize: 15, height: 1.3),
            ),
            actions: [
              ElevatedButton(
                style: ElevatedButton.styleFrom(
                  backgroundColor: Colors.orange[800],
                ),
                onPressed: () => Navigator.pop(context),
                child: const Text(
                  "Entendido",
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
            ],
          ),
        );
        return; // 🔥 Interrumpimos el flujo aquí de manera segura. No se guarda local ni se envía a la API.
      }

      // -------------------------------------------------------------------------
      // 📴 CASO OBLIGATORIO 1: EL USUARIO REGISTRA EMERGENCIA SIN INTERNET (Intacto)
      // -------------------------------------------------------------------------
      if (estaOffline) {
        print(
          "🚨 [MODO OFFLINE ACTIVADO] Guardando solicitud en la cola local de SQLite...",
        );

        // 💾 GUARDADO LIMPIO: Estructura exacta para tu tabla local de SQLite
        final Map<String, dynamic> emergenciaLocal = {
          "cliente_id": widget.userId,
          "lat":
              latitudFinal, // 👈 Captura el dato dinámico real obtenido arriba
          "lng":
              longitudFinal, // 👈 Captura el dato dinámico real obtenido arriba
          "descripcion": _descripcion.text.trim().isEmpty
              ? "Emergencia Offline"
              : _descripcion.text.trim(),
          "fecha_creacion": DateTime.now().toIso8601String(),
          "sincronizado": 0,
        };

        // Guardamos en la base de datos interna del teléfono
        await DatabaseHelper.instance.guardarEmergenciaOffline(emergenciaLocal);

        if (!mounted) return;
        setState(() => _enviando = false);

        // Desplegamos el aviso en la pantalla actual
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Row(
              children: [
                Icon(Icons.cloud_off_rounded, color: Colors.white),
                SizedBox(width: 10),
                Expanded(
                  child: Text(
                    "Modo Offline: Guardado localmente. Se enviará al recuperar señal.",
                  ),
                ),
              ],
            ),
            backgroundColor: Colors.deepOrange,
            duration: Duration(seconds: 2),
          ),
        );

        // ⏳ CANDADO VISUAL: Esperamos los 2 segundos a que el SnackBar se dibuje
        await Future.delayed(const Duration(seconds: 2));

        if (!mounted) return;

        // Retornamos de forma limpia y segura al panel principal (Home)
        Navigator.pushNamedAndRemoveUntil(
          context,
          '/home',
          (route) => false,
          arguments: {"user_id": widget.userId, "name": "Cliente"},
        );
        return;
      }

      // -------------------------------------------------------------------------
      // 🌐 CASO TRADICIONAL: SÍ HAY INTERNET (Tu flujo original intacto)
      // -------------------------------------------------------------------------
      print("🚀 Despachando payload hacia la arquitectura distribuida...");

      final respuesta = await _api.enviarEmergencia(
        clienteId: widget.userId,
        latitud: latitudFinal, // 👈 100% dinámico
        longitud: longitudFinal, // 👈 100% dinámico
        descripcion: _descripcion.text.trim().isEmpty
            ? "Emergencia"
            : _descripcion.text.trim(),
      );

      // Evaluar la respuesta del ecosistema (Frenos de Reglas de Negocio)
      if (respuesta != null &&
          (respuesta.containsKey("error") || respuesta.containsKey("detail"))) {
        final String mensajeDeBloqueo =
            respuesta["detail"] ??
            respuesta["error"] ??
            "Restricción de integridad.";

        if (!mounted) return;
        setState(() => _enviando = false);

        showDialog(
          context: context,
          barrierDismissible: false,
          builder: (context) => AlertDialog(
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(15),
            ),
            title: const Row(
              children: [
                Icon(Icons.gpp_bad_rounded, color: Colors.red, size: 28),
                SizedBox(width: 10),
                Text(
                  "Regla de Negocio",
                  style: TextStyle(fontWeight: FontWeight.bold),
                ),
              ],
            ),
            content: Text(
              mensajeDeBloqueo,
              style: const TextStyle(fontSize: 15, height: 1.3),
            ),
            actions: [
              ElevatedButton(
                style: ElevatedButton.styleFrom(backgroundColor: Colors.red),
                onPressed: () => Navigator.pop(context),
                child: const Text(
                  "Entendido",
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
            ],
          ),
        );
      } else if (respuesta != null) {
        final incidenteId = respuesta["incidente_id"];

        if (_imagenProblema != null) {
          await _api.subirImagenIncidente(
            incidenteId: incidenteId,
            imagen: _imagenProblema!,
          );
        }

        _mensaje("Solicitud enviada correctamente", Colors.green);

        if (!mounted) return;

        Navigator.push(
          context,
          MaterialPageRoute(
            builder: (context) => MonitoreoMapaPantalla(
              clienteLat: latitudFinal,
              clienteLng: longitudFinal,
              incidenteId: incidenteId,
              clienteId: widget.userId,
            ),
          ),
        );
      } else {
        _mensaje("No se pudo procesar la solicitud de auxilio", Colors.red);
      }
    } catch (e) {
      print("🚨 Error crítico en UI de pánico: $e");
      _mensaje("Error inesperado al procesar SOS", Colors.orange);
    }

    if (mounted) {
      setState(() => _enviando = false);
    }
  }

  void _mensaje(String texto, Color color) {
    if (!mounted) return;

    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(texto), backgroundColor: color));
  }

  @override
  void dispose() {
    _descripcion.dispose();
    _speech.stop();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    // 🚀 LA SOLUCIÓN: Envolvemos todo en un Scaffold para dar el lienzo Material que exige el TextField
    return Scaffold(
      backgroundColor: Colors.white, // O el color de fondo que use tu tema
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(20),
          child: Column(
            children: [
              const SizedBox(height: 15),

              const Icon(Icons.car_crash, size: 90, color: Colors.red),

              const SizedBox(height: 15),

              const Text(
                "Solicitar Auxilio",
                style: TextStyle(fontSize: 25, fontWeight: FontWeight.bold),
              ),

              const SizedBox(height: 25),

              TextField(
                controller: _descripcion,
                maxLines: 4,
                decoration: InputDecoration(
                  hintText: "Describe el problema o usa el micrófono",
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(14),
                  ),
                ),
              ),

              const SizedBox(height: 20),

              ElevatedButton.icon(
                onPressed: _escuchando ? _detenerVoz : _escucharVoz,
                icon: Icon(_escuchando ? Icons.stop : Icons.mic),
                label: Text(_escuchando ? "Detener micrófono" : "Hablar"),
                style: ElevatedButton.styleFrom(
                  backgroundColor: _escuchando ? Colors.orange : Colors.blue,
                  foregroundColor: Colors.white,
                ),
              ),

              const SizedBox(height: 20),

              SizedBox(
                width: double.infinity,
                child: ElevatedButton.icon(
                  onPressed: () async {
                    // 1. Consultamos el estado del incidente en caliente
                    final data = await ApiServicio().obtenerSolicitudActiva(
                      widget.userId,
                    );

                    if (!context.mounted) return;

                    if (data != null && data["activa"] == true) {
                      String statusReal = data["status"] ?? "pendiente";
                      String incidenteId = data["incidente_id"];

                      if (statusReal == "pendiente") {
                        // 🔄 Si sigue pendiente, va a la pantalla de esperar ofertas (inyectando parámetros si los pide)
                        Navigator.push(
                          context,
                          MaterialPageRoute(
                            builder: (context) => CotizacionesRecibidasPantalla(
                              // Si tu pantalla pide parámetros obligatorios, se los pasamos aquí.
                              // Si no los pide, puedes borrar estas dos líneas de adentro:
                              incidenteId: incidenteId,
                              clienteId: widget.userId,
                            ),
                          ),
                        );
                      } else if (statusReal == "en_camino" ||
                          statusReal == "atendiendo" ||
                          statusReal == "pagado_en_camino") {
                        // 🚀 SOLUCIÓN: Si ya fue aceptada, lo mandamos directo al mapa final de trazabilidad
                        Navigator.push(
                          context,
                          MaterialPageRoute(
                            builder: (context) => TrazabilidadMapaPantalla(
                              incidenteId: incidenteId,
                              clienteId: widget.userId,
                            ),
                          ),
                        );
                      }
                    } else {
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                          content: Text("No tienes ninguna solicitud en curso"),
                        ),
                      );
                    }
                  },
                  icon: const Icon(Icons.assignment),
                  label: const Text("Ver solicitud activa"),
                ),
              ),

              const SizedBox(height: 20),

              ElevatedButton.icon(
                onPressed: _tomarFoto,
                icon: const Icon(Icons.camera_alt),
                label: Text(
                  _imagenProblema == null
                      ? "Tomar fotografía opcional"
                      : "Fotografía agregada",
                ),
                style: ElevatedButton.styleFrom(
                  backgroundColor: Colors.blueGrey,
                  foregroundColor: Colors.white,
                ),
              ),

              if (_imagenProblema != null) ...[
                const SizedBox(height: 12),
                ClipRRect(
                  borderRadius: BorderRadius.circular(14),
                  child: Image.file(
                    _imagenProblema!,
                    height: 160,
                    width: double.infinity,
                    fit: BoxFit.cover,
                  ),
                ),
              ],

              const SizedBox(height: 30),

              GestureDetector(
                onTap: _enviando ? null : _enviarSolicitud,
                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 250),
                  width: 190,
                  height: 190,
                  decoration: BoxDecoration(
                    color: _enviando ? Colors.grey : Colors.red,
                    shape: BoxShape.circle,
                  ),
                  child: Center(
                    child: _enviando
                        ? const CircularProgressIndicator(color: Colors.white)
                        : const Text(
                            "SOS",
                            style: TextStyle(
                              color: Colors.white,
                              fontSize: 34,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                  ),
                ),
              ),

              const SizedBox(height: 20),

              Text(
                _enviando
                    ? "Enviando solicitud..."
                    : "Presiona para pedir ayuda",
                style: const TextStyle(fontSize: 16),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
