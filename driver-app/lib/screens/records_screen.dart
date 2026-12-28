import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../config/app_theme.dart';
import '../providers/attendance_provider.dart';
import '../providers/auth_provider.dart';
import '../widgets/app_brand_header.dart';

enum DateFilterOption {
  today('Today'),
  yesterday('Yesterday'),
  last7Days('Last 7 Days'),
  last30Days('Last 30 Days'),
  thisMonth('This Month'),
  lastMonth('Last Month');

  final String label;
  const DateFilterOption(this.label);
}

class RecordsScreen extends StatefulWidget {
  const RecordsScreen({super.key});

  @override
  State<RecordsScreen> createState() => _RecordsScreenState();
}

class _RecordsScreenState extends State<RecordsScreen> {
  String _selectedFilter = 'all'; // 'all', 'in_progress', 'completed'
  DateFilterOption _selectedDateFilter = DateFilterOption.today;

  (String, String) _getDateRange(DateFilterOption option) {
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    String format(DateTime d) =>
        '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

    switch (option) {
      case DateFilterOption.today:
        final s = format(today);
        return (s, s);
      case DateFilterOption.yesterday:
        final y = today.subtract(const Duration(days: 1));
        final s = format(y);
        return (s, s);
      case DateFilterOption.last7Days:
        final from = today.subtract(const Duration(days: 6));
        return (format(from), format(today));
      case DateFilterOption.last30Days:
        final from = today.subtract(const Duration(days: 29));
        return (format(from), format(today));
      case DateFilterOption.thisMonth:
        final from = DateTime(now.year, now.month, 1);
        return (format(from), format(today));
      case DateFilterOption.lastMonth:
        final firstDayLastMonth = DateTime(now.year, now.month - 1, 1);
        final lastDayLastMonth = DateTime(now.year, now.month, 0);
        return (format(firstDayLastMonth), format(lastDayLastMonth));
    }
  }

  void _applyDateFilter(DateFilterOption option) {
    setState(() {
      _selectedDateFilter = option;
    });
    final (from, to) = _getDateRange(option);
    context.read<AttendanceProvider>().fetchHistory(fromDate: from, toDate: to);
  }

