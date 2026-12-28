"""
GPS Vendor Configuration
========================
Central configuration for all GPS vendor login details, Excel file paths,
and DOM selectors for each vendor's login page.
Reads credentials dynamically from .env instead of hardcoding.
"""

import os
import sys
from dataclasses import dataclass, field
from typing import Optional

# Base directory for data files (project root)
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATA_DIR = os.path.join(BASE_DIR, "Data")
GPS_DETAILS_DIR = os.path.join(DATA_DIR, "GPS_Details")
GPS_DISTANCE_DIR = os.path.join(DATA_DIR, "GPS_Distance")

# ─────────────────────────────────────────────────────────────────────────────
# Load Environment Variables (.env -> config.py)
# ─────────────────────────────────────────────────────────────────────────────

ENV_PATH = os.path.join(BASE_DIR, ".env")

try:
    from dotenv import load_dotenv
    load_dotenv(ENV_PATH, override=True)
except ImportError:
    # Fallback parser if python-dotenv is not installed
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())


@dataclass
class VendorConfig:
    """Configuration for a single GPS vendor portal."""

    name: str
    excel_file: str  # Filename inside Data/GPS_Details/ directory
    url: str
    username: str
    password: str

    # CSS / Playwright selectors for login form elements
    username_selector: str
    password_selector: str
    submit_selector: str

    # If True, the login page is a JS SPA that needs extra wait time
    is_spa: bool = False

    # Optional: timeout in ms to wait for selectors on SPA pages
    spa_load_timeout: int = 15_000

    @property
    def excel_path(self) -> str:
        """Full absolute path to the vendor's Excel file."""
        # 1. Check inside GPS_Details folder
        details_path = os.path.join(GPS_DETAILS_DIR, self.excel_file)
        if os.path.exists(details_path):
            return details_path

        # 1b. Check alternative OPS master filenames if applicable
        if self.excel_file in ("Master.xlsx", "OPS_Master.xlsx", "OPS_New_Master.xlsx"):
            for alt_name in ("OPS_New_Master.xlsx", "OPS_Master.xlsx", "Master.xlsx"):
                alt_details = os.path.join(GPS_DETAILS_DIR, alt_name)
                if os.path.exists(alt_details):
                    return alt_details

        # 2. Fallback to Data/ root folder
        data_path = os.path.join(DATA_DIR, self.excel_file)
        if os.path.exists(data_path):
            return data_path

        if self.excel_file in ("Master.xlsx", "OPS_Master.xlsx", "OPS_New_Master.xlsx"):
            for alt_name in ("OPS_New_Master.xlsx", "OPS_Master.xlsx", "Master.xlsx"):
                alt_data = os.path.join(DATA_DIR, alt_name)
                if os.path.exists(alt_data):
                    return alt_data

        # Default to GPS_Details path
        return details_path


# ─────────────────────────────────────────────────────────────────────────────
# Vendor Configurations (Loaded from .env)
# ─────────────────────────────────────────────────────────────────────────────

MAPMYINDIA = VendorConfig(
    name="Mapmyindia",
    excel_file="OPS_New_Master.xlsx",
    url=os.getenv("MAPMYINDIA_URL"),
    username=os.getenv("MAPMYINDIA_USERNAME"),
    password=os.getenv("MAPMYINDIA_PASSWORD"),
    # InTouch NextGen Angular SPA selectors
    username_selector='input[name="email"]',
    password_selector='input[name="password"]',
    submit_selector="button.enter_btn",
    is_spa=True,
    spa_load_timeout=20_000,
)

ADITI_TRACKING = VendorConfig(
    name="Aditi Tracking",
    excel_file="OPS_New_Master.xlsx",
    url=os.getenv("ADITI_URL"),
    username=os.getenv("ADITI_USERNAME"),
    password=os.getenv("ADITI_PASSWORD"),
    username_selector="#username",
    password_selector="#password",
    submit_selector='#login_form button[name="submit"][type="submit"]',
    is_spa=False,
)

SENSEL_TECHNOLOGY = VendorConfig(
    name="Sensel Technology",
    excel_file="OPS_New_Master.xlsx",
    url=os.getenv("SENSEL_URL"),
    username=os.getenv("SENSEL_USERNAME"),
    password=os.getenv("SENSEL_PASSWORD"),
    # Sensel Telematics selectors
    username_selector="#Username",
    password_selector="#Password",
    submit_selector="#LoginButton",
    is_spa=False,
)

