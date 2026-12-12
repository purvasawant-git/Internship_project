import 'package:flutter/material.dart';
import '../config/app_theme.dart';
import '../widgets/app_brand_header.dart';
import '../widgets/dashed_border_box.dart';
import 'leave_records_screen.dart';

class RequestLeaveScreen extends StatefulWidget {
  const RequestLeaveScreen({super.key});

  @override
  State<RequestLeaveScreen> createState() => _RequestLeaveScreenState();
}

class _RequestLeaveScreenState extends State<RequestLeaveScreen> {
  static const List<String> _leaveTypes = [
    'Casual Leave',
    'Sick Leave',
    'Earned Leave',
    'Others',
  ];

  static const List<String> _dayTypes = [
    'Full Day',
    'First Half',
    'Second Half',
  ];

  String _selectedLeaveType = 'Casual Leave';
  String _selectedDayType = 'Full Day';
  DateTime _startDate = DateTime.now().add(const Duration(days: 1));
  DateTime _endDate = DateTime.now().add(const Duration(days: 2));
  final _customLeaveController = TextEditingController();
  final _reasonController = TextEditingController();
  String? _attachedFileName;

  @override
  void dispose() {
    _customLeaveController.dispose();
    _reasonController.dispose();
    super.dispose();
  }

  String _formatDate(DateTime d) {
    final dd = d.day.toString().padLeft(2, '0');
    final mm = d.month.toString().padLeft(2, '0');
    return '$dd/$mm/${d.year}';
  }

  String _formatShortRange(DateTime start, DateTime end) {
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    if (start.year == end.year && start.month == end.month && start.day == end.day) {
      return '${start.day} ${months[start.month - 1]}';
    }
    if (start.year == end.year && start.month == end.month) {
      return '${start.day} – ${end.day} ${months[start.month - 1]}';
    }
    return '${start.day} ${months[start.month - 1]} – ${end.day} ${months[end.month - 1]}';
  }

  double get _computedDays {
    if (_selectedDayType != 'Full Day') return 0.5;
    final diff = _endDate.difference(DateTime(_startDate.year, _startDate.month, _startDate.day)).inDays + 1;
    return diff > 0 ? diff.toDouble() : 1.0;
  }

  String get _durationDisplay {
    final d = _computedDays;
    if (d == 0.5) return '0.5 day';
    return d == 1 ? '1 day' : '${d.toInt()} days';
  }

  Future<void> _pickDate({required bool isStart}) async {
    final initial = isStart ? _startDate : _endDate;
    final picked = await showDatePicker(
      context: context,
      initialDate: initial,
      firstDate: DateTime.now(),
      lastDate: DateTime.now().add(const Duration(days: 365)),
    );
    if (picked != null) {
      setState(() {
        if (isStart) {
          _startDate = picked;
          if (_endDate.isBefore(_startDate)) _endDate = _startDate;
        } else {
          _endDate = picked.isBefore(_startDate) ? _startDate : picked;
        }
        if (_selectedDayType != 'Full Day') {
          _endDate = _startDate;
        }
      });
    }
  }

  void _pickMockDocument() {
    setState(() {
      _attachedFileName = 'supporting_doc_${_startDate.day}${_startDate.month}.pdf';
    });
  }

  void _submitRequest() {
    final leaveLabel = _selectedLeaveType == 'Others'
        ? _customLeaveController.text.trim()
        : _selectedLeaveType;

    if (leaveLabel.isEmpty) {
      _showMsg('Please specify the leave type.', isError: true);
      return;
    }
    if (_reasonController.text.trim().isEmpty) {
      _showMsg('Reason is required.', isError: true);
      return;
    }

    LeaveMockStore.addRequest(
      LeaveRecordItem(
        id: 'lv-${DateTime.now().millisecondsSinceEpoch}',
        leaveType: leaveLabel,
        dateRangeLabel: _formatShortRange(_startDate, _endDate),
        durationLabel: _durationDisplay,
        dayTypeLabel: _selectedDayType,
        status: 'Pending',
        personLabel: 'Approver: R. Sharma (Branch Mgr)',
        reason: _reasonController.text.trim(),
      ),
    );

    _showMsg('Leave request submitted ($leaveLabel · $_durationDisplay).');
    Navigator.of(context).pop();
  }

