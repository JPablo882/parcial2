import 'package:http/http.dart' as http;
import 'dart:convert';
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:shared_preferences/shared_preferences.dart';

class NotificacionServicio {
  final String urlBase = "http://192.168.0.13:8000/api";
  static final FirebaseMessaging _firebaseMessaging =
      FirebaseMessaging.instance;
  static final FlutterLocalNotificationsPlugin _localNotificationsPlugin =
      FlutterLocalNotificationsPlugin();

  // 🚀 Inicialización 100% Nombrada
  static Future<void> inicializarNotificaciones() async {
    try {
      await Firebase.initializeApp(
        options: const FirebaseOptions(
          apiKey: "AIzaSyFakeKey_SoloParaQueNoFalleElArranqueLocal",
          appId: "1:1234567890:android:fakeappidxxxxxxx",
          messagingSenderId: "1234567890",
          projectId: "auxilio-vehicular-local",
        ),
      );

      await _firebaseMessaging.requestPermission(
        alert: true,
        badge: true,
        sound: true,
      );

      const AndroidInitializationSettings initializationSettingsAndroid =
          AndroidInitializationSettings('@mipmap/ic_launcher');

      const InitializationSettings initializationSettings =
          InitializationSettings(android: initializationSettingsAndroid);

      // 🔥 CORREGIDO: Añadimos la etiqueta 'settings:' que exige tu versión
      await _localNotificationsPlugin.initialize(
        settings: initializationSettings,
      );
      print("✅ Sistema de notificaciones locales listo.");
    } catch (e) {
      print("⚠️ Nota en inicialización: $e");
    }
  }

  // 🚀 Mostrar Alerta 100% Nombrada
  static Future<void> mostrarNotificacionBarra(
    String titulo,
    String cuerpo,
  ) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final notificacionesActivas =
          prefs.getBool('notificaciones_activas') ?? true;

      // Si el usuario las apagó en la configuración, salimos de la función sin pintar la push
      if (!notificacionesActivas) {
        print(
          "ℹ️ Notificación bloqueada localmente porque el usuario las desactivó.",
        );
        return;
      }
      const AndroidNotificationDetails androidPlatformChannelSpecifics =
          AndroidNotificationDetails(
            'auxilio_canal_id',
            'Auxilio Alertas',
            importance: Importance.max,
            priority: Priority.high,
            showWhen: true,
          );

      const NotificationDetails platformChannelSpecifics = NotificationDetails(
        android: androidPlatformChannelSpecifics,
      );

      // 🔥 CORREGIDO: Mapeamos cada argumento con su nombre correspondiente
      await _localNotificationsPlugin.show(
        id: DateTime.now().millisecondsSinceEpoch ~/ 1000,
        title: titulo,
        body: cuerpo,
        notificationDetails: platformChannelSpecifics,
      );
      print("🔔 Notificación forzada con éxito en la barra superior.");
    } catch (e) {
      print("❌ Error al mostrar la notificación en barra: $e");
    }
  }

  static Future<String?> obtenerTokenFCM() async {
    try {
      String? token = await _firebaseMessaging.getToken();
      return token ?? "token_emulador_local_777";
    } catch (e) {
      return "token_emulador_local_777";
    }
  }

  Future<void> registrarTokenDispositivo(String usuarioId, String token) async {
    try {
      await http.put(
        Uri.parse(
          '$urlBase/usuarios/token-notificacion?usuario_id=$usuarioId&token=$token',
        ),
        headers: {"Content-Type": "application/json"},
      );
    } catch (e) {
      print("❌ Error al actualizar token post-login: $e");
    }
  }
}
