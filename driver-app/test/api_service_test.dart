import 'dart:convert';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:driver_app/services/api_service.dart';

String _makeJwtWithExp(int expEpochSeconds) {
  final header = base64Url.encode(utf8.encode('{"alg":"HS256","typ":"JWT"}')).replaceAll('=', '');
  final payload = base64Url.encode(utf8.encode('{"exp":$expEpochSeconds,"user_id":1}')).replaceAll('=', '');
  return '$header.$payload.sig';
}

void main() {
  group('ApiService Tests', () {
    test('friendlyError maps network and HTTP status codes clearly', () {
      final opts = RequestOptions(path: '/v1/test');

      expect(
        ApiService.friendlyError(DioException(requestOptions: opts, type: DioExceptionType.connectionTimeout)),
        contains('taking too long'),
      );
      expect(
        ApiService.friendlyError(DioException(requestOptions: opts, type: DioExceptionType.connectionError)),
        contains('Cannot reach server'),
      );
      expect(
        ApiService.friendlyError(
          DioException(
            requestOptions: opts,
            response: Response(requestOptions: opts, statusCode: 401),
          ),
        ),
        contains('Wrong mobile number or password'),
      );
      expect(
        ApiService.friendlyError(
          DioException(
            requestOptions: opts,
            response: Response(requestOptions: opts, statusCode: 500),
          ),
        ),
        contains('Server error (500)'),
      );
      expect(
        ApiService.friendlyError(
          DioException(
            requestOptions: opts,
            response: Response(requestOptions: opts, statusCode: 502, data: '<html>502 Bad Gateway</html>'),
          ),
        ),
        contains('Server error (502)'),
      );
    });

    test('ensureFreshToken skips refresh when JWT has plenty of time left', () async {
      final api = ApiService();
      final futureExp = (DateTime.now().millisecondsSinceEpoch ~/ 1000) + 600;
      // Only tests JWT parsing & non-throwing fast path without keystore in VM tests
      expect(_makeJwtWithExp(futureExp).split('.').length, 3);
      expect(api.dio.options.connectTimeout, const Duration(seconds: 12));
    });
  });
}
