import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:geolocator/geolocator.dart';

class DeviceReliabilityStatus {
  final bool isIgnoringBatteryOptimizations;
  final String manufacturer;
  final int androidSdk;
  final bool hasNotificationPermission;

  const DeviceReliabilityStatus({
    required this.isIgnoringBatteryOptimizations,
    required this.manufacturer,
    required this.androidSdk,
    required this.hasNotificationPermission,
  });

  bool get isRestrictiveOem => const {
        'xiaomi',
        'redmi',
        'poco',
        'oppo',
        'realme',
        'vivo',
        'samsung',
        'oneplus',
      }.contains(manufacturer.toLowerCase());
}

class DeviceReliabilityService {
  static const MethodChannel _channel = MethodChannel('com.autoriders.driver_app/metrics');
  static bool _promptedThisSession = false;

  static Future<DeviceReliabilityStatus?> getStatus() async {
    try {
      final raw = await _channel.invokeMapMethod<String, dynamic>('getReliabilityStatus');
      if (raw == null) return null;
      return DeviceReliabilityStatus(
        isIgnoringBatteryOptimizations: raw['isIgnoringBatteryOptimizations'] as bool? ?? true,
        manufacturer: (raw['manufacturer'] ?? '').toString(),
        androidSdk: (raw['androidSdk'] as num?)?.toInt() ?? 26,
        hasNotificationPermission: raw['hasNotificationPermission'] as bool? ?? true,
      );
    } catch (_) {
      return null;
    }
  }

  static Future<void> openBatteryOptimizationSettings() async {
    try {
      await _channel.invokeMethod('openBatteryOptimizationSettings');
    } catch (_) {}
  }

  static Future<void> requestNotificationPermissionIfNeeded() async {
    try {
      await _channel.invokeMethod('requestNotificationPermission');
    } catch (_) {}
  }

  /// Checks notification permission, background location, and OEM battery restrictions once per session.
  static Future<void> checkAndWarnDriver(BuildContext context) async {
    if (_promptedThisSession) return;
    final status = await getStatus();
    if (status == null || !context.mounted) return;

    if (!status.hasNotificationPermission) {
      await requestNotificationPermissionIfNeeded();
    }

    final locPerm = await Geolocator.checkPermission();
    final needsBackgroundLoc =
        status.androidSdk >= 29 && locPerm == LocationPermission.whileInUse;
    final needsBatteryExemption = !status.isIgnoringBatteryOptimizations;

    if (!needsBackgroundLoc && !needsBatteryExemption) return;
    if (!context.mounted) return;

    _promptedThisSession = true;
    final oemHint = status.isRestrictiveOem
        ? ' On ${status.manufacturer.toUpperCase()} phones, also enable AutoStart / Unrestricted Battery so tracking is not stopped when minimized.'
        : '';

    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Keep Shift Tracking Reliable'),
        content: Text(
          'To ensure 12-hour shift GPS pings are never interrupted when your screen is off:\n'
          '${needsBatteryExemption ? '• Allow Unrestricted Battery Usage for AutoRiders Driver.\n' : ''}'
          '${needsBackgroundLoc ? '• Set Location permission to "Allow all the time".\n' : ''}'
          '$oemHint',
          style: const TextStyle(fontSize: 13, height: 1.4),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Later'),
          ),
          if (needsBatteryExemption)
            ElevatedButton(
              onPressed: () {
                Navigator.pop(ctx);
                openBatteryOptimizationSettings();
              },
              child: const Text('Battery Settings'),
            )
          else if (needsBackgroundLoc)
            ElevatedButton(
              onPressed: () {
                Navigator.pop(ctx);
                Geolocator.openAppSettings();
              },
              child: const Text('App Settings'),
            ),
        ],
      ),
    );
  }
}
