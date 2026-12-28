import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:driver_app/providers/attendance_provider.dart';
import 'package:driver_app/providers/auth_provider.dart';
import 'package:driver_app/screens/login_screen.dart';

void main() {
  group('Phase 5 Widget & Responsive Layout Tests', () {
    testWidgets('LoginScreen renders without overflow on small screen (320x568) and large font (1.6x)',
        (tester) async {
      tester.view.physicalSize = const Size(320, 568);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      await tester.pumpWidget(
        MultiProvider(
          providers: [
            ChangeNotifierProvider(create: (_) => AuthProvider()),
            ChangeNotifierProvider(create: (_) => AttendanceProvider()),
          ],
          child: const MaterialApp(
            home: MediaQuery(
              data: MediaQueryData(textScaler: TextScaler.linear(1.6)),
              child: LoginScreen(),
            ),
          ),
        ),
      );
      await tester.pump();

      expect(find.text('AUTORIDERS INTERNATIONAL LTD.'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('AuthProvider disposes cleanly without throwing', (tester) async {
      final auth = AuthProvider();
      auth.setAppForeground(false);
      auth.setAppForeground(true);
      auth.dispose();
    });
  });
}
