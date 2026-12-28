import socket
import time
from datetime import date, datetime, timezone
from functools import lru_cache
from typing import Any
from urllib.parse import urlparse

from django.conf import settings
from django.core.cache import cache
from pymongo import MongoClient

from apps.accounts.models import Branch
from apps.categories.models import RideCategory
from apps.drivers.models import Driver

ATT_CONFIG_TTL = 300  # 5 minutes

DEFAULT_ATTENDANCE_RULES = {
    "start_window_mins": 10,
    "evaluation_grace_mins": 60,
    "allowed_shortfall_mins": 15,
    "geofence_radius_m": 100.0,
    "weekly_off_days": [6],
    "offday_pay_rule": "extra_duty",
    "auto_mark_enabled": True,
    "auto_close_stale_hours": 16,
    "enforce_mock_gps_block": True,
}


_mongo_down_until: float = 0.0
_MONGO_CIRCUIT_COOLDOWN_S = 30.0


def is_mongo_available() -> bool:
    """Fast-fail TCP check with 30s circuit breaker so offline MongoDB never stalls requests."""
    global _mongo_down_until
    now = time.monotonic()
    if now < _mongo_down_until:
        return False

    parsed = urlparse(getattr(settings, "MONGO_URI", "mongodb://localhost:27017"))
    host = parsed.hostname or "localhost"
    port = parsed.port or 27017
    try:
        with socket.create_connection((host, port), timeout=0.15):
            return True
    except OSError:
        _mongo_down_until = now + _MONGO_CIRCUIT_COOLDOWN_S
        return False


@lru_cache(maxsize=1)
def _get_mongo_client() -> MongoClient:
    return MongoClient(
        settings.MONGO_URI,
        serverSelectionTimeoutMS=500,
        connectTimeoutMS=500,
        socketTimeoutMS=1500,
    )


def get_mongo_db():
    return _get_mongo_client()[settings.MONGO_DB_NAME]


def _validate_scope_id(scope: str, scope_id: int | str | None) -> int | str | None:
    if scope == "global":
        return None
    if scope_id is None:
        raise ValueError(f"scope_id is required for scope={scope}")
    if scope == "branch":
        bid = int(scope_id)
        if not Branch.objects.filter(id=bid).exists():
            raise ValueError(f"Branch {bid} does not exist in PostgreSQL.")
        return bid
    if scope == "category":
        cid = int(scope_id)
        if not RideCategory.objects.filter(id=cid).exists():
            raise ValueError(f"RideCategory {cid} does not exist in PostgreSQL.")
        return cid
    if scope == "driver":
        did = int(scope_id)
        if not Driver.objects.filter(id=did).exists():
            raise ValueError(f"Driver {did} does not exist in PostgreSQL.")
        return did
    if scope == "state":
        st = str(scope_id).strip()
        if not st:
            raise ValueError("state scope_id cannot be empty.")
        return st
    raise ValueError(f"Unsupported scope: {scope}")


def invalidate_attendance_config_cache(driver_id: int | None = None) -> None:
    if driver_id is not None:
        cache.delete(f"config:att:{driver_id}")
        return
    # Best-effort wildcard clear when using django-redis; safe no-op on LocMemCache
    if hasattr(cache, "delete_pattern"):
        cache.delete_pattern("config:att:*")


def resolve_attendance_config(driver: Driver) -> dict[str, Any]:
    """
    Resolve 4-level attendance policy from MongoDB (driver > category > branch > global),
    cached 5 min in Redis under config:att:{driver_id}.
    """
    cache_key = f"config:att:{driver.id}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    db = get_mongo_db()
    col = db["attendance_configs"]

    queries = [{"scope": "global", "scope_id": None}]
    if driver.branch_id:
        queries.append({"scope": "branch", "scope_id": driver.branch_id})
    if driver.ride_category_id:
        queries.append({"scope": "category", "scope_id": driver.ride_category_id})
    queries.append({"scope": "driver", "scope_id": driver.id})

    docs = {
        (d.get("scope"), d.get("scope_id")): d.get("rules", {})
        for d in col.find({"$or": queries})
    }

    merged = dict(DEFAULT_ATTENDANCE_RULES)
    for scope_key in (
        ("global", None),
        ("branch", driver.branch_id),
        ("category", driver.ride_category_id),
        ("driver", driver.id),
    ):
        if scope_key in docs and isinstance(docs[scope_key], dict):
            merged.update(docs[scope_key])

    cache.set(cache_key, merged, timeout=ATT_CONFIG_TTL)
    return merged


