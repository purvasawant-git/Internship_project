import 'package:dio/dio.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import '../config/app_theme.dart';
import '../services/api_service.dart';
import '../widgets/app_brand_header.dart';
import '../widgets/dashed_border_box.dart';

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

  final ApiService _api = ApiService();
  String _selectedLeaveType = 'Casual Leave';
  String _selectedDayType = 'Full Day';
  DateTime _startDate = DateTime.now().add(const Duration(days: 1));
  DateTime _endDate = DateTime.now().add(const Duration(days: 2));
  final _customLeaveController = TextEditingController();
  final _reasonController = TextEditingController();
  String? _attachedFileName;
  bool _isSubmitting = false;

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

  String _toIsoDate(DateTime d) {
    final dd = d.day.toString().padLeft(2, '0');
    final mm = d.month.toString().padLeft(2, '0');
    return '${d.year}-$mm-$dd';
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

  Future<void> _pickDocument() async {
    try {
      final result = await FilePicker.pickFiles(
        type: FileType.custom,
        allowedExtensions: ['jpg', 'jpeg', 'png', 'pdf'],
      );
      if (result.isNotEmpty) {
        setState(() {
          _attachedFileName = result.first.name;
        });
      }
    } catch (_) {
      _showMsg('Unable to open file picker.', isError: true);
    }
  }

  Future<void> _submitRequest() async {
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

    setState(() => _isSubmitting = true);

    try {
      final res = await _api.dio.post(
        '/v1/driver/leaves',
        data: {
          'leave_type': leaveLabel,
          'from_date': _toIsoDate(_startDate),
          'to_date': _toIsoDate(_endDate),
          'duration_type': _selectedDayType,
          'reason': _reasonController.text.trim(),
        },
      );

      if (!mounted) return;
      if (res.statusCode == 201 || res.statusCode == 200) {
        _showMsg('Leave request submitted ($leaveLabel · $_durationDisplay).');
        Navigator.of(context).pop(true);
        return;
      }
    } on DioException catch (e) {
      if (mounted) _showMsg(ApiService.friendlyError(e), isError: true);
    } catch (_) {
      if (mounted) _showMsg('Failed to submit leave request.', isError: true);
    } finally {
      if (mounted) setState(() => _isSubmitting = false);
    }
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
              _fieldLabel('Reason', required: true),
              TextField(
                controller: _reasonController,
                decoration: _underlineDecoration(hintText: 'Family function out of town'),
              ),

              const SizedBox(height: 18),
              _fieldLabel('Supporting Document (Optional)'),
              DashedUploadBox(
                label: 'Tap to attach a document file',
                selectedFileName: _attachedFileName,
                onTap: _pickDocument,
                onClear: () => setState(() => _attachedFileName = null),
              ),

              const SizedBox(height: 24),
              SizedBox(
                width: double.infinity,
                height: 48,
                child: ElevatedButton(
                  onPressed: _isSubmitting ? null : _submitRequest,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: AppColors.emeraldGreen,
                    foregroundColor: Colors.white,
                    elevation: 0,
                    shape: const RoundedRectangleBorder(
                      borderRadius: BorderRadius.zero,
                    ),
                  ),
                  child: _isSubmitting
                      ? const SizedBox(
                          width: 20,
                          height: 20,
                          child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                        )
                      : const Text(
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
