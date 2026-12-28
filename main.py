"""
Entry point for GPS Vendor Parallel Extraction & Variance Pipeline.
Forwards execution to app.main.
"""

import sys
import os
import asyncio

# Ensure project root and app directory are on sys.path
if getattr(sys, "frozen", False):
    _PROJECT_ROOT = os.path.dirname(sys.executable)
    _APP_DIR = os.path.join(_PROJECT_ROOT, "app") if os.path.exists(os.path.join(_PROJECT_ROOT, "app")) else _PROJECT_ROOT
else:
    _PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
    _APP_DIR = os.path.join(_PROJECT_ROOT, "app")
for _p in (_PROJECT_ROOT, _APP_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.main import (
    main,
    parse_cli_args,
    logger,
    get_yesterday_date_range,
    get_date_range,
    load_vehicle_data,
    perform_login,
)

if __name__ == "__main__":
    cli_args = parse_cli_args()
    try:
        asyncio.run(main(cli_args))
    except Exception as _fatal:
        logger.error(f"[FATAL] Unhandled exception: {_fatal}", exc_info=True)
        import traceback
        traceback.print_exc()
    finally:
        if getattr(sys, "frozen", False):
            print("\n" + "=" * 60)
            print("Pipeline finished. Press Enter to close this window...")
            print("=" * 60)
            try:
                input()
            except (EOFError, KeyboardInterrupt):
                pass
