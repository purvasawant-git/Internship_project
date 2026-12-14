import 'dart:async';
import 'package:flutter/foundation.dart';
import 'package:dio/dio.dart';
import '../services/api_service.dart';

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
  String? get defaultCategory => _profile?['default_category'] as String?;
  int get heartbeatSeconds => _heartbeatSeconds;
  int get syncSeconds => _syncSeconds;

  // Key for local persistence of setup per driver login id
  String _setupKey(String loginId) => 'profile_setup_done_${loginId.trim().toLowerCase()}';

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

  void _startHeartbeat() {
    _stopHeartbeat();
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

  void handleUnauthorized() {
    _stopHeartbeat();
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
      await fetchAppConfig();
      final token = await _api.getToken();
      if (token != null && token.isNotEmpty) {
        _token = token;
        final res = await _api.dio.get('/v1/auth/me');
        if (res.statusCode == 200) {
          _profile = res.data;
          if (_profile?['branch_id'] != null) {
            await _api.storage.write(key: 'driver_branch_id', value: _profile!['branch_id'].toString());
          }
          _driverName = _profile?['name'] ?? '';
          _loginId = _profile?['login_id'] ?? '';
          _mustChangePassword = _profile?['must_change_password'] ?? false;
          _isLoggedIn = true;

          // Check if driver has completed one-time profile setup
          final done = await _api.storage.read(key: _setupKey(_loginId));
          final hasServerProfile = (_profile?['dl_number'] != null && _profile!['dl_number'].toString().trim().isNotEmpty);
          _isProfileSetupCompleted = (done == 'true') || hasServerProfile;
          if (_isProfileSetupCompleted) {
            await _api.storage.write(key: _setupKey(_loginId), value: 'true');
          }
          _startHeartbeat();
        } else {
          await _api.clearToken();
          _isLoggedIn = false;
        }
      }
    } on DioException catch (_) {
      // Token read succeeded but server unreachable → don't auto-logout
      // Just fall through to login screen
      _isLoggedIn = false;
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

        await _api.saveToken(_token!);
        if (data['refresh_token'] != null) {
          await _api.saveRefreshToken(data['refresh_token'].toString());
        }
        await fetchAppConfig();

        // Fetch full profile after login
        try {
          final profRes = await _api.dio.get('/v1/auth/me');
          if (profRes.statusCode == 200) {
            _profile = profRes.data;
            if (_profile?['branch_id'] != null) {
              await _api.storage.write(key: 'driver_branch_id', value: _profile!['branch_id'].toString());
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

        // Check if driver has already done profile setup
        final done = await _api.storage.read(key: _setupKey(_loginId));
        final hasServerProfile = (_profile?['dl_number'] != null && _profile!['dl_number'].toString().trim().isNotEmpty);
        _isProfileSetupCompleted = (done == 'true') || hasServerProfile;
        if (_isProfileSetupCompleted) {
          await _api.storage.write(key: _setupKey(_loginId), value: 'true');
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
        data: {'current_password': currentPassword.trim()},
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
        await _api.storage.write(key: _setupKey(_loginId), value: 'true');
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
  Future<void> completeProfileSetup({
    required String fullName,
    required String mobile,
    required String dob,
    required String dlNumber,
    required String dlExpiry,
    required String defaultCategory,
    bool notify = false,
  }) async {
    // 1. Mark as completed in secure storage so it never asks again
    await _api.storage.write(key: _setupKey(_loginId), value: 'true');

    // 2. Sync to backend database
    try {
      await _api.dio.post(
        '/v1/auth/profile-setup',
        data: {
          'name': fullName.trim(),
          'mobile': mobile.trim(),
          'dob': dob.trim(),
          'dl_number': dlNumber.trim(),
          'dl_expiry': dlExpiry.trim(),
          'default_category': defaultCategory.trim(),
        },
      );
    } catch (_) {
      // Backend sync error is non-fatal
    }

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
