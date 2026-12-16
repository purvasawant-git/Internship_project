import 'package:flutter/foundation.dart';
import 'package:geolocator/geolocator.dart';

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

    // 3. Fast path: return fresh cached position immediately (< 50ms) if <= 60s old and accurate.
    try {
      final lastKnown = await Geolocator.getLastKnownPosition();
      if (lastKnown != null) {
        final age = DateTime.now().difference(lastKnown.timestamp);
        if (age.inSeconds <= 60 && lastKnown.accuracy <= 100) {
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
          timeLimit: Duration(seconds: 5),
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
            timeLimit: Duration(seconds: 3),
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
