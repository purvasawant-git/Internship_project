import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../config/app_theme.dart';
import '../providers/auth_provider.dart';
import '../widgets/category_picker_sheet.dart';

class ProfileSetupScreen extends StatefulWidget {
  final VoidCallback onSetupCompleted;

  const ProfileSetupScreen({super.key, required this.onSetupCompleted});

  @override
  State<ProfileSetupScreen> createState() => _ProfileSetupScreenState();
}

class _ProfileSetupScreenState extends State<ProfileSetupScreen> {
  int _currentStep = 1; // 1: Personal & Mobile, 2: Driving License

  // Step 1 Controllers
  late TextEditingController _nameController;
  late TextEditingController _mobileController;
  bool _isMobileConfirmed = false;

  // Step 2 Controllers
  late TextEditingController _dobController;
  late TextEditingController _dlNumberController;
  late TextEditingController _dlExpiryController;
  String? _selectedCategory;

  @override
  void initState() {
    super.initState();
    final auth = Provider.of<AuthProvider>(context, listen: false);
    _nameController = TextEditingController(text: auth.driverName);
    final initialMobile = (auth.profile?['mobile'] ?? 
                           auth.profile?['mobile_number'] ?? 
                           (auth.mobile.isNotEmpty ? auth.mobile : auth.loginId)).toString().trim();
    _mobileController = TextEditingController(text: initialMobile);
    final initialDob = (auth.profile?['dob'] ?? auth.profile?['date_of_birth'] ?? '').toString();
    final initialDl = (auth.profile?['license_number'] ?? auth.profile?['dl_number'] ?? '').toString();
    final initialExpiry = (auth.profile?['license_expiry'] ?? auth.profile?['dl_expiry'] ?? '').toString();
    final initialCat = (auth.profile?['default_category'] ?? '').toString();
    _dobController = TextEditingController(text: initialDob);
    _dlNumberController = TextEditingController(text: initialDl);
    _dlExpiryController = TextEditingController(text: initialExpiry);
    _selectedCategory = initialCat.isNotEmpty ? initialCat : null;
  }

  @override
  void dispose() {
    _nameController.dispose();
    _mobileController.dispose();
    _dobController.dispose();
    _dlNumberController.dispose();
    _dlExpiryController.dispose();
    super.dispose();
  }

  String _getInitials(String name) {
    if (name.trim().isEmpty) return 'DR';
    final parts = name.trim().split(RegExp(r'\s+'));
    if (parts.length == 1) {
      return parts[0].substring(0, parts[0].length >= 2 ? 2 : 1).toUpperCase();
    }
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }

  Future<void> _pickDateOfBirth() async {
    DateTime initial = DateTime(1990, 1, 1);
    if (_dobController.text.trim().isNotEmpty) {
      try {
        final parts = _dobController.text.trim().split('/');
        if (parts.length == 3) {
          initial = DateTime(int.parse(parts[2]), int.parse(parts[1]), int.parse(parts[0]));
        }
      } catch (_) {}
    }

    final now = DateTime.now();
    final maxDob = DateTime(now.year - 18, now.month, now.day);
    if (initial.isAfter(maxDob)) initial = maxDob;

    final DateTime? picked = await showDatePicker(
      context: context,
      initialDate: initial,
      firstDate: DateTime(1945),
      lastDate: maxDob,
      helpText: 'Select Date of Birth',
      cancelText: 'Cancel',
      confirmText: 'Select',
      builder: (context, child) {
        return Theme(
          data: Theme.of(context).copyWith(
            colorScheme: const ColorScheme.light(
              primary: AppColors.primaryNavy,
              onPrimary: Colors.white,
              onSurface: AppColors.textPrimary,
            ),
          ),
          child: child!,
        );
      },
    );

    if (picked != null) {
      final day = picked.day.toString().padLeft(2, '0');
      final month = picked.month.toString().padLeft(2, '0');
      final year = picked.year.toString();
      setState(() {
        _dobController.text = '$day/$month/$year';
      });
    }
  }

