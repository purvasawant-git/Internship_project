import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'config/app_theme.dart';
import 'providers/auth_provider.dart';
import 'providers/attendance_provider.dart';
import 'screens/login_screen.dart';
import 'screens/main_navigation.dart';
import 'screens/profile_setup_screen.dart';
import 'screens/force_change_password_screen.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const AutoRidersDriverApp());
}

class AutoRidersDriverApp extends StatelessWidget {
  const AutoRidersDriverApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MultiProvider(
      providers: [
        ChangeNotifierProvider(
          create: (_) => AuthProvider()..checkAuthStatus(),
        ),
        ChangeNotifierProvider(
          create: (_) => AttendanceProvider(),
        ),
      ],
      child: MaterialApp(
        title: 'AutoRiders Driver',
        debugShowCheckedModeBanner: false,
        theme: AppTheme.lightTheme,
        home: const AuthWrapper(),
      ),
    );
  }
}

class AuthWrapper extends StatefulWidget {
  const AuthWrapper({super.key});

  @override
  State<AuthWrapper> createState() => _AuthWrapperState();
}

class _AuthWrapperState extends State<AuthWrapper> {
  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();

    // 1. Splash check while reading stored JWT token
    if (auth.isCheckingAuth) {
      return Scaffold(
        backgroundColor: AppColors.canvas,
        body: Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Container(
                width: 80,
                height: 80,
                decoration: BoxDecoration(
                  color: Colors.white,
                  shape: BoxShape.circle,
                  border: Border.all(color: AppColors.border, width: 1.5),
                ),
                padding: const EdgeInsets.all(12),
                child: Image.asset(
                  'assets/images/autoriders_logo.png',
                  fit: BoxFit.contain,
                  errorBuilder: (context, error, stackTrace) => const Icon(
                    Icons.directions_car_filled_rounded,
                    color: AppColors.crimson,
                    size: 38,
                  ),
                ),
              ),
              const SizedBox(height: 16),
              const Text(
                'AUTORIDERS INTERNATIONAL LTD.',
                textAlign: TextAlign.center,
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w800,
                  letterSpacing: 0.5,
                  color: AppColors.primaryNavy,
                ),
              ),
              const SizedBox(height: 24),
              const SizedBox(
                width: 24,
                height: 24,
                child: CircularProgressIndicator(
                  strokeWidth: 2.5,
                  color: AppColors.crimson,
                ),
              ),
            ],
          ),
        ),
      );
    }

    // 2. Authenticated Session
    if (auth.isLoggedIn) {
      // First-time login: show Profile Setup Screen (Step 1 & 2 -> Confirmation Pop-up -> Reset Password Pop-up -> Punch In Page)
      // Admin password reset for driver who has already completed profile setup:
      if (auth.mustChangePassword && auth.isProfileSetupCompleted) {
        return ForceChangePasswordScreen(
          onPasswordChanged: () {
            setState(() {});
          },
        );
      }

      if (auth.mustChangePassword || !auth.isProfileSetupCompleted) {
        return ProfileSetupScreen(
          onSetupCompleted: () {
            setState(() {});
          },
        );
      }

      // Normal session -> Punch In Page (HomeScreen / Main Navigation)
      return const MainNavigationScreen();
    }

    // 3. Unauthenticated -> Login Screen
    return const LoginScreen();
  }
}
