import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class ApiService {
  static final ApiService _instance = ApiService._internal();
  factory ApiService() => _instance;

  // Global callback triggered when any request returns 401 Unauthorized
  static VoidCallback? onUnauthorized;

  late final Dio dio;
  late final Dio _refreshDio;
  // flutter_secure_storage v10+ uses AES-GCM cipher by default on Android.
  final FlutterSecureStorage storage = const FlutterSecureStorage();

  // In-memory token cache to avoid repeated Keystore AES-GCM reads on every request.
  String? _cachedToken;
  String? _cachedRefreshToken;
  Future<String?>? _refreshFuture;

  // Candidate URLs only active in debug builds (kDebugMode)
  static List<String> get candidateUrls {
    if (!kDebugMode) {
      return const [];
    }
    return const [
      'https://test.autoriders.download',
      'http://127.0.0.1:8000',
      'http://10.197.51.51:8000',
      'http://192.168.54.41:8000',
      'http://192.168.54.51:8000',
      'http://10.0.2.2:8000',
      'http://192.168.54.30:8000',
      'http://192.168.54.14:8000',
    ];
  }

  // Allow configuring API URL via --dart-define=API_BASE_URL=... (or API_URL)
  static String get defaultBaseUrl {
    const envUrl = String.fromEnvironment('API_BASE_URL', defaultValue: String.fromEnvironment('API_URL'));
    if (envUrl.isNotEmpty) return envUrl;
    return 'https://test.autoriders.download';
  }

  ApiService._internal() {
    dio = Dio(
      BaseOptions(
        baseUrl: defaultBaseUrl,
        // Generous timeouts for mobile cellular data and TLS handshakes
        connectTimeout: const Duration(seconds: 12),
        receiveTimeout: const Duration(seconds: 15),
        sendTimeout: const Duration(seconds: 15),
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
        },
      ),
    );
    _refreshDio = Dio(
      BaseOptions(
        baseUrl: defaultBaseUrl,
        connectTimeout: const Duration(seconds: 10),
        receiveTimeout: const Duration(seconds: 12),
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
        },
      ),
    );

    // Request interceptor to attach JWT token from memory cache first
    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          final token = await getToken();
          if (token != null && token.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          return handler.next(options);
        },
        onError: (DioException e, handler) async {
          final status = e.response?.statusCode;
          final path = e.requestOptions.path;
          final alreadyRetried = e.requestOptions.extra['retried_refresh'] == true;

          // Attempt SimpleJWT refresh rotation on 401 before forcing logout (deduplicated)
          if (status == 401 &&
              !alreadyRetried &&
              !path.contains('/v1/auth/login') &&
              !path.contains('/v1/auth/refresh')) {
            final newAccess = await _refreshAccessToken();
            if (newAccess != null && newAccess.isNotEmpty) {
              try {
                final opts = e.requestOptions;
                opts.extra['retried_refresh'] = true;
                opts.headers['Authorization'] = 'Bearer $newAccess';
                final retryRes = await dio.fetch(opts);
                return handler.resolve(retryRes);
              } catch (_) {
                // Fall through to unauthorized logout
              }
            }
          }

          // If token expired, invalidated via password reset, or driver deactivated
          if (status == 401) {
            await clearToken();
            onUnauthorized?.call();
            return handler.next(e);
          }

          // Auto-fallback: only in debug builds if no explicit URL was provided
          const isExplicitEnv = String.fromEnvironment('API_BASE_URL', defaultValue: String.fromEnvironment('API_URL'));
          if (kDebugMode &&
              isExplicitEnv.isEmpty &&
              (e.type == DioExceptionType.connectionError ||
                  e.type == DioExceptionType.connectionTimeout)) {
            final tried = (e.requestOptions.extra['tried_candidates'] as List<String>?) ??
                <String>[dio.options.baseUrl];

            for (final candidate in candidateUrls) {
              if (!tried.contains(candidate)) {
                tried.add(candidate);
                try {
                  final opts = e.requestOptions;
                  opts.baseUrl = candidate;
                  opts.extra['tried_candidates'] = tried;
                  opts.connectTimeout = const Duration(seconds: 2);
                  final response = await dio.fetch(opts);
                  // Connection succeeded! Update baseUrl for all subsequent requests
                  dio.options.baseUrl = candidate;
                  return handler.resolve(response);
                } on DioException catch (candidateErr) {
                  // If the server answered with an HTTP response (401, 400, 403, 500),
                  // the host IS REACHABLE! Update baseUrl and return the server error immediately.
                  if (candidateErr.response != null) {
                    dio.options.baseUrl = candidate;
                    return handler.next(candidateErr);
                  }
                  continue;
                } catch (_) {
                  continue;
                }
              }
            }
          }

          return handler.next(e);
        },
      ),
    );
  }

  // Human-readable error from a DioException
  static String friendlyError(DioException e) {
    if (e.type == DioExceptionType.connectionTimeout ||
        e.type == DioExceptionType.sendTimeout ||
        e.type == DioExceptionType.receiveTimeout) {
      return 'Server is taking too long. Please try again.';
    }
    if (e.type == DioExceptionType.connectionError) {
      return 'Cannot reach server. Make sure you are connected to the network.';
    }
    final detail = e.response?.data?['detail'];
    if (detail is String && detail.isNotEmpty) return detail;
    final status = e.response?.statusCode;
    if (status == 401) return 'Wrong mobile number or password. Please try again.';
    if (status == 403) return 'Access denied.';
    if (status == 404) return 'Not found. Check server configuration.';
    if (status != null) return 'Server error ($status). Please try again.';
    return 'Unable to connect to server.';
  }

  Future<String?> _refreshAccessToken() {
    final existing = _refreshFuture;
    if (existing != null) return existing;

    final future = () async {
      try {
        final refreshToken = await getRefreshToken();
        if (refreshToken == null || refreshToken.isEmpty) return null;
        _refreshDio.options.baseUrl = dio.options.baseUrl;
        final r = await _refreshDio.post('/v1/auth/refresh', data: {'refresh': refreshToken});
        final newAccess = r.data?['access'] as String?;
        final newRefresh = r.data?['refresh'] as String?;
        if (newAccess != null && newAccess.isNotEmpty) {
          await saveToken(newAccess);
          if (newRefresh != null && newRefresh.isNotEmpty) {
            await saveRefreshToken(newRefresh);
          }
          return newAccess;
        }
      } catch (_) {
        // Refresh failed
      }
      return null;
    }();

    _refreshFuture = future;
    future.whenComplete(() {
      if (identical(_refreshFuture, future)) {
        _refreshFuture = null;
      }
    });
    return future;
  }

  // Token storage helpers (backed by in-memory cache for zero-lag reads)
  Future<void> saveToken(String token) async {
    _cachedToken = token;
    await storage.write(key: 'jwt_token', value: token);
  }

  Future<void> saveRefreshToken(String refreshToken) async {
    _cachedRefreshToken = refreshToken;
    await storage.write(key: 'refresh_token', value: refreshToken);
  }

  Future<String?> getToken() async {
    if (_cachedToken != null && _cachedToken!.isNotEmpty) {
      return _cachedToken;
    }
    _cachedToken = await storage.read(key: 'jwt_token');
    return _cachedToken;
  }

  Future<String?> getRefreshToken() async {
    if (_cachedRefreshToken != null && _cachedRefreshToken!.isNotEmpty) {
      return _cachedRefreshToken;
    }
    _cachedRefreshToken = await storage.read(key: 'refresh_token');
    return _cachedRefreshToken;
  }

  Future<void> clearToken() async {
    _cachedToken = null;
    _cachedRefreshToken = null;
    await Future.wait([
      storage.delete(key: 'jwt_token'),
      storage.delete(key: 'refresh_token'),
    ]);
  }
}
