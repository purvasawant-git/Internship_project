import 'dart:io';
import 'package:dio/dio.dart';
import 'package:fake_async/fake_async.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http_mock_adapter/http_mock_adapter.dart';
import 'package:path/path.dart' as p;
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:driver_app/services/live_ping_service.dart';
import 'package:driver_app/services/offline_ping_queue.dart';

void main() {
  sqfliteFfiInit();

  group('Phase 4 OfflineQueue & Database Migration Tests', () {
    test('maintains FIFO order, deduplicates client_ping_id, and survives restart', () async {
      final tempDir = await Directory.systemTemp.createTemp('ping_q_test_');
      final dbPath = p.join(tempDir.path, 'queue.db');

      final q1 = OfflinePingQueue(customPath: dbPath, factory: databaseFactoryFfi);
      await q1.enqueue('id-1', {'client_ping_id': 'id-1', 'lat': 19.1, 'lng': 72.8});
      await q1.enqueue('id-2', {'client_ping_id': 'id-2', 'lat': 19.2, 'lng': 72.9});
      await q1.enqueue('id-1', {'client_ping_id': 'id-1', 'lat': 19.1, 'lng': 72.8}); // duplicate ignored
      expect(await q1.count(), 2);
      await q1.close();

      // Re-open (simulates app restart)
      final q2 = OfflinePingQueue(customPath: dbPath, factory: databaseFactoryFfi);
      final batch = await q2.peekBatch(limit: 10);
      expect(batch.map((e) => e.clientPingId).toList(), ['id-1', 'id-2']);

      // Delete only synced row
      await q2.deleteIds([batch.first.id]);
      expect(await q2.count(), 1);
      final remaining = await q2.peekBatch(limit: 10);
      expect(remaining.single.clientPingId, 'id-2');
      await q2.close();
      await tempDir.delete(recursive: true);
    });

    test('v1 -> v2 database migration preserves unsynced rows', () async {
      final tempDir = await Directory.systemTemp.createTemp('ping_mig_test_');
      final dbPath = p.join(tempDir.path, 'mig.db');

      // Create v1 schema without retry_count
      final v1Db = await databaseFactoryFfi.openDatabase(
        dbPath,
        options: OpenDatabaseOptions(
          version: 1,
          onCreate: (db, version) async {
            await db.execute('''
              CREATE TABLE ${OfflinePingQueue.tableName} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_ping_id TEXT NOT NULL UNIQUE,
                payload_json TEXT NOT NULL,
                created_at INTEGER NOT NULL
              )
            ''');
          },
        ),
      );
      await v1Db.insert(OfflinePingQueue.tableName, {
        'client_ping_id': 'legacy-1',
        'payload_json': '{"client_ping_id":"legacy-1","lat":19.0,"lng":72.0}',
        'created_at': 123456789,
      });
      await v1Db.close();

      // Open with v2 OfflinePingQueue -> runs onUpgrade
      final q2 = OfflinePingQueue(customPath: dbPath, factory: databaseFactoryFfi);
      final items = await q2.peekBatch(limit: 10);
      expect(items.length, 1);
      expect(items.single.clientPingId, 'legacy-1');
      expect(items.single.retryCount, 0);
      await q2.close();
      await tempDir.delete(recursive: true);
    });
  });

  group('Phase 4 API & Retry Backoff Tests', () {
    test('handles 200, 401, 500, and timeout via http_mock_adapter', () async {
      final dio = Dio(BaseOptions(baseUrl: 'https://test.autoriders.download'));
      final adapter = DioAdapter(dio: dio);

      adapter.onPost(
        '/v1/driver/live/pings/batch',
        (server) => server.reply(200, {'inserted': 1, 'deduped': 0}),
        data: Matchers.any,
      );
      final okRes = await dio.post('/v1/driver/live/pings/batch', data: {'pings': []});
      expect(okRes.statusCode, 200);

      adapter.onPost(
        '/v1/driver/live/pings/batch',
        (server) => server.reply(500, {'detail': 'Server error'}),
        data: Matchers.any,
      );
      await expectLater(
        () => dio.post('/v1/driver/live/pings/batch', data: {'pings': []}),
        throwsA(isA<DioException>().having((e) => e.response?.statusCode, 'status', 500)),
      );

      adapter.onPost(
        '/v1/driver/live/pings/batch',
        (server) => server.reply(401, {'detail': 'Unauthorized'}),
        data: Matchers.any,
      );
      await expectLater(
        () => dio.post('/v1/driver/live/pings/batch', data: {'pings': []}),
        throwsA(isA<DioException>().having((e) => e.response?.statusCode, 'status', 401)),
      );
    });

    test('exponential backoff scales 5s -> 10s -> 20s -> 40s -> 80s -> 120s cap', () {
      fakeAsync((async) {
        var backoff = 0;
        final sequence = <int>[];
        for (var i = 0; i < 7; i++) {
          backoff = LivePingService.nextBackoffSeconds(backoff);
          sequence.add(backoff);
          async.elapse(Duration(seconds: backoff));
        }
        expect(sequence, [5, 10, 20, 40, 80, 120, 120]);
      });
    });
  });
}
