import 'dart:async';
import 'dart:math';
import 'package:flutter/foundation.dart';
import 'package:dio/dio.dart';
import '../services/api_service.dart';
import '../services/location_service.dart';

class AttendanceProvider with ChangeNotifier {
  final ApiService _api = ApiService();

  bool _isLoading = false;
  bool _isPunching = false;
  String? _punchPhase;
  String? _errorMessage;

  Map<String, dynamic>? _todayData;
  List<dynamic> _todayShifts = [];
  Map<String, dynamic>? _currentOpenShift;
  bool _hasOpenShift = false;
  bool _canPunchIn = false;
  bool _canCancel = false;
  int _cancelSecondsRemaining = 0;
  Timer? _cancelTimer;

  List<dynamic> _history = [];
  String? _tempCategory;
  String? _reportingFrom;
  String? _reportingTo;
  double? _dutyHours;
  String? _autoClosedNotice;
  String? _explicitClosedNotice;
  bool _dismissedAutoCloseNotice = false;

  bool get isLoading => _isLoading;
  bool get hasLoadedOnce => _todayData != null;
  bool get isPunching => _isPunching;
  String? get punchPhase => _punchPhase;
  String? get errorMessage => _errorMessage;

  Map<String, dynamic>? get todayData => _todayData;
  List<dynamic> get todayShifts => _todayShifts;
  Map<String, dynamic>? get currentOpenShift => _currentOpenShift;
  bool get hasOpenShift => _hasOpenShift;
  bool get canPunchIn => _canPunchIn;
  bool get canCancel => _canCancel;
  int get cancelSecondsRemaining => _cancelSecondsRemaining;
  List<dynamic> get history => _history;
  String? get tempCategory => _tempCategory;
  String? get reportingFrom => _reportingFrom;
  String? get reportingTo => _reportingTo;
  double? get dutyHours => _dutyHours;
  String? get autoClosedNotice => _dismissedAutoCloseNotice ? null : _autoClosedNotice;
  String? get explicitClosedNotice => _explicitClosedNotice;

  void dismissAutoCloseNotice() {
    _dismissedAutoCloseNotice = true;
    notifyListeners();
  }

  void setTempCategory(String? cat) {
    _tempCategory = cat;
    notifyListeners();
  }

  void clearTempCategory() {
    _tempCategory = null;
    notifyListeners();
  }

