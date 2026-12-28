import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import '../config/app_theme.dart';
import '../services/api_service.dart';
import '../widgets/app_brand_header.dart';

class ExpenseRecordItem {
  final String id;
  final String claimCode;
  final String expenseType;
  final String billDate;
  final String description;
  final double claimedAmount;
  final double? approvedAmount;
  final String status; // PENDING | APPROVED | PAID | REJECTED

  const ExpenseRecordItem({
    required this.id,
    required this.claimCode,
    required this.expenseType,
    required this.billDate,
    required this.description,
    required this.claimedAmount,
    this.approvedAmount,
    required this.status,
  });

  factory ExpenseRecordItem.fromJson(Map<String, dynamic> json) {
    final rawType = (json['expense_type'] ?? 'OTHER').toString().toUpperCase();
    final typeLabel = switch (rawType) {
      'FUEL' => 'Fuel',
      'TOLL' => 'Toll',
      'PARKING' => 'Parking',
      _ => 'Other',
    };

    final rawStatus = (json['status'] ?? 'PENDING').toString().toUpperCase();
    final statusLabel = switch (rawStatus) {
      'APPROVED' => 'Approved',
      'PAID' => 'Paid',
      'REJECTED' => 'Rejected',
      _ => 'Pending',
    };

    return ExpenseRecordItem(
      id: (json['id'] ?? '').toString(),
      claimCode: (json['claim_code'] ?? '').toString(),
      expenseType: typeLabel,
      billDate: _formatDate((json['bill_date'] ?? '').toString()),
      description: (json['description'] ?? '').toString(),
      claimedAmount: double.tryParse(json['claimed_amount']?.toString() ?? '0') ?? 0,
      approvedAmount: json['approved_amount'] != null
          ? double.tryParse(json['approved_amount'].toString())
          : null,
      status: statusLabel,
    );
  }

  static String _formatDate(String iso) {
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    try {
      final dt = DateTime.parse(iso);
      return '${dt.day} ${months[dt.month - 1]} ${dt.year}';
    } catch (_) {
      return iso;
    }
  }
}

class ExpenseRecordsScreen extends StatefulWidget {
  const ExpenseRecordsScreen({super.key});

  @override
  State<ExpenseRecordsScreen> createState() => _ExpenseRecordsScreenState();
}

class _ExpenseRecordsScreenState extends State<ExpenseRecordsScreen> {
  final ApiService _api = ApiService();
  String _selectedFilter = 'All';
  bool _isLoading = true;
  String? _error;
  List<ExpenseRecordItem> _records = [];

  @override
  void initState() {
    super.initState();
    _fetchExpenses();
  }

