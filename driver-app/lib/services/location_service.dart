import 'dart:math' as math;
import 'package:flutter/foundation.dart';
import 'package:geolocator/geolocator.dart';
import 'live_ping_service.dart';

class LocationResult {
  final double latitude;
  final double longitude;
  final double accuracy;
  final bool isMocked;

  LocationResult({
    required this.latitude,
    required this.longitude,
    required this.accuracy,
    required this.isMocked,
  });
}

class LocationService {
  static Future<bool> openLocationSettings() => Geolocator.openLocationSettings();
  static Future<bool> openAppSettings() => Geolocator.openAppSettings();

  /// Haversine distance in meters between two WGS84 coordinates.
  static double haversineMeters(double lat1, double lng1, double lat2, double lng2) {
    const r = 6371000.0;
    final p1 = lat1 * math.pi / 180.0;
    final p2 = lat2 * math.pi / 180.0;
    final dp = (lat2 - lat1) * math.pi / 180.0;
    final dl = (lng2 - lng1) * math.pi / 180.0;
    final a = math.sin(dp / 2) * math.sin(dp / 2) +
        math.cos(p1) * math.cos(p2) * math.sin(dl / 2) * math.sin(dl / 2);
    return 2 * r * math.asin(math.sqrt(a));
  }

  /// Rejects wildly inaccurate fixes (>200m) or impossible speed jumps (>55 m/s ≈ 198 km/h).
  static bool isValidFix({
    required double accuracyM,
    required double distanceM,
    required int elapsedSeconds,
  }) {
    if (accuracyM > 200.0) return false;
    if (elapsedSeconds > 0 && (distanceM / elapsedSeconds) > 55.0) {
      return false;
    }
    return true;
  }

  /// One-shot silent GPS warm-up so subsequent punch-in/out hits the cached fix.
  static Future<void> prewarmLocation() async {
    try {
      final serviceEnabled = await Geolocator.isLocationServiceEnabled();
      if (!serviceEnabled) return;
      final permission = await Geolocator.checkPermission();
      if (permission != LocationPermission.always &&
          permission != LocationPermission.whileInUse) {
        return;
      }
      await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.medium,
          timeLimit: Duration(seconds: 3),
        ),
      );
    } catch (_) {}
  }

  static Future<LocationResult> getCurrentLocation() async {
    // 1. Verify device location service is enabled
    bool serviceEnabled = await Geolocator.isLocationServiceEnabled();
    if (!serviceEnabled) {
      throw Exception('GPS is turned off. Please turn on Location in phone settings.');
    }

    // 2. Verify runtime permissions
    LocationPermission permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
      if (permission == LocationPermission.denied) {
        throw Exception('Location permission is required to punch attendance.');
      }
    }

    if (permission == LocationPermission.deniedForever) {
      throw Exception(
        'Location permission is permanently denied. Please enable it in phone Settings.'
      );
    }

    Position? position;

    // 3a. Reuse fresh fix from active LivePingService stream to avoid duplicate GPS hardware calls.
    final streamFix = LivePingService().latestFreshLocation;
    if (streamFix != null) {
      return streamFix;
    }

    // 3b. Fast path: return fresh cached position immediately (< 50ms) if <= 15s old and accurate.
    try {
      final lastKnown = await Geolocator.getLastKnownPosition();
      if (lastKnown != null) {
        final age = DateTime.now().difference(lastKnown.timestamp);
        if (age.inSeconds <= 15 && lastKnown.accuracy <= 50) {
          return LocationResult(
            latitude: lastKnown.latitude,
            longitude: lastKnown.longitude,
            accuracy: lastKnown.accuracy,
            isMocked: lastKnown.isMocked,
          );
        }
        position = lastKnown;
      }
    } catch (_) {}

    // 4. Try high accuracy (GPS) with tight timeout.
    try {
      position = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 3),
        ),
      );
    } catch (e) {
      debugPrint('[LocationService] High accuracy position failed: $e');
    }

    // 5. Fallback: If high accuracy timed out (e.g. Approximate location or indoors),
    // try low/coarse accuracy.
    if (position == null) {
      try {
        position = await Geolocator.getCurrentPosition(
          locationSettings: const LocationSettings(
            accuracy: LocationAccuracy.low,
            timeLimit: Duration(seconds: 2),
          ),
        );
      } catch (e) {
        debugPrint('[LocationService] Low accuracy position failed: $e');
      }
    }

    if (position == null) {
      throw Exception(
        'Unable to acquire GPS fix. Please ensure Location is enabled, or set location in emulator settings.'
      );
    }

    return LocationResult(
      latitude: position.latitude,
      longitude: position.longitude,
      accuracy: position.accuracy,
      isMocked: position.isMocked,
    );
  }
}
