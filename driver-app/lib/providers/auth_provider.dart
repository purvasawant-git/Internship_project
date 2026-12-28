import 'dart:async';
import 'package:flutter/foundation.dart';
import 'package:dio/dio.dart';
import '../services/api_service.dart';
import '../services/live_ping_service.dart';

class AuthProvider with ChangeNotifier {
  final ApiService _api = ApiService();

  bool _isLoading = false;
  bool _isCheckingAuth = true;
  String? _errorMessage;

  String? _token;
  bool _isLoggedIn = false;
  bool _mustChangePassword = false;
  bool _isProfileSetupCompleted = true; // default true until verified
  String _driverName = '';
  String _loginId = '';
  String _mobile = '';
  Map<String, dynamic>? _profile;
  Timer? _heartbeatTimer;
  bool _isForeground = true;

  // Polling intervals with baked-in defaults (30s heartbeat, 60s sync)
  int _heartbeatSeconds = 30;
  int _syncSeconds = 60;

  bool get isLoading => _isLoading;
  bool get isCheckingAuth => _isCheckingAuth;
  String? get errorMessage => _errorMessage;
  bool get isLoggedIn => _isLoggedIn;
  bool get mustChangePassword => _mustChangePassword;
  bool get isProfileSetupCompleted => _isProfileSetupCompleted;
  String get driverName => _driverName;
  String get loginId => _loginId.isNotEmpty ? _loginId : (_profile?['login_id'] ?? '');
  String get mobile => _mobile.isNotEmpty ? _mobile : ((_profile?['mobile'] ?? _profile?['mobile_number'] ?? _loginId) ?? '');
  Map<String, dynamic>? get profile => _profile;
  String? get defaultCategory =>
      (_profile?['default_category'] ?? _profile?['ride_category']) as String?;
  int get heartbeatSeconds => _heartbeatSeconds;
  int get syncSeconds => _syncSeconds;

  // Key for local persistence of setup per driver login id / mobile
  String _setupKey(String id) => 'profile_setup_done_${id.trim().toLowerCase()}';

  bool _hasCompletedServerProfile(Map<String, dynamic>? prof) {
    if (prof == null) return false;
    final dl = prof['dl_number']?.toString().trim() ?? '';
    final dob = prof['dob']?.toString().trim() ?? '';
    return dl.isNotEmpty || dob.isNotEmpty;
  }

  /// Normalizes DD/MM/YYYY -> YYYY-MM-DD for backend ISO date parsing.
  String _toIsoDate(String raw) {
    final trimmed = raw.trim();
    if (trimmed.isEmpty) return '';
    final slashParts = trimmed.split('/');
    if (slashParts.length == 3) {
      final d = slashParts[0].padLeft(2, '0');
      final m = slashParts[1].padLeft(2, '0');
      final y = slashParts[2];
      return '$y-$m-$d';
    }
    return trimmed;
  }

  Future<bool> _isSetupDoneLocally() async {
    final keys = <String>{
      if (_loginId.trim().isNotEmpty) _setupKey(_loginId),
      if (_mobile.trim().isNotEmpty) _setupKey(_mobile),
    };
    if (keys.isEmpty) return false;
    final values = await Future.wait(keys.map((k) => _api.storage.read(key: k)));
    return values.any((v) => v == 'true');
  }

  Future<void> _markSetupDoneLocally() async {
    final keys = <String>{
      if (_loginId.trim().isNotEmpty) _setupKey(_loginId),
      if (_mobile.trim().isNotEmpty) _setupKey(_mobile),
    };
    if (keys.isEmpty) return;
    await Future.wait(keys.map((k) => _api.storage.write(key: k, value: 'true')));
  }

  AuthProvider() {
    ApiService.onUnauthorized = handleUnauthorized;
  }

