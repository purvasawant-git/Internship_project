import 'package:dio/dio.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_image_compress/flutter_image_compress.dart';
import '../config/app_theme.dart';
import '../services/api_service.dart';
import '../widgets/app_brand_header.dart';
import '../widgets/dashed_border_box.dart';

class DailyExpensesScreen extends StatefulWidget {
  const DailyExpensesScreen({super.key});

  @override
  State<DailyExpensesScreen> createState() => _DailyExpensesScreenState();
}

class _DailyExpensesScreenState extends State<DailyExpensesScreen> {
  static const List<String> _categories = [
    'Fuel',
    'Toll',
    'Parking',
    'Food',
    'Others',
  ];

  final ApiService _api = ApiService();
  String _selectedCategory = 'Fuel';
  DateTime _expenseDate = DateTime.now();
  final _customCategoryController = TextEditingController();
  final _amountController = TextEditingController();
  final _descriptionController = TextEditingController();
  String? _attachedFileName;
  String? _attachedFilePath;
  bool _isSubmitting = false;

  @override
  void dispose() {
    _customCategoryController.dispose();
    _amountController.dispose();
    _descriptionController.dispose();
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

  Future<void> _pickDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _expenseDate,
      firstDate: DateTime(2025, 1, 1),
      lastDate: DateTime.now().add(const Duration(days: 7)),
    );
    if (picked != null) {
      setState(() => _expenseDate = picked);
    }
  }

  Future<void> _pickReceipt() async {
    try {
      final result = await FilePicker.pickFiles(
        type: FileType.custom,
        allowedExtensions: ['jpg', 'jpeg', 'png', 'pdf'],
      );
      if (result.isNotEmpty) {
        final file = result.first;
        setState(() {
          _attachedFileName = file.name;
          _attachedFilePath = file.path;
        });
      }
    } catch (_) {
      _showMsg('Unable to open file picker.', isError: true);
    }
  }

  Future<void> _submitExpense() async {
    final categoryLabel = _selectedCategory == 'Others'
        ? _customCategoryController.text.trim()
        : _selectedCategory;
    if (categoryLabel.isEmpty) {
      _showMsg('Please specify the expense category.', isError: true);
      return;
    }
    final amountVal = double.tryParse(_amountController.text.trim()) ?? 0;
    if (amountVal <= 0) {
      _showMsg('Please enter a valid amount.', isError: true);
      return;
    }
    if (_descriptionController.text.trim().isEmpty) {
      _showMsg('Description is required.', isError: true);
      return;
    }
    if (_attachedFileName == null) {
      _showMsg('Please attach a receipt or bill file.', isError: true);
      return;
    }

    setState(() => _isSubmitting = true);

    try {
      final formMap = <String, dynamic>{
        'expense_type': categoryLabel.toUpperCase(),
        'bill_date': _toIsoDate(_expenseDate),
        'claimed_amount': amountVal.toStringAsFixed(2),
        'description': _descriptionController.text.trim(),
        'receipt_name': _attachedFileName!,
      };
      if (_attachedFilePath != null && _attachedFilePath!.isNotEmpty) {
        final lower = (_attachedFileName ?? '').toLowerCase();
        final isImage = lower.endsWith('.jpg') || lower.endsWith('.jpeg') || lower.endsWith('.png');
        MultipartFile? compressedPart;
        if (isImage) {
          try {
            final bytes = await FlutterImageCompress.compressWithFile(
              _attachedFilePath!,
              minWidth: 1280,
              minHeight: 1280,
              quality: 70,
            );
            if (bytes != null && bytes.isNotEmpty) {
              compressedPart = MultipartFile.fromBytes(
                bytes,
                filename: _attachedFileName!.replaceAll(RegExp(r'\.png$', caseSensitive: false), '.jpg'),
              );
            }
          } catch (_) {
            // Fall back to original file if compression fails
          }
        }
        formMap['receipt'] = compressedPart ??
            await MultipartFile.fromFile(
              _attachedFilePath!,
              filename: _attachedFileName,
            );
      }

      final res = await _api.dio.post(
        '/v1/driver/expenses',
        data: FormData.fromMap(formMap),
        options: Options(contentType: 'multipart/form-data'),
      );

      if (!mounted) return;
      if (res.statusCode == 201 || res.statusCode == 200) {
        _showMsg('Expense submitted for $categoryLabel (₹${_amountController.text.trim()}).');
        Navigator.of(context).pop(true);
        return;
      }
    } on DioException catch (e) {
      if (mounted) _showMsg(ApiService.friendlyError(e), isError: true);
    } catch (_) {
      if (mounted) _showMsg('Failed to submit expense.', isError: true);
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
                    'Daily Expenses',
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

              _fieldLabel('Expense Category', required: true),
              DropdownButtonFormField<String>(
                initialValue: _selectedCategory,
                decoration: _underlineDecoration(),
                borderRadius: BorderRadius.zero,
                items: _categories
                    .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                    .toList(),
                onChanged: (val) {
                  if (val != null) setState(() => _selectedCategory = val);
                },
              ),

              if (_selectedCategory == 'Others') ...[
                const SizedBox(height: 16),
                _fieldLabel('Specify Category', required: true),
                TextField(
                  controller: _customCategoryController,
                  decoration: _underlineDecoration(hintText: 'Enter expense category'),
                ),
              ],

              const SizedBox(height: 16),
              Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _fieldLabel('Expense Date', required: true),
                        InkWell(
                          onTap: _pickDate,
                          child: InputDecorator(
                            decoration: _underlineDecoration(),
                            child: Text(
                              _formatDate(_expenseDate),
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
                        _fieldLabel('Amount (₹)', required: true),
                        TextField(
                          controller: _amountController,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: _underlineDecoration(hintText: '850'),
                        ),
                      ],
                    ),
                  ),
                ],
              ),

              const SizedBox(height: 16),
              _fieldLabel('Description', required: true),
              TextField(
                controller: _descriptionController,
                decoration: _underlineDecoration(hintText: 'Diesel, Andheri pump'),
              ),

              const SizedBox(height: 18),
              _fieldLabel('Receipt / Bill', required: true),
              DashedUploadBox(
                label: 'Tap to upload receipt or bill file',
                selectedFileName: _attachedFileName,
                onTap: _pickReceipt,
                onClear: () => setState(() {
                  _attachedFileName = null;
                  _attachedFilePath = null;
                }),
              ),

              const SizedBox(height: 24),
              SizedBox(
                width: double.infinity,
                height: 48,
                child: ElevatedButton(
                  onPressed: _isSubmitting ? null : _submitExpense,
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
                          'SUBMIT EXPENSE',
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
