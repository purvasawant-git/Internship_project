import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../config/app_theme.dart';
import '../providers/attendance_provider.dart';
import '../providers/auth_provider.dart';
import '../widgets/category_picker_sheet.dart';

class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key});

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  // Password change controllers
  final _oldPasswordController = TextEditingController();
  final _newPasswordController = TextEditingController();
  final _confirmPasswordController = TextEditingController();

  bool _obscureOld = true;
  bool _obscureNew = true;
  bool _obscureConfirm = true;

  @override
  void dispose() {
    _oldPasswordController.dispose();
    _newPasswordController.dispose();
    _confirmPasswordController.dispose();
    super.dispose();
  }

  String _getInitials(String name) {
    if (name.trim().isEmpty) return 'DR';
    final parts = name.trim().split(RegExp(r'\s+'));
    if (parts.length == 1) return parts[0].substring(0, parts[0].length >= 2 ? 2 : 1).toUpperCase();
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }

  void _showChangePasswordDialog(BuildContext context) {
    _oldPasswordController.clear();
    _newPasswordController.clear();
    _confirmPasswordController.clear();

    int step = 1; // 1: Verify Current, 2: Set New, 3: Success, 4: Max Attempts Reached
    int failedAttempts = 0;
    const int maxAttempts = 6;
    String? localError;
    bool isVerifying = false;
    bool isSubmitting = false;

    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (ctx) {
        return StatefulBuilder(
          builder: (dialogCtx, setDialogState) {
            final auth = Provider.of<AuthProvider>(context, listen: false);
            final branchName = (auth.profile?['branch'] is Map)
                ? (auth.profile!['branch']?['name'] ?? 'Branch Operations')
                : (auth.profile?['branch'] ?? 'Branch Operations');

            return Dialog(
              backgroundColor: AppColors.surface,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
              insetPadding: const EdgeInsets.symmetric(horizontal: 24),
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    // Top Accent Crimson Bar
                    Container(
                      height: 5,
                      width: double.infinity,
                      decoration: const BoxDecoration(
                        color: AppColors.crimson,
                        borderRadius: BorderRadius.vertical(top: Radius.circular(16)),
                      ),
                    ),

                    Padding(
                      padding: const EdgeInsets.all(20),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          // STEP 1: Verify Current Password
                          if (step == 1) ...[
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Row(
                                  children: [
                                    Container(
                                      width: 28,
                                      height: 28,
                                      decoration: BoxDecoration(
                                        color: AppColors.crimson.withValues(alpha: 0.1),
                                        shape: BoxShape.circle,
                                      ),
                                      child: const Center(
                                        child: Text(
                                          '1',
                                          style: TextStyle(
                                            fontSize: 13,
                                            fontWeight: FontWeight.w800,
                                            color: AppColors.crimson,
                                          ),
                                        ),
                                      ),
                                    ),
                                    const SizedBox(width: 8),
                                    Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: const [
                                        Text(
                                          'Current Password',
                                          style: TextStyle(
                                            fontSize: 14,
                                            fontWeight: FontWeight.w700,
                                            color: AppColors.textPrimary,
                                          ),
                                        ),
                                        Text(
                                          'Step 1 of 2: Verify Credentials',
                                          style: TextStyle(fontSize: 11, color: AppColors.textMuted),
                                        ),
                                      ],
                                    ),
                                  ],
                                ),
                                IconButton(
                                  icon: const Icon(Icons.close, size: 20, color: AppColors.textMuted),
                                  onPressed: () => Navigator.pop(dialogCtx),
                                ),
                              ],
                            ),
                            const SizedBox(height: 12),
                            const Text(
                              'Enter your current login password to verify your identity before setting a new one.',
                              style: TextStyle(fontSize: 12, color: AppColors.textSecondary, height: 1.4),
                            ),
                            const SizedBox(height: 16),
                            const Text(
                              'Current Password',
                              style: TextStyle(
                                fontSize: 11,
                                fontWeight: FontWeight.w600,
                                color: AppColors.textSecondary,
                              ),
                            ),
                            const SizedBox(height: 6),
                            TextField(
                              controller: _oldPasswordController,
                              obscureText: _obscureOld,
                              decoration: InputDecoration(
                                hintText: 'Enter current login password',
                                suffixIcon: IconButton(
                                  icon: Icon(
                                    _obscureOld ? Icons.visibility_off : Icons.visibility,
                                    size: 18,
                                    color: AppColors.textMuted,
                                  ),
                                  onPressed: () {
                                    setDialogState(() {
                                      _obscureOld = !_obscureOld;
                                    });
                                  },
                                ),
                              ),
                            ),
                            if (localError != null) ...[
                              const SizedBox(height: 8),
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                                decoration: BoxDecoration(
                                  color: AppColors.errorRed.withValues(alpha: 0.08),
                                  borderRadius: BorderRadius.circular(6),
                                  border: Border.all(color: AppColors.errorRed.withValues(alpha: 0.3)),
                                ),
                                child: Row(
                                  children: [
                                    const Icon(Icons.error_outline_rounded, size: 14, color: AppColors.errorRed),
                                    const SizedBox(width: 6),
                                    Expanded(
                                      child: Text(
                                        localError!,
                                        style: const TextStyle(fontSize: 11, color: AppColors.errorRed, fontWeight: FontWeight.w500),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                            const SizedBox(height: 20),
                            Row(
                              children: [
                                Expanded(
                                  child: OutlinedButton(
                                    onPressed: () => Navigator.pop(dialogCtx),
                                    style: OutlinedButton.styleFrom(
                                      foregroundColor: AppColors.textSecondary,
                                      side: const BorderSide(color: AppColors.border),
                                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                                    ),
                                    child: const Text('Cancel'),
                                  ),
                                ),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: ElevatedButton(
                                    onPressed: isVerifying
                                        ? null
                                        : () async {
                                            final currentP = _oldPasswordController.text.trim();
                                            if (currentP.isEmpty) {
                                              setDialogState(() {
                                                localError = 'Please enter your current password.';
                                              });
                                              return;
                                            }

                                            setDialogState(() {
                                              isVerifying = true;
                                              localError = null;
                                            });

                                            final ok = await auth.verifyCurrentPassword(currentP);

                                            if (!dialogCtx.mounted) return;

                                            if (ok) {
                                              setDialogState(() {
                                                isVerifying = false;
                                                failedAttempts = 0;
                                                localError = null;
                                                step = 2; // Passwords match -> Proceed to Step 2!
                                              });
                                            } else {
                                              failedAttempts++;
                                              setDialogState(() {
                                                isVerifying = false;
                                                if (failedAttempts >= maxAttempts) {
                                                  step = 4; // Locked out -> Direct user to contact admin!
                                                } else {
                                                  final remaining = maxAttempts - failedAttempts;
                                                  localError = (auth.errorMessage != null && !auth.errorMessage!.contains('mobile'))
                                                      ? auth.errorMessage
                                                      : 'Incorrect current password. (Attempt $failedAttempts of $maxAttempts. $remaining remaining)';
                                                }
                                              });
                                            }
                                          },
                                    style: ElevatedButton.styleFrom(
                                      backgroundColor: AppColors.crimson,
                                      elevation: 0,
                                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                                    ),
                                    child: isVerifying
                                        ? const SizedBox(
                                            width: 18,
                                            height: 18,
                                            child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2),
                                          )
                                        : const Text('Next'),
                                  ),
                                ),
                              ],
                            ),
                          ]

                          // STEP 2: Set New Password & Confirm Password
                          else if (step == 2) ...[
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Row(
                                  children: [
                                    Container(
                                      width: 28,
                                      height: 28,
                                      decoration: BoxDecoration(
                                        color: AppColors.crimson.withValues(alpha: 0.1),
                                        shape: BoxShape.circle,
                                      ),
                                      child: const Center(
                                        child: Text(
                                          '2',
                                          style: TextStyle(
                                            fontSize: 13,
                                            fontWeight: FontWeight.w800,
                                            color: AppColors.crimson,
                                          ),
                                        ),
                                      ),
                                    ),
                                    const SizedBox(width: 8),
                                    Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: const [
                                        Text(
                                          'Set New Password',
                                          style: TextStyle(
                                            fontSize: 14,
                                            fontWeight: FontWeight.w700,
                                            color: AppColors.textPrimary,
                                          ),
                                        ),
                                        Text(
                                          'Step 2 of 2: Create & Confirm',
                                          style: TextStyle(fontSize: 11, color: AppColors.textMuted),
                                        ),
                                      ],
                                    ),
                                  ],
                                ),
                                IconButton(
                                  icon: const Icon(Icons.close, size: 20, color: AppColors.textMuted),
                                  onPressed: () => Navigator.pop(dialogCtx),
                                ),
                              ],
                            ),
                            const SizedBox(height: 12),
                            const Text(
                              'Create a secure password with at least 8 characters and 1 number.',
                              style: TextStyle(fontSize: 12, color: AppColors.textSecondary, height: 1.4),
                            ),
                            const SizedBox(height: 14),
                            const Text(
                              'New Password',
                              style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppColors.textSecondary),
                            ),
                            const SizedBox(height: 4),
                            TextField(
                              controller: _newPasswordController,
                              obscureText: _obscureNew,
                              decoration: InputDecoration(
                                hintText: 'Minimum 8 characters with 1 number',
                                suffixIcon: IconButton(
                                  icon: Icon(
                                    _obscureNew ? Icons.visibility_off : Icons.visibility,
                                    size: 18,
                                    color: AppColors.textMuted,
                                  ),
                                  onPressed: () {
                                    setDialogState(() {
                                      _obscureNew = !_obscureNew;
                                    });
                                  },
                                ),
                              ),
                            ),
                            const SizedBox(height: 10),
                            const Text(
                              'Confirm New Password',
                              style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppColors.textSecondary),
                            ),
                            const SizedBox(height: 4),
                            TextField(
                              controller: _confirmPasswordController,
                              obscureText: _obscureConfirm,
                              decoration: InputDecoration(
                                hintText: 'Re-enter new password',
                                suffixIcon: IconButton(
                                  icon: Icon(
                                    _obscureConfirm ? Icons.visibility_off : Icons.visibility,
                                    size: 18,
                                    color: AppColors.textMuted,
                                  ),
                                  onPressed: () {
                                    setDialogState(() {
                                      _obscureConfirm = !_obscureConfirm;
                                    });
                                  },
                                ),
                              ),
                            ),
                            if (localError != null) ...[
                              const SizedBox(height: 8),
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                                decoration: BoxDecoration(
                                  color: AppColors.errorRed.withValues(alpha: 0.08),
                                  borderRadius: BorderRadius.circular(6),
                                  border: Border.all(color: AppColors.errorRed.withValues(alpha: 0.3)),
                                ),
                                child: Row(
                                  children: [
                                    const Icon(Icons.error_outline_rounded, size: 14, color: AppColors.errorRed),
                                    const SizedBox(width: 6),
                                    Expanded(
                                      child: Text(
                                        localError!,
                                        style: const TextStyle(fontSize: 11, color: AppColors.errorRed, fontWeight: FontWeight.w500),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                            const SizedBox(height: 20),
                            Row(
                              children: [
                                SizedBox(
                                  width: 80,
                                  child: OutlinedButton(
                                    onPressed: () {
                                      setDialogState(() {
                                        localError = null;
                                        step = 1;
                                      });
                                    },
                                    style: OutlinedButton.styleFrom(
                                      foregroundColor: AppColors.textSecondary,
                                      side: const BorderSide(color: AppColors.border),
                                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                                    ),
                                    child: const Text('Back'),
                                  ),
                                ),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: ElevatedButton(
                                    onPressed: isSubmitting
                                        ? null
                                        : () async {
                                            final newP = _newPasswordController.text.trim();
                                            final confP = _confirmPasswordController.text.trim();

                                            if (newP.length < 8) {
                                              setDialogState(() {
                                                localError = 'Password must be at least 8 characters.';
                                              });
                                              return;
                                            }

                                            if (!newP.contains(RegExp(r'[0-9]'))) {
                                              setDialogState(() {
                                                localError = 'Password must contain at least 1 number.';
                                              });
                                              return;
                                            }

                                            // Verify if new_password matches confirm_password
                                            if (newP != confP) {
                                              setDialogState(() {
                                                localError = 'Confirm password does not match new password.';
                                              });
                                              return;
                                            }

                                            if (newP == _oldPasswordController.text.trim()) {
                                              setDialogState(() {
                                                localError = 'New password must be different from current password.';
                                              });
                                              return;
                                            }

                                            setDialogState(() {
                                              isSubmitting = true;
                                              localError = null;
                                            });

                                            // Once they match, update system data so confirm_password becomes new login password
                                            final ok = await auth.changePassword(
                                              _oldPasswordController.text.trim(),
                                              confP,
                                            );

                                            if (!dialogCtx.mounted) return;

                                            if (ok) {
                                              setDialogState(() {
                                                isSubmitting = false;
                                                step = 3; // Success!
                                              });
                                            } else {
                                              setDialogState(() {
                                                isSubmitting = false;
                                                localError = auth.errorMessage ?? 'Password change failed.';
                                              });
                                            }
                                          },
                                    style: ElevatedButton.styleFrom(
                                      backgroundColor: AppColors.crimson,
                                      elevation: 0,
                                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                                    ),
                                    child: isSubmitting
                                        ? const SizedBox(
                                            width: 18,
                                            height: 18,
                                            child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2),
                                          )
                                        : const Text('Update Password'),
                                  ),
                                ),
                              ],
                            ),
                          ]

                          // STEP 3: Success Screen
                          else if (step == 3) ...[
                            Center(
                              child: Column(
                                children: [
                                  Container(
                                    width: 52,
                                    height: 52,
                                    decoration: BoxDecoration(
                                      color: AppColors.emeraldGreen.withValues(alpha: 0.1),
                                      shape: BoxShape.circle,
                                    ),
                                    child: const Icon(
                                      Icons.check_circle_rounded,
                                      color: AppColors.emeraldGreen,
                                      size: 34,
                                    ),
                                  ),
                                  const SizedBox(height: 14),
                                  const Text(
                                    'Password Updated!',
                                    style: TextStyle(
                                      fontSize: 16,
                                      fontWeight: FontWeight.w700,
                                      color: AppColors.textPrimary,
                                    ),
                                  ),
                                  const SizedBox(height: 8),
                                  const Text(
                                    'Your new login password has been saved in the system. Use it for your next login.',
                                    textAlign: TextAlign.center,
                                    style: TextStyle(fontSize: 12, color: AppColors.textSecondary, height: 1.4),
                                  ),
                                  const SizedBox(height: 20),
                                  SizedBox(
                                    width: double.infinity,
                                    child: ElevatedButton(
                                      onPressed: () {
                                        _oldPasswordController.clear();
                                        _newPasswordController.clear();
                                        _confirmPasswordController.clear();
                                        Navigator.pop(dialogCtx);
                                      },
                                      style: ElevatedButton.styleFrom(
                                        backgroundColor: AppColors.crimson,
                                        elevation: 0,
                                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                                      ),
                                      child: const Text('Done'),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ]

                          // STEP 4: Max Attempts Exceeded -> Direct to Admin
                          else if (step == 4) ...[
                            Center(
                              child: Column(
                                children: [
                                  Container(
                                    width: 54,
                                    height: 54,
                                    decoration: BoxDecoration(
                                      color: AppColors.crimson.withValues(alpha: 0.1),
                                      shape: BoxShape.circle,
                                    ),
                                    child: const Icon(
                                      Icons.lock_person_rounded,
                                      color: AppColors.crimson,
                                      size: 32,
                                    ),
                                  ),
                                  const SizedBox(height: 14),
                                  const Text(
                                    'Maximum Attempts Reached',
                                    style: TextStyle(
                                      fontSize: 16,
                                      fontWeight: FontWeight.w800,
                                      color: AppColors.textPrimary,
                                    ),
                                  ),
                                  const SizedBox(height: 8),
                                  const Text(
                                    'You have entered an incorrect password 6 times.',
                                    textAlign: TextAlign.center,
                                    style: TextStyle(fontSize: 12, color: AppColors.textSecondary, fontWeight: FontWeight.w600),
                                  ),
                                  const SizedBox(height: 12),
                                  Container(
                                    padding: const EdgeInsets.all(12),
                                    decoration: BoxDecoration(
                                      color: AppColors.canvas,
                                      borderRadius: BorderRadius.circular(8),
                                      border: Border.all(color: AppColors.border),
                                    ),
                                    child: Row(
                                      children: [
                                        const Icon(Icons.admin_panel_settings_rounded, size: 20, color: AppColors.primaryNavy),
                                        const SizedBox(width: 10),
                                        Expanded(
                                          child: Text(
                                            'For security, password change is locked. Please contact your $branchName administrator to reset your password.',
                                            style: const TextStyle(fontSize: 11, color: AppColors.textPrimary, height: 1.4),
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                  const SizedBox(height: 20),
                                  SizedBox(
                                    width: double.infinity,
                                    child: ElevatedButton(
                                      onPressed: () {
                                        _oldPasswordController.clear();
                                        _newPasswordController.clear();
                                        _confirmPasswordController.clear();
                                        Navigator.pop(dialogCtx);
                                      },
                                      style: ElevatedButton.styleFrom(
                                        backgroundColor: AppColors.primaryNavy,
                                        elevation: 0,
                                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                                      ),
                                      child: const Text('Contact Admin & Close'),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            );
          },
        );
      },
    );
  }

  void _handleLogout(BuildContext context) {
    showDialog(
      context: context,
      builder: (ctx) {
        return AlertDialog(
          backgroundColor: AppColors.surface,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
          title: const Text(
            'Log Out',
            style: TextStyle(fontWeight: FontWeight.w700, color: AppColors.textPrimary),
          ),
          content: const Text(
            'Are you sure you want to log out of the Driver Portal?',
            style: TextStyle(fontSize: 13, color: AppColors.textSecondary),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancel', style: TextStyle(color: AppColors.textSecondary)),
            ),
            ElevatedButton(
              onPressed: () async {
                Navigator.pop(ctx);
                // AuthWrapper watches auth.isLoggedIn and will automatically
                // redirect to LoginScreen when logout() sets it to false.
                // No manual Navigator push needed — it causes a race condition.
                await Provider.of<AuthProvider>(context, listen: false).logout();
              },
              style: ElevatedButton.styleFrom(
                backgroundColor: AppColors.crimson,
                elevation: 0,
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
              ),
              child: const Text('Log Out'),
            ),
          ],
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    final profile = auth.profile ?? {};

    final driverName = auth.driverName.isNotEmpty ? auth.driverName : 'Driver';
    final loginId = auth.loginId;
    final mobileNumber = (profile['mobile'] ?? profile['mobile_number'] ?? '').toString();
    final branchName = (profile['branch'] is String)
        ? profile['branch'] as String
        : (profile['branch']?['name'] ?? 'MUMBAI');

    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.primaryNavy,
          onRefresh: () async {
            await auth.refreshProfile();
          },
          child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
            child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Header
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
                ],
              ),
              const SizedBox(height: 20),

              // Driver Quick Summary Card
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: AppColors.surface,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppColors.border),
                ),
                child: Row(
                  children: [
                    // Monogram Avatar
                    Container(
                      width: 48,
                      height: 48,
                      decoration: const BoxDecoration(
                        color: AppColors.crimson,
                        shape: BoxShape.circle,
                      ),
                      child: Center(
                        child: Text(
                          _getInitials(driverName),
                          style: const TextStyle(
                            fontSize: 18,
                            fontWeight: FontWeight.w800,
                            color: Colors.white,
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Container(
                                width: 8,
                                height: 8,
                                decoration: const BoxDecoration(
                                  color: AppColors.emeraldGreen,
                                  shape: BoxShape.circle,
                                ),
                              ),
                              const SizedBox(width: 6),
                              Expanded(
                                child: Text(
                                  driverName,
                                  style: const TextStyle(
                                    fontSize: 16,
                                    fontWeight: FontWeight.w700,
                                    color: AppColors.textPrimary,
                                  ),
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 2),
                          Text(
                            'Driver ID: $loginId',
                            style: const TextStyle(
                              fontSize: 12,
                              color: AppColors.textSecondary,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ],
                      ),
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(
                        color: AppColors.emeraldGreen.withValues(alpha: 0.1),
                        borderRadius: BorderRadius.circular(4),
                        border: Border.all(color: AppColors.emeraldGreen.withValues(alpha: 0.3)),
                      ),
                      child: const Text(
                        'Active',
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w700,
                          color: AppColors.emeraldGreen,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 20),

              // Essential Information Table Card
              Container(
                decoration: BoxDecoration(
                  color: AppColors.surface,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppColors.border),
                ),
                child: Column(
                  children: [
                    // Header
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                      decoration: BoxDecoration(
                        color: AppColors.mutedGray,
                        borderRadius: const BorderRadius.vertical(top: Radius.circular(12)),
                        border: const Border(bottom: BorderSide(color: AppColors.border)),
                      ),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: const [
                          Text(
                            'ESSENTIAL INFORMATION',
                            style: TextStyle(
                              fontSize: 11,
                              fontWeight: FontWeight.w800,
                              color: AppColors.textSecondary,
                              letterSpacing: 0.5,
                            ),
                          ),
                          Text(
                            'Synced with Branch',
                            style: TextStyle(fontSize: 11, color: AppColors.textMuted),
                          ),
                        ],
                      ),
                    ),

                    // Information Rows (Without assigned state, with real branch)
                    _buildInfoRow('Full Name', driverName),
                    const Divider(height: 1, color: AppColors.border),
                    _buildInfoRow('Driver & Staff ID', loginId, isMonospace: true),
                    const Divider(height: 1, color: AppColors.border),
                    _buildInfoRow(
                      'Mobile Number',
                      mobileNumber.isNotEmpty ? mobileNumber : '--',
                      trailingIcon: mobileNumber.isNotEmpty ? Icons.check_circle_rounded : null,
                      trailingColor: AppColors.emeraldGreen,
                    ),
                    const Divider(height: 1, color: AppColors.border),
                    _buildInfoRow('Branch', branchName),
                    const Divider(height: 1, color: AppColors.border),
                    _buildDefaultCategoryRow(context, auth),
                  ],
                ),
              ),
              const SizedBox(height: 20),

              // Change Password Card
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: AppColors.surface,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppColors.border),
                ),
                child: Row(
                  children: [
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: AppColors.mutedGray,
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: const Icon(Icons.lock_outline, size: 20, color: AppColors.primaryNavy),
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: const [
                          Text(
                            'Change Password',
                            style: TextStyle(
                              fontSize: 14,
                              fontWeight: FontWeight.w700,
                              color: AppColors.textPrimary,
                            ),
                          ),
                          SizedBox(height: 2),
                          Text(
                            'Protect access to your logistics console',
                            style: TextStyle(fontSize: 11, color: AppColors.textMuted),
                          ),
                        ],
                      ),
                    ),
                    ElevatedButton(
                      onPressed: () => _showChangePasswordDialog(context),
                      style: ElevatedButton.styleFrom(
                        backgroundColor: AppColors.crimson,
                        elevation: 0,
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                        minimumSize: Size.zero,
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(6)),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: const [
                          Text('Change', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                          SizedBox(width: 4),
                          Icon(Icons.arrow_forward_ios_rounded, size: 10),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 24),

              // Logout Button
              SizedBox(
                width: double.infinity,
                height: 48,
                child: OutlinedButton(
                  onPressed: () => _handleLogout(context),
                  style: OutlinedButton.styleFrom(
                    foregroundColor: AppColors.crimson,
                    backgroundColor: AppColors.crimson.withValues(alpha: 0.05),
                    side: BorderSide(color: AppColors.crimson.withValues(alpha: 0.3)),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                  ),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: const [
                      Icon(Icons.logout_rounded, size: 18),
                      SizedBox(width: 8),
                      Text(
                        'Log Out of Driver Portal',
                        style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 30),
            ],
          ),
        ),
      ),
    ),
  );
}

  Widget _buildInfoRow(
    String label,
    String value, {
    bool isMonospace = false,
    IconData? trailingIcon,
    Color? trailingColor,
  }) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          Text(
            label,
            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w500, color: AppColors.textSecondary),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                Flexible(
                  child: Text(
                    value,
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                      color: AppColors.textPrimary,
                      fontFamily: isMonospace ? 'monospace' : null,
                    ),
                    textAlign: TextAlign.right,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                if (trailingIcon != null) ...[
                  const SizedBox(width: 4),
                  Icon(trailingIcon, size: 14, color: trailingColor ?? AppColors.textMuted),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildDefaultCategoryRow(BuildContext context, AuthProvider auth) {
    final defaultCategory = auth.defaultCategory;
    final att = context.watch<AttendanceProvider>();
    final hasActiveShift = att.hasOpenShift;

    return InkWell(
      onTap: () async {
        final picked = await CategoryPickerSheet.show(
          context,
          selectedCategory: defaultCategory,
          title: 'Select Default Ride Category',
        );
        if (picked != null && picked.isNotEmpty && picked != defaultCategory) {
          final success = await auth.updateDefaultCategory(picked);
          if (context.mounted) {
            if (success) {
              ScaffoldMessenger.of(context).showSnackBar(
                SnackBar(
                  content: Text(
                    hasActiveShift
                        ? 'Default category updated. Current active shift remains unchanged.'
                        : 'Default ride category updated successfully!',
                  ),
                  backgroundColor: AppColors.emeraldGreen,
                  behavior: SnackBarBehavior.floating,
                ),
              );
            } else {
              ScaffoldMessenger.of(context).showSnackBar(
                SnackBar(
                  content: Text(auth.errorMessage ?? 'Failed to update category'),
                  backgroundColor: AppColors.errorRed,
                  behavior: SnackBarBehavior.floating,
                ),
              );
            }
          }
        }
      },
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.center,
          children: [
            const Text(
              'Default Category',
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w500,
                color: AppColors.textSecondary,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  Flexible(
                    child: Text(
                      (defaultCategory != null && defaultCategory.isNotEmpty)
                          ? defaultCategory
                          : 'Not set',
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                        color: (defaultCategory != null && defaultCategory.isNotEmpty)
                            ? AppColors.primaryNavy
                            : AppColors.textMuted,
                      ),
                      textAlign: TextAlign.right,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  const SizedBox(width: 6),
                  const Icon(
                    Icons.edit_outlined,
                    size: 14,
                    color: AppColors.crimson,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