  Future<void> fetchAppConfig() async {
    // 1. Read cached intervals first
    try {
      final cachedHb = await _api.storage.read(key: 'app_heartbeat_seconds');
      final cachedSync = await _api.storage.read(key: 'app_sync_seconds');
      if (cachedHb != null && int.tryParse(cachedHb) != null) {
        _heartbeatSeconds = int.parse(cachedHb);
      }
      if (cachedSync != null && int.tryParse(cachedSync) != null) {
        _syncSeconds = int.parse(cachedSync);
      }
    } catch (_) {}

    // 2. Fetch fresh intervals from /v1/config/app
    try {
      final res = await _api.dio.get('/v1/config/app');
      if (res.statusCode == 200 && res.data != null) {
        final hb = res.data['heartbeat_seconds'];
        final sync = res.data['sync_seconds'];
        bool changed = false;
        if (hb is int && hb > 0) {
          _heartbeatSeconds = hb;
          await _api.storage.write(key: 'app_heartbeat_seconds', value: hb.toString());
          changed = true;
        }
        if (sync is int && sync > 0) {
          _syncSeconds = sync;
          await _api.storage.write(key: 'app_sync_seconds', value: sync.toString());
          changed = true;
        }
        if (changed) {
          notifyListeners();
          if (_heartbeatTimer != null && _isLoggedIn) {
            _startHeartbeat();
          }
        }
      }
    } catch (_) {
      // Never stop timers on config failure: cached or default fallback is used
    }
  }

  void setAppForeground(bool isForeground) {
    if (_isForeground == isForeground) return;
    _isForeground = isForeground;
    if (!isForeground) {
      _stopHeartbeat();
    } else if (_isLoggedIn) {
      _startHeartbeat();
    }
  }

  void _startHeartbeat() {
    _stopHeartbeat();
    if (!_isForeground) return;
    // Live heartbeat configured from server (default 30s) to detect admin password reset or deactivation
    _heartbeatTimer = Timer.periodic(Duration(seconds: _heartbeatSeconds), (_) async {
      if (!_isLoggedIn) {
        _stopHeartbeat();
        return;
      }
      try {
        final res = await _api.dio.get('/v1/auth/me');
        if (res.statusCode == 200 && res.data != null) {
          final mustChange = res.data['must_change_password'] ?? false;
          if (mustChange != _mustChangePassword) {
            _mustChangePassword = mustChange;
            notifyListeners();
          }
        }
      } catch (_) {
        // If 401 Unauthorized is returned, ApiService.onUnauthorized triggers automatically!
      }
    });
  }

  void _stopHeartbeat() {
    _heartbeatTimer?.cancel();
    _heartbeatTimer = null;
  }

  @override
  void dispose() {
    _stopHeartbeat();
    super.dispose();
  }

  void handleUnauthorized() {
    _stopHeartbeat();
    LivePingService().stop();
    if (_isLoggedIn) {
      _token = null;
      _isLoggedIn = false;
      _profile = null;
      _driverName = '';
      _errorMessage = 'Password was reset by administration. Please sign in with your new password.';
      notifyListeners();
    }
  }

  // On App Launch: Check if JWT exists in secure storage
  Future<void> checkAuthStatus() async {
    _isCheckingAuth = true;
    notifyListeners();

    try {
      // Read cached config + token in parallel; refresh remote config in background
      final results = await Future.wait([
        _api.storage.read(key: 'app_heartbeat_seconds'),
        _api.storage.read(key: 'app_sync_seconds'),
        _api.getToken(),
      ]);
      final cachedHb = results[0];
      final cachedSync = results[1];
      final token = results[2];

      if (cachedHb != null && int.tryParse(cachedHb) != null) {
        _heartbeatSeconds = int.parse(cachedHb);
      }
      if (cachedSync != null && int.tryParse(cachedSync) != null) {
        _syncSeconds = int.parse(cachedSync);
      }
      unawaited(fetchAppConfig());

      if (token != null && token.isNotEmpty) {
        _token = token;
        final res = await _api.dio.get('/v1/auth/me');
        if (res.statusCode == 200) {
          _profile = res.data;
          if (_profile?['branch_id'] != null) {
            unawaited(_api.storage.write(key: 'driver_branch_id', value: _profile!['branch_id'].toString()));
          }
          _driverName = _profile?['name'] ?? '';
          _loginId = (_profile?['login_id'] ?? _profile?['mobile'] ?? '').toString();
          _mobile = (_profile?['mobile'] ?? _loginId).toString().trim();
          _mustChangePassword = _profile?['must_change_password'] ?? false;
          _isLoggedIn = true;

          // Check if driver has completed one-time profile setup
          final doneLocally = await _isSetupDoneLocally();
          final hasServerProfile = _hasCompletedServerProfile(_profile);
          _isProfileSetupCompleted = doneLocally || hasServerProfile;
          if (_isProfileSetupCompleted && !doneLocally) {
            unawaited(_markSetupDoneLocally());
          }
          _startHeartbeat();
        } else {
          await _api.clearToken();
          _isLoggedIn = false;
        }
      }
    } on DioException catch (e) {
      final status = e.response?.statusCode;
      if (status == 401 || status == 403) {
        await _api.clearToken();
        _isLoggedIn = false;
      } else if (_token != null && _token!.isNotEmpty) {
        // Server unreachable on launch — keep local session instead of logging driver out
        _isLoggedIn = true;
        _isProfileSetupCompleted = await _isSetupDoneLocally();
      } else {
        _isLoggedIn = false;
      }
    } catch (_) {
      _isLoggedIn = false;
    } finally {
      _isCheckingAuth = false;
      notifyListeners();
    }
  }

