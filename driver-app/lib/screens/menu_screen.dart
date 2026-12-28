import 'package:flutter/material.dart';
import '../config/app_theme.dart';
import '../widgets/app_brand_header.dart';
import 'daily_expenses_screen.dart';
import 'expense_records_screen.dart';
import 'leave_records_screen.dart';
import 'records_screen.dart';
import 'request_leave_screen.dart';

class MenuScreen extends StatelessWidget {
  const MenuScreen({super.key});

  void _push(BuildContext context, Widget page) {
    Navigator.of(context).push(
      MaterialPageRoute(builder: (_) => page),
    );
  }

  @override
  Widget build(BuildContext context) {
    final items = [
      _MenuTileData(
        title: 'Duty Records',
        icon: Icons.schedule_rounded,
        onTap: () => _push(context, const RecordsScreen()),
      ),
      _MenuTileData(
        title: 'Leave Records',
        icon: Icons.event_available_outlined,
        onTap: () => _push(context, const LeaveRecordsScreen()),
      ),
      _MenuTileData(
        title: 'Request Leave',
        icon: Icons.post_add_outlined,
        onTap: () => _push(context, const RequestLeaveScreen()),
      ),
      _MenuTileData(
        title: 'Daily Expenses',
        icon: Icons.account_balance_wallet_outlined,
        onTap: () => _push(context, const DailyExpensesScreen()),
      ),
      _MenuTileData(
        title: 'Expense Records',
        icon: Icons.receipt_long_outlined,
        onTap: () => _push(context, const ExpenseRecordsScreen()),
      ),
    ];

    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const AppBrandHeader(),
              const SizedBox(height: 16),
              const Text(
                'Menu',
                style: TextStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.w800,
                  color: AppColors.primaryNavy,
                  letterSpacing: -0.5,
                ),
              ),
              const SizedBox(height: 18),
              GridView.builder(
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                itemCount: items.length,
                gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                  crossAxisCount: 2,
                  crossAxisSpacing: 14,
                  mainAxisSpacing: 14,
                  childAspectRatio: 1.18,
                ),
                itemBuilder: (context, index) {
                  return _MenuGridCard(item: items[index]);
                },
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _MenuTileData {
  final String title;
  final IconData icon;
  final VoidCallback onTap;

  const _MenuTileData({
    required this.title,
    required this.icon,
    required this.onTap,
  });
}

class _MenuGridCard extends StatelessWidget {
  final _MenuTileData item;

  const _MenuGridCard({required this.item});

  @override
  Widget build(BuildContext context) {
    return Material(
      color: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.zero,
        side: BorderSide(color: AppColors.border, width: 1),
      ),
      child: InkWell(
        onTap: item.onTap,
        borderRadius: BorderRadius.zero,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 18),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              Icon(
                item.icon,
                size: 32,
                color: AppColors.crimson,
              ),
              const SizedBox(height: 12),
              Text(
                item.title,
                textAlign: TextAlign.center,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.w700,
                  color: AppColors.textPrimary,
                  letterSpacing: -0.2,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
