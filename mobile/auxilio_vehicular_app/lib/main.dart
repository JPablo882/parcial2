import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'pantallas/registro_pantalla.dart';
import 'pantallas/boton_panico_pantalla.dart';
import 'pantallas/login_pantalla.dart';
import 'pantallas/perfil_pantalla.dart';
import 'pantallas/vehiculos_pantalla.dart';
import 'pantallas/solicitud_atendida_pantalla.dart';
import 'pantallas/configuracion_pantalla.dart';
import 'pantallas/pagos_pantalla.dart';
import 'pantallas/trazabilidad_mapa_pantalla.dart'; // 🚀 Asegúrate de que este import apunte bien a tu mapa
import 'servicios/api_servicio.dart';
import 'servicios/notificacion_servicio.dart';
import 'servicios/sync_service.dart';

// 🚀 1. CONTROLADOR NAVEGADOR GLOBAL PARA SEGUNDO PLANO (MODO OFFLINE)
final GlobalKey<NavigatorState> navigatorKey = GlobalKey<NavigatorState>();

// 🚀 CONTROLADOR GLOBAL DEL TEMA (MODO OSCURO)
final ValueNotifier<ThemeMode> temaGlobalNotifier = ValueNotifier(
  ThemeMode.light,
);

void main() async {
  // Asegura la inicialización de canales nativos
  WidgetsFlutterBinding.ensureInitialized();

  // Inicializamos los servicios de forma asíncrona segura (Firebase)
  try {
    await NotificacionServicio.inicializarNotificaciones().timeout(
      const Duration(seconds: 4),
      onTimeout: () {
        print(
          "⚠️ Tiempo de espera agotado al inicializar Firebase/Notificaciones, continuando arranque...",
        );
      },
    );
  } catch (e) {
    print("⚠️ Error no bloqueante al arrancar servicios: $e");
  }

  // Cargamos preferencias del tema del usuario (Modo Oscuro/Claro)
  try {
    final prefs = await SharedPreferences.getInstance();
    final modoOscuroActivo = prefs.getBool('modo_oscuro') ?? false;
    temaGlobalNotifier.value = modoOscuroActivo
        ? ThemeMode.dark
        : ThemeMode.light;
  } catch (e) {
    print("⚠️ Error cargando preferencias de tema: $e");
  }

  // 🚀 2. ENCENDEMOS EL GUARDIÁN DE CONECTIVIDAD PARA COLA OFFLINE SINCRO
  SyncService().escucharConectividad();

  runApp(const MiAplicacionAuxilio());
}

class MiAplicacionAuxilio extends StatelessWidget {
  const MiAplicacionAuxilio({Key? key}) : super(key: key);

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<ThemeMode>(
      valueListenable: temaGlobalNotifier,
      builder: (_, modoActual, __) {
        return MaterialApp(
          debugShowCheckedModeBanner: false,
          title: 'Auxilio Vehicular',

          // 🚀 3. INYECTAMOS LA LLAVE GLOBAL REGISTRADA EN EL MOTOR GRÁFICO
          navigatorKey: navigatorKey,

          theme: ThemeData(
            primarySwatch: Colors.red,
            brightness: Brightness.light,
          ),
          darkTheme: ThemeData(
            brightness: Brightness.dark,
            primarySwatch: Colors.red,
          ),
          themeMode: modoActual,
          initialRoute: '/login', // 👈 Flujo transaccional real de entrada

          routes: {
            '/login': (context) => const LoginPantalla(),
            '/registro': (context) => const RegistroPantalla(),
            '/home': (context) {
              final args =
                  ModalRoute.of(context)!.settings.arguments
                      as Map<String, dynamic>;
              return PantallaPrincipal(
                userId: args["user_id"],
                nombre: args["name"],
              );
            },
            // 🚀 4. ENTRADA ARQUITECTÓNICA EXIGIDA PARA EL REDIRECCIONAMIENTO AUTOMÁTICO OFFLINE
            '/trazabilidad': (context) {
              final args =
                  ModalRoute.of(context)!.settings.arguments
                      as Map<String, dynamic>;
              return TrazabilidadMapaPantalla(
                incidenteId: args["incidenteId"],
                clienteId: args["clienteId"],
              );
            },
          },
        );
      },
    );
  }
}

// =============================================================================
// CONTENEDOR CORE: PANTALLA PRINCIPAL (TABS NATIVOS)
// =============================================================================
class PantallaPrincipal extends StatefulWidget {
  final String userId;
  final String nombre;

  const PantallaPrincipal({
    super.key,
    required this.userId,
    required this.nombre,
  });

  @override
  State<PantallaPrincipal> createState() => _PantallaPrincipalState();
}

class _PantallaPrincipalState extends State<PantallaPrincipal> {
  int index = 0;

  @override
  Widget build(BuildContext context) {
    final paginas = [
      BotonPanicoPantalla(userId: widget.userId),
      VehiculosPantalla(userId: widget.userId),
      PerfilPantalla(userId: widget.userId),
      ConfiguracionPantalla(userId: widget.userId),
      PagosPantalla(userId: widget.userId),
    ];

    return Scaffold(
      appBar: AppBar(
        title: const Text("Auxilio Vehicular"),
        backgroundColor: Colors.red,
        actions: [
          IconButton(
            icon: const Icon(Icons.notifications),
            onPressed: () async {
              final data = await ApiServicio().obtenerSolicitudActiva(
                widget.userId,
              );
              if (!context.mounted) return;
              if (data != null && data["activa"] == true) {
                Navigator.push(
                  context,
                  MaterialPageRoute(
                    builder: (_) => SolicitudAtendidaPantalla(
                      incidenteId: data["incidente_id"],
                    ),
                  ),
                );
              } else {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(
                    content: Text("No tienes solicitudes activas"),
                  ),
                );
              }
            },
          ),
        ],
      ),
      body: paginas[index],
      bottomNavigationBar: BottomNavigationBar(
        currentIndex: index,
        selectedItemColor: Colors.red,
        unselectedItemColor: Colors.grey,
        type: BottomNavigationBarType.fixed,
        onTap: (i) => setState(() => index = i),
        items: const [
          BottomNavigationBarItem(icon: Icon(Icons.home), label: "Inicio"),
          BottomNavigationBarItem(
            icon: Icon(Icons.directions_car),
            label: "Vehículos",
          ),
          BottomNavigationBarItem(icon: Icon(Icons.person), label: "Perfil"),
          BottomNavigationBarItem(
            icon: Icon(Icons.settings),
            label: "Configuración",
          ),
          BottomNavigationBarItem(
            icon: Icon(Icons.credit_card),
            label: "Pagos",
          ),
        ],
      ),
    );
  }
}
