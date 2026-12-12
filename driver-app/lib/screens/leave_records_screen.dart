import 'package:flutter/material.dart';
import '../config/app_theme.dart';
import '../widgets/app_brand_header.dart';

class LeaveRecordItem {
  final String id;
  final String leaveType;
  final String dateRangeLabel;
  final String durationLabel;
  final String dayTypeLabel;
  final String status; // Pending | Approved | Rejected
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
}

class LeaveMockStore {
  static final ValueNotifier<List<LeaveRecordItem>> records =
      ValueNotifier<List<LeaveRecordItem>>([
    const LeaveRecordItem(
      id: 'lv-1',
      leaveType: 'Casual Leave',
      dateRangeLabel: '14 – 15 Dec',
      durationLabel: '2 days',
      dayTypeLabel: 'Full day',
      status: 'Pending',
      personLabel: 'Approver: R. Sharma (Branch Mgr)',
    ),
    const LeaveRecordItem(
      id: 'lv-2',
      leaveType: 'Sick Leave',
      dateRangeLabel: '2 Dec',
      durationLabel: '0.5 day',
      dayTypeLabel: 'Half day',
      status: 'Approved',
      personLabel: 'Approved by: R. Sharma',
    ),
    const LeaveRecordItem(
      id: 'lv-3',
      leaveType: 'Earned Leave',
      dateRangeLabel: '20 – 24 Nov',
      durationLabel: '5 days',
      dayTypeLabel: 'Full day',
      status: 'Rejected',
      personLabel: 'Rejected by: A. Nair',
      reason: 'Peak season, no cover available.',
    ),
  ]);

  static void addRequest(LeaveRecordItem item) {
    records.value = [item, ...records.value];
  }
}

class LeaveRecordsScreen extends StatefulWidget {
  const LeaveRecordsScreen({super.key});

  @override
  State<LeaveRecordsScreen> createState() => _LeaveRecordsScreenState();
}

class _LeaveRecordsScreenState extends State<LeaveRecordsScreen> {
  String _selectedFilter = 'All';

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        child: ValueListenableBuilder<List<LeaveRecordItem>>(
          valueListenable: LeaveMockStore.records,
          builder: (context, allRecords, _) {
            final pendingCount = allRecords.where((r) => r.status == 'Pending').length;
            final approvedCount = allRecords.where((r) => r.status == 'Approved').length;
            final rejectedCount = allRecords.where((r) => r.status == 'Rejected').length;

            final filtered = _selectedFilter == 'All'
                ? allRecords
                : allRecords.where((r) => r.status == _selectedFilter).toList();

            return CustomScrollView(
              slivers: [
                SliverPadding(
                  padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
                  sliver: SliverList(
                    delegate: SliverChildListDelegate([
                      const AppBrandHeader(),
                      const SizedBox(height: 16),

                      // Title Row (Plain Back Arrow + Title, NO "MY LEAVES" badge)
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

                      // Filter Tabs (Sharp Corners)
                      SingleChildScrollView(
                        scrollDirection: Axis.horizontal,
                        child: Row(
                          children: [
                            _buildFilterTab('All', 'All Entries (${allRecords.length})'),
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

                      // Records Count Row (NO "This Month" element)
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

                      // Floating Leave Cards (No outer container box)
                      if (filtered.isEmpty)
                        const Padding(
                          padding: EdgeInsets.symmetric(vertical: 28),
                          child: Center(
                            child: Text(
                              'No leave records found.',
                              style: TextStyle(
                                fontSize: 13,
                                color: AppColors.textMuted,
                              ),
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
            );
          },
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
          if (item.status == 'Rejected' && item.reason != null && item.reason!.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(
              'Reason: ${item.reason}',
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w500,
                color: AppColors.crimson,
              ),
            ),
          ],
        ],
      ),
    );
  }
}
