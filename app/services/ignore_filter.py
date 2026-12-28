"""
Ignore Vehicle Filtering Module
================================
Filters out vehicles specified in Ignore.xlsx for their respective GPS vendors.
Runs immediately after portal extraction and before pushing DataFrames to distance.db.
"""

import logging
import os
from typing import Optional, Set, Tuple

import pandas as pd

logger = logging.getLogger("gps_automation.ignore")

# App/project root path discovery
_SERVICES_DIR = os.path.dirname(os.path.abspath(__file__))
_APP_DIR = os.path.dirname(_SERVICES_DIR)
_PROJECT_ROOT = os.path.dirname(_APP_DIR)


def canonical_vendor(name: str) -> str:
    """
    Normalize vendor names to a canonical token for fuzzy-resilient comparison.
    Handles variations like 'Force i-Pulse' vs 'Force', 'TM Fleet Edge' vs 'Tata', etc.
    """
    if not name:
        return ""
    s = name.replace(" ", "").replace("-", "").replace("_", "").lower()
    if "aditi" in s:
        return "aditi"
    if "mapmyindia" in s or "mmi" in s:
        return "mapmyindia"
    if "sensel" in s:
        return "sensel"
    if "transight" in s:
        return "transight"
    if "force" in s or "ipulse" in s:
        return "force"
    if "tata" in s or "fleetedge" in s or "tm" in s:
        return "tata"
    if "eicher" in s:
        return "eicher"
    return s


def get_reg_variants(norm_v: str) -> list[str]:
    """
    Handle Telangana state code change (TS <-> TG) and formatting variations.
    E.g. TS07Y0253 <-> TG07Y0253.
    """
    clean = norm_v.replace(" ", "").replace("-", "").upper()
    variants = [clean]
    if clean.startswith("TS") and len(clean) >= 4 and clean[2:4].isdigit():
        variants.append("TG" + clean[2:])
    elif clean.startswith("TG") and len(clean) >= 4 and clean[2:4].isdigit():
        variants.append("TS" + clean[2:])
    return variants


def load_ignore_set(ignore_file_path: Optional[str] = None) -> Set[Tuple[str, str]]:
    """
    Load Ignore.xlsx and return a set of (normalized_vehicle_no, canonical_vendor_name).
    Handles combined vendor fields such as 'Mapmyindia+Aditi Tracking', and TS <-> TG aliases.

    Returns:
        Set of tuples: (normalized_v_no, canonical_vendor)
    """
    if ignore_file_path is None:
        candidates = [
            os.path.join(_PROJECT_ROOT, "Data", "GPS_Details", "Ignore.xlsx"),
            os.path.join(_PROJECT_ROOT, "Data", "GPS_Details", "ignore.xlsx"),
            os.path.join(_PROJECT_ROOT, "Data", "Ignore.xlsx"),
            os.path.join(_PROJECT_ROOT, "Data", "ignore.xlsx"),
        ]
        try:
            from config import GPS_DETAILS_DIR, DATA_DIR
            candidates.insert(0, os.path.join(GPS_DETAILS_DIR, "Ignore.xlsx"))
            candidates.insert(1, os.path.join(DATA_DIR, "Ignore.xlsx"))
        except ImportError:
            pass

        for path in candidates:
            if os.path.exists(path):
                ignore_file_path = path
                break

    if not ignore_file_path or not os.path.exists(ignore_file_path):
        logger.warning(f"[Ignore Filter] Ignore file not found at {ignore_file_path}")
        return set()

    try:
        df = pd.read_excel(ignore_file_path, engine="openpyxl")
    except Exception as e:
        logger.error(f"[Ignore Filter] Failed to read ignore file '{ignore_file_path}': {e}")
        return set()

    veh_col = None
    for c in ("Vehicle No", "vehicle_no", "Vehicle_No", "Vehicle"):
        if c in df.columns:
            veh_col = c
            break

    vend_col = None
    for c in ("GPS  Vendor", "GPS Vendor", "gps_vendor", "Vendor"):
        if c in df.columns:
            vend_col = c
            break

    if not veh_col:
        logger.warning(f"[Ignore Filter] No Vehicle No column found in '{ignore_file_path}'")
        return set()

    ignore_set: Set[Tuple[str, str]] = set()
    for _, row in df.iterrows():
        v_no = str(row.get(veh_col, "") or "").strip()
        if not v_no or v_no.lower() in ("nan", "none"):
            continue

        raw_vend = str(row.get(vend_col, "") or "").strip() if vend_col else ""
        vendors_to_add = []
        if raw_vend and raw_vend.lower() not in ("nan", "none"):
            # Handles combined entries like 'Mapmyindia+Aditi Tracking'
            parts = [p.strip() for p in raw_vend.split("+") if p.strip()]
            for p in parts:
                vendors_to_add.append(canonical_vendor(p))
        else:
            # If no vendor specified, ignore across all vendors
            vendors_to_add.append("")

        for v_variant in get_reg_variants(v_no):
            for c_vend in vendors_to_add:
                ignore_set.add((v_variant, c_vend))

    logger.info(
        f"[Ignore Filter] Loaded {len(ignore_set)} vehicle-vendor ignore rules from {os.path.basename(ignore_file_path)}"
    )
    return ignore_set


def filter_ignored_vehicles(
    df: Optional[pd.DataFrame],
    vendor_name: str,
    ignore_set: Set[Tuple[str, str]],
) -> Tuple[Optional[pd.DataFrame], int]:
    """
    Remove vehicles matching (vehicle_no, vendor_name) from df.
    Emits log for each removed vehicle and a summary log.

    Args:
        df: Input DataFrame (vendor extraction result)
        vendor_name: GPS vendor name (e.g. 'Aditi Tracking', 'Mapmyindia')
        ignore_set: Set of (norm_v_no, canonical_vendor) from load_ignore_set()

    Returns:
        (filtered_df, removed_count)
    """
    if df is None or df.empty or not ignore_set:
        return df, 0

    veh_col = None
    for c in ("Vehicle No", "vehicle_no", "Vehicle_No", "Vehicle"):
        if c in df.columns:
            veh_col = c
            break

    if not veh_col:
        return df, 0

    c_vendor = canonical_vendor(vendor_name)
    keep_mask = []
    removed_vehicles = []

    for _, row in df.iterrows():
        raw_v = str(row.get(veh_col, "") or "").strip()
        norm_v = raw_v.replace(" ", "").upper()

        # Check if matched for this vendor or universal ignore across registration variants (e.g. TG/TS)
        matched = False
        for v_variant in get_reg_variants(raw_v):
            if (v_variant, c_vendor) in ignore_set or (v_variant, "") in ignore_set:
                matched = True
                break

        if matched:
            keep_mask.append(False)
            removed_vehicles.append(raw_v)
            logger.info(f"[IGNORE] Removed {raw_v:<12} from {vendor_name} (matched in Ignore.xlsx)")
        else:
            keep_mask.append(True)

    removed_count = len(removed_vehicles)
    if removed_count > 0:
        filtered_df = df[keep_mask].copy().reset_index(drop=True)
        logger.info(
            f"[IGNORE] {vendor_name}: removed {removed_count} of {len(df)} vehicles ({len(filtered_df)} retained)"
        )
        return filtered_df, removed_count

    return df, 0
