import 'package:flutter/material.dart';
import '../config/app_theme.dart';

class AppBrandHeader extends StatelessWidget {
  const AppBrandHeader({super.key});

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Image.asset(
          'assets/images/autoriders_logo.png',
          height: 32,
          fit: BoxFit.contain,
          errorBuilder: (context, error, stackTrace) => const Icon(
            Icons.directions_car_rounded,
            color: AppColors.crimson,
            size: 24,
          ),
        ),
        const SizedBox(width: 8),
        const Expanded(
          child: Text(
            'AUTORIDERS INTERNATIONAL LTD.',
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w800,
              color: AppColors.primaryNavy,
              letterSpacing: 0.3,
            ),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ),
      ],
    );
  }
}
