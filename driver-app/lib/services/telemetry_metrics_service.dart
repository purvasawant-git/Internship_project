import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

class DeviceMetricsSample {
  final double? batteryLevel;
  final double? batteryTempC;
  final int rxBytes;
  final int txBytes;

  const DeviceMetricsSample({
    this.batteryLevel,
    this.batteryTempC,
    this.rxBytes = 0,
    this.txBytes = 0,
  });

  int get totalBytes => rxBytes + txBytes;
}

typedef MetricsSampler = Future<DeviceMetricsSample?> Function();

class TelemetryMetricsService {
  static final TelemetryMetricsService _instance = TelemetryMetricsService._internal();
  factory TelemetryMetricsService() => _instance;
  TelemetryMetricsService._internal();

  static const MethodChannel _channel = MethodChannel('com.autoriders.driver_app/metrics');

  MetricsSampler? _customSampler;
  int _pingsAttempted = 0;
  int _pingsSucceeded = 0;
  int _pingsFailed = 0;
  int _pingsQueued = 0;
  int _gapCount = 0;
  int _maxGapSeconds = 0;
  DateTime? _lastPingAt;

  double? _startBatteryLevel;
  double? _latestBatteryLevel;
  double? _maxBatteryTempC;
  int? _startDataBytes;
  int? _latestDataBytes;

  int get pingsAttempted => _pingsAttempted;
  int get pingsSucceeded => _pingsSucceeded;
  int get pingsFailed => _pingsFailed;
  int get pingsQueued => _pingsQueued;
  int get gapCount => _gapCount;
  int get maxGapSeconds => _maxGapSeconds;
  double? get maxBatteryTempC => _maxBatteryTempC;

  double get pingSuccessRate =>
      _pingsAttempted == 0 ? 100.0 : (_pingsSucceeded / _pingsAttempted) * 100.0;

  double? get batteryDrainPct => (_startBatteryLevel != null && _latestBatteryLevel != null)
      ? _startBatteryLevel! - _latestBatteryLevel!
      : null;

  int get dataUsedBytes => (_startDataBytes != null && _latestDataBytes != null)
      ? (_latestDataBytes! - _startDataBytes!).clamp(0, 1 << 62)
      : 0;

  @visibleForTesting
  void configureForTest({MetricsSampler? sampler}) {
    _customSampler = sampler;
    reset();
  }

  void reset() {
    _pingsAttempted = 0;
    _pingsSucceeded = 0;
    _pingsFailed = 0;
    _pingsQueued = 0;
    _gapCount = 0;
    _maxGapSeconds = 0;
    _lastPingAt = null;
    _startBatteryLevel = null;
    _latestBatteryLevel = null;
    _maxBatteryTempC = null;
    _startDataBytes = null;
    _latestDataBytes = null;
  }

  void recordPingAttempt({DateTime? now, int gapThresholdSeconds = 35}) {
    final ts = now ?? DateTime.now();
    _pingsAttempted++;
    if (_lastPingAt != null) {
      final gap = ts.difference(_lastPingAt!).inSeconds;
      if (gap > _maxGapSeconds) _maxGapSeconds = gap;
      if (gap > gapThresholdSeconds) _gapCount++;
    }
    _lastPingAt = ts;
  }

  Future<void> recordPingOutcome({required bool succeeded, bool queued = false}) async {
    if (succeeded) {
      _pingsSucceeded++;
    } else {
      _pingsFailed++;
      if (queued) _pingsQueued++;
    }
    await sampleDeviceMetrics();
    debugPrint(formatSummary());
  }

  Future<void> sampleDeviceMetrics() async {
    try {
      final sample = _customSampler != null
          ? await _customSampler!()
          : await _readPlatformMetrics();
      if (sample == null) return;
      _startBatteryLevel ??= sample.batteryLevel;
      _latestBatteryLevel = sample.batteryLevel ?? _latestBatteryLevel;
      if (sample.batteryTempC != null) {
        if (_maxBatteryTempC == null || sample.batteryTempC! > _maxBatteryTempC!) {
          _maxBatteryTempC = sample.batteryTempC;
        }
      }
      _startDataBytes ??= sample.totalBytes;
      _latestDataBytes = sample.totalBytes;
    } catch (_) {
      // Never impact tracking if metrics sampling fails
    }
  }

  Future<DeviceMetricsSample?> _readPlatformMetrics() async {
    final raw = await _channel.invokeMapMethod<String, dynamic>('getDeviceMetrics');
    if (raw == null) return null;
    return DeviceMetricsSample(
      batteryLevel: (raw['batteryLevel'] as num?)?.toDouble(),
      batteryTempC: (raw['batteryTempC'] as num?)?.toDouble(),
      rxBytes: (raw['rxBytes'] as num?)?.toInt() ?? 0,
      txBytes: (raw['txBytes'] as num?)?.toInt() ?? 0,
    );
  }

  String formatSummary() {
    final temp = _maxBatteryTempC != null ? '${_maxBatteryTempC!.toStringAsFixed(1)}C' : 'n/a';
    final drain = batteryDrainPct != null ? '${batteryDrainPct!.toStringAsFixed(1)}%' : 'n/a';
    final kb = (dataUsedBytes / 1024).toStringAsFixed(1);
    return '[BaselineMetrics] pings=$_pingsSucceeded/$_pingsAttempted (${pingSuccessRate.toStringAsFixed(1)}%) '
        'queued=$_pingsQueued gaps=$_gapCount maxGap=${_maxGapSeconds}s '
        'drain=$drain maxTemp=$temp data=${kb}KB';
  }
}