  void _showDateFilterMenu() {
    showDialog(
      context: context,
      barrierColor: Colors.black26,
      builder: (ctx) {
        return Stack(
          children: [
            Positioned(
              left: 20,
              bottom: 84,
              child: Material(
                color: Colors.transparent,
                child: Container(
                  width: 160,
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(10),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withValues(alpha: 0.18),
                        blurRadius: 16,
                        offset: const Offset(0, 4),
                      ),
                    ],
                    border: Border.all(color: AppColors.border),
                  ),
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(10),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: DateFilterOption.values.map((opt) {
                        final isSelected = _selectedDateFilter == opt;
                        return InkWell(
                          onTap: () {
                            Navigator.of(ctx).pop();
                            _applyDateFilter(opt);
                          },
                          child: Container(
                            color: isSelected ? const Color(0xFF0F172A) : Colors.transparent,
                            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                            child: Text(
                              opt.label,
                              style: TextStyle(
                                fontSize: 13,
                                fontWeight: isSelected ? FontWeight.w700 : FontWeight.w500,
                                color: isSelected ? Colors.white : const Color(0xFF1E293B),
                              ),
                            ),
                          ),
                        );
                      }).toList(),
                    ),
                  ),
                ),
              ),
            ),
          ],
        );
      },
    );
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final (from, to) = _getDateRange(_selectedDateFilter);
      context.read<AttendanceProvider>().fetchHistory(fromDate: from, toDate: to);
    });
  }

  String _formatDisplayDate(String? dateStr) {
    if (dateStr == null) return '--';
    try {
      final dt = DateTime.parse(dateStr);
      final now = DateTime.now();
      final today = DateTime(now.year, now.month, now.day);
      final recordDate = DateTime(dt.year, dt.month, dt.day);

      const months = [
        'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'
      ];
      final monthStr = months[dt.month - 1];

      if (recordDate == today) {
        return 'Today, ${dt.day} $monthStr';
      } else if (recordDate == today.subtract(const Duration(days: 1))) {
        return 'Yesterday, ${dt.day} $monthStr';
      } else {
        return '${dt.day} $monthStr ${dt.year}';
      }
    } catch (_) {
      return dateStr;
    }
  }

  DateTime? _parseUtcToLocal(String? isoString) {
    if (isoString == null || isoString.isEmpty) return null;
    try {
      String clean = isoString.trim();
      if (!clean.endsWith('Z') && !clean.contains('+')) {
        clean = '${clean}Z';
      }
      return DateTime.parse(clean).toLocal();
    } catch (_) {
      return null;
    }
  }

  String _formatTimeOnly(String? isoString) {
    if (isoString == null) return '--:--';
    final dt = _parseUtcToLocal(isoString);
    if (dt == null) return '--:--';
    int hour = dt.hour % 12;
    if (hour == 0) hour = 12;
    final hStr = hour.toString().padLeft(2, '0');
    final mStr = dt.minute.toString().padLeft(2, '0');
    final ampm = dt.hour >= 12 ? 'PM' : 'AM';
    return '$hStr:$mStr $ampm';
  }

  String _calculateDuration(String? inIso, String? outIso) {
    if (inIso == null) return '--';
    final inTime = _parseUtcToLocal(inIso);
    if (inTime == null) return '--';
    final outTime = outIso != null ? (_parseUtcToLocal(outIso) ?? DateTime.now()) : DateTime.now();
    final diff = outTime.difference(inTime);
    final h = diff.inHours;
    final m = diff.inMinutes % 60;
    if (outIso == null) {
      return '${h}h ${m}m (On Shift)';
    }
    return '${h}h ${m}m';
  }

  @override
  Widget build(BuildContext context) {
    final att = context.watch<AttendanceProvider>();
    final auth = context.watch<AuthProvider>();
    final history = att.history;

    final (fromStr, toStr) = _getDateRange(_selectedDateFilter);
    final fromDate = DateTime.parse(fromStr);
    final toDate = DateTime.parse(toStr);

    // Merge any live shifts from today if today falls within selected range
    final List<dynamic> combinedHistory = List.from(history);
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final includesToday = !today.isBefore(fromDate) && !today.isAfter(toDate);

    if (includesToday) {
      if (att.currentOpenShift != null &&
          !combinedHistory.any((s) => s['id'] == att.currentOpenShift!['id'])) {
        combinedHistory.insert(0, att.currentOpenShift!);
      }
      for (var shift in att.todayShifts) {
        if (!combinedHistory.any((s) => s['id'] == shift['id'])) {
          combinedHistory.insert(0, shift);
        }
      }
    }

    // Filter shifts based on real date range and punch_out status
    final filteredRecords = combinedHistory.where((shift) {
      // 1. Date filter check
      final bDateStr = shift['business_date'] as String?;
      if (bDateStr != null) {
        try {
          final bDate = DateTime.parse(bDateStr);
          final bDay = DateTime(bDate.year, bDate.month, bDate.day);
          if (bDay.isBefore(fromDate) || bDay.isAfter(toDate)) {
            return false;
          }
        } catch (_) {}
      }

      // 2. Status filter
      final out = shift['punch_out_at'] ?? shift['punch_out_time'];
      final isOpen = out == null;
      if (_selectedFilter == 'in_progress') return isOpen;
      if (_selectedFilter == 'completed') return !isOpen;
      return true;
    }).toList();

    final inProgressCount = combinedHistory.where((s) => (s['punch_out_at'] ?? s['punch_out_time']) == null).length;
    final completedCount = combinedHistory.where((s) => (s['punch_out_at'] ?? s['punch_out_time']) != null).length;

    final branchRaw = auth.profile?['branch'];
    final defaultBranch = (branchRaw is Map)
        ? (branchRaw['name']?.toString() ?? 'Assigned Branch')
        : (branchRaw?.toString() ?? 'Assigned Branch');

    return Scaffold(
      backgroundColor: AppColors.canvas,
      floatingActionButtonLocation: FloatingActionButtonLocation.startFloat,
      floatingActionButton: Padding(
        padding: const EdgeInsets.only(bottom: 6, left: 6),
        child: Material(
          color: Colors.transparent,
          elevation: 6,
          shadowColor: AppColors.primaryNavy.withValues(alpha: 0.35),
          shape: const CircleBorder(),
          child: InkWell(
            onTap: _showDateFilterMenu,
            customBorder: const CircleBorder(),
            child: Container(
              width: 52,
              height: 52,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                gradient: const LinearGradient(
                  colors: [AppColors.primaryNavy, Color(0xFF1E293B)],
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                ),
                border: Border.all(color: Colors.white, width: 2),
              ),
              child: const Icon(
                Icons.calendar_month_rounded,
                color: Colors.white,
                size: 24,
              ),
            ),
          ),
        ),
      ),
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.primaryNavy,
          onRefresh: () async {
            final (from, to) = _getDateRange(_selectedDateFilter);
            await Future.wait([
              att.fetchHistory(fromDate: from, toDate: to),
              att.fetchTodayAttendance(),
            ]);
          },
          child: CustomScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            slivers: [
              SliverPadding(
                padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
                sliver: SliverList(
                  delegate: SliverChildListDelegate([
                    const AppBrandHeader(),
                    const SizedBox(height: 16),

                    // Title Bar (Clean title + Live GPS tag, without recent punches box)
                    Row(
                      children: [
                        if (Navigator.canPop(context)) ...[
                          InkWell(
                            onTap: () => Navigator.pop(context),
                            child: const Padding(
                              padding: EdgeInsets.only(right: 8, top: 4, bottom: 4),
                              child: Icon(
                                Icons.arrow_back_ios_new_rounded,
                                size: 18,
                                color: AppColors.primaryNavy,
                              ),
                            ),
                          ),
                        ],
                        const Text(
                          'Punch Records',
                          style: TextStyle(
                            fontSize: 22,
                            fontWeight: FontWeight.w800,
                            color: AppColors.primaryNavy,
                            letterSpacing: -0.5,
                          ),
                        ),
                        const SizedBox(width: 10),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: BoxDecoration(
                            border: Border.all(color: AppColors.border),
                            borderRadius: BorderRadius.circular(4),
                          ),
                          child: const Text(
                            'LIVE GPS',
                            style: TextStyle(
                              fontSize: 10,
                              fontWeight: FontWeight.w700,
                              color: AppColors.textSecondary,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 16),

                    // Filter Tab Pills
                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: Row(
                        children: [
                          _buildFilterTab('all', 'All Entries (${inProgressCount + completedCount})'),
                          const SizedBox(width: 8),
                          _buildFilterTab('in_progress', 'In Progress ($inProgressCount)'),
                          const SizedBox(width: 8),
                          _buildFilterTab('completed', 'Completed ($completedCount)'),
                        ],
                      ),
                    ),
                    const SizedBox(height: 12),

                    // Active Date Filter Indicator
                    Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                          decoration: BoxDecoration(
                            color: AppColors.mutedGray,
                            borderRadius: BorderRadius.circular(6),
                            border: Border.all(color: AppColors.border),
                          ),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              const Icon(
                                Icons.calendar_today_rounded,
                                size: 12,
                                color: AppColors.primaryNavy,
                              ),
                              const SizedBox(width: 6),
                              Text(
                                _selectedDateFilter.label,
                                style: const TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w700,
                                  color: AppColors.primaryNavy,
                                ),
                              ),
                            ],
                          ),
                        ),
                        const Spacer(),
                        Text(
                          '${filteredRecords.length} record${filteredRecords.length == 1 ? '' : 's'}',
                          style: const TextStyle(
                            fontSize: 11,
                            color: AppColors.textMuted,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 16),
                  ]),
                ),
              ),

              // Records List or Empty State
              if (att.isLoading && history.isEmpty)
                const SliverFillRemaining(
                  child: Center(
                    child: CircularProgressIndicator(color: AppColors.primaryNavy),
                  ),
                )
              else if (filteredRecords.isEmpty)
                SliverFillRemaining(
                  hasScrollBody: false,
                  child: Center(
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: const [
                        Icon(Icons.receipt_long_outlined, size: 48, color: AppColors.textMuted),
                        SizedBox(height: 12),
                        Text(
                          'No punch records found',
                          style: TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w600,
                            color: AppColors.textSecondary,
                          ),
                        ),
                        SizedBox(height: 4),
                        Text(
                          'Shifts will automatically appear here once punched in.',
                          style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                        ),
                      ],
                    ),
                  ),
                )
              else
                SliverPadding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  sliver: SliverList(
                    delegate: SliverChildBuilderDelegate(
                      (context, index) {
                        final shift = filteredRecords[index];
                        return _buildShiftCard(shift, defaultBranch);
                      },
                      childCount: filteredRecords.length,
                    ),
                  ),
                ),

              const SliverPadding(
                padding: EdgeInsets.only(bottom: 24),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildFilterTab(String key, String label) {
    final isSelected = _selectedFilter == key;
    return InkWell(
      onTap: () {
        setState(() {
          _selectedFilter = key;
        });
      },
      borderRadius: BorderRadius.circular(6),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
        decoration: BoxDecoration(
          color: isSelected ? AppColors.crimson : AppColors.surface,
          borderRadius: BorderRadius.circular(6),
          border: Border.all(
            color: isSelected ? AppColors.crimson : AppColors.border,
          ),
        ),
        child: Text(
          label,
          style: TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w600,
            color: isSelected ? Colors.white : AppColors.textSecondary,
          ),
        ),
      ),
    );
  }

  Widget _buildShiftCard(Map<String, dynamic> shift, String defaultBranch) {
    final businessDate = shift['business_date'] as String?;
    final inTime = (shift['punch_in_at'] ?? shift['punch_in_time']) as String?;
    final outTime = (shift['punch_out_at'] ?? shift['punch_out_time']) as String?;
    final isOpen = outTime == null;
    final shiftNo = shift['shift_no'] ?? 1;
    final isFlagged = shift['in_flagged'] == true || shift['out_flagged'] == true;

    final branch = (shift['branch_name'] ?? defaultBranch).toString();
    final inLat = shift['in_lat'];
    final inLng = shift['in_lng'];
    final inAccuracy = shift['in_accuracy_m'];

    String locationLabel = branch;
    if (inLat != null && inLng != null) {
      locationLabel = '$branch (${(inLat as num).toStringAsFixed(3)}, ${(inLng as num).toStringAsFixed(3)})';
    }

    final category = (shift['category'] as String?)?.trim();

    return Container(
      margin: const EdgeInsets.only(bottom: 14),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        children: [
          // Header Bar
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
            decoration: const BoxDecoration(
              color: AppColors.mutedGray,
              borderRadius: BorderRadius.vertical(top: Radius.circular(10)),
              border: Border(bottom: BorderSide(color: AppColors.border)),
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Expanded(
                  child: Row(
                    children: [
                      Container(
                        width: 7,
                        height: 7,
                        decoration: BoxDecoration(
                          color: isOpen ? AppColors.emeraldGreen : AppColors.primaryNavy,
                          shape: BoxShape.circle,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Flexible(
                        child: Text(
                          '${_formatDisplayDate(businessDate)} • Shift $shiftNo',
                          style: const TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w700,
                            color: AppColors.primaryNavy,
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 6),
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(4),
                        border: Border.all(color: AppColors.border),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(
                            Icons.local_taxi_outlined,
                            size: 11,
                            color: AppColors.crimson,
                          ),
                          const SizedBox(width: 4),
                          ConstrainedBox(
                            constraints: const BoxConstraints(maxWidth: 80),
                            child: Text(
                              (category != null && category.isNotEmpty) ? category : '—',
                              style: const TextStyle(
                                fontSize: 10,
                                fontWeight: FontWeight.w600,
                                color: AppColors.textSecondary,
                              ),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 6),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(4),
                        border: Border.all(color: AppColors.border),
                      ),
                      child: Row(
                        children: [
                          Icon(
                            isOpen ? Icons.timer_outlined : Icons.schedule_rounded,
                            size: 13,
                            color: isOpen ? AppColors.crimson : AppColors.primaryNavy,
                          ),
                          const SizedBox(width: 4),
                          Text(
                            _calculateDuration(inTime, outTime),
                            style: TextStyle(
                              fontSize: 11,
                              fontWeight: FontWeight.w700,
                              color: isOpen ? AppColors.crimson : AppColors.primaryNavy,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),

          // In & Out Grid
          Padding(
            padding: const EdgeInsets.all(14),
            child: Row(
              children: [
                // In Column
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: const [
                          Icon(Icons.login_rounded, size: 14, color: AppColors.emeraldGreen),
                          SizedBox(width: 4),
                          Text(
                            'IN TIME',
                            style: TextStyle(
                              fontSize: 10,
                              fontWeight: FontWeight.w700,
                              color: AppColors.textMuted,
                              letterSpacing: 0.5,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        _formatTimeOnly(inTime),
                        style: const TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                          color: AppColors.primaryNavy,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        locationLabel,
                        style: const TextStyle(fontSize: 11, color: AppColors.textMuted),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ],
                  ),
                ),

                // Out Column
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(
                            Icons.logout_rounded,
                            size: 14,
                            color: isOpen ? AppColors.textMuted : AppColors.crimson,
                          ),
                          const SizedBox(width: 4),
                          const Text(
                            'OUT TIME',
                            style: TextStyle(
                              fontSize: 10,
                              fontWeight: FontWeight.w700,
                              color: AppColors.textMuted,
                              letterSpacing: 0.5,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        isOpen ? 'In Progress' : _formatTimeOnly(outTime),
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                          color: isOpen ? AppColors.crimson : AppColors.primaryNavy,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        isOpen ? 'Active duty shift' : locationLabel,
                        style: const TextStyle(fontSize: 11, color: AppColors.textMuted),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),

          // Footer Bar
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
            decoration: const BoxDecoration(
              color: AppColors.canvas,
              borderRadius: BorderRadius.vertical(bottom: Radius.circular(10)),
              border: Border(top: BorderSide(color: AppColors.border)),
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Row(
                  children: [
                    Icon(
                      isFlagged ? Icons.warning_amber_rounded : Icons.verified_rounded,
                      size: 14,
                      color: isFlagged ? AppColors.amber : AppColors.emeraldGreen,
                    ),
                    const SizedBox(width: 4),
                    Text(
                      isFlagged
                          ? 'Flagged (> 50m distance)'
                          : (inAccuracy != null ? 'Verified GPS (±${(inAccuracy as num).round()}m)' : 'Verified GPS Geo-fence'),
                      style: TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w600,
                        color: isFlagged ? AppColors.amber : AppColors.emeraldGreen,
                      ),
                    ),
                  ],
                ),
                Text(
                  isOpen ? 'Active' : 'Completed',
                  style: const TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w500,
                    color: AppColors.textMuted,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