  Future<void> _pickLicenseExpiry() async {
    DateTime initial = DateTime.now().add(const Duration(days: 365 * 3));
    if (_dlExpiryController.text.trim().isNotEmpty) {
      try {
        final parts = _dlExpiryController.text.trim().split('/');
        if (parts.length == 3) {
          initial = DateTime(int.parse(parts[2]), int.parse(parts[1]), int.parse(parts[0]));
        }
      } catch (_) {}
    }

    final DateTime? picked = await showDatePicker(
      context: context,
      initialDate: initial,
      firstDate: DateTime(2000),
      lastDate: DateTime(2055),
      helpText: 'Select License Expiry Date',
      cancelText: 'Cancel',
      confirmText: 'Select',
      builder: (context, child) {
        return Theme(
          data: Theme.of(context).copyWith(
            colorScheme: const ColorScheme.light(
              primary: AppColors.primaryNavy,
              onPrimary: Colors.white,
              onSurface: AppColors.textPrimary,
            ),
          ),
          child: child!,
        );
      },
    );

    if (picked != null) {
      final day = picked.day.toString().padLeft(2, '0');
      final month = picked.month.toString().padLeft(2, '0');
      final year = picked.year.toString();
      setState(() {
        _dlExpiryController.text = '$day/$month/$year';
      });
    }
  }

