import 'package:flutter/material.dart';
import '../config/app_theme.dart';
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

  String _selectedCategory = 'Fuel';
  DateTime _expenseDate = DateTime.now();
  final _customCategoryController = TextEditingController();
  final _amountController = TextEditingController();
  final _descriptionController = TextEditingController();
  String? _attachedFileName;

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

  void _pickMockReceipt() {
    setState(() {
      _attachedFileName =
          'receipt_${_selectedCategory.toLowerCase()}_${_expenseDate.day}${_expenseDate.month}.pdf';
    });
  }

  void _submitExpense() {
    final categoryLabel = _selectedCategory == 'Others'
        ? _customCategoryController.text.trim()
        : _selectedCategory;
    if (categoryLabel.isEmpty) {
      _showMsg('Please specify the expense category.', isError: true);
      return;
    }
    if (_amountController.text.trim().isEmpty ||
        (double.tryParse(_amountController.text.trim()) ?? 0) <= 0) {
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

    _showMsg('Expense submitted for $categoryLabel (₹${_amountController.text.trim()}).');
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

              // Direct Form Fields (No outer card, underline inputs)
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
              _fieldLabel('Description (Required)'),
              TextField(
                controller: _descriptionController,
                decoration: _underlineDecoration(hintText: 'Diesel, Andheri pump'),
              ),

              const SizedBox(height: 18),
              _fieldLabel('Receipt / Bill', required: true),
              DashedUploadBox(
                label: 'Tap to upload receipt or bill file',
                selectedFileName: _attachedFileName,
                onTap: _pickMockReceipt,
                onClear: () => setState(() => _attachedFileName = null),
              ),

              const SizedBox(height: 24),
              SizedBox(
                width: double.infinity,
                height: 48,
                child: ElevatedButton(
                  onPressed: _submitExpense,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: AppColors.emeraldGreen,
                    foregroundColor: Colors.white,
                    elevation: 0,
                    shape: const RoundedRectangleBorder(
                      borderRadius: BorderRadius.zero,
                    ),
                  ),
                  child: const Text(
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
