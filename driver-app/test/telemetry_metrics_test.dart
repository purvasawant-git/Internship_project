import 'package:flutter_test/flutter_test.dart';
import 'package:driver_app/services/telemetry_metrics_service.dart';

void main() {
  group('TelemetryMetricsService (Phase 2 Baseline)', () {
    test('tracks ping success rate and detects gaps > 35s', () async {
      final metrics = TelemetryMetricsService();
      metrics.configureForTest(
        sampler: () async => const DeviceMetricsSample(
          batteryLevel: 90.0,
          batteryTempC: 36.5,
          rxBytes: 1024,
          txBytes: 2048,
        ),
      );

      final t0 = DateTime(2026, 12, 23, 9, 0, 0);
      metrics.recordPingAttempt(now: t0);
      await metrics.recordPingOutcome(succeeded: true);

      metrics.recordPingAttempt(now: t0.add(const Duration(seconds: 30)));
      await metrics.recordPingOutcome(succeeded: true);

      // Simulate a 75s gap and offline queue
      metrics.recordPingAttempt(now: t0.add(const Duration(seconds: 105)));
      await metrics.recordPingOutcome(succeeded: false, queued: true);

      expect(metrics.pingsAttempted, 3);
      expect(metrics.pingsSucceeded, 2);
      expect(metrics.pingsFailed, 1);
      expect(metrics.pingsQueued, 1);
      expect(metrics.gapCount, 1);
      expect(metrics.maxGapSeconds, 75);
      expect(metrics.pingSuccessRate, closeTo(66.67, 0.1));
      expect(metrics.maxBatteryTempC, 36.5);
    });

    test('calculates battery drain and data delta across samples', () async {
      var sampleIndex = 0;
      final samples = [
        const DeviceMetricsSample(batteryLevel: 85.0, batteryTempC: 35.0, rxBytes: 1000, txBytes: 1000),
        const DeviceMetricsSample(batteryLevel: 82.5, batteryTempC: 39.2, rxBytes: 3000, txBytes: 5000),
      ];

      final metrics = TelemetryMetricsService();
      metrics.configureForTest(
        sampler: () async => samples[sampleIndex++],
      );

      await metrics.recordPingOutcome(succeeded: true);
      await metrics.recordPingOutcome(succeeded: true);

      expect(metrics.batteryDrainPct, 2.5);
      expect(metrics.maxBatteryTempC, 39.2);
      expect(metrics.dataUsedBytes, 6000);
      expect(metrics.formatSummary(), contains('drain=2.5%'));
      expect(metrics.formatSummary(), contains('maxTemp=39.2C'));
    });
  });
}