  void _handleHeaderBack() {
    if (_currentStep == 2) {
      setState(() => _currentStep = 1);
    } else {
      // If on step 1, show confirmation before logging out/canceling onboarding
      showDialog(
        context: context,
        builder: (ctx) => AlertDialog(
          backgroundColor: AppColors.surface,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
          title: const Text('Exit Setup?', style: TextStyle(fontWeight: FontWeight.w700)),
          content: const Text(
            'Profile setup is required once to access shift attendance. Are you sure you want to log out?',
            style: TextStyle(fontSize: 13),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Stay', style: TextStyle(color: AppColors.textSecondary)),
            ),
            ElevatedButton(
              onPressed: () {
                Navigator.pop(ctx);
                context.read<AuthProvider>().logout();
              },
              style: ElevatedButton.styleFrom(backgroundColor: AppColors.crimson),
              child: const Text('Log Out'),
            ),
          ],
        ),
      );
    }
  }

  Future<void> _pickCategory() async {
    final picked = await CategoryPickerSheet.show(
      context,
      selectedCategory: _selectedCategory,
      title: 'Select Default Ride Category',
    );
    if (picked != null) {
      setState(() {
        _selectedCategory = picked;
      });
    }
  }

  void _submitOnboarding() {
    if (!_isMobileConfirmed) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Please authenticate your registered mobile number first.'),
          backgroundColor: AppColors.crimson,
        ),
      );
      setState(() => _currentStep = 1);
      return;
    }

    final dob = _dobController.text.trim();
    final dl = _dlNumberController.text.trim();
    final expiry = _dlExpiryController.text.trim();

    if (dob.isEmpty || dl.isEmpty || expiry.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Please complete all license fields.'),
          backgroundColor: AppColors.crimson,
        ),
      );
      return;
    }

    if (_selectedCategory == null || _selectedCategory!.trim().isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Please select your Default Ride Category.'),
          backgroundColor: AppColors.crimson,
        ),
      );
      return;
    }

    _showProfileConfirmationDialog();
  }

  // Pop-up 1: Confirmation of Profile
  void _showProfileConfirmationDialog() {
    final auth = context.read<AuthProvider>();
    final driverName = _nameController.text.trim().isNotEmpty
        ? _nameController.text.trim()
        : (auth.driverName.isNotEmpty ? auth.driverName : 'Driver');
    final loginId = auth.loginId;
    final mobile = _mobileController.text.trim();
    final branchName = (auth.profile?['branch'] is String)
        ? auth.profile!['branch'] as String
        : (auth.profile?['branch']?['name'] ?? 'MUMBAI HQ');
    final dob = _dobController.text.trim();
    final dl = _dlNumberController.text.trim();
    final expiry = _dlExpiryController.text.trim();

    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (confirmCtx) => Dialog(
        backgroundColor: AppColors.surface,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        insetPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 24),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    // Title Header
                    Row(
                      children: [
                        Container(
                          width: 40,
                          height: 40,
                          decoration: BoxDecoration(
                            color: AppColors.emeraldGreen.withValues(alpha: 0.12),
                            shape: BoxShape.circle,
                          ),
                          child: const Icon(
                            Icons.assignment_turned_in_rounded,
                            color: AppColors.emeraldGreen,
                            size: 24,
                          ),
                        ),
                        const SizedBox(width: 12),
                        const Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                'Confirm Profile Details',
                                style: TextStyle(
                                  fontSize: 16,
                                  fontWeight: FontWeight.w800,
                                  color: AppColors.primaryNavy,
                                ),
                              ),
                              SizedBox(height: 2),
                              Text(
                                'Please verify your information carefully',
                                style: TextStyle(
                                  fontSize: 11,
                                  color: AppColors.textSecondary,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 16),

                    // Information Card Table
                    Container(
                      decoration: BoxDecoration(
                        color: AppColors.mutedGray,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: AppColors.border),
                      ),
                      child: Column(
                        children: [
                          _buildConfirmRow('Full Name', driverName),
                          const Divider(height: 1, color: AppColors.border),
                          _buildConfirmRow('Driver ID', loginId),
                          const Divider(height: 1, color: AppColors.border),
                          _buildConfirmRow('Mobile No.', mobile, statusBadge: _isMobileConfirmed ? 'Active' : null),
                          const Divider(height: 1, color: AppColors.border),
                          _buildConfirmRow('Branch', branchName),
                          const Divider(height: 1, color: AppColors.border),
                          _buildConfirmRow('Date of Birth', dob),
                          const Divider(height: 1, color: AppColors.border),
                          _buildConfirmRow('Driving License', dl),
                          const Divider(height: 1, color: AppColors.border),
                          _buildConfirmRow('License Expiry', expiry),
                          const Divider(height: 1, color: AppColors.border),
                          _buildConfirmRow('Default Category', _selectedCategory ?? '--'),
                        ],
                      ),
                    ),
                    const SizedBox(height: 14),

                    // Next Step Notice
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                      decoration: BoxDecoration(
                        color: AppColors.primaryNavy.withValues(alpha: 0.05),
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.shield_rounded, size: 16, color: AppColors.primaryNavy),
                          const SizedBox(width: 8),
                          const Expanded(
                            child: Text(
                              'Next: Set your new permanent password to access daily attendance.',
                              style: TextStyle(
                                fontSize: 11,
                                fontWeight: FontWeight.w500,
                                color: AppColors.primaryNavy,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 18),

                    // Action Buttons
                    Row(
                      children: [
                        Expanded(
                          flex: 2,
                          child: OutlinedButton(
                            onPressed: () => Navigator.pop(confirmCtx),
                            style: OutlinedButton.styleFrom(
                              side: const BorderSide(color: AppColors.border),
                              foregroundColor: AppColors.textSecondary,
                              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                            ),
                            child: const Text('Edit', style: TextStyle(fontWeight: FontWeight.w600)),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          flex: 3,
                          child: ElevatedButton(
                            onPressed: () {
                              Navigator.pop(confirmCtx);
                              _showResetPasswordDialog();
                            },
                            style: ElevatedButton.styleFrom(
                              backgroundColor: AppColors.crimson,
                              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                            ),
                            child: const Row(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: [
                                Text('Confirm Profile', style: TextStyle(fontWeight: FontWeight.w700)),
                                SizedBox(width: 4),
                                Icon(Icons.arrow_forward_rounded, size: 16),
                              ],
                            ),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildConfirmRow(String label, String value, {String? statusBadge}) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(
            label,
            style: const TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.w600,
              color: AppColors.textSecondary,
            ),
          ),
          const SizedBox(width: 8),
          Flexible(
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Flexible(
                  child: Text(
                    value,
                    style: const TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                      color: AppColors.textPrimary,
                    ),
                    overflow: TextOverflow.ellipsis,
                    textAlign: TextAlign.right,
                  ),
                ),
                if (statusBadge != null) ...[
                  const SizedBox(width: 6),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1.5),
                    decoration: BoxDecoration(
                      color: AppColors.emeraldGreen.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(4),
                    ),
                    child: Text(
                      statusBadge,
                      style: const TextStyle(
                        fontSize: 9.5,
                        fontWeight: FontWeight.w700,
                        color: AppColors.emeraldGreen,
                      ),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  // Pop-up 2: Reset Password (New Password & Confirm Password)
  void _showResetPasswordDialog() {
    final newPasswordController = TextEditingController();
    final confirmPasswordController = TextEditingController();
    bool obscureNew = true;
    bool obscureConfirm = true;
    bool isSaving = false;
    String? localError;

    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (ctx) {
        return StatefulBuilder(
          builder: (dialogCtx, setDialogState) {
            return Dialog(
              backgroundColor: AppColors.surface,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
              insetPadding: const EdgeInsets.symmetric(horizontal: 20),
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Padding(
                      padding: const EdgeInsets.all(20),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          // Header
                          Row(
                            children: [
                              Container(
                                width: 40,
                                height: 40,
                                decoration: BoxDecoration(
                                  color: AppColors.crimson.withValues(alpha: 0.1),
                                  shape: BoxShape.circle,
                                ),
                                child: const Icon(
                                  Icons.lock_reset_rounded,
                                  color: AppColors.crimson,
                                  size: 24,
                                ),
                              ),
                              const SizedBox(width: 12),
                              const Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      'Reset Password',
                                      style: TextStyle(
                                        fontSize: 16,
                                        fontWeight: FontWeight.w800,
                                        color: AppColors.primaryNavy,
                                      ),
                                    ),
                                    SizedBox(height: 2),
                                    Text(
                                      'Set your permanent login password',
                                      style: TextStyle(
                                        fontSize: 11,
                                        color: AppColors.textSecondary,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 18),

                          // New Password Field
                          const Text(
                            'New Password',
                            style: TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                              color: AppColors.textSecondary,
                            ),
                          ),
                          const SizedBox(height: 6),
                          TextField(
                            controller: newPasswordController,
                            obscureText: obscureNew,
                            decoration: InputDecoration(
                              hintText: 'Enter new password (min. 8 characters)',
                              prefixIcon: const Icon(Icons.lock_outline_rounded, size: 18, color: AppColors.textMuted),
                              suffixIcon: IconButton(
                                icon: Icon(
                                  obscureNew ? Icons.visibility_off : Icons.visibility,
                                  size: 18,
                                  color: AppColors.textMuted,
                                ),
                                onPressed: () {
                                  setDialogState(() => obscureNew = !obscureNew);
                                },
                              ),
                            ),
                          ),
                          const SizedBox(height: 14),

                          // Confirm Password Field
                          const Text(
                            'Confirm Password',
                            style: TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                              color: AppColors.textSecondary,
                            ),
                          ),
                          const SizedBox(height: 6),
                          TextField(
                            controller: confirmPasswordController,
                            obscureText: obscureConfirm,
                            decoration: InputDecoration(
                              hintText: 'Re-enter new password',
                              prefixIcon: const Icon(Icons.lock_outline_rounded, size: 18, color: AppColors.textMuted),
                              suffixIcon: IconButton(
                                icon: Icon(
                                  obscureConfirm ? Icons.visibility_off : Icons.visibility,
                                  size: 18,
                                  color: AppColors.textMuted,
                                ),
                                onPressed: () {
                                  setDialogState(() => obscureConfirm = !obscureConfirm);
                                },
                              ),
                            ),
                          ),

                          // Password Requirement Notice
                          const SizedBox(height: 10),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                            decoration: BoxDecoration(
                              color: AppColors.mutedGray,
                              borderRadius: BorderRadius.circular(6),
                            ),
                            child: const Row(
                              children: [
                                Icon(Icons.info_outline, size: 14, color: AppColors.textSecondary),
                                SizedBox(width: 6),
                                Expanded(
                                  child: Text(
                                    'Minimum 8 characters with at least 1 number.',
                                    style: TextStyle(fontSize: 11, color: AppColors.textSecondary),
                                  ),
                                ),
                              ],
                            ),
                          ),

                          // Error Display
                          if (localError != null) ...[
                            const SizedBox(height: 10),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                              decoration: BoxDecoration(
                                color: AppColors.errorRed.withValues(alpha: 0.08),
                                borderRadius: BorderRadius.circular(6),
                                border: Border.all(color: AppColors.errorRed.withValues(alpha: 0.3)),
                              ),
                              child: Row(
                                children: [
                                  const Icon(Icons.error_outline_rounded, size: 16, color: AppColors.errorRed),
                                  const SizedBox(width: 8),
                                  Expanded(
                                    child: Text(
                                      localError!,
                                      style: const TextStyle(
                                        fontSize: 11.5,
                                        color: AppColors.errorRed,
                                        fontWeight: FontWeight.w600,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                          const SizedBox(height: 20),

                          // Save Password & Punch In Button
                          SizedBox(
                            width: double.infinity,
                            height: 48,
                            child: ElevatedButton(
                              onPressed: isSaving
                                  ? null
                                  : () async {
                                      final newPass = newPasswordController.text.trim();
                                      final confPass = confirmPasswordController.text.trim();

                                      if (newPass.length < 8) {
                                        setDialogState(() {
                                          localError = 'Password must be at least 8 characters long.';
                                        });
                                        return;
                                      }

                                      if (!newPass.contains(RegExp(r'[0-9]'))) {
                                        setDialogState(() {
                                          localError = 'Password must contain at least 1 number.';
                                        });
                                        return;
                                      }

                                      if (newPass != confPass) {
                                        setDialogState(() {
                                          localError = 'Confirm password does not match new password.';
                                        });
                                        return;
                                      }

                                      setDialogState(() {
                                        isSaving = true;
                                        localError = null;
                                      });

                                      final auth = context.read<AuthProvider>();
                                      final nav = Navigator.of(dialogCtx, rootNavigator: true);

                                      // 1. Save profile details (without premature notifyListeners)
                                      final profileSaved = await auth.completeProfileSetup(
                                        fullName: _nameController.text.trim(),
                                        mobile: _mobileController.text.trim(),
                                        dob: _dobController.text.trim(),
                                        dlNumber: _dlNumberController.text.trim(),
                                        dlExpiry: _dlExpiryController.text.trim(),
                                        defaultCategory: _selectedCategory ?? '',
                                        notify: false,
                                      );

                                      if (!profileSaved) {
                                        if (dialogCtx.mounted) {
                                          setDialogState(() {
                                            isSaving = false;
                                            localError = auth.errorMessage ?? 'Failed to save profile details. Please try again.';
                                          });
                                        }
                                        return;
                                      }

                                      // 2. Set new password via backend first-login-password endpoint
                                      final success = await auth.firstLoginResetPassword(newPass);

                                      if (success) {
                                        if (nav.canPop()) {
                                          nav.pop();
                                        }
                                        widget.onSetupCompleted();
                                      } else {
                                        if (dialogCtx.mounted) {
                                          setDialogState(() {
                                            isSaving = false;
                                            localError = auth.errorMessage ?? 'Failed to update password. Please try again.';
                                          });
                                        }
                                      }
                                    },
                              style: ElevatedButton.styleFrom(
                                backgroundColor: AppColors.crimson,
                                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                              ),
                              child: isSaving
                                  ? const SizedBox(
                                      width: 20,
                                      height: 20,
                                      child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                                    )
                                  : const Row(
                                      mainAxisAlignment: MainAxisAlignment.center,
                                      children: [
                                        Text(
                                          'Save Password & Punch In',
                                          style: TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
                                        ),
                                        SizedBox(width: 6),
                                        Icon(Icons.arrow_forward_rounded, size: 16),
                                      ],
                                    ),
                            ),
                          ),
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

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    final driverName = _nameController.text.isNotEmpty ? _nameController.text : (auth.driverName.isNotEmpty ? auth.driverName : 'Driver');
    final loginId = auth.loginId;
    final branchName = (auth.profile?['branch'] is String)
        ? auth.profile!['branch'] as String
        : (auth.profile?['branch']?['name'] ?? 'MUMBAI HQ');

    final reactiveMobile = (auth.profile?['mobile'] ?? 
                            auth.profile?['mobile_number'] ?? 
                            (auth.mobile.isNotEmpty ? auth.mobile : auth.loginId)).toString().trim();
    if (_mobileController.text.trim().isEmpty && reactiveMobile.isNotEmpty) {
      _mobileController.text = reactiveMobile;
    }
    if (_nameController.text.trim().isEmpty && auth.driverName.isNotEmpty) {
      _nameController.text = auth.driverName;
    }

    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        child: Column(
          children: [
            // Top App Brand Bar with Back Button
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
              decoration: const BoxDecoration(
                color: AppColors.surface,
                border: Border(bottom: BorderSide(color: AppColors.border)),
              ),
              child: Row(
                children: [
                  InkWell(
                    onTap: _handleHeaderBack,
                    borderRadius: BorderRadius.circular(8),
                    child: Container(
                      width: 34,
                      height: 34,
                      decoration: BoxDecoration(
                        color: AppColors.mutedGray,
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: AppColors.border),
                      ),
                      child: const Icon(
                        Icons.arrow_back_rounded,
                        size: 20,
                        color: AppColors.primaryNavy,
                      ),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Image.asset(
                    'assets/images/autoriders_logo.png',
                    height: 30,
                    fit: BoxFit.contain,
                    errorBuilder: (context, error, stackTrace) => const Icon(
                      Icons.directions_car_rounded,
                      color: AppColors.crimson,
                      size: 24,
                    ),
                  ),
                  const SizedBox(width: 10),
                  const Expanded(
                    child: Text(
                      'AUTORIDERS INTERNATIONAL LTD.',
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 0.3,
                        color: AppColors.primaryNavy,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ],
              ),
            ),

            // Scrollable Content
            Expanded(
              child: SingleChildScrollView(
                padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    // Driver Identifier (Frameless clean layout without box or Mumbai HQ pill)
                    Row(
                      children: [
                        Container(
                          width: 44,
                          height: 44,
                          decoration: const BoxDecoration(
                            color: AppColors.crimson,
                            shape: BoxShape.circle,
                          ),
                          child: Center(
                            child: Text(
                              _getInitials(driverName),
                              style: const TextStyle(
                                fontSize: 15,
                                fontWeight: FontWeight.w800,
                                color: Colors.white,
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Text(
                                    driverName,
                                    style: const TextStyle(
                                      fontSize: 15,
                                      fontWeight: FontWeight.w700,
                                      color: AppColors.textPrimary,
                                    ),
                                  ),
                                  const SizedBox(width: 4),
                                  const Icon(
                                    Icons.verified_rounded,
                                    size: 16,
                                    color: AppColors.emeraldGreen,
                                  ),
                                ],
                              ),
                              const SizedBox(height: 2),
                              Text(
                                'Driver ID: $loginId',
                                style: const TextStyle(
                                  fontSize: 12,
                                  fontWeight: FontWeight.w600,
                                  color: AppColors.textSecondary,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 16),

                    // Step Switcher Tabs (Pills)
                    Container(
                      padding: const EdgeInsets.all(4),
                      decoration: BoxDecoration(
                        color: AppColors.mutedGray,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: AppColors.border),
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: InkWell(
                              onTap: () => setState(() => _currentStep = 1),
                              borderRadius: BorderRadius.circular(7),
                              child: Container(
                                padding: const EdgeInsets.symmetric(vertical: 9),
                                decoration: BoxDecoration(
                                  color: _currentStep == 1 ? AppColors.surface : Colors.transparent,
                                  borderRadius: BorderRadius.circular(7),
                                  boxShadow: _currentStep == 1
                                      ? [BoxShadow(color: Colors.black.withValues(alpha: 0.05), blurRadius: 3)]
                                      : null,
                                ),
                                child: Text(
                                  'Step 1: Personal Info',
                                  textAlign: TextAlign.center,
                                  style: TextStyle(
                                    fontSize: 12,
                                    fontWeight: FontWeight.w700,
                                    color: _currentStep == 1 ? AppColors.primaryNavy : AppColors.textSecondary,
                                  ),
                                ),
                              ),
                            ),
                          ),
                          const SizedBox(width: 6),
                          Expanded(
                            child: InkWell(
                              onTap: () {
                                if (!_isMobileConfirmed) {
                                  ScaffoldMessenger.of(context).hideCurrentSnackBar();
                                  ScaffoldMessenger.of(context).showSnackBar(
                                    const SnackBar(
                                      content: Text('Please authenticate your registered mobile number first to proceed to Step 2.'),
                                      backgroundColor: AppColors.primaryNavy,
                                      duration: Duration(seconds: 2),
                                    ),
                                  );
                                  return;
                                }
                                setState(() => _currentStep = 2);
                              },
                              borderRadius: BorderRadius.circular(7),
                              child: Container(
                                padding: const EdgeInsets.symmetric(vertical: 9),
                                decoration: BoxDecoration(
                                  color: _currentStep == 2 ? AppColors.surface : Colors.transparent,
                                  borderRadius: BorderRadius.circular(7),
                                  boxShadow: _currentStep == 2
                                      ? [BoxShadow(color: Colors.black.withValues(alpha: 0.05), blurRadius: 3)]
                                      : null,
                                ),
                                child: Row(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  children: [
                                    if (!_isMobileConfirmed && _currentStep == 1) ...[
                                      const Icon(Icons.lock_outline_rounded, size: 13, color: AppColors.textMuted),
                                      const SizedBox(width: 4),
                                    ],
                                    Text(
                                      'Step 2: Driving License',
                                      textAlign: TextAlign.center,
                                      style: TextStyle(
                                        fontSize: 12,
                                        fontWeight: FontWeight.w700,
                                        color: _currentStep == 2
                                            ? AppColors.primaryNavy
                                            : (_isMobileConfirmed ? AppColors.textSecondary : AppColors.textMuted),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 20),

                    // ==============================================
                    // STEP 1: PERSONAL & MOBILE DETAILS
                    // ==============================================
                    if (_currentStep == 1) ...[
                      // Account Information Title Bar (No card box)
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Row(
                            children: const [
                              Icon(Icons.badge_outlined, size: 16, color: AppColors.crimson),
                              SizedBox(width: 6),
                              Text(
                                'ACCOUNT INFORMATION',
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w800,
                                  letterSpacing: 0.5,
                                  color: AppColors.textSecondary,
                                ),
                              ),
                            ],
                          ),
                          const Text(
                            'read only section',
                            style: TextStyle(fontSize: 11, color: AppColors.textMuted, fontWeight: FontWeight.w600),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),

                      // Staff Code
                      const Text(
                        'Driver Staff Code / Login ID',
                        style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.textSecondary),
                      ),
                      const SizedBox(height: 6),
                      TextField(
                        controller: TextEditingController(text: loginId),
                        readOnly: true,
                        style: const TextStyle(fontWeight: FontWeight.w700, letterSpacing: 0.5),
                        decoration: const InputDecoration(
                          prefixIcon: Icon(Icons.badge_outlined, size: 19, color: AppColors.textMuted),
                        ),
                      ),
                      const SizedBox(height: 14),

                      // Full Legal Name (Locked / Read-Only as requested by lead)
                      const Text(
                        'Full Legal Name',
                        style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.textSecondary),
                      ),
                      const SizedBox(height: 6),
                      TextField(
                        controller: _nameController,
                        readOnly: true,
                        style: const TextStyle(fontWeight: FontWeight.w600),
                        decoration: const InputDecoration(
                          prefixIcon: Icon(Icons.person_outline_rounded, size: 19, color: AppColors.textMuted),
                        ),
                      ),
                      const SizedBox(height: 14),

                      // Operational Branch
                      const Text(
                        'Operational Branch',
                        style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.textSecondary),
                      ),
                      const SizedBox(height: 6),
                      TextField(
                        controller: TextEditingController(text: branchName),
                        readOnly: true,
                        decoration: const InputDecoration(),
                      ),
                      const SizedBox(height: 20),

                      // Verified Contact Title (No card box)
                      Row(
                        children: const [
                          Icon(Icons.call_outlined, size: 16, color: AppColors.emeraldGreen),
                          SizedBox(width: 6),
                          Text(
                            'VERIFIED CONTACT NUMBER',
                            style: TextStyle(
                              fontSize: 11,
                              fontWeight: FontWeight.w800,
                              letterSpacing: 0.5,
                              color: AppColors.textSecondary,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),

                      // Mobile Number (Locked / Read-Only from company records)
                      const Text(
                        'Registered Mobile Number',
                        style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.textSecondary),
                      ),
                      const SizedBox(height: 6),
                      TextField(
                        controller: _mobileController,
                        readOnly: true,
                        style: const TextStyle(fontWeight: FontWeight.w600, letterSpacing: 0.3),
                        decoration: const InputDecoration(
                          prefixIcon: Icon(Icons.phone_android_rounded, size: 19, color: AppColors.textMuted),
                        ),
                      ),
                      const SizedBox(height: 14),

                      // Authentication Checkbox (Tickable by driver to guarantee number belongs to them and is active)
                      InkWell(
                        onTap: () => setState(() => _isMobileConfirmed = !_isMobileConfirmed),
                        borderRadius: BorderRadius.circular(10),
                        child: Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: _isMobileConfirmed
                                ? AppColors.emeraldGreen.withValues(alpha: 0.06)
                                : AppColors.mutedGray,
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(
                              color: _isMobileConfirmed
                                  ? AppColors.emeraldGreen.withValues(alpha: 0.3)
                                  : AppColors.border,
                            ),
                          ),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              SizedBox(
                                width: 22,
                                height: 22,
                                child: Checkbox(
                                  value: _isMobileConfirmed,
                                  activeColor: AppColors.emeraldGreen,
                                  onChanged: (v) => setState(() => _isMobileConfirmed = v ?? false),
                                ),
                              ),
                              const SizedBox(width: 10),
                              const Expanded(
                                child: Text(
                                  'I authenticate and guarantee that this registered mobile number belongs to me and is active for company communication and daily attendance.',
                                  style: TextStyle(fontSize: 12, color: AppColors.textSecondary, height: 1.4),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 24),

                      // Proceed to Step 2 Button
                      SizedBox(
                        width: double.infinity,
                        height: 52,
                        child: ElevatedButton(
                          onPressed: _isMobileConfirmed
                              ? () => setState(() => _currentStep = 2)
                              : null,
                          style: ElevatedButton.styleFrom(
                            backgroundColor: AppColors.crimson,
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                            elevation: 1,
                          ),
                          child: const Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Text('Proceed to Step 2: Driving License', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
                              SizedBox(width: 8),
                              Icon(Icons.arrow_forward_rounded, size: 20),
                            ],
                          ),
                        ),
                      ),
                    ]

                    // ==============================================
                    // STEP 2: DRIVING LICENSE & DOB
                    // ==============================================
                    else if (_currentStep == 2) ...[
                      // Clean seamless fields (Curved box & RTO verified header removed)
                      const Row(
                        children: [
                          Text(
                            'Date of Birth (as per License) ',
                            style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.textSecondary),
                          ),
                          Text('*', style: TextStyle(color: AppColors.crimson, fontWeight: FontWeight.w700)),
                        ],
                      ),
                      const SizedBox(height: 6),
                      TextField(
                        controller: _dobController,
                        readOnly: true,
                        onTap: _pickDateOfBirth,
                        decoration: InputDecoration(
                          hintText: 'Select Date of Birth (DD/MM/YYYY)',
                          prefixIcon: IconButton(
                            icon: const Icon(Icons.calendar_month_rounded, size: 20, color: AppColors.primaryNavy),
                            onPressed: _pickDateOfBirth,
                          ),
                          suffixIcon: const Icon(Icons.arrow_drop_down, color: AppColors.textMuted),
                        ),
                      ),
                      const SizedBox(height: 14),

                      // Commercial Driving License No.
                      const Row(
                        children: [
                          Text(
                            'Commercial Driving License No. (DL) ',
                            style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.textSecondary),
                          ),
                          Text('*', style: TextStyle(color: AppColors.crimson, fontWeight: FontWeight.w700)),
                        ],
                      ),
                      const SizedBox(height: 6),
                      TextField(
                        controller: _dlNumberController,
                        style: const TextStyle(fontWeight: FontWeight.w700, letterSpacing: 0.5),
                        decoration: const InputDecoration(
                          hintText: 'MH-02-YYYY-NNNNNNN',
                          prefixIcon: Icon(Icons.credit_card_rounded, size: 19, color: AppColors.textMuted),
                        ),
                      ),
                      const SizedBox(height: 14),

                      // License Expiry Date
                      const Row(
                        children: [
                          Text(
                            'License Expiry Date ',
                            style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.textSecondary),
                          ),
                          Text('*', style: TextStyle(color: AppColors.crimson, fontWeight: FontWeight.w700)),
                        ],
                      ),
                      const SizedBox(height: 6),
                      TextField(
                        controller: _dlExpiryController,
                        readOnly: true,
                        onTap: _pickLicenseExpiry,
                        decoration: InputDecoration(
                          hintText: 'Select Expiry Date (DD/MM/YYYY)',
                          prefixIcon: IconButton(
                            icon: const Icon(Icons.event_available_rounded, size: 20, color: AppColors.primaryNavy),
                            onPressed: _pickLicenseExpiry,
                          ),
                          suffixIcon: const Icon(Icons.arrow_drop_down, color: AppColors.textMuted),
                        ),
                      ),
                      const SizedBox(height: 16),

                      // Default Ride Category
                      const Row(
                        children: [
                          Text(
                            'Default Ride Category ',
                            style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.textSecondary),
                          ),
                          Text('*', style: TextStyle(color: AppColors.crimson, fontWeight: FontWeight.w700)),
                        ],
                      ),
                      const SizedBox(height: 6),
                      InkWell(
                        onTap: _pickCategory,
                        borderRadius: BorderRadius.circular(10),
                        child: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 14),
                          decoration: BoxDecoration(
                            color: AppColors.surface,
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(color: AppColors.border),
                          ),
                          child: Row(
                            children: [
                              const Icon(Icons.category_outlined, size: 20, color: AppColors.primaryNavy),
                              const SizedBox(width: 10),
                              Expanded(
                                child: Text(
                                  _selectedCategory ?? 'Select Default Ride Category',
                                  style: TextStyle(
                                    fontSize: 14,
                                    fontWeight: _selectedCategory != null ? FontWeight.w600 : FontWeight.w400,
                                    color: _selectedCategory != null ? AppColors.textPrimary : AppColors.textMuted,
                                  ),
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                              const Icon(Icons.arrow_drop_down, color: AppColors.textMuted),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 16),

                      // Plain Clean One-Time Record Notice
                      Row(
                        children: const [
                          Icon(Icons.info_outline_rounded, size: 16, color: AppColors.primaryNavy),
                          SizedBox(width: 8),
                          Expanded(
                            child: Text.rich(
                              TextSpan(
                                text: 'One-Time Setup: ',
                                style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.primaryNavy),
                                children: [
                                  TextSpan(
                                    text: 'This information is recorded once. You will not be asked for profile setup on subsequent logins.',
                                    style: TextStyle(fontWeight: FontWeight.normal, color: AppColors.textSecondary),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 24),

                      // Submit Profile Button
                      SizedBox(
                        width: double.infinity,
                        height: 52,
                        child: ElevatedButton(
                          onPressed: _submitOnboarding,
                          style: ElevatedButton.styleFrom(
                            backgroundColor: AppColors.crimson,
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                            elevation: 1,
                          ),
                          child: const Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Text('Submit Profile & Continue', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
                              SizedBox(width: 8),
                              Icon(Icons.arrow_forward_rounded, size: 20),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
