"""
Build and Package Script for Autoriders Variance Calculator Automation
======================================================================
Compiles the complete pipeline (extraction -> db -> variance -> dashboard refresh -> email)
into a standalone Windows distribution: dist/main/main.exe
"""

import os
import shutil
import subprocess
import sys

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DIST_DIR = os.path.join(PROJECT_ROOT, "dist")
OUTPUT_APP_DIR = os.path.join(DIST_DIR, "main")

def log(msg: str):
    print(f"\n[BUILD] {msg}")

def run_pyinstaller():
    log("Running PyInstaller to compile main.spec...")
    cmd = [sys.executable, "-m", "PyInstaller", "--clean", "main.spec"]
    result = subprocess.run(cmd, cwd=PROJECT_ROOT)
    if result.returncode != 0:
        log(f"ERROR: PyInstaller compilation failed with code {result.returncode}")
        sys.exit(result.returncode)
    log("PyInstaller compilation succeeded!")

def sync_assets():
    log("Synchronizing configuration and data assets into distribution folder...")

    # 1. Copy .env
    src_env = os.path.join(PROJECT_ROOT, ".env")
    dst_env = os.path.join(OUTPUT_APP_DIR, ".env")
    if os.path.exists(src_env):
        shutil.copy2(src_env, dst_env)
        log(f"Copied .env -> {dst_env}")
    else:
        log("WARNING: .env not found in project root!")

    # 2. Ensure Data/ directories exist
    data_folders = [
        "Dashboard",
        "GPS_Details",
        "GPS_Distance",
        "Result",
        "Violation_Reports",
    ]
    for folder in data_folders:
        dst_folder = os.path.join(OUTPUT_APP_DIR, "Data", folder)
        os.makedirs(dst_folder, exist_ok=True)

    # 3. Copy Dashboards (.pbix)
    src_dash = os.path.join(PROJECT_ROOT, "Data", "Dashboard")
    dst_dash = os.path.join(OUTPUT_APP_DIR, "Data", "Dashboard")
    if os.path.exists(src_dash):
        for item in os.listdir(src_dash):
            if item.endswith(".pbix"):
                s_file = os.path.join(src_dash, item)
                d_file = os.path.join(dst_dash, item)
                shutil.copy2(s_file, d_file)
                log(f"Synced Dashboard: {item}")

    # 4. Ensure logs folder exists
    logs_dir = os.path.join(OUTPUT_APP_DIR, "logs")
    os.makedirs(logs_dir, exist_ok=True)

    # 5. Verify Playwright browsers
    ms_playwright_dir = os.path.join(OUTPUT_APP_DIR, "ms-playwright")
    if not os.path.exists(ms_playwright_dir):
        # Check system local app data
        local_app_data = os.getenv("LOCALAPPDATA", "")
        system_pw = os.path.join(local_app_data, "ms-playwright")
        if os.path.exists(system_pw):
            log(f"Copying portable ms-playwright from {system_pw}...")
            shutil.copytree(system_pw, ms_playwright_dir)
        else:
            log("WARNING: ms-playwright browser binaries not found next to executable.")

    # 6. Create root launcher: Run_Automation.bat
    launcher_path = os.path.join(PROJECT_ROOT, "Run_Automation.bat")
    with open(launcher_path, "w", encoding="utf-8") as f:
        f.write("@echo off\r\n")
        f.write("title Autoriders GPS & Variance Automation Pipeline\r\n")
        f.write("cd /d \"%~dp0dist\\main\"\r\n")
        f.write("main.exe %*\r\n")
        f.write("pause\r\n")
    log(f"Created root launcher: {launcher_path}")

def main():
    log("Starting Autoriders Automation Package Build...")
    run_pyinstaller()
    sync_assets()
    log("=" * 60)
    log("PACKAGE BUILD COMPLETE!")
    log(f"Executable location: {os.path.join(OUTPUT_APP_DIR, 'main.exe')}")
    log(f"Root launcher:       {os.path.join(PROJECT_ROOT, 'Run_Automation.bat')}")
    log("=" * 60)

if __name__ == "__main__":
    main()

