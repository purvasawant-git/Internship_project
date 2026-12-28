import 'dart:async';
import 'dart:math';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:geolocator/geolocator.dart';
import 'api_service.dart';
import 'location_service.dart';
import 'offline_ping_queue.dart';
import 'telemetry_metrics_service.dart';

class LivePingService {
  static final LivePingService _instance = LivePingService._internal();
  factory LivePingService() => _instance;
  LivePingService._internal();

  static const int defaultIntervalSeconds = 30;
  static const double stationaryThresholdMeters = 15.0;
  static final Random _rng = Random.secure();

  final ApiService _api = ApiService();
  final OfflinePingQueue _queue = OfflinePingQueue();

  Timer? _pingTimer;
  Timer? _watchdogTimer;
  StreamSubscription<Position>? _positionSub;
  DateTime? _lastPingAt;
  Position? _latestPosition;
  DateTime? _latestPositionAt;
  int _stationaryStreak = 0;
  bool _isFlushing = false;
  bool _isStarted = false;
  bool _hasQueuedItems = true;
  int _backoffSeconds = 0;
  DateTime? _nextFlushAllowedAt;

  /// Latest fresh position from the active stream (<= 15s old, <= 50m accuracy).
  LocationResult? get latestFreshLocation {
    final pos = _latestPosition;
    final at = _latestPositionAt;
    if (pos == null || at == null) return null;
    final age = DateTime.now().difference(at);
    if (age.inSeconds <= 15 && pos.accuracy <= 50.0) {
      return LocationResult(
        latitude: pos.latitude,
        longitude: pos.longitude,
        accuracy: pos.accuracy,
        isMocked: pos.isMocked,
      );
    }
    return null;
  }

  static String newUuidV4() {
    final b = List<int>.generate(16, (_) => _rng.nextInt(256));
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    String hex(int v) => v.toRadixString(16).padLeft(2, '0');
    return '${hex(b[0])}${hex(b[1])}${hex(b[2])}${hex(b[3])}-'
        '${hex(b[4])}${hex(b[5])}-'
        '${hex(b[6])}${hex(b[7])}-'
        '${hex(b[8])}${hex(b[9])}-'
        '${hex(b[10])}${hex(b[11])}${hex(b[12])}${hex(b[13])}${hex(b[14])}${hex(b[15])}';
  }

  static int nextBackoffSeconds(int currentSeconds) {
    if (currentSeconds <= 0) return 5;
    return (currentSeconds * 2).clamp(5, 120);
  }

  void start({int intervalSeconds = defaultIntervalSeconds}) {
    if (_isStarted) return;
    _isStarted = true;
    unawaited(flushQueue());
    unawaited(_startBackgroundStreamOrTimer(intervalSeconds));
  }

  Future<void> _startBackgroundStreamOrTimer(int intervalSeconds) async {
    try {
      final serviceEnabled = await Geolocator.isLocationServiceEnabled();
      final permission = await Geolocator.checkPermission();
      if (!serviceEnabled ||
          (permission != LocationPermission.always &&
              permission != LocationPermission.whileInUse)) {
        _startFallbackTimer(intervalSeconds);
        return;
      }

      late final LocationSettings settings;
      if (defaultTargetPlatform == TargetPlatform.android) {
        settings = AndroidSettings(
          accuracy: LocationAccuracy.high,
          distanceFilter: 25,
          intervalDuration: Duration(seconds: intervalSeconds),
          foregroundNotificationConfig: const ForegroundNotificationConfig(
            notificationTitle: 'AutoRiders Shift Active',
            notificationText: 'Sharing live duty location with dispatch.',
            enableWakeLock: false,
          ),
        );
      } else {
        settings = const LocationSettings(
          accuracy: LocationAccuracy.high,
          distanceFilter: 25,
        );
      }

      _positionSub = Geolocator.getPositionStream(locationSettings: settings).listen(
        (pos) => _handleStreamPosition(pos, intervalSeconds),
        onError: (Object err) {
          debugPrint('[LivePingService] Stream error, falling back to timer: $err');
          _positionSub?.cancel();
          _positionSub = null;
          _watchdogTimer?.cancel();
          _watchdogTimer = null;
          if (_isStarted) _startFallbackTimer(intervalSeconds);
        },
      );
      _startWatchdog(intervalSeconds);
    } catch (e) {
      debugPrint('[LivePingService] Stream init failed, using timer: $e');
      if (_isStarted) _startFallbackTimer(intervalSeconds);
    }
  }

  void _handleStreamPosition(Position pos, int intervalSeconds) {
    final now = DateTime.now();

    if (_latestPosition != null && _latestPositionAt != null) {
      final dtSec = now.difference(_latestPositionAt!).inSeconds;
      final distM = LocationService.haversineMeters(
        _latestPosition!.latitude,
        _latestPosition!.longitude,
        pos.latitude,
        pos.longitude,
      );
      if (!LocationService.isValidFix(
        accuracyM: pos.accuracy,
        distanceM: distM,
        elapsedSeconds: dtSec,
      )) {
        return;
      }
      if (distM < stationaryThresholdMeters && pos.speed < 1.0) {
        _stationaryStreak++;
      } else {
        _stationaryStreak = 0;
      }
    }

    _latestPosition = pos;
    _latestPositionAt = now;

    final effectiveInterval = _stationaryStreak >= 2 ? intervalSeconds * 2 : intervalSeconds;
    if (_lastPingAt != null &&
        now.difference(_lastPingAt!).inSeconds < effectiveInterval - 2) {
      return;
    }
    _lastPingAt = now;

    final payload = <String, dynamic>{
      'client_ping_id': newUuidV4(),
      'lat': pos.latitude,
      'lng': pos.longitude,
      'speed_kmh': (pos.speed >= 0 ? pos.speed * 3.6 : 0.0),
      'heading': pos.heading >= 0 ? pos.heading.round() : 0,
      'accuracy_m': pos.accuracy,
      'is_mocked': pos.isMocked,
      'ts': now.toUtc().toIso8601String(),
    };
    unawaited(_sendOrQueue(payload));
  }