TRANSIGHT_COMPASS_PRO = VendorConfig(
    name="Transight Compass Pro",
    excel_file="OPS_New_Master.xlsx",
    url=os.getenv("TRANSIGHT_URL"),
    username=os.getenv("TRANSIGHT_USERNAME"),
    password=os.getenv("TRANSIGHT_PASSWORD"),
    # Transight Compass Pro selectors
    username_selector='input[name="username"]',
    password_selector='input[name="password"]',
    submit_selector="#btn_submit",
    is_spa=False,
)

FORCE_IPULSE = VendorConfig(
    name="Force i-Pulse",
    excel_file="OPS_New_Master.xlsx",
    url=os.getenv("FORCE_URL"),
    username=os.getenv("FORCE_USERNAME"),
    password=os.getenv("FORCE_PASSWORD"),
    # Force i-Pulse Angular SPA selectors
    username_selector="#userName",
    password_selector="input[type='password']",
    submit_selector="button[type='submit']:has-text('Login')",
    is_spa=True,
    spa_load_timeout=20_000,
)

TATA_FLEET_EDGE = VendorConfig(
    name="TM Fleet Edge",
    excel_file="OPS_New_Master.xlsx",
    url=os.getenv("TATA_URL"),
    username=os.getenv("TATA_USERNAME"),
    password=os.getenv("TATA_PASSWORD"),
    # Tata Motors Fleet Edge selectors
    username_selector='input[name="username"]',
    password_selector='input[name="password"]',
    submit_selector="button.btn-login",
    is_spa=True,
    spa_load_timeout=20_000,
)

MY_EICHER = VendorConfig(
    name="My Eicher",
    excel_file="OPS_New_Master.xlsx",
    url=os.getenv("EICHER_URL", "https://www.myeicher.in/kam-portal/auth/login"),
    username=os.getenv("EICHER_USERNAME_1") or os.getenv("EICHER_USERNAME"),
    password=os.getenv("EICHER_PASSWORD_1") or os.getenv("EICHER_PASSWORD"),
    # My Eicher Angular SPA selectors
    username_selector="#mobile",
    password_selector="#pwd",
    submit_selector="button:has-text('LOGIN')",
    is_spa=True,
    spa_load_timeout=20_000,
)

OPS_MANIFEST_V3 = VendorConfig(
    name="OPS_ManifestV3",
    excel_file="OPS_New_Master.xlsx",
    url=os.getenv("OPS_URL", "https://app.indecab.com/login"),
    username=os.getenv("OPS_USERNAME"),
    password=os.getenv("OPS_PASSWORD"),
    # Autoriders Indicab Portal selectors (2-step login)
    username_selector='input[name="email"]',
    password_selector='input[type="password"]',
    submit_selector='button:has-text("LOGIN")',
    is_spa=True,
    spa_load_timeout=20_000,
)

EXCEL_EXPORT = VendorConfig(
    name="Indecab_Excel_Export",
    excel_file="OPS_New_Master.xlsx",
    url=os.getenv("EXCEL_URL", os.getenv("OPS_URL", "https://app.indecab.com/login")),
    username=os.getenv("EXCEL_USERNAME", os.getenv("OPS_USERNAME")),
    password=os.getenv("EXCEL_PASSWORD", os.getenv("OPS_PASSWORD")),
    # Autoriders Indicab Excel Export selectors (2-step login)
    username_selector='input[name="email"]',
    password_selector='input[type="password"]',
    submit_selector='button:has-text("LOGIN")',
    is_spa=True,
    spa_load_timeout=20_000,
)

# All vendors in processing order (TM Fleet Edge temporarily disabled per requirement)
ALL_VENDORS: list[VendorConfig] = [
    MAPMYINDIA,
    ADITI_TRACKING,
    SENSEL_TECHNOLOGY,
    TRANSIGHT_COMPASS_PRO,
    FORCE_IPULSE,
    # TATA_FLEET_EDGE,  # Temporarily excluded per requirement
    MY_EICHER,
    OPS_MANIFEST_V3,
    EXCEL_EXPORT,
]

# Excel column names (matching the actual sheet headers)
COL_VEHICLE_NO = "Vehicle No"
COL_GPS_VENDOR = "GPS  Vendor"  # Note: double space in original data
COL_GPS_STATUS = "GPS Status"
COL_STR_CORPORATE = "STR/Corporate"
COL_CAR_BUS = "Car/Bus"
COL_CITY = "City"
COL_SOURCE = "Source"
COL_VARIANT = "Variant"
COL_VEHICLE_TYPE = "Vehicle Type"
