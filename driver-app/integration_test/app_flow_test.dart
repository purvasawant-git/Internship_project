import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:provider/provider.dart';
import 'package:driver_app/providers/attendance_provider.dart';
import 'package:driver_app/providers/auth_provider.dart';
import 'package:driver_app/screens/login_screen.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('Integration flow: Login validation prevents empty submit', (tester) async {
    await tester.pumpWidget(
      MultiProvider(
        providers: [
          ChangeNotifierProvider(create: (_) => AuthProvider()),
          ChangeNotifierProvider(create: (_) => AttendanceProvider()),
        ],
        child: const MaterialApp(home: LoginScreen()),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('Sign In to Shift'));
    await tester.pumpAndSettle();

    expect(find.text('Please enter your Login ID'), findsOneWidget);
    expect(find.text('Please enter your password'), findsOneWidget);
  });
}