  void _startWatchdog(int intervalSeconds) {
    _watchdogTimer?.cancel();
    _watchdogTimer = Timer.periodic(Duration(seconds: intervalSeconds), (_) {
      if (!_isStarted) return;
      final last = _lastPingAt;
      if (last == null || DateTime.now().difference(last).inSeconds >= intervalSeconds * 2) {
        unawaited(sendCurrentPing());
      }
    });
  }

  void _startFallbackTimer(int intervalSeconds) {
    _pingTimer?.cancel();
    _pingTimer = Timer.periodic(Duration(seconds: intervalSeconds), (_) {
      unawaited(sendCurrentPing());
    });
  }

  void stop() {
    _isStarted = false;
    _stationaryStreak = 0;
    _backoffSeconds = 0;
    _nextFlushAllowedAt = null;
    _pingTimer?.cancel();
    _pingTimer = null;
    _watchdogTimer?.cancel();
    _watchdogTimer = null;
    _positionSub?.cancel();
    _positionSub = null;
  }

  Future<void> sendCurrentPing() async {
    try {
      final loc = await LocationService.getCurrentLocation();
      final now = DateTime.now();
      _lastPingAt = now;
      final payload = <String, dynamic>{
        'client_ping_id': newUuidV4(),
        'lat': loc.latitude,
        'lng': loc.longitude,
        'accuracy_m': loc.accuracy,
        'is_mocked': loc.isMocked,
        'ts': now.toUtc().toIso8601String(),
      };
      await _sendOrQueue(payload);
    } catch (e) {
      debugPrint('[LivePingService] GPS skipped: $e');
    }
  }

  Future<void> _sendOrQueue(Map<String, dynamic> payload) async {
    final metrics = TelemetryMetricsService();
    metrics.recordPingAttempt();
    await flushQueue();

    if (_nextFlushAllowedAt != null && DateTime.now().isBefore(_nextFlushAllowedAt!)) {
      await _enqueuePayload(payload);
      await metrics.recordPingOutcome(succeeded: false, queued: true);
      return;
    }

    try {
      await _api.dio.post('/v1/driver/live/pings/batch', data: {'pings': [payload]});
      _backoffSeconds = 0;
      _nextFlushAllowedAt = null;
      await metrics.recordPingOutcome(succeeded: true);
    } on DioException catch (e) {
      if (_isRetryableFailure(e)) {
        _scheduleBackoff();
        await _enqueuePayload(payload);
        await metrics.recordPingOutcome(succeeded: false, queued: true);
      } else {
        await metrics.recordPingOutcome(succeeded: false);
      }
    } catch (_) {
      await metrics.recordPingOutcome(succeeded: false);
    }
  }

  Future<void> _enqueuePayload(Map<String, dynamic> payload) async {
    final pid = payload['client_ping_id']?.toString() ?? newUuidV4();
    await _queue.enqueue(pid, payload);
    _hasQueuedItems = true;
  }

  void _scheduleBackoff() {
    _backoffSeconds = nextBackoffSeconds(_backoffSeconds);
    _nextFlushAllowedAt = DateTime.now().add(Duration(seconds: _backoffSeconds));
  }

  Future<void> flushQueue() async {
    if (_isFlushing || !_hasQueuedItems) return;
    if (_nextFlushAllowedAt != null && DateTime.now().isBefore(_nextFlushAllowedAt!)) {
      return;
    }
    _isFlushing = true;
    try {
      while (true) {
        final batch = await _queue.peekBatch(limit: 25);
        if (batch.isEmpty) {
          _hasQueuedItems = false;
          _backoffSeconds = 0;
          _nextFlushAllowedAt = null;
          break;
        }
        try {
          await _api.dio.post(
            '/v1/driver/live/pings/batch',
            data: {'pings': batch.map((e) => e.payload).toList()},
          );
          await _queue.deleteIds(batch.map((e) => e.id).toList());
          _backoffSeconds = 0;
          _nextFlushAllowedAt = null;
        } on DioException catch (e) {
          if (_isRetryableFailure(e)) {
            _scheduleBackoff();
            break;
          }
          // Drop unrecoverable 4xx batch so it doesn't poison the queue
          await _queue.deleteIds(batch.map((e) => e.id).toList());
        } catch (_) {
          break;
        }
      }
    } finally {
      _isFlushing = false;
    }
  }

  bool _isRetryableFailure(DioException e) {
    final status = e.response?.statusCode;
    if (status != null && status >= 500) return true;
    return e.type == DioExceptionType.connectionError ||
        e.type == DioExceptionType.connectionTimeout ||
        e.type == DioExceptionType.sendTimeout ||
        e.type == DioExceptionType.receiveTimeout;
  }
}
