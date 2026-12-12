import 'package:flutter/material.dart';
import '../config/app_theme.dart';

class DashedUploadBox extends StatelessWidget {
  final String label;
  final String? selectedFileName;
  final VoidCallback onTap;
  final VoidCallback? onClear;

  const DashedUploadBox({
    super.key,
    required this.label,
    required this.onTap,
    this.selectedFileName,
    this.onClear,
  });

  @override
  Widget build(BuildContext context) {
    final hasFile = selectedFileName != null && selectedFileName!.isNotEmpty;

    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.zero,
      child: CustomPaint(
        painter: _DashedRectPainter(
          color: hasFile ? AppColors.emeraldGreen : AppColors.textMuted,
          strokeWidth: 1.2,
          gap: 5,
          dash: 6,
        ),
        child: Container(
          width: double.infinity,
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),
          color: AppColors.surface,
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(
                Icons.upload_file_outlined,
                size: 28,
                color: hasFile ? AppColors.emeraldGreen : AppColors.textSecondary,
              ),
              const SizedBox(height: 8),
              Text(
                hasFile ? selectedFileName! : label,
                textAlign: TextAlign.center,
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: hasFile ? FontWeight.w600 : FontWeight.w500,
                  color: hasFile ? AppColors.emeraldGreen : AppColors.textSecondary,
                ),
              ),
              if (hasFile && onClear != null) ...[
                const SizedBox(height: 6),
                GestureDetector(
                  onTap: onClear,
                  child: const Text(
                    'Remove file',
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w600,
                      color: AppColors.crimson,
                    ),
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _DashedRectPainter extends CustomPainter {
  final Color color;
  final double strokeWidth;
  final double dash;
  final double gap;

  const _DashedRectPainter({
    required this.color,
    required this.strokeWidth,
    required this.dash,
    required this.gap,
  });

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = color
      ..strokeWidth = strokeWidth
      ..style = PaintingStyle.stroke;

    _drawDashedLine(canvas, paint, Offset.zero, Offset(size.width, 0));
    _drawDashedLine(canvas, paint, Offset(size.width, 0), Offset(size.width, size.height));
    _drawDashedLine(canvas, paint, Offset(size.width, size.height), Offset(0, size.height));
    _drawDashedLine(canvas, paint, Offset(0, size.height), Offset.zero);
  }

  void _drawDashedLine(Canvas canvas, Paint paint, Offset start, Offset end) {
    final total = (end - start).distance;
    final dir = (end - start) / total;
    double progress = 0;
    while (progress < total) {
      final segEnd = (progress + dash).clamp(0.0, total);
      canvas.drawLine(start + dir * progress, start + dir * segEnd, paint);
      progress += dash + gap;
    }
  }

  @override
  bool shouldRepaint(covariant _DashedRectPainter oldDelegate) {
    return oldDelegate.color != color ||
        oldDelegate.strokeWidth != strokeWidth ||
        oldDelegate.dash != dash ||
        oldDelegate.gap != gap;
  }
}