  // Driver Login
  Future<bool> login(String loginId, String password) async {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      final response = await _api.dio.post(
        '/v1/auth/login',
        data: {'mobile': loginId.trim(), 'login_id': loginId.trim(), 'password': password.trim()},
      );

      if (response.statusCode == 200) {
        final data = response.data;
        _token = data['access_token'];
        _mustChangePassword = data['must_change_password'] ?? false;
        _driverName = data['driver_name'] ?? '';
        _loginId = data['login_id'] ?? loginId.trim();
        _mobile = (data['mobile'] ?? data['login_id'] ?? loginId.trim()).toString().trim();
        _isLoggedIn = true;

        await Future.wait([
          _api.saveToken(_token!),
          if (data['refresh_token'] != null)
            _api.saveRefreshToken(data['refresh_token'].toString()),
        ]);
        unawaited(fetchAppConfig());

        // Fetch full profile after login
        try {
          final profRes = await _api.dio.get('/v1/auth/me');
          if (profRes.statusCode == 200) {
            _profile = profRes.data;
            if (_profile?['branch_id'] != null) {
              unawaited(_api.storage.write(key: 'driver_branch_id', value: _profile!['branch_id'].toString()));
            }
            if (_profile?['login_id'] != null) {
              _loginId = _profile!['login_id'];
            }
            if (_profile?['mobile'] != null) {
              _mobile = _profile!['mobile'].toString().trim();
            }
          }
        } catch (_) {
          // Profile fetch failure is non-fatal — login still succeeded
        }

        // Check if driver has already done profile setup (only ask on 1st login)
        final doneLocally = await _isSetupDoneLocally();
        final hasServerProfile = _hasCompletedServerProfile(_profile);
        _isProfileSetupCompleted = doneLocally || hasServerProfile;
        if (_isProfileSetupCompleted && !doneLocally) {
          unawaited(_markSetupDoneLocally());
        }

        _startHeartbeat();
        _isLoading = false;
        notifyListeners();
        return true;
      }
    } on DioException catch (e) {
      _errorMessage = ApiService.friendlyError(e);
    } catch (_) {
      _errorMessage = 'An unexpected error occurred.';
    }

