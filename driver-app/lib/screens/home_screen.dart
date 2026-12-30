import 'dart:async';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../config/app_theme.dart';
import '../providers/attendance_provider.dart';
import '../providers/auth_provider.dart';
import '../services/device_reliability_service.dart';
import '../services/live_ping_service.dart';
import '../services/location_service.dart';
import '../widgets/category_picker_sheet.dart';

class HomeScreen extends StatefulWidget {
  final VoidCallback? onNavigateToProfile;

  const HomeScreen({super.key, this.onNavigateToProfile});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> with WidgetsBindingObserver {
  Timer? _secondTimer;
  Timer? _syncTimer;
  int _lastSyncSeconds = 0;
  final ValueNotifier<DateTime> _timeNotifier = ValueNotifier<DateTime>(DateTime.now());

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    // Refresh today's attendance and pre-warm GPS cache on screen mount
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      context.read<AttendanceProvider>().fetchTodayAttendance();
      unawaited(LocationService.prewarmLocation());
      unawaited(DeviceReliabilityService.checkAndWarnDriver(context));
    });

    _startSecondTimer();
    _scheduleSyncTimer(context.read<AuthProvider>().syncSeconds);
  }

  void _startSecondTimer() {
    _secondTimer?.cancel();
    _secondTimer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) {
        _timeNotifier.value = DateTime.now();
      }
    });
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final isForeground = state == AppLifecycleState.resumed;
    context.read<AuthProvider>().setAppForeground(isForeground);
    if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.inactive ||
        state == AppLifecycleState.hidden) {
      _secondTimer?.cancel();
      _secondTimer = null;
      _syncTimer?.cancel();
      _syncTimer = null;
    } else if (state == AppLifecycleState.resumed && mounted) {
      _timeNotifier.value = DateTime.now();
      _startSecondTimer();
      _scheduleSyncTimer(_lastSyncSeconds > 0 ? _lastSyncSeconds : 60);
      context.read<AttendanceProvider>().fetchTodayAttendance(silent: true);
    }
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final syncSec = context.watch<AuthProvider>().syncSeconds;
    if (syncSec != _lastSyncSeconds) {
      _scheduleSyncTimer(syncSec);
    }
    final hasOpenShift = context.watch<AttendanceProvider>().hasOpenShift;
    if (hasOpenShift) {
      LivePingService().start();
    } else {
      LivePingService().stop();
    }
  }

  void _scheduleSyncTimer(int syncSec) {
    _lastSyncSeconds = syncSec;
    _syncTimer?.cancel();
    _syncTimer = Timer.periodic(Duration(seconds: syncSec), (_) {
      if (mounted) {
        context.read<AttendanceProvider>().fetchTodayAttendance(silent: true);
      }
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _secondTimer?.cancel();
    _syncTimer?.cancel();
    LivePingService().stop();
    _timeNotifier.dispose();
    super.dispose();
  }

  String _formatTime(DateTime dt) {
    int hour = dt.hour % 12;
    if (hour == 0) hour = 12;
    final hStr = hour.toString().padLeft(2, '0');
    final mStr = dt.minute.toString().padLeft(2, '0');
    return '$hStr:$mStr';
  }

  String _formatAmPm(DateTime dt) {
    return dt.hour >= 12 ? 'PM' : 'AM';
  }

  String _formatDate(DateTime dt) {
    const weekdays = [
      'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'
    ];
    const months = [
      'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'
    ];
    final dayName = weekdays[dt.weekday - 1];
    final monthName = months[dt.month - 1];
    return '$dayName, $monthName ${dt.day}, ${dt.year}';
  }

  DateTime? _parseUtcToLocal(String? isoString) {
    if (isoString == null || isoString.isEmpty) return null;
    try {
      String clean = isoString.trim();
      if (!clean.endsWith('Z') && !clean.contains('+')) {
        clean = '${clean}Z';
      }
      return DateTime.parse(clean).toLocal();
    } catch (_) {
      return null;
    }
  }

  String _calculateElapsed(String? punchInIso, DateTime now) {
    if (punchInIso == null) return '00h 00m 00s';
    final inTime = _parseUtcToLocal(punchInIso);
    if (inTime == null) return '00h 00m 00s';
    final diff = now.difference(inTime);
    if (diff.isNegative) return '00h 00m 00s';
    final h = diff.inHours.toString().padLeft(2, '0');
    final m = (diff.inMinutes % 60).toString().padLeft(2, '0');
    final s = (diff.inSeconds % 60).toString().padLeft(2, '0');
    return '${h}h ${m}m ${s}s';
  }

  String _formatPunchTime(String? isoString) {
    if (isoString == null) return '--:--';
    final dt = _parseUtcToLocal(isoString);
    if (dt == null) return '--:--';
    int hour = dt.hour % 12;
    if (hour == 0) hour = 12;
    final hStr = hour.toString().padLeft(2, '0');
    final mStr = dt.minute.toString().padLeft(2, '0');
    final ampm = dt.hour >= 12 ? 'PM' : 'AM';
    return '$hStr:$mStr $ampm';
  }

  String _formatPunchDate(String? isoString) {
    if (isoString == null) return '';
    final dt = _parseUtcToLocal(isoString);
    if (dt == null) return '';
    const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
    return '${dt.day} ${months[dt.month - 1]} ${dt.year}';
  }

  String _formatCoords(dynamic lat, dynamic lng) {
    if (lat == null || lng == null) return 'No GPS data';
    final latD = double.tryParse(lat.toString());
    final lngD = double.tryParse(lng.toString());
    if (latD == null || lngD == null) return 'No GPS data';
    return '${latD.toStringAsFixed(5)}, ${lngD.toStringAsFixed(5)}';
  }

  Future<void> _handlePunchAction(BuildContext context, AttendanceProvider att) async {
    final messenger = ScaffoldMessenger.of(context);
    final auth = context.read<AuthProvider>();
    final isPunchOut = att.hasOpenShift;

    // Fallback: If off duty and default category is NULL (existing drivers), prompt once
    if (!isPunchOut) {
      final defaultCat = auth.defaultCategory;
      final tempCat = att.tempCategory;
      if ((defaultCat == null || defaultCat.trim().isEmpty) &&
          (tempCat == null || tempCat.trim().isEmpty)) {
        final picked = await CategoryPickerSheet.show(
          context,
          title: 'Select Default Ride Category',
        );
        if (picked == null || picked.trim().isEmpty) {
          return;
        }
        await auth.updateDefaultCategory(picked);
      }
    }

    final success = isPunchOut ? await att.punchOut() : await att.punchIn();

    if (!mounted) return;

    if (success) {
      messenger.showSnackBar(
        SnackBar(
          content: Text(
            isPunchOut ? 'Shift Punched Out Successfully!' : 'Shift Punched In Successfully!',
          ),
          backgroundColor: AppColors.emeraldGreen,
          behavior: SnackBarBehavior.floating,
        ),
      );
    } else if (att.errorMessage != null) {
      final err = att.errorMessage!;
      final isGpsOff = err.contains('GPS is turned off') || err.contains('phone settings');
      final isPermDenied = err.contains('permanently denied') || err.contains('Settings');

      messenger.showSnackBar(
        SnackBar(
          content: Text(err),
          backgroundColor: AppColors.errorRed,
          behavior: SnackBarBehavior.floating,
          duration: const Duration(seconds: 5),
          action: isGpsOff
              ? SnackBarAction(
                  label: 'Turn On',
                  textColor: Colors.white,
                  onPressed: () => LocationService.openLocationSettings(),
                )
              : isPermDenied
                  ? SnackBarAction(
                      label: 'Settings',
                      textColor: Colors.white,
                      onPressed: () => LocationService.openAppSettings(),
                    )
                  : null,
        ),
      );
    }
  }

  Future<void> _showCancelPunchDialog(BuildContext context, AttendanceProvider att) async {
    final messenger = ScaffoldMessenger.of(context);
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) {
        return AlertDialog(
          backgroundColor: AppColors.surface,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
          title: const Text(
            'Cancel Punch-In?',
            style: TextStyle(fontWeight: FontWeight.w700, color: AppColors.textPrimary),
          ),
          content: const Text(
            'Did you punch in by mistake? Cancelling will void this shift and let you punch in later without affecting your attendance record.',
            style: TextStyle(fontSize: 13, color: AppColors.textSecondary, height: 1.4),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Keep Shift', style: TextStyle(color: AppColors.textSecondary)),
            ),
            ElevatedButton(
              onPressed: () => Navigator.pop(ctx, true),
              style: ElevatedButton.styleFrom(
                backgroundColor: AppColors.crimson,
                elevation: 0,
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
              ),
              child: const Text('Yes, Cancel Punch', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w700)),
            ),
          ],
        );
      },
    );

    if (confirmed == true && mounted) {
      final success = await att.cancelPunch(reason: 'Punched in by mistake');
      if (success && mounted) {
        messenger.showSnackBar(
          const SnackBar(
            content: Text('Punch cancelled. Shift voided successfully.'),
            backgroundColor: AppColors.emeraldGreen,
            behavior: SnackBarBehavior.floating,
          ),
        );
      } else if (att.errorMessage != null && mounted) {
        messenger.showSnackBar(
          SnackBar(
            content: Text(att.errorMessage!),
            backgroundColor: AppColors.errorRed,
            behavior: SnackBarBehavior.floating,
          ),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    // Use context.select so ONLY changes to these specific fields trigger a rebuild.
    // Prevents full 700-line repaints when unrelated state (isLoading, errorMessage) changes.
    final driverName = context.select<AuthProvider, String>(
      (auth) => auth.driverName.isNotEmpty ? auth.driverName : 'Driver',
    );

    final hasLoadedOnce = context.select<AttendanceProvider, bool>(
      (att) => att.hasLoadedOnce,
    );
    final hasOpenShift = context.select<AttendanceProvider, bool>(
      (att) => att.hasOpenShift,
    );
    final canPunchIn = context.select<AttendanceProvider, bool>(
      (att) => att.canPunchIn,
    );
    final isPunching = context.select<AttendanceProvider, bool>(
      (att) => att.isPunching,
    );
    final punchPhase = context.select<AttendanceProvider, String?>(
      (att) => att.punchPhase,
    );
    final currentShift = context.select<AttendanceProvider, Map<String, dynamic>?>(
      (att) => att.currentOpenShift,
    );
    final shifts = context.select<AttendanceProvider, List<dynamic>>(
      (att) => att.todayShifts,
    );
    final attError = context.select<AttendanceProvider, String?>(
      (att) => att.errorMessage,
    );

    // Still need read-access for punch action callback (no rebuild needed)
    final att = context.read<AttendanceProvider>();

    // Get the most recent shift (or active shift)
    Map<String, dynamic>? latestShift;
    if (hasOpenShift && currentShift != null) {
      latestShift = currentShift;
    } else if (shifts.isNotEmpty) {
      latestShift = shifts.last as Map<String, dynamic>?;
    }

    final punchInTimeStr = latestShift != null
        ? (latestShift['punch_in_at'] ?? latestShift['punch_in_time']) as String?
        : null;
    final punchOutTimeStr = latestShift != null
        ? (latestShift['punch_out_at'] ?? latestShift['punch_out_time']) as String?
        : null;
    final inLat = latestShift?['in_lat'];
    final inLng = latestShift?['in_lng'];
    final outLat = latestShift?['out_lat'];
    final outLng = latestShift?['out_lng'];
    final shiftCategory = latestShift?['category'] as String?;

    final defaultCategory = context.select<AuthProvider, String?>(
      (auth) => auth.defaultCategory,
    );
    final tempCategory = context.select<AttendanceProvider, String?>(
      (att) => att.tempCategory,
    );
    final activeShiftCategory = currentShift?['category'] as String?;
    final displayedCategory = hasOpenShift
        ? (activeShiftCategory ?? defaultCategory ?? '—')
        : (tempCategory ?? defaultCategory ?? 'Select Category');


    if (!hasLoadedOnce) {
      return const Scaffold(
        backgroundColor: AppColors.canvas,
        body: SafeArea(
          child: Center(
            child: CircularProgressIndicator(
              strokeWidth: 2.5,
              color: AppColors.crimson,
            ),
          ),
        ),
      );
    }

    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.primaryNavy,
          onRefresh: () async {
            await Future.wait([
              att.fetchTodayAttendance(),
              context.read<AuthProvider>().refreshProfile(),
            ]);
          },
          child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Error banner — shown when server call fails
                if (attError != null)
                  GestureDetector(
                    onTap: () => att.fetchTodayAttendance(),
                    child: Container(
                      width: double.infinity,
                      margin: const EdgeInsets.only(bottom: 12),
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                      decoration: BoxDecoration(
                        color: AppColors.errorRed.withValues(alpha: 0.08),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: AppColors.errorRed.withValues(alpha: 0.3)),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.wifi_off_rounded, size: 16, color: AppColors.errorRed),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              attError,
                              style: const TextStyle(fontSize: 12, color: AppColors.errorRed, fontWeight: FontWeight.w500),
                            ),
                          ),
                          const Text('Retry', style: TextStyle(fontSize: 12, color: AppColors.errorRed, fontWeight: FontWeight.w700)),
                        ],
                      ),
                    ),
                  ),

                // Top Brand Bar
                Row(
                  children: [
                    Image.asset(
                      'assets/images/autoriders_logo.png',
                      height: 32,
                      fit: BoxFit.contain,
                      errorBuilder: (context, error, stackTrace) => const Icon(
                        Icons.directions_car_rounded,
                        color: AppColors.crimson,
                        size: 24,
                      ),
                    ),
                    const SizedBox(width: 8),
                    const Expanded(
                      child: Text(
                        'AUTORIDERS INTERNATIONAL LTD.',
                        style: TextStyle(
                          fontSize: 13,
                          fontWeight: FontWeight.w800,
                          color: AppColors.primaryNavy,
                          letterSpacing: 0.3,
                        ),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    _buildNotificationBell(context, att),
                  ],
                ),
                const SizedBox(height: 16),

                // Driver Identity Line
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                  decoration: BoxDecoration(
                    color: AppColors.surface,
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: AppColors.border),
                  ),
                  child: Row(
                    children: [
                      Container(
                        width: 8,
                        height: 8,
                        decoration: BoxDecoration(
                          color: hasOpenShift ? AppColors.emeraldGreen : AppColors.amber,
                          shape: BoxShape.circle,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          driverName,
                          style: const TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w700,
                            color: AppColors.textPrimary,
                          ),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                        decoration: BoxDecoration(
                          color: hasOpenShift
                              ? AppColors.emeraldGreen.withValues(alpha: 0.1)
                              : AppColors.mutedGray,
                          borderRadius: BorderRadius.circular(4),
                        ),
                        child: Text(
                          hasOpenShift ? 'ON DUTY' : 'OFF DUTY',
                          style: TextStyle(
                            fontSize: 10,
                            fontWeight: FontWeight.w800,
                            color: hasOpenShift ? AppColors.emeraldGreen : AppColors.textSecondary,
                            letterSpacing: 0.5,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),

                // Shift Auto-Closed Notice Banner
                _buildAutoCloseNotice(att),

                // Duty Ending Soon Warning Banner (10 minutes before reporting_to)
                ValueListenableBuilder<DateTime>(
                  valueListenable: _timeNotifier,
                  builder: (context, now, _) => _buildDutyEndReminder(att, now),
                ),

                // Live Digital Clock & Shift Status Centerpiece
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.symmetric(vertical: 24, horizontal: 20),
                  decoration: BoxDecoration(
                    color: AppColors.surface,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: AppColors.border),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withValues(alpha: 0.03),
                        blurRadius: 10,
                        offset: const Offset(0, 4),
                      ),
                    ],
                  ),
                  child: Column(
                    children: [
                      // Active Shift Status Pill
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                        decoration: BoxDecoration(
                          color: hasOpenShift
                              ? AppColors.emeraldGreen.withValues(alpha: 0.08)
                              : AppColors.mutedGray,
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(
                            color: hasOpenShift
                                ? AppColors.emeraldGreen.withValues(alpha: 0.3)
                                : AppColors.border,
                          ),
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Container(
                              width: 7,
                              height: 7,
                              decoration: BoxDecoration(
                                color: hasOpenShift ? AppColors.emeraldGreen : AppColors.textMuted,
                                shape: BoxShape.circle,
                              ),
                            ),
                            const SizedBox(width: 6),
                            Text(
                              hasOpenShift
                                  ? 'Shift Active • In at ${_formatPunchTime(punchInTimeStr)}'
                                  : (att.canPunchIn ? 'Ready for Next Duty Shift' : 'All Shifts Completed Today'),
                              style: TextStyle(
                                fontSize: 11,
                                fontWeight: FontWeight.w600,
                                color: hasOpenShift ? AppColors.emeraldGreen : AppColors.textSecondary,
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 14),

                      // Big Digital Clock & Duration (Isolated builder to avoid full-screen rebuilds)
                      ValueListenableBuilder<DateTime>(
                        valueListenable: _timeNotifier,
                        builder: (context, currentTime, _) {
                          return Column(
                            children: [
                              Row(
                                mainAxisAlignment: MainAxisAlignment.center,
                                crossAxisAlignment: CrossAxisAlignment.baseline,
                                textBaseline: TextBaseline.alphabetic,
                                children: [
                                  Text(
                                    _formatTime(currentTime),
                                    style: const TextStyle(
                                      fontSize: 52,
                                      fontWeight: FontWeight.w800,
                                      color: AppColors.primaryNavy,
                                      letterSpacing: -1.5,
                                      fontFeatures: [FontFeature.tabularFigures()],
                                    ),
                                  ),
                                  const SizedBox(width: 8),
                                  Text(
                                    _formatAmPm(currentTime),
                                    style: const TextStyle(
                                      fontSize: 20,
                                      fontWeight: FontWeight.w700,
                                      color: AppColors.textSecondary,
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 4),
                              Text(
                                _formatDate(currentTime),
                                style: const TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w500,
                                  color: AppColors.textSecondary,
                                ),
                              ),
                              const SizedBox(height: 20),

                              // Shift Elapsed Duration Box
                              Container(
                                width: double.infinity,
                                padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 16),
                                decoration: BoxDecoration(
                                  color: AppColors.mutedGray,
                                  borderRadius: BorderRadius.circular(8),
                                  border: Border.all(color: AppColors.border),
                                ),
                                child: Row(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  children: [
                                    const Icon(
                                      Icons.timer_outlined,
                                      size: 18,
                                      color: AppColors.textSecondary,
                                    ),
                                    const SizedBox(width: 8),
                                    const Text(
                                      'Active Duration: ',
                                      style: TextStyle(
                                        fontSize: 13,
                                        color: AppColors.textSecondary,
                                        fontWeight: FontWeight.w500,
                                      ),
                                    ),
                                    Text(
                                      hasOpenShift ? _calculateElapsed(punchInTimeStr, currentTime) : '--h --m --s',
                                      style: const TextStyle(
                                        fontSize: 14,
                                        fontWeight: FontWeight.w700,
                                        color: AppColors.primaryNavy,
                                        fontFeatures: [FontFeature.tabularFigures()],
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          );
                        },
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 24),

                // Primary Duty Punch Button
                if (hasOpenShift || canPunchIn)
                  Column(
                    children: [
                      // Compact Ride Category Selector Chip
                      Container(
                        margin: const EdgeInsets.only(bottom: 12),
                        child: Align(
                          alignment: Alignment.center,
                          child: InkWell(
                            onTap: hasOpenShift
                                ? null
                                : () async {
                                    final picked = await CategoryPickerSheet.show(
                                      context,
                                      selectedCategory: tempCategory ?? defaultCategory,
                                      title: 'Select Next Shift Category',
                                    );
                                    if (picked != null) {
                                      att.setTempCategory(picked);
                                    }
                                  },
                            borderRadius: BorderRadius.circular(20),
                            child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                              decoration: BoxDecoration(
                                color: hasOpenShift
                                    ? AppColors.mutedGray
                                    : AppColors.surface,
                                borderRadius: BorderRadius.circular(20),
                                border: Border.all(
                                  color: hasOpenShift
                                      ? AppColors.border
                                      : AppColors.crimson.withValues(alpha: 0.35),
                                ),
                                boxShadow: hasOpenShift
                                    ? null
                                    : [
                                        BoxShadow(
                                          color: Colors.black.withValues(alpha: 0.03),
                                          blurRadius: 4,
                                          offset: const Offset(0, 1),
                                        ),
                                      ],
                              ),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Icon(
                                    hasOpenShift ? Icons.lock_outline_rounded : Icons.local_taxi_outlined,
                                    size: 14,
                                    color: hasOpenShift ? AppColors.textMuted : AppColors.crimson,
                                  ),
                                  const SizedBox(width: 6),
                                  ConstrainedBox(
                                    constraints: const BoxConstraints(maxWidth: 220),
                                    child: Text(
                                      'Category: $displayedCategory',
                                      style: TextStyle(
                                        fontSize: 12,
                                        fontWeight: FontWeight.w600,
                                        color: hasOpenShift ? AppColors.textSecondary : AppColors.primaryNavy,
                                      ),
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                  ),
                                  if (!hasOpenShift) ...[
                                    const SizedBox(width: 4),
                                    const Icon(
                                      Icons.arrow_drop_down,
                                      size: 18,
                                      color: AppColors.textSecondary,
                                    ),
                                  ],
                                ],
                              ),
                            ),
                          ),
                        ),
                      ),
                      ValueListenableBuilder<DateTime>(
                        valueListenable: _timeNotifier,
                        builder: (context, currentTime, _) {
                          final punchInTime = _parseUtcToLocal(punchInTimeStr);
                          final elapsedSec = punchInTime != null
                              ? currentTime.difference(punchInTime).inSeconds
                              : 999;
                          final isInCancelWindow = hasOpenShift && elapsedSec < 180;
                          final cancelSecRemaining = isInCancelWindow ? (180 - elapsedSec) : 0;

                          if (hasOpenShift && isInCancelWindow) {
                            return Column(
                              children: [
                                SizedBox(
                                  width: double.infinity,
                                  height: 54,
                                  child: ElevatedButton(
                                    onPressed: null, // Locked during 3-min freeze
                                    style: ElevatedButton.styleFrom(
                                      backgroundColor: AppColors.mutedGray,
                                      disabledBackgroundColor: Colors.grey.shade300,
                                      elevation: 0,
                                      shape: RoundedRectangleBorder(
                                        borderRadius: BorderRadius.circular(10),
                                      ),
                                    ),
                                    child: Row(
                                      mainAxisAlignment: MainAxisAlignment.center,
                                      children: [
                                        const Icon(
                                          Icons.lock_clock,
                                          size: 20,
                                          color: AppColors.textSecondary,
                                        ),
                                        const SizedBox(width: 8),
                                        Text(
                                          'PUNCH OUT (LOCKED ${cancelSecRemaining ~/ 60}:${(cancelSecRemaining % 60).toString().padLeft(2, '0')})',
                                          style: const TextStyle(
                                            fontSize: 14,
                                            fontWeight: FontWeight.w700,
                                            color: AppColors.textSecondary,
                                            letterSpacing: 0.5,
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ),
                                const SizedBox(height: 10),
                                SizedBox(
                                  width: double.infinity,
                                  height: 48,
                                  child: OutlinedButton(
                                    onPressed: isPunching
                                        ? null
                                        : () => _showCancelPunchDialog(context, att),
                                    style: OutlinedButton.styleFrom(
                                      side: const BorderSide(color: AppColors.crimson, width: 1.5),
                                      shape: RoundedRectangleBorder(
                                        borderRadius: BorderRadius.circular(10),
                                      ),
                                      backgroundColor: AppColors.crimson.withValues(alpha: 0.06),
                                    ),
                                    child: Selector<AttendanceProvider, int>(
                                      selector: (_, a) => a.cancelSecondsRemaining,
                                      builder: (_, secs, _) {
                                        final mins = secs ~/ 60;
                                        final rem = (secs % 60).toString().padLeft(2, '0');
                                        final label = secs > 0
                                            ? 'Cancel Punch (${mins}m ${rem}s)'
                                            : 'Punched by Mistake? Cancel Punch';
                                        return Row(
                                          mainAxisAlignment: MainAxisAlignment.center,
                                          children: [
                                            const Icon(
                                              Icons.cancel_outlined,
                                              size: 20,
                                              color: AppColors.crimson,
                                            ),
                                            const SizedBox(width: 8),
                                            Text(
                                              label,
                                              style: const TextStyle(
                                                fontSize: 14,
                                                fontWeight: FontWeight.w700,
                                                color: AppColors.crimson,
                                              ),
                                            ),
                                          ],
                                        );
                                      },
                                    ),
                                  ),
                                ),
                              ],
                            );
                          }

                          return SizedBox(
                            width: double.infinity,
                            height: 54,
                            child: ElevatedButton(
                              onPressed: isPunching
                                  ? null
                                  : () => _handlePunchAction(context, att),
                              style: ElevatedButton.styleFrom(
                                backgroundColor:
                                    hasOpenShift ? AppColors.crimson : AppColors.emeraldGreen,
                                elevation: 0,
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(10),
                                ),
                              ),
                              child: isPunching
                                  ? Row(
                                      mainAxisAlignment: MainAxisAlignment.center,
                                      children: [
                                        const SizedBox(
                                          width: 18,
                                          height: 18,
                                          child: CircularProgressIndicator(
                                            strokeWidth: 2.2,
                                            color: Colors.white,
                                          ),
                                        ),
                                        const SizedBox(width: 10),
                                        Text(
                                          punchPhase ?? 'Saving punch...',
                                          style: const TextStyle(
                                            fontSize: 15,
                                            fontWeight: FontWeight.w700,
                                            color: Colors.white,
                                          ),
                                        ),
                                      ],
                                    )
                                  : Row(
                                      mainAxisAlignment: MainAxisAlignment.center,
                                      children: [
                                        Icon(
                                          hasOpenShift ? Icons.logout_rounded : Icons.login_rounded,
                                          size: 22,
                                        ),
                                        const SizedBox(width: 8),
                                        Text(
                                          hasOpenShift ? 'PUNCH OUT' : 'PUNCH IN',
                                          style: const TextStyle(
                                            fontSize: 16,
                                            fontWeight: FontWeight.w700,
                                            letterSpacing: 0.5,
                                          ),
                                        ),
                                      ],
                                    ),
                            ),
                          );
                        },
                      ),
                    ],
                  )
                else
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.symmetric(vertical: 16, horizontal: 20),
                    decoration: BoxDecoration(
                      color: AppColors.mutedGray,
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: AppColors.border),
                    ),
                    child: Column(
                      children: [
                        const Icon(
                          Icons.check_circle_outline,
                          color: AppColors.emeraldGreen,
                          size: 32,
                        ),
                        const SizedBox(height: 6),
                        const Text(
                          'Shift Completed for Today',
                          style: TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w700,
                            color: AppColors.textPrimary,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          "Today's duty shift has been completed.",
                          style: TextStyle(
                            fontSize: 12,
                            color: AppColors.textSecondary,
                          ),
                        ),
                      ],
                    ),
                  ),

                const SizedBox(height: 28),

                // Today's Activity Record Section
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      "Today's Activity Record",
                      style: TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w700,
                        color: AppColors.textPrimary,
                        letterSpacing: -0.2,
                      ),
                    ),
                    if (shiftCategory != null && shiftCategory.isNotEmpty)
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                        decoration: BoxDecoration(
                          color: AppColors.mutedGray,
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: AppColors.border),
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            const Icon(Icons.local_taxi_outlined, size: 12, color: AppColors.crimson),
                            const SizedBox(width: 4),
                            ConstrainedBox(
                              constraints: const BoxConstraints(maxWidth: 160),
                              child: Text(
                                shiftCategory,
                                style: const TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w600,
                                  color: AppColors.primaryNavy,
                                ),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                          ],
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 12),

                Row(
                  children: [
                    // Punch In Card
                    Expanded(
                      child: Container(
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: AppColors.surface,
                          borderRadius: BorderRadius.circular(10),
                          border: Border.all(color: AppColors.border),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Text(
                                  'PUNCH IN',
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.w700,
                                    color: AppColors.textMuted,
                                    letterSpacing: 0.5,
                                  ),
                                ),
                                Icon(
                                  Icons.login_rounded,
                                  size: 16,
                                  color: punchInTimeStr != null
                                      ? AppColors.emeraldGreen
                                      : AppColors.textMuted,
                                ),
                              ],
                            ),
                            const SizedBox(height: 10),
                            Text(
                              _formatPunchTime(punchInTimeStr),
                              style: const TextStyle(
                                fontSize: 18,
                                fontWeight: FontWeight.w800,
                                color: AppColors.primaryNavy,
                                letterSpacing: -0.5,
                              ),
                            ),
                            if (punchInTimeStr != null)
                              Text(
                                _formatPunchDate(punchInTimeStr),
                                style: const TextStyle(
                                  fontSize: 10,
                                  fontWeight: FontWeight.w500,
                                  color: AppColors.textSecondary,
                                ),
                              ),
                            const SizedBox(height: 8),
                            Row(
                              children: [
                                const Icon(Icons.location_on_outlined, size: 12, color: AppColors.textMuted),
                                const SizedBox(width: 3),
                                Expanded(
                                  child: Text(
                                    _formatCoords(inLat, inLng),
                                    style: const TextStyle(
                                      fontSize: 10,
                                      fontWeight: FontWeight.w500,
                                      color: AppColors.textMuted,
                                    ),
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 4),
                            Row(
                              children: [
                                Icon(
                                  punchInTimeStr != null
                                      ? Icons.check_circle_rounded
                                      : Icons.radio_button_unchecked,
                                  size: 13,
                                  color: punchInTimeStr != null
                                      ? AppColors.emeraldGreen
                                      : AppColors.textMuted,
                                ),
                                const SizedBox(width: 4),
                                Text(
                                  punchInTimeStr != null ? 'Verified GPS' : 'Pending',
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.w600,
                                    color: punchInTimeStr != null
                                        ? AppColors.emeraldGreen
                                        : AppColors.textMuted,
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(width: 12),

                    // Punch Out Card
                    Expanded(
                      child: Container(
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: AppColors.surface,
                          borderRadius: BorderRadius.circular(10),
                          border: Border.all(color: AppColors.border),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Text(
                                  'PUNCH OUT',
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.w700,
                                    color: AppColors.textMuted,
                                    letterSpacing: 0.5,
                                  ),
                                ),
                                Icon(
                                  Icons.logout_rounded,
                                  size: 16,
                                  color: punchOutTimeStr != null
                                      ? AppColors.crimson
                                      : AppColors.textMuted,
                                ),
                              ],
                            ),
                            const SizedBox(height: 10),
                            Text(
                              _formatPunchTime(punchOutTimeStr),
                              style: TextStyle(
                                fontSize: 18,
                                fontWeight: FontWeight.w800,
                                color: punchOutTimeStr != null
                                    ? AppColors.primaryNavy
                                    : AppColors.textMuted,
                                letterSpacing: -0.5,
                              ),
                            ),
                            if (punchOutTimeStr != null)
                              Text(
                                _formatPunchDate(punchOutTimeStr),
                                style: const TextStyle(
                                  fontSize: 10,
                                  fontWeight: FontWeight.w500,
                                  color: AppColors.textSecondary,
                                ),
                              ),
                            const SizedBox(height: 8),
                            Row(
                              children: [
                                const Icon(Icons.location_on_outlined, size: 12, color: AppColors.textMuted),
                                const SizedBox(width: 3),
                                Expanded(
                                  child: Text(
                                    _formatCoords(outLat, outLng),
                                    style: const TextStyle(
                                      fontSize: 10,
                                      fontWeight: FontWeight.w500,
                                      color: AppColors.textMuted,
                                    ),
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 4),
                            Row(
                              children: [
                                Icon(
                                  punchOutTimeStr != null
                                      ? Icons.check_circle_rounded
                                      : Icons.hourglass_empty_rounded,
                                  size: 13,
                                  color: punchOutTimeStr != null
                                      ? AppColors.emeraldGreen
                                      : AppColors.textMuted,
                                ),
                                const SizedBox(width: 4),
                                Text(
                                  punchOutTimeStr != null
                                      ? 'Completed'
                                      : (hasOpenShift ? 'In Progress' : 'Awaiting Shift'),
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.w600,
                                    color: punchOutTimeStr != null
                                        ? AppColors.emeraldGreen
                                        : AppColors.textMuted,
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 24),
              ],
            ),
          ),
        ),
      ),
    );
  }

  int? _getMinutesToDutyEnd(String? reportingTo, DateTime now) {
    if (reportingTo == null || reportingTo.trim().isEmpty) return null;
    try {
      final parts = reportingTo.trim().split(':');
      if (parts.length < 2) return null;
      final hour = int.parse(parts[0]);
      final minute = int.parse(parts[1]);
      DateTime endTime = DateTime(now.year, now.month, now.day, hour, minute);

      final diffMins = endTime.difference(now).inMinutes;
      if (diffMins < -720) {
        endTime = endTime.add(const Duration(days: 1));
      } else if (diffMins > 720) {
        endTime = endTime.subtract(const Duration(days: 1));
      }
      return endTime.difference(now).inMinutes;
    } catch (_) {
      return null;
    }
  }

  Widget _buildAutoCloseNotice(AttendanceProvider att) {
    final notice = att.autoClosedNotice;
    if (notice == null) return const SizedBox.shrink();

    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.amber.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppColors.amber.withValues(alpha: 0.5)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(Icons.info_outline_rounded, color: AppColors.amber, size: 20),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Shift Auto-Submitted',
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w700,
                    color: AppColors.primaryNavy,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  notice,
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w500,
                    color: AppColors.textPrimary,
                    height: 1.3,
                  ),
                ),
              ],
            ),
          ),
          InkWell(
            onTap: () => att.dismissAutoCloseNotice(),
            child: const Padding(
              padding: EdgeInsets.all(4.0),
              child: Icon(Icons.close_rounded, size: 16, color: AppColors.textSecondary),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildDutyEndReminder(AttendanceProvider att, DateTime now) {
    if (!att.hasOpenShift || att.reportingTo == null) return const SizedBox.shrink();

    final diffMins = _getMinutesToDutyEnd(att.reportingTo, now);
    if (diffMins == null) return const SizedBox.shrink();

    // Trigger when 10 minutes or less before duty end, up to 120 minutes overdue
    if (diffMins > 10 || diffMins < -120) return const SizedBox.shrink();

    final isOverdue = diffMins < 0;
    final color = isOverdue ? AppColors.crimson : const Color(0xFFD97706);

    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: color.withValues(alpha: 0.4)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            isOverdue ? Icons.timer_off_outlined : Icons.alarm_rounded,
            color: color,
            size: 20,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  isOverdue ? 'Duty Time Exceeded' : 'Duty Ending Soon',
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w700,
                    color: color,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  isOverdue
                      ? 'Your assigned duty ended ${-diffMins} min(s) ago (${att.reportingTo}). Please punch out when your ride concludes.'
                      : 'Assigned duty ends in $diffMins min(s) (${att.reportingTo}). Please complete required logs and prepare to punch out.',
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w500,
                    color: AppColors.textPrimary,
                    height: 1.3,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildNotificationBell(BuildContext context, AttendanceProvider att) {
    final now = DateTime.now();
    int activeCount = 0;
    if (att.autoClosedNotice != null) activeCount++;
    if (att.hasOpenShift && att.reportingTo != null) {
      final diff = _getMinutesToDutyEnd(att.reportingTo, now);
      if (diff != null && diff <= 10 && diff >= -120) activeCount++;
    }
    if (att.explicitClosedNotice != null && !att.hasOpenShift) activeCount++;

    return Stack(
      clipBehavior: Clip.none,
      children: [
        IconButton(
          icon: const Icon(Icons.notifications_none_rounded, color: AppColors.primaryNavy),
          splashRadius: 20,
          tooltip: 'Shift Notifications',
          onPressed: () => _showNotificationSheet(context, att),
        ),
        if (activeCount > 0)
          Positioned(
            right: 8,
            top: 8,
            child: Container(
              padding: const EdgeInsets.all(4),
              decoration: const BoxDecoration(
                color: AppColors.crimson,
                shape: BoxShape.circle,
              ),
              constraints: const BoxConstraints(minWidth: 16, minHeight: 16),
              child: Center(
                child: Text(
                  '$activeCount',
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 10,
                    fontWeight: FontWeight.bold,
                    height: 1,
                  ),
                ),
              ),
            ),
          ),
      ],
    );
  }

  void _showNotificationSheet(BuildContext context, AttendanceProvider att) {
    final now = DateTime.now();
    final diffMins = att.hasOpenShift && att.reportingTo != null
        ? _getMinutesToDutyEnd(att.reportingTo, now)
        : null;
    final isEndingSoon = diffMins != null && diffMins <= 10 && diffMins >= -120;

    showModalBottomSheet(
      context: context,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      backgroundColor: AppColors.surface,
      builder: (ctx) {
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Center(
                  child: Container(
                    width: 40,
                    height: 4,
                    decoration: BoxDecoration(
                      color: AppColors.border,
                      borderRadius: BorderRadius.circular(2),
                    ),
                  ),
                ),
                const SizedBox(height: 16),
                const Row(
                  children: [
                    Icon(Icons.notifications_active_rounded, color: AppColors.primaryNavy, size: 22),
                    SizedBox(width: 8),
                    Text(
                      'Shift & Duty Alerts',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w800,
                        color: AppColors.primaryNavy,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                if (att.autoClosedNotice != null) ...[
                  _buildNotificationItem(
                    icon: Icons.access_time_filled_rounded,
                    color: AppColors.amber,
                    title: 'Auto Shift Submission',
                    message: att.autoClosedNotice!,
                  ),
                  const SizedBox(height: 10),
                ],
                if (isEndingSoon) ...[
                  _buildNotificationItem(
                    icon: diffMins < 0 ? Icons.timer_off_outlined : Icons.alarm_on_rounded,
                    color: diffMins < 0 ? AppColors.crimson : const Color(0xFFD97706),
                    title: diffMins < 0 ? 'Assigned Duty Overdue' : 'Approaching Shift End',
                    message: diffMins < 0
                        ? 'Your assigned duty concluded ${-diffMins} min(s) ago (${att.reportingTo}). Please punch out when vehicle handover is complete.'
                        : 'Your assigned duty ends in $diffMins min(s) (${att.reportingTo}). Please ensure vehicle status is updated and prepare to punch out.',
                  ),
                  const SizedBox(height: 10),
                ],
                if (att.explicitClosedNotice != null && !att.hasOpenShift) ...[
                  _buildNotificationItem(
                    icon: Icons.check_circle_rounded,
                    color: AppColors.emeraldGreen,
                    title: 'Shift Closed',
                    message: att.explicitClosedNotice!,
                  ),
                  const SizedBox(height: 10),
                ],
                if (att.autoClosedNotice == null && !isEndingSoon && (att.explicitClosedNotice == null || att.hasOpenShift))
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 24),
                    child: Center(
                      child: Column(
                        children: const [
                          Icon(Icons.done_all_rounded, color: AppColors.emeraldGreen, size: 36),
                          SizedBox(height: 8),
                          Text(
                            'No new shift alerts',
                            style: TextStyle(
                              fontSize: 13,
                              fontWeight: FontWeight.w600,
                              color: AppColors.textSecondary,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                const SizedBox(height: 8),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildNotificationItem({
    required IconData icon,
    required Color color,
    required String title,
    required String message,
  }) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: color.withValues(alpha: 0.3)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: color, size: 20),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w700,
                    color: color,
                  ),
                ),
                const SizedBox(height: 3),
                Text(
                  message,
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w500,
                    color: AppColors.textPrimary,
                    height: 1.3,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