def upsert_attendance_config(scope: str, scope_id: int | str | None, rules: dict[str, Any], updated_by: int) -> dict[str, Any]:
    validated_id = _validate_scope_id(scope, scope_id)
    if not isinstance(rules, dict) or not rules:
        raise ValueError("rules must be a non-empty object.")

    now = datetime.now(timezone.utc)
    db = get_mongo_db()
    db["attendance_configs"].update_one(
        {"scope": scope, "scope_id": validated_id},
        {"$set": {"rules": rules, "updated_by": updated_by, "updated_at": now}},
        upsert=True,
    )
    invalidate_attendance_config_cache(validated_id if scope == "driver" else None)
    return {"scope": scope, "scope_id": validated_id, "rules": rules}


def upsert_versioned_rule(
    collection_name: str,
    scope: str,
    scope_id: int | str | None,
    payload: dict[str, Any],
    effective_from: date,
    created_by: int,
) -> dict[str, Any]:
    """
    Atomically-ordered versioning for salary_configs and tax_regime_rules:
    1. Validate PostgreSQL IDs.
    2. Insert the new active version FIRST (so there is never a gap with zero active rules).
    3. Close effective_to on any older active version.
    """
    validated_id = _validate_scope_id(scope, scope_id)
    now = datetime.now(timezone.utc)
    eff_iso = effective_from.isoformat()

    db = get_mongo_db()
    col = db[collection_name]

    new_doc = {
        **payload,
        "scope": scope,
        "scope_id": validated_id,
        "effective_from": eff_iso,
        "effective_to": None,
        "is_active": True,
        "created_by": created_by,
        "created_at": now,
    }
    res = col.insert_one(new_doc)
    col.update_many(
        {
            "_id": {"$ne": res.inserted_id},
            "scope": scope,
            "scope_id": validated_id,
            "effective_to": None,
            "is_active": True,
        },
        {"$set": {"effective_to": eff_iso, "is_active": False}},
    )
    new_doc["_id"] = str(res.inserted_id)
    return new_doc


def get_active_salary_config(driver: Driver, as_of: date) -> dict[str, Any]:
    """Resolve effective-dated salary package (driver > category). Raises ValueError if missing."""
    db = get_mongo_db()
    col = db["salary_configs"]
    as_of_iso = as_of.isoformat()

    date_filter = {
        "effective_from": {"$lte": as_of_iso},
        "$or": [{"effective_to": None}, {"effective_to": {"$gt": as_of_iso}}],
    }

    doc = col.find_one({"scope": "driver", "scope_id": driver.id, **date_filter}, sort=[("effective_from", -1)])
    if not doc and driver.ride_category_id:
        doc = col.find_one({"scope": "category", "scope_id": driver.ride_category_id, **date_filter}, sort=[("effective_from", -1)])
    if not doc:
        raise ValueError(f"Missing salary_configs rule in MongoDB for driver {driver.id} as of {as_of_iso}.")
    doc["_id"] = str(doc["_id"])
    return doc


def get_active_tax_rules(branch_id: int | None, state: str | None, as_of: date) -> dict[str, Any]:
    """Resolve hierarchical tax_regime_rules (branch > state > global). Raises ValueError if global rule is missing."""
    db = get_mongo_db()
    col = db["tax_regime_rules"]
    as_of_iso = as_of.isoformat()

    date_filter = {
        "effective_from": {"$lte": as_of_iso},
        "$or": [{"effective_to": None}, {"effective_to": {"$gt": as_of_iso}}],
    }

    global_doc = col.find_one({"scope": "global", "scope_id": None, **date_filter}, sort=[("effective_from", -1)])
    if not global_doc:
        raise ValueError(f"Missing global tax_regime_rules in MongoDB as of {as_of_iso}.")

    merged = {k: v for k, v in global_doc.items() if k != "_id"}
    if state:
        st_doc = col.find_one({"scope": "state", "scope_id": state, **date_filter}, sort=[("effective_from", -1)])
        if st_doc:
            merged.update({k: v for k, v in st_doc.items() if k != "_id" and v is not None})
    if branch_id:
        br_doc = col.find_one({"scope": "branch", "scope_id": branch_id, **date_filter}, sort=[("effective_from", -1)])
        if br_doc:
            merged.update({k: v for k, v in br_doc.items() if k != "_id" and v is not None})
    return merged


def write_attendance_audit(event: dict[str, Any]) -> None:
    db = get_mongo_db()
    db["attendance_audits"].insert_one({**event, "created_at": datetime.now(timezone.utc)})


def write_time_series_metric(collection_name: str, doc: dict[str, Any]) -> None:
    db = get_mongo_db()
    ts_val = doc.get("ts")
    if isinstance(ts_val, str):
        ts_val = datetime.fromisoformat(ts_val.replace("Z", "+00:00"))
    elif ts_val is None:
        ts_val = datetime.now(timezone.utc)
    db[collection_name].insert_one({**doc, "ts": ts_val})
