import 'package:sqflite/sqflite.dart';
import 'package:path/path.dart';

class DatabaseHelper {
  static final DatabaseHelper instance = DatabaseHelper._init();
  static Database? _database;

  DatabaseHelper._init();

  Future<Database> get database async {
    if (_database != null) return _database!;
    _database = await _initDB('auxilio_offline.db');
    return _database!;
  }

  Future<Database> _initDB(String filePath) async {
    final dbPath = await getDatabasesPath();
    final path = join(dbPath, filePath);

    return await openDatabase(path, version: 1, onCreate: _createDB);
  }

  Future _createDB(Database db, int version) async {
    // Tabla espejo temporal para almacenar los SOS que no pudieron viajar
    await db.execute('''
      CREATE TABLE emergencias_offline (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cliente_id TEXT NOT NULL,
        lat REAL NOT NULL,
        lng REAL NOT NULL,
        descripcion TEXT NOT NULL,
        fecha_creacion TEXT NOT NULL,
        sincronizado INTEGER NOT NULL DEFAULT 0
      )
    ''');
  }

  // Insertar un incidente que falló por falta de red
  Future<int> guardarEmergenciaOffline(Map<String, dynamic> row) async {
    final db = await instance.database;
    return await db.insert('emergencias_offline', row);
  }

  // Recuperar todas las solicitudes atoradas pendientes de sincronización
  Future<List<Map<String, dynamic>>> obtenerPendientesSincronizacion() async {
    final db = await instance.database;
    return await db.query('emergencias_offline', where: 'sincronizado = 0');
  }

  // Marcar como sincronizado o directamente eliminar para liberar espacio
  Future<int> eliminarSincronizada(int id) async {
    final db = await instance.database;
    return await db.delete(
      'emergencias_offline',
      where: 'id = ?',
      whereArgs: [id],
    );
  }
}