  void _showMsg(String msg, {bool isError = false}) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(msg),
        backgroundColor: isError ? AppColors.errorRed : AppColors.emeraldGreen,
      ),
    );
  }

  InputDecoration _underlineDecoration({String? hintText}) {
    return InputDecoration(
      hintText: hintText,
      filled: false,
      isDense: true,
      contentPadding: const EdgeInsets.symmetric(horizontal: 0, vertical: 10),
      border: const UnderlineInputBorder(
        borderSide: BorderSide(color: AppColors.border, width: 1.2),
      ),
      enabledBorder: const UnderlineInputBorder(
        borderSide: BorderSide(color: AppColors.border, width: 1.2),
      ),
      focusedBorder: const UnderlineInputBorder(
        borderSide: BorderSide(color: AppColors.primaryNavy, width: 1.8),
      ),
    );
  }

  Widget _fieldLabel(String text, {bool required = false}) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: RichText(
        text: TextSpan(
          text: text,
          style: const TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w600,
            color: AppColors.textSecondary,
          ),
          children: required
              ? const [
                  TextSpan(
                    text: ' *',
                    style: TextStyle(color: AppColors.crimson, fontWeight: FontWeight.w700),
                  ),
                ]
              : [],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const AppBrandHeader(),
              const SizedBox(height: 16),

              // Title Row (Plain Back Arrow + Page Title)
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
                    'Request Leave',
                    style: TextStyle(
                      fontSize: 22,
                      fontWeight: FontWeight.w800,
                      color: AppColors.primaryNavy,
                      letterSpacing: -0.5,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 20),

              // Direct Form Fields (No outer card, underline inputs)
              _fieldLabel('Leave Type', required: true),
              DropdownButtonFormField<String>(
                initialValue: _selectedLeaveType,
                decoration: _underlineDecoration(),
                borderRadius: BorderRadius.zero,
                items: _leaveTypes
                    .map((t) => DropdownMenuItem(value: t, child: Text(t)))
                    .toList(),
                onChanged: (val) {
                  if (val != null) setState(() => _selectedLeaveType = val);
                },
              ),

              if (_selectedLeaveType == 'Others') ...[
                const SizedBox(height: 16),
                _fieldLabel('Specify Leave Type', required: true),
                TextField(
                  controller: _customLeaveController,
                  decoration: _underlineDecoration(hintText: 'Enter leave type'),
                ),
              ],

              const SizedBox(height: 16),
              Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _fieldLabel('Start Date', required: true),
                        InkWell(
                          onTap: () => _pickDate(isStart: true),
                          child: InputDecorator(
                            decoration: _underlineDecoration(),
                            child: Text(
                              _formatDate(_startDate),
                              style: const TextStyle(
                                fontSize: 14,
                                fontWeight: FontWeight.w500,
                                color: AppColors.textPrimary,
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 16),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _fieldLabel('End Date', required: true),
                        InkWell(
                          onTap: _selectedDayType == 'Full Day'
                              ? () => _pickDate(isStart: false)
                              : null,
                          child: InputDecorator(
                            decoration: _underlineDecoration(),
                            child: Text(
                              _formatDate(_endDate),
                              style: TextStyle(
                                fontSize: 14,
                                fontWeight: FontWeight.w500,
                                color: _selectedDayType == 'Full Day'
                                    ? AppColors.textPrimary
                                    : AppColors.textMuted,
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),

              const SizedBox(height: 16),
              Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _fieldLabel('Day Type', required: true),
                        DropdownButtonFormField<String>(
                          initialValue: _selectedDayType,
                          decoration: _underlineDecoration(),
                          borderRadius: BorderRadius.zero,
                          items: _dayTypes
                              .map((d) => DropdownMenuItem(value: d, child: Text(d)))
                              .toList(),
                          onChanged: (val) {
                            if (val != null) {
                              setState(() {
                                _selectedDayType = val;
                                if (val != 'Full Day') {
                                  _endDate = _startDate;
                                }
                              });
                            }
                          },
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 16),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _fieldLabel('Duration'),
                        InputDecorator(
                          decoration: _underlineDecoration(),
                          child: Text(
                            _durationDisplay,
                            style: const TextStyle(
                              fontSize: 14,
                              fontWeight: FontWeight.w600,
                              color: AppColors.primaryNavy,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),

              const SizedBox(height: 16),
              _fieldLabel('Reason (Required)'),
              TextField(
                controller: _reasonController,
                decoration: _underlineDecoration(hintText: 'Family function out of town'),
              ),

              const SizedBox(height: 18),
              _fieldLabel('Supporting Document (Optional)'),
              DashedUploadBox(
                label: 'Tap to attach a document file',
                selectedFileName: _attachedFileName,
                onTap: _pickMockDocument,
                onClear: () => setState(() => _attachedFileName = null),
              ),

              const SizedBox(height: 24),
              SizedBox(
                width: double.infinity,
                height: 48,
                child: ElevatedButton(
                  onPressed: _submitRequest,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: AppColors.emeraldGreen,
                    foregroundColor: Colors.white,
                    elevation: 0,
                    shape: const RoundedRectangleBorder(
                      borderRadius: BorderRadius.zero,
                    ),
                  ),
                  child: const Text(
                    'SUBMIT REQUEST',
                    style: TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w700,
                      letterSpacing: 0.5,
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
