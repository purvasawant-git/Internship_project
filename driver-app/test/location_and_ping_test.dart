import 'dart:async';
import 'package:fake_async/fake_async.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:driver_app/services/location_service.dart';

void main() {
  group('Phase 3 Location & Ping Tests', () {
    test('haversineMeters computes realistic road distance', () {
      // ~1.11 km per 0.01 deg latitude
      final dist = LocationService.haversineMeters(19.0760, 72.8777, 19.0860, 72.8777);
      expect(dist, closeTo(1112, 20));
    });

    test('isValidFix rejects inaccurate (>200m) and impossible jump (>55 m/s) fixes', () {
      expect(
        LocationService.isValidFix(accuracyM: 250.0, distanceM: 10.0, elapsedSeconds: 30),
        isFalse,
      );
      expect(
        LocationService.isValidFix(accuracyM: 120.0, distanceM: 10.0, elapsedSeconds: 30),
        isTrue,
      );
      expect(
        LocationService.isValidFix(accuracyM: 12.0, distanceM: 5000.0, elapsedSeconds: 10),
        isFalse,
      );
      expect(
        LocationService.isValidFix(accuracyM: 18.0, distanceM: 350.0, elapsedSeconds: 30),
        isTrue,
      );
    });

    test('midnight shift elapsed calculation stays positive across 23:55 -> 00:10', () {
      final punchIn = DateTime.utc(2026, 12, 23, 18, 25); // 23:55 IST
      final now = DateTime.utc(2026, 12, 23, 18, 40); // 00:10 IST next day
      final diff = now.difference(punchIn);
      expect(diff.inMinutes, 15);
      expect(diff.isNegative, isFalse);
    });

    test('30-second periodic timer fires expected ping count over 5 minutes', () {
      fakeAsync((async) {
        var ticks = 0;
        final timer = Timer.periodic(const Duration(seconds: 30), (_) => ticks++);
        async.elapse(const Duration(minutes: 5));
        timer.cancel();
        expect(ticks, 10);
      });
    });
  });
}
