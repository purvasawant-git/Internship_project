import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import '../config/app_theme.dart';
import '../services/api_service.dart';
import '../widgets/app_brand_header.dart';

class LeaveRecordItem {
  final String id;
  final String leaveType;
  final String dateRangeLabel;
  final String durationLabel;
  final String dayTypeLabel;
  final String status; // Pending | Approved | Rejected | Availed
  final String personLabel;
  final String? reason;

  const LeaveRecordItem({
    required this.id,
    required this.leaveType,
    required this.dateRangeLabel,
    required this.durationLabel,
    required this.dayTypeLabel,
    required this.status,
    required this.personLabel,
    this.reason,
  });

  factory LeaveRecordItem.fromJson(Map<String, dynamic> json) {
    final rawType = (json['leave_type'] ?? 'CL').toString();
    final typeLabel = switch (rawType.toUpperCase()) {
      'CL' => 'Casual Leave',
      'SL' => 'Sick Leave',
      'EL' => 'Earned Leave',
      _ => rawType,
    };

    final rawStatus = (json['status'] ?? 'pending').toString().toLowerCase();
    final statusLabel = switch (rawStatus) {
      'approved' => 'Approved',
      'rejected' => 'Rejected',
      'availed' => 'Availed',
      _ => 'Pending',
    };

    final rawDur = (json['duration_type'] ?? 'full_day').toString().toLowerCase();
    final dayTypeLabel = switch (rawDur) {
      'first_half' => 'First Half',
      'second_half' => 'Second Half',
      _ => 'Full day',
    };

    final daysNum = double.tryParse(json['days']?.toString() ?? '1') ?? 1.0;
    final durationLabel = daysNum == 0.5
        ? '0.5 day'
        : (daysNum == 1.0 ? '1 day' : '${daysNum.toInt()} days');

    final fromStr = (json['from_date'] ?? '').toString();
    final toStr = (json['to_date'] ?? fromStr).toString();
    final dateRangeLabel = _formatDateRange(fromStr, toStr);

    final approver = (json['approved_by_name'] ?? '').toString().trim();
    final personLabel = statusLabel == 'Pending'
        ? 'Awaiting Branch Approval'
        : (approver.isNotEmpty ? '$statusLabel by: $approver' : '$statusLabel by Admin');

    return LeaveRecordItem(
      id: (json['id'] ?? '').toString(),
      leaveType: typeLabel,
      dateRangeLabel: dateRangeLabel,
      durationLabel: durationLabel,
      dayTypeLabel: dayTypeLabel,
      status: statusLabel,
      personLabel: personLabel,
      reason: json['reason']?.toString(),
    );
  }

  static String _formatDateRange(String fromIso, String toIso) {
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    try {
      final start = DateTime.parse(fromIso);
      final end = DateTime.parse(toIso);
      if (start.year == end.year && start.month == end.month && start.day == end.day) {
        return '${start.day} ${months[start.month - 1]}';
      }
      if (start.year == end.year && start.month == end.month) {
        return '${start.day} – ${end.day} ${months[start.month - 1]}';
      }
      return '${start.day} ${months[start.month - 1]} – ${end.day} ${months[end.month - 1]}';
    } catch (_) {
      return fromIso;
    }
  }
}

class LeaveRecordsScreen extends StatefulWidget {
  const LeaveRecordsScreen({super.key});

  @override
  State<LeaveRecordsScreen> createState() => _LeaveRecordsScreenState();
}

class _LeaveRecordsScreenState extends State<LeaveRecordsScreen> {
  final ApiService _api = ApiService();
  String _selectedFilter = 'All';
  bool _isLoading = true;
  String? _error;
  List<LeaveRecordItem> _records = [];

  @override
  void initState() {
    super.initState();
    _fetchLeaves();
  }

  Future<void> _fetchLeaves() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });
    try {
      final res = await _api.dio.get('/v1/driver/leaves');
      if (res.statusCode == 200 && res.data is List) {
        final items = (res.data as List)
            .whereType<Map<String, dynamic>>()
            .map(LeaveRecordItem.fromJson)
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
      _error = 'Failed to load leave records.';
    }
    if (mounted) {
      setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final pendingCount = _records.where((r) => r.status == 'Pending').length;
    final approvedCount = _records.where((r) => r.status == 'Approved' || r.status == 'Availed').length;
    final rejectedCount = _records.where((r) => r.status == 'Rejected').length;

    final filtered = _selectedFilter == 'All'
        ? _records
        : _records.where((r) {
            if (_selectedFilter == 'Approved') {
              return r.status == 'Approved' || r.status == 'Availed';
            }
            return r.status == _selectedFilter;
          }).toList();

    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.primaryNavy,
          onRefresh: _fetchLeaves,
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
                          'Leave Records',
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
                          _buildFilterTab('All', 'All Entries (${_records.length})'),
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
                            TextButton(onPressed: _fetchLeaves, child: const Text('Retry')),
                          ],
                        ),
                      )
                    else if (filtered.isEmpty)
                      const Padding(
                        padding: EdgeInsets.symmetric(vertical: 28),
                        child: Center(
                          child: Text(
                            'No leave records found.',
                            style: TextStyle(fontSize: 13, color: AppColors.textMuted),
                          ),
                        ),
                      )
                    else
                      ...List.generate(filtered.length, (i) {
                        final item = filtered[i];
                        return Padding(
                          padding: EdgeInsets.only(bottom: i == filtered.length - 1 ? 0 : 12),
                          child: _LeaveCard(item: item),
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

class _LeaveCard extends StatelessWidget {
  final LeaveRecordItem item;

  const _LeaveCard({required this.item});

  @override
  Widget build(BuildContext context) {
    Color badgeBg;
    Color badgeFg;
    switch (item.status) {
      case 'Approved':
      case 'Availed':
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
                  item.leaveType,
                  style: const TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                    color: AppColors.primaryNavy,
                  ),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: badgeBg,
                  borderRadius: BorderRadius.zero,
                ),
                child: Text(
                  item.status,
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                    color: badgeFg,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          Text(
            '${item.dateRangeLabel} · ${item.durationLabel} · ${item.dayTypeLabel}',
            style: const TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w500,
              color: AppColors.textSecondary,
            ),
          ),
          const SizedBox(height: 8),
          Text(
            item.personLabel,
            style: const TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
              color: AppColors.textPrimary,
            ),
          ),
          if (item.reason != null && item.reason!.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(
              'Reason: ${item.reason}',
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w500,
                color: item.status == 'Rejected' ? AppColors.crimson : AppColors.textSecondary,
              ),
            ),
          ],
        ],
      ),
    );
  }
}