  void _syncCancelTimer() {
    _cancelTimer?.cancel();
    _cancelTimer = null;
    if (_canCancel && _cancelSecondsRemaining > 0) {
      _cancelTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
        if (_cancelSecondsRemaining <= 1) {
          _cancelSecondsRemaining = 0;
          _canCancel = false;
          timer.cancel();
          _cancelTimer = null;
        } else {
          _cancelSecondsRemaining--;
        }
        notifyListeners();
      });
    }
  }

  @override
  void dispose() {
    _cancelTimer?.cancel();
    super.dispose();
  }

  static final Random _rng = Random.secure();

  String _newUuidV4() {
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

  // Fetch today's shift status
  Future<void> fetchTodayAttendance({bool silent = false}) async {
    if (!silent) {
      _isLoading = true;
      _errorMessage = null;
      notifyListeners();
    }

    try {
      final res = await _api.dio.get('/v1/attendance/today');
      if (res.statusCode == 200) {
        _todayData = res.data;
        _todayShifts = res.data['shifts'] ?? [];
        _hasOpenShift = res.data['has_open_shift'] ?? false;
        _currentOpenShift = res.data['current_open_shift'];
        _canPunchIn = res.data['can_punch_in'] ?? false;
        _canCancel = res.data['can_cancel'] ?? false;
        _cancelSecondsRemaining = res.data['cancel_seconds_remaining'] ?? 0;
        _syncCancelTimer();
        _reportingFrom = res.data['reporting_from']?.toString();
        _reportingTo = res.data['reporting_to']?.toString();
        if (res.data['duty_hours'] != null) {
          _dutyHours = double.tryParse(res.data['duty_hours'].toString());
        }
        final incomingAutoNotice = res.data['auto_closed_notice']?.toString();
        if (incomingAutoNotice != _autoClosedNotice) {
          _autoClosedNotice = incomingAutoNotice;
          _dismissedAutoCloseNotice = false;
        }
        _explicitClosedNotice = res.data['explicit_closed_notice']?.toString();
        if (silent) {
          notifyListeners();
        }
      }
    } on DioException catch (e) {
      if (!silent) {
        _errorMessage = ApiService.friendlyError(e);
        // Do NOT fake canPunchIn — show the real error state
        _canPunchIn = false;
        _canCancel = false;
        _cancelSecondsRemaining = 0;
      }
    } catch (_) {
      if (!silent) {
        _errorMessage = 'Failed to load shift status.';
        _canCancel = false;
        _cancelSecondsRemaining = 0;
      }
    } finally {
      if (!silent) {
        _isLoading = false;
        notifyListeners();
      }
    }
  }

  // Punch In with GPS & Ride Category
  Future<bool> punchIn({String? category}) async {
    _isPunching = true;
    _punchPhase = 'Acquiring GPS...';
    _errorMessage = null;
    notifyListeners();

    try {
      // 1. Capture precise GPS with permission check
      final LocationResult loc = await LocationService.getCurrentLocation();

      _punchPhase = 'Saving punch...';
      notifyListeners();

      final categoryToSend = category ?? _tempCategory;
      final payload = <String, dynamic>{
        'client_request_id': _newUuidV4(),
        'latitude': loc.latitude,
        'longitude': loc.longitude,
        'accuracy_m': loc.accuracy,
        'is_mocked': loc.isMocked,
      };
      if (categoryToSend != null && categoryToSend.isNotEmpty) {
        payload['category'] = categoryToSend;
      }

      // 2. Send punch-in to backend server
      final res = await _api.dio.post(
        '/v1/attendance/punch-in',
        data: payload,
      );

      if (res.statusCode == 200) {
        final shift = res.data?['shift'];
        if (shift is Map<String, dynamic>) {
          _currentOpenShift = shift;
          _hasOpenShift = true;
          _canPunchIn = false;
          _canCancel = true;
          _cancelSecondsRemaining = 190;
          _syncCancelTimer();
          _todayShifts = [shift];
          unawaited(fetchTodayAttendance(silent: true));
        } else {
          await fetchTodayAttendance();
        }
        _isPunching = false;
        _punchPhase = null;
        notifyListeners();
        return true;
      }
    } on DioException catch (e) {
      _errorMessage = ApiService.friendlyError(e);
      debugPrint('[Attendance] DioException on punch-in: $e');
      // If server reports conflict (e.g. shift already open), auto-resync state immediately
      if (e.response?.statusCode == 409 || _errorMessage?.toLowerCase().contains('already open') == true) {
        await fetchTodayAttendance();
      }
    } catch (e) {
      final msg = e.toString().replaceFirst(RegExp(r'^Exception:\s*'), '');
      _errorMessage = msg.isNotEmpty ? msg : 'Could not get location or connect to server.';
      debugPrint('[Attendance] Exception on punch-in: $e');
    } finally {
      _isPunching = false;
      _punchPhase = null;
      notifyListeners();
    }

    return false;
  }

  // Punch Out with GPS
  Future<bool> punchOut() async {
    _isPunching = true;
    _punchPhase = 'Acquiring GPS...';
    _errorMessage = null;
    notifyListeners();

    try {
      final LocationResult loc = await LocationService.getCurrentLocation();

      _punchPhase = 'Saving punch...';
      notifyListeners();

      final res = await _api.dio.post(
        '/v1/attendance/punch-out',
        data: {
          'client_request_id': _newUuidV4(),
          'latitude': loc.latitude,
          'longitude': loc.longitude,
          'accuracy_m': loc.accuracy,
          'is_mocked': loc.isMocked,
        },
      );

      if (res.statusCode == 200) {
        // Reset temporary category to default on punch-out completion
        _tempCategory = null;
        final shift = res.data?['shift'];
        if (shift is Map<String, dynamic>) {
          _currentOpenShift = null;
          _hasOpenShift = false;
          _canPunchIn = false;
          _canCancel = false;
          _cancelSecondsRemaining = 0;
          _syncCancelTimer();
          _todayShifts = [shift];
          unawaited(fetchTodayAttendance(silent: true));
        } else {
          await fetchTodayAttendance();
        }
        _isPunching = false;
        _punchPhase = null;
        notifyListeners();
        return true;
      }
    } on DioException catch (e) {
      _errorMessage = ApiService.friendlyError(e);
      debugPrint('[Attendance] DioException on punch-out: $e');
      // If server reports conflict or not found, auto-resync state immediately
      if (e.response?.statusCode == 409 || e.response?.statusCode == 404) {
        await fetchTodayAttendance();
      }
    } catch (e) {
      final msg = e.toString().replaceFirst(RegExp(r'^Exception:\s*'), '');
      _errorMessage = msg.isNotEmpty ? msg : 'Could not get location or connect to server.';
      debugPrint('[Attendance] Exception on punch-out: $e');
    } finally {
      _isPunching = false;
      _punchPhase = null;
      notifyListeners();
    }

    return false;
  }

  // Cancel Punch (Accidental punch within 3 minutes)
  Future<bool> cancelPunch({String? reason}) async {
    _isPunching = true;
    _errorMessage = null;
    notifyListeners();

    try {
      final res = await _api.dio.post(
        '/v1/attendance/cancel-punch',
        data: {
          'reason': reason ?? 'Punched in by mistake',
        },
      );

      if (res.statusCode == 200) {
        _tempCategory = null;
        await fetchTodayAttendance();
        _isPunching = false;
        notifyListeners();
        return true;
      }
    } on DioException catch (e) {
      _errorMessage = ApiService.friendlyError(e);
      debugPrint('[Attendance] DioException on cancel-punch: $e');
    } catch (e) {
      final msg = e.toString().replaceFirst(RegExp(r'^Exception:\s*'), '');
      _errorMessage = msg.isNotEmpty ? msg : 'Could not connect to server.';
      debugPrint('[Attendance] Exception on cancel-punch: $e');
    } finally {
      _isPunching = false;
      _punchPhase = null;
      notifyListeners();
    }

    return false;
  }

  // Fetch shift history (called lazily when Records tab is opened or filtered)
  Future<void> fetchHistory({String? fromDate, String? toDate, int limit = 150}) async {
    _isLoading = true;
    notifyListeners();

    try {
      final queryParams = <String, dynamic>{'limit': limit};
      if (fromDate != null && fromDate.isNotEmpty) {
        queryParams['from_date'] = fromDate;
      }
      if (toDate != null && toDate.isNotEmpty) {
        queryParams['to_date'] = toDate;
      }

      final res = await _api.dio.get('/v1/attendance/history', queryParameters: queryParams);
      if (res.statusCode == 200) {
        _history = res.data;
      }
    } on DioException catch (e) {
      _errorMessage = ApiService.friendlyError(e);
    } catch (_) {
      // Silently fail — records just stay empty
    }

    _isLoading = false;
    notifyListeners();
  }
}
