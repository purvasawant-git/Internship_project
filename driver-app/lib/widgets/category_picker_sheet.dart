import 'package:flutter/material.dart';
import '../config/app_theme.dart';
import '../services/api_service.dart';

class CategoryPickerSheet extends StatefulWidget {
  final String? selectedCategory;
  final int? branchId;
  final String title;

  const CategoryPickerSheet({
    super.key,
    this.selectedCategory,
    this.branchId,
    this.title = 'Select Ride Category',
  });

  static Future<String?> show(
    BuildContext context, {
    String? selectedCategory,
    int? branchId,
    String title = 'Select Ride Category',
  }) {
    return showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (ctx) => CategoryPickerSheet(
        selectedCategory: selectedCategory,
        branchId: branchId,
        title: title,
      ),
    );
  }

  @override
  State<CategoryPickerSheet> createState() => _CategoryPickerSheetState();
}

class _CategoryPickerSheetState extends State<CategoryPickerSheet> {
  final TextEditingController _searchController = TextEditingController();
  final ApiService _api = ApiService();

  static final Map<int?, List<String>> _cachedCategories = {};
  static const List<String> defaultFallbackCategories = [
    'Corporate',
  ];

  List<String> _allCategories = [];
  List<String> _filteredCategories = [];
  bool _isLoading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final cached = _cachedCategories[widget.branchId];
    if (cached != null && cached.isNotEmpty) {
      _allCategories = List.from(cached);
      _filteredCategories = List.from(cached);
    } else {
      _isLoading = true;
    }
    _fetchCategories();
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _fetchCategories() async {
    if (_allCategories.isEmpty && mounted) {
      setState(() {
        _isLoading = true;
        _error = null;
      });
    }
    try {
      int? branchId = widget.branchId;
      if (branchId == null) {
        final cachedBranch = await _api.storage.read(key: 'driver_branch_id');
        if (cachedBranch != null) {
          branchId = int.tryParse(cachedBranch);
        }
      }
      final queryParams = <String, dynamic>{};
      if (branchId != null) {
        queryParams['branch_id'] = branchId;
      }
      final res = await _api.dio.get('/v1/categories', queryParameters: queryParams);
      if (res.statusCode == 200 && res.data is List) {
        final List<dynamic> list = res.data;
        final names = list
            .map((item) => (item['name'] ?? '').toString())
            .where((name) => name.isNotEmpty)
            .toList();
        if (names.isNotEmpty) {
          _cachedCategories[widget.branchId] = names;
          _allCategories = names;
          _onSearchChanged(_searchController.text);
        }
      }
    } catch (_) {
      if (_allCategories.isEmpty) {
        _error = 'Failed to load categories. Please check connection.';
        _allCategories = List.from(defaultFallbackCategories);
        _filteredCategories = List.from(defaultFallbackCategories);
      }
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  void _onSearchChanged(String query) {
    final q = query.trim().toLowerCase();
    setState(() {
      if (q.isEmpty) {
        _filteredCategories = List.from(_allCategories);
      } else {
        _filteredCategories = _allCategories
            .where((cat) => cat.toLowerCase().contains(q))
            .toList();
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final bottomInset = MediaQuery.of(context).viewInsets.bottom;

    return Container(
      constraints: BoxConstraints(
        maxHeight: MediaQuery.of(context).size.height * 0.85,
      ),
      margin: EdgeInsets.only(bottom: bottomInset),
      decoration: const BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          // Drag handle
          Center(
            child: Container(
              margin: const EdgeInsets.only(top: 10, bottom: 8),
              width: 38,
              height: 4,
              decoration: BoxDecoration(
                color: AppColors.border,
                borderRadius: BorderRadius.circular(2),
              ),
            ),
          ),

          // Header
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Expanded(
                  child: Text(
                    widget.title,
                    style: const TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w700,
                      color: AppColors.primaryNavy,
                    ),
                  ),
                ),
                IconButton(
                  icon: const Icon(Icons.close, size: 20, color: AppColors.textMuted),
                  onPressed: () => Navigator.pop(context),
                  padding: EdgeInsets.zero,
                  constraints: const BoxConstraints(),
                ),
              ],
            ),
          ),

          // Search Bar
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 12),
            child: TextField(
              controller: _searchController,
              onChanged: _onSearchChanged,
              decoration: InputDecoration(
                hintText: 'Search ride category...',
                hintStyle: const TextStyle(fontSize: 13, color: AppColors.textMuted),
                prefixIcon: const Icon(Icons.search, size: 20, color: AppColors.textMuted),
                suffixIcon: _searchController.text.isNotEmpty
                    ? IconButton(
                        icon: const Icon(Icons.clear, size: 16, color: AppColors.textMuted),
                        onPressed: () {
                          _searchController.clear();
                          _onSearchChanged('');
                        },
                      )
                    : null,
                filled: true,
                fillColor: AppColors.mutedGray,
                contentPadding: const EdgeInsets.symmetric(vertical: 10, horizontal: 12),
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(10),
                  borderSide: const BorderSide(color: AppColors.border),
                ),
                enabledBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(10),
                  borderSide: const BorderSide(color: AppColors.border),
                ),
                focusedBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(10),
                  borderSide: const BorderSide(color: AppColors.primaryNavy, width: 1.5),
                ),
              ),
            ),
          ),

          const Divider(height: 1, color: AppColors.border),

          // Content List
          Flexible(
            child: _isLoading
                ? const Padding(
                    padding: EdgeInsets.all(40),
                    child: Center(
                      child: CircularProgressIndicator(color: AppColors.primaryNavy),
                    ),
                  )
                : _error != null
                    ? Padding(
                        padding: const EdgeInsets.all(32),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            const Icon(Icons.error_outline, size: 36, color: AppColors.errorRed),
                            const SizedBox(height: 8),
                            Text(
                              _error!,
                              textAlign: TextAlign.center,
                              style: const TextStyle(fontSize: 13, color: AppColors.textSecondary),
                            ),
                            const SizedBox(height: 12),
                            TextButton(
                              onPressed: _fetchCategories,
                              child: const Text('Retry'),
                            ),
                          ],
                        ),
                      )
                    : _filteredCategories.isEmpty
                        ? Padding(
                            padding: const EdgeInsets.all(32),
                            child: Center(
                              child: Text(
                                _searchController.text.isEmpty
                                    ? 'No categories available'
                                    : 'No categories matching "${_searchController.text}"',
                                style: const TextStyle(fontSize: 13, color: AppColors.textMuted),
                              ),
                            ),
                          )
                        : ListView.separated(
                            shrinkWrap: true,
                            padding: const EdgeInsets.symmetric(vertical: 8),
                            itemCount: _filteredCategories.length,
                            separatorBuilder: (_, _) => const Divider(
                              height: 1,
                              color: AppColors.border,
                              indent: 20,
                              endIndent: 20,
                            ),
                            itemBuilder: (context, index) {
                              final cat = _filteredCategories[index];
                              final isSelected = widget.selectedCategory?.trim().toLowerCase() ==
                                  cat.trim().toLowerCase();

                              return ListTile(
                                dense: true,
                                contentPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 4),
                                title: Text(
                                  cat,
                                  style: TextStyle(
                                    fontSize: 13.5,
                                    fontWeight: isSelected ? FontWeight.w700 : FontWeight.w500,
                                    color: isSelected ? AppColors.crimson : AppColors.textPrimary,
                                  ),
                                ),
                                trailing: isSelected
                                    ? const Icon(
                                        Icons.check_circle_rounded,
                                        color: AppColors.crimson,
                                        size: 20,
                                      )
                                    : null,
                                onTap: () {
                                  Navigator.pop(context, cat);
                                },
                              );
                            },
                          ),
          ),
          const SizedBox(height: 12),
        ],
      ),
    );
  }
}
