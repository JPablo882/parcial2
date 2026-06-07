import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import '../main.dart'; // Importamos el notificador global

class ConfiguracionPantalla extends StatefulWidget {
  final String userId;
  const ConfiguracionPantalla({super.key, required this.userId});

  @override
  State<ConfiguracionPantalla> createState() => _ConfiguracionPantallaState();
}

class _ConfiguracionPantallaState extends State<ConfiguracionPantalla> {
  bool _modoOscuro = false;
  bool _notificacionesActivas = true;

  @override
  void initState() {
    // 👈 CORREGIDO EL MÉTODO NATIVO DE CICLO DE VIDA
    super.initState();
    _cargarPreferencias();
  }

  Future<void> _cargarPreferencias() async {
    final prefs = await SharedPreferences.getInstance();
    setState(() {
      _modoOscuro = prefs.getBool('modo_oscuro') ?? false;
      _notificacionesActivas = prefs.getBool('notificaciones_activas') ?? true;
    });
  }

  Future<void> _guardarPreferencia(String key, bool valor) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(key, valor);
  }

  Future<void> _eliminarCuentaServidor() async {
    try {
      final url = Uri.parse(
        'http://192.168.0.20:8000/api/usuarios/${widget.userId}',
      );
      final respuesta = await http.delete(url);

      if (!mounted) return;

      if (respuesta.statusCode == 200) {
        final prefs = await SharedPreferences.getInstance();
        await prefs.clear();
        temaGlobalNotifier.value =
            ThemeMode.light; // Reseteamos el tema al salir

        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Cuenta eliminada de PostgreSQL.'),
            backgroundColor: Colors.red,
          ),
        );
        Navigator.of(
          context,
        ).pushNamedAndRemoveUntil('/login', (route) => false);
      } else {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Error: Verifica las dependencias en el Back.'),
            backgroundColor: Colors.orange,
          ),
        );
      }
    } catch (e) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Error de conexión: $e'),
          backgroundColor: Colors.red,
        ),
      );
    }
  }

  void _confirmarEliminarCuenta() {
    showDialog(
      context: context,
      builder: (BuildContext context) {
        return AlertDialog(
          title: const Text('¿Eliminar Cuenta?'),
          content: const Text(
            'Esta acción borrará permanentemente tus registros de la base de datos central.',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(context).pop(),
              child: const Text('Cancelar'),
            ),
            ElevatedButton(
              style: ElevatedButton.styleFrom(
                backgroundColor: Colors.red,
                foregroundColor: Colors.white,
              ),
              onPressed: () {
                Navigator.of(context).pop();
                _eliminarCuentaServidor();
              },
              child: const Text('Eliminar'),
            ),
          ],
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: ListView(
        padding: const EdgeInsets.all(16.0),
        children: [
          const Text(
            'Preferencias',
            style: TextStyle(
              fontSize: 16,
              fontWeight: FontWeight.bold,
              color: Colors.red,
            ),
          ),
          const SizedBox(height: 10),

          // Modo Oscuro Real
          SwitchListTile(
            title: const Text('Modo Oscuro'),
            subtitle: const Text('Cambiar apariencia visual del sistema'),
            secondary: Icon(
              _modoOscuro ? Icons.dark_mode : Icons.light_mode,
              color: Colors.red,
            ),
            activeColor: Colors.red,
            value: _modoOscuro,
            onChanged: (bool valor) {
              setState(() => _modoOscuro = valor);
              _guardarPreferencia('modo_oscuro', valor);
              // Cambia el tema de toda la app al instante
              temaGlobalNotifier.value = valor
                  ? ThemeMode.dark
                  : ThemeMode.light;
            },
          ),
          const Divider(),

          // Notificaciones Persistentes
          SwitchListTile(
            title: const Text('Permitir Notificaciones'),
            subtitle: const Text('Alertas de estados en ruta'),
            secondary: Icon(
              _notificacionesActivas
                  ? Icons.notifications_active
                  : Icons.notifications_off,
              color: Colors.red,
            ),
            activeColor: Colors.red,
            value: _notificacionesActivas,
            onChanged: (bool valor) {
              setState(() => _notificacionesActivas = valor);
              _guardarPreferencia('notificaciones_activas', valor);
            },
          ),
          const Divider(),

          const SizedBox(height: 40),
          Card(
            color: Colors.red.shade50,
            child: ListTile(
              title: const Text(
                'Eliminar mi cuenta',
                style: TextStyle(
                  color: Colors.red,
                  fontWeight: FontWeight.bold,
                ),
              ),
              leading: const Icon(Icons.delete_forever, color: Colors.red),
              onTap: _confirmarEliminarCuenta,
            ),
          ),
        ],
      ),
    );
  }
}
