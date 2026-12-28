import 'dart:convert';
import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

class QueuedPing {
  final int id;
  final String clientPingId;
  final Map<String, dynamic> payload;
  final int retryCount;

  const QueuedPing({
    required this.id,
    required this.clientPingId,
    required this.payload,
    required this.retryCount,
  });
}

class OfflinePingQueue {
  static const String tableName = 'offline_pings';
  static const int currentVersion = 2;
  static const int maxRows = 2000; // ~16.6 hours at 30s intervals

  Database? _db;
  final String? customPath;
  final DatabaseFactory? factory;

  OfflinePingQueue({this.customPath, this.factory});

  Future<Database> _getDb() async {
    if (_db != null && _db!.isOpen) return _db!;
    final dbPath = customPath ?? p.join(await getDatabasesPath(), 'autoriders_ping_queue.db');
    final dbFactory = factory ?? databaseFactory;
    _db = await dbFactory.openDatabase(
      dbPath,
      options: OpenDatabaseOptions(
        version: currentVersion,
        onCreate: (db, version) async {
          await db.execute('''
            CREATE TABLE $tableName (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              client_ping_id TEXT NOT NULL UNIQUE,
              payload_json TEXT NOT NULL,
              created_at INTEGER NOT NULL,
              retry_count INTEGER NOT NULL DEFAULT 0
            )
          ''');
        },
        onUpgrade: (db, oldVersion, newVersion) async {
          if (oldVersion < 2) {
            await db.execute(
              'ALTER TABLE $tableName ADD COLUMN retry_count INTEGER NOT NULL DEFAULT 0',
            );
          }
        },
      ),
    );
    return _db!;
  }

  Future<void> enqueue(String clientPingId, Map<String, dynamic> payload) async {
    final db = await _getDb();
    await db.insert(
      tableName,
      {
        'client_ping_id': clientPingId,
        'payload_json': jsonEncode(payload),
        'created_at': DateTime.now().millisecondsSinceEpoch,
        'retry_count': 0,
      },
      conflictAlgorithm: ConflictAlgorithm.ignore,
    );
    // Prune oldest rows only if exceeding 16h cap
    final count = Sqflite.firstIntValue(
          await db.rawQuery('SELECT COUNT(*) FROM $tableName'),
        ) ??
        0;
    if (count > maxRows) {
      final excess = count - maxRows;
      await db.rawDelete(
        'DELETE FROM $tableName WHERE id IN (SELECT id FROM $tableName ORDER BY id ASC LIMIT ?)',
        [excess],
      );
    }
  }

  Future<List<QueuedPing>> peekBatch({int limit = 25}) async {
    final db = await _getDb();
    final rows = await db.query(
      tableName,
      orderBy: 'id ASC',
      limit: limit,
    );
    return rows.map((r) {
      final decoded = jsonDecode(r['payload_json'] as String) as Map<String, dynamic>;
      return QueuedPing(
        id: r['id'] as int,
        clientPingId: r['client_ping_id'] as String,
        payload: decoded,
        retryCount: (r['retry_count'] as int?) ?? 0,
      );
    }).toList();
  }

  Future<void> deleteIds(List<int> ids) async {
    if (ids.isEmpty) return;
    final db = await _getDb();
    final placeholders = List.filled(ids.length, '?').join(',');
    await db.rawDelete('DELETE FROM $tableName WHERE id IN ($placeholders)', ids);
  }

  Future<int> count() async {
    final db = await _getDb();
    return Sqflite.firstIntValue(await db.rawQuery('SELECT COUNT(*) FROM $tableName')) ?? 0;
  }

  Future<void> close() async {
    await _db?.close();
    _db = null;
  }
}
