import 'package:flutter/foundation.dart';
import 'package:dio/dio.dart';
import '../services/api_service.dart';
import '../services/location_service.dart';

class AttendanceProvider with ChangeNotifier {
  final ApiService _api = ApiService();

  bool _isLoading = false;
  bool _isPunching = false;
  String? _errorMessage;

  Map<String, dynamic>? _todayData;
  List<dynamic> _todayShifts = [];
  Map<String, dynamic>? _currentOpenShift;
  bool _hasOpenShift = false;
  bool _canPunchIn = false;
  bool _canCancel = false;
  int _cancelSecondsRemaining = 0;

  List<dynamic> _history = [];
  String? _tempCategory;
  String? _reportingFrom;
  String? _reportingTo;
  double? _dutyHours;
  String? _autoClosedNotice;
  String? _explicitClosedNotice;
  bool _dismissedAutoCloseNotice = false;

  bool get isLoading => _isLoading;
  bool get isPunching => _isPunching;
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

  // Fetch today's shift status
  Future<void> fetchTodayAttendance() async {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();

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
      }
    } on DioException catch (e) {
      _errorMessage = ApiService.friendlyError(e);
      // Do NOT fake canPunchIn — show the real error state
      _canPunchIn = false;
      _canCancel = false;
      _cancelSecondsRemaining = 0;
    } catch (_) {
      _errorMessage = 'Failed to load shift status.';
      _canCancel = false;
      _cancelSecondsRemaining = 0;
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  // Punch In with GPS & Ride Category
  Future<bool> punchIn({String? category}) async {
    _isPunching = true;
    _errorMessage = null;
    notifyListeners();

    try {
      // 1. Capture precise GPS with permission check
      final LocationResult loc = await LocationService.getCurrentLocation();

      final categoryToSend = category ?? _tempCategory;
      final payload = {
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
        await fetchTodayAttendance();
        _isPunching = false;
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
    }

    _isPunching = false;
    notifyListeners();
    return false;
  }

  // Punch Out with GPS
  Future<bool> punchOut() async {
    _isPunching = true;
    _errorMessage = null;
    notifyListeners();

    try {
      final LocationResult loc = await LocationService.getCurrentLocation();

      final res = await _api.dio.post(
        '/v1/attendance/punch-out',
        data: {
          'latitude': loc.latitude,
          'longitude': loc.longitude,
          'accuracy_m': loc.accuracy,
          'is_mocked': loc.isMocked,
        },
      );

      if (res.statusCode == 200) {
        // Reset temporary category to default on punch-out completion
        _tempCategory = null;
        await fetchTodayAttendance();
        _isPunching = false;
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
    }

    _isPunching = false;
    notifyListeners();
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
    }

    _isPunching = false;
    notifyListeners();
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