    _isLoading = false;
    notifyListeners();
    return false;
  }

  // Force Change Password (admin-required on first login)
  Future<bool> changePassword(String oldPassword, String newPassword) async {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      final response = await _api.dio.post(
        '/v1/auth/change-password',
        data: {
          'old_password': oldPassword.trim(),
          'new_password': newPassword.trim(),
        },
      );

      if (response.statusCode == 200) {
        _mustChangePassword = false;
        _isLoading = false;
        notifyListeners();
        return true;
      }
    } on DioException catch (e) {
      _errorMessage = ApiService.friendlyError(e);
    } catch (_) {
      _errorMessage = 'Error updating password.';
    }

    _isLoading = false;
    notifyListeners();
    return false;
  }

  // Verify current password before proceeding to Step 2
  Future<bool> verifyCurrentPassword(String currentPassword) async {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      final response = await _api.dio.post(
        '/v1/auth/verify-password',
        data: {'password': currentPassword.trim()},
      );

      if (response.statusCode == 200) {
        _isLoading = false;
        notifyListeners();
        return true;
      }
    } on DioException catch (e) {
      _errorMessage = ApiService.friendlyError(e);
    } catch (_) {
      _errorMessage = 'Error verifying current password.';
    }

    _isLoading = false;
    notifyListeners();
    return false;
  }

  // First Login Reset Password (New Password & Confirm Password)
  Future<bool> firstLoginResetPassword(String newPassword) async {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      final response = await _api.dio.post(
        '/v1/auth/first-login-password',
        data: {'new_password': newPassword.trim()},
      );

      if (response.statusCode == 200) {
        _mustChangePassword = false;
        _isProfileSetupCompleted = true;
        await _markSetupDoneLocally();
        _isLoading = false;
        notifyListeners();
        return true;
      }
    } on DioException catch (e) {
      _errorMessage = ApiService.friendlyError(e);
    } catch (_) {
      _errorMessage = 'Error setting new password.';
    }

    _isLoading = false;
    notifyListeners();
    return false;
  }

  // Complete one-time profile setup and persist record locally & sync state
  Future<bool> completeProfileSetup({
    required String fullName,
    required String mobile,
    required String dob,
    required String dlNumber,
    required String dlExpiry,
    required String defaultCategory,
    bool notify = false,
  }) async {
    _errorMessage = null;

    // 1. Sync to backend database first (convert DD/MM/YYYY -> YYYY-MM-DD for ISO date fields)
    final isoDob = _toIsoDate(dob);
    final isoExpiry = _toIsoDate(dlExpiry);
    try {
      await _api.dio.post(
        '/v1/auth/profile-setup',
        data: {
          'name': fullName.trim(),
          'mobile': mobile.trim(),
          'dob': isoDob,
          'dl_number': dlNumber.trim(),
          'dl_expiry': isoExpiry,
          'default_category': defaultCategory.trim(),
        },
      );
    } on DioException catch (e) {
      _errorMessage = ApiService.friendlyError(e);
      if (notify) notifyListeners();
      return false;
    } catch (_) {
      _errorMessage = 'Failed to save profile setup. Please try again.';
      if (notify) notifyListeners();
      return false;
    }

    // 2. Mark as completed in secure storage only after backend sync succeeds
    await _markSetupDoneLocally();

    // 3. Update local state
    if (fullName.isNotEmpty) _driverName = fullName;
    if (_profile != null) {
      _profile!['name'] = fullName;
      _profile!['mobile'] = mobile;
      _profile!['dob'] = dob;
      _profile!['dl_number'] = dlNumber;
      _profile!['dl_expiry'] = dlExpiry;
      _profile!['default_category'] = defaultCategory.trim();
    }

    _isProfileSetupCompleted = true;
    if (notify) {
      notifyListeners();
    }
    return true;
  }

  // Update default category from Profile or prompt
  Future<bool> updateDefaultCategory(String newCategory) async {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      final res = await _api.dio.patch(
        '/v1/auth/default-category',
        data: {'default_category': newCategory.trim()},
      );

      if (res.statusCode == 200) {
        if (_profile != null) {
          _profile!['default_category'] = newCategory.trim();
        }
        _isLoading = false;
        notifyListeners();
        return true;
      }
    } on DioException catch (e) {
      _errorMessage = ApiService.friendlyError(e);
    } catch (_) {
      _errorMessage = 'Failed to update default category';
    }

    _isLoading = false;
    notifyListeners();
    return false;
  }

  // Refresh latest driver profile from server
  Future<void> refreshProfile() async {
    try {
      final res = await _api.dio.get('/v1/auth/me');
      if (res.statusCode == 200) {
        _profile = res.data;
        _driverName = _profile?['name'] ?? _driverName;
        _loginId = _profile?['login_id'] ?? _loginId;
        notifyListeners();
      }
    } catch (_) {}
  }

  // Logout — AuthWrapper in main.dart watches isLoggedIn and handles navigation
  Future<void> logout() async {
    _stopHeartbeat();
    LivePingService().stop();
    // Step 1: Tell the server to blacklist the refresh token
    try {
      final refreshToken = await _api.getRefreshToken();
      await _api.dio.post(
        '/v1/auth/logout',
        data: refreshToken != null ? {'refresh_token': refreshToken} : null,
      );
    } catch (_) {
      // Even if the server call fails (network loss), we still clear locally
    }

    // Step 2: Clear local storage & state
    await _api.clearToken();
    _token = null;
    _isLoggedIn = false;
    _mustChangePassword = false;
    _isProfileSetupCompleted = false;
    _profile = null;
    _driverName = '';
    _loginId = '';
    _mobile = '';
    _errorMessage = null;
    notifyListeners();
  }
}