  Future<void> _fetchExpenses() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });
    try {
      final res = await _api.dio.get('/v1/driver/expenses');
      if (res.statusCode == 200 && res.data is List) {
        final items = (res.data as List)
            .whereType<Map<String, dynamic>>()
            .map(ExpenseRecordItem.fromJson)
            .toList();
        if (mounted) {
          setState(() {
            _records = items;
            _isLoading = false;
          });
        }
        return;
      }
    } on DioException catch (e) {
      _error = ApiService.friendlyError(e);
    } catch (_) {
      _error = 'Failed to load expense records.';
    }
    if (mounted) {
      setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final pendingCount = _records.where((r) => r.status == 'Pending').length;
    final approvedCount = _records.where((r) => r.status == 'Approved' || r.status == 'Paid').length;
    final rejectedCount = _records.where((r) => r.status == 'Rejected').length;

    final filtered = _selectedFilter == 'All'
        ? _records
        : _records.where((r) {
            if (_selectedFilter == 'Approved') {
              return r.status == 'Approved' || r.status == 'Paid';
            }
            return r.status == _selectedFilter;
          }).toList();

    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.primaryNavy,
          onRefresh: _fetchExpenses,
          child: CustomScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            slivers: [
              SliverPadding(
                padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
                sliver: SliverList(
                  delegate: SliverChildListDelegate([
                    const AppBrandHeader(),
                    const SizedBox(height: 16),
                    Row(
                      children: [
                        InkWell(
                          onTap: () => Navigator.of(context).pop(),
                          child: const Padding(
                            padding: EdgeInsets.only(right: 10, top: 4, bottom: 4),
                            child: Icon(
                              Icons.arrow_back_ios_new_rounded,
                              size: 18,
                              color: AppColors.primaryNavy,
                            ),
                          ),
                        ),
                        const Text(
                          'Expense Records',
                          style: TextStyle(
                            fontSize: 22,
                            fontWeight: FontWeight.w800,
                            color: AppColors.primaryNavy,
                            letterSpacing: -0.5,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 16),
                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: Row(
                        children: [
                          _buildFilterTab('All', 'All Claims (${_records.length})'),
                          const SizedBox(width: 8),
                          _buildFilterTab('Pending', 'Pending ($pendingCount)'),
                          const SizedBox(width: 8),
                          _buildFilterTab('Approved', 'Approved ($approvedCount)'),
                          const SizedBox(width: 8),
                          _buildFilterTab('Rejected', 'Rejected ($rejectedCount)'),
                        ],
                      ),
                    ),
                    const SizedBox(height: 10),
                    Align(
                      alignment: Alignment.centerRight,
                      child: Text(
                        '${filtered.length} records',
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w500,
                          color: AppColors.textMuted,
                        ),
                      ),
                    ),
                    const SizedBox(height: 10),
                    if (_isLoading)
                      const Padding(
                        padding: EdgeInsets.symmetric(vertical: 40),
                        child: Center(
                          child: CircularProgressIndicator(color: AppColors.primaryNavy),
                        ),
                      )
                    else if (_error != null)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 28),
                        child: Column(
                          children: [
                            Text(
                              _error!,
                              textAlign: TextAlign.center,
                              style: const TextStyle(fontSize: 13, color: AppColors.errorRed),
                            ),
                            const SizedBox(height: 10),
                            TextButton(onPressed: _fetchExpenses, child: const Text('Retry')),
                          ],
                        ),
                      )
                    else if (filtered.isEmpty)
                      const Padding(
                        padding: EdgeInsets.symmetric(vertical: 28),
                        child: Center(
                          child: Text(
                            'No expense claims found.',
                            style: TextStyle(fontSize: 13, color: AppColors.textMuted),
                          ),
                        ),
                      )
                    else
                      ...List.generate(filtered.length, (i) {
                        final item = filtered[i];
                        return Padding(
                          padding: EdgeInsets.only(bottom: i == filtered.length - 1 ? 0 : 12),
                          child: _ExpenseCard(item: item),
                        );
                      }),
                  ]),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildFilterTab(String value, String label) {
    final active = _selectedFilter == value;
    return InkWell(
      onTap: () => setState(() => _selectedFilter = value),
      borderRadius: BorderRadius.zero,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
        decoration: BoxDecoration(
          color: active ? AppColors.crimson : AppColors.surface,
          border: Border.all(
            color: active ? AppColors.crimson : AppColors.border,
            width: 1,
          ),
          borderRadius: BorderRadius.zero,
        ),
        child: Text(
          label,
          style: TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w700,
            color: active ? Colors.white : AppColors.textSecondary,
          ),
        ),
      ),
    );
  }
}

class _ExpenseCard extends StatelessWidget {
  final ExpenseRecordItem item;

  const _ExpenseCard({required this.item});

  @override
  Widget build(BuildContext context) {
    Color badgeBg;
    Color badgeFg;
    switch (item.status) {
      case 'Approved':
      case 'Paid':
        badgeBg = const Color(0xFFD1FAE5);
        badgeFg = AppColors.emeraldGreen;
        break;
      case 'Rejected':
        badgeBg = const Color(0xFFFEE2E2);
        badgeFg = AppColors.crimson;
        break;
      default:
        badgeBg = const Color(0xFFFEF3C7);
        badgeFg = const Color(0xFFB45309);
    }

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppColors.surface,
        border: Border.all(color: AppColors.border, width: 0.8),
        borderRadius: BorderRadius.zero,
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.06),
            blurRadius: 10,
            offset: const Offset(0, 3),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  '${item.expenseType} · ₹${item.claimedAmount.toStringAsFixed(0)}',
                  style: const TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                    color: AppColors.primaryNavy,
                  ),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(color: badgeBg, borderRadius: BorderRadius.zero),
                child: Text(
                  item.status,
                  style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: badgeFg),
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          Text(
            '${item.billDate} · ${item.claimCode}',
            style: const TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w500,
              color: AppColors.textSecondary,
            ),
          ),
          if (item.description.isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(
              item.description,
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w500,
                color: AppColors.textPrimary,
              ),
            ),
          ],
          if (item.approvedAmount != null) ...[
            const SizedBox(height: 4),
            Text(
              'Approved: ₹${item.approvedAmount!.toStringAsFixed(0)}',
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w600,
                color: AppColors.emeraldGreen,
              ),
            ),
          ],
        ],
      ),
    );
  }
}
