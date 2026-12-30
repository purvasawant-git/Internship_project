from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.db import models, transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication, DriverJWTAuthentication
from apps.accounts.rbac import RBACPermission, has_perm
from apps.chauffeur_management.attendance.rulebook import ist_today
from apps.core.mongo import get_mongo_db, is_mongo_available
from apps.core.outbox import emit_outbox_event
from apps.core.scoping import apply_branch_and_category_scope
from apps.drivers.models import Driver
from apps.shifts.models import ShiftPunch, ShiftStatus

IST = ZoneInfo("Asia/Kolkata")


def _driver_initials(name: str) -> str:
    parts = [p for p in name.replace("_", " ").split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    if parts:
        return parts[0][:2].upper()
    return "DR"


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_ist(dt: datetime | None) -> str:
    utc_dt = _to_utc(dt)
    if utc_dt is None:
        return "—"
    return utc_dt.astimezone(IST).strftime("%d %b, %I:%M %p")


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw:
        return None
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return _to_utc(dt)


class LiveDriversView(APIView):
    """GET /v1/admin/live/drivers — live status & latest GPS telemetry for Live List & Map tabs."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_live"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        branch_id = request.query_params.get("branch_id")
        category_id = request.query_params.get("category_id")
        search = (request.query_params.get("search") or "").strip()
        status_filter = (request.query_params.get("status") or "").strip()

        drv_qs = apply_branch_and_category_scope(
            Driver.objects.select_related("branch", "ride_category").filter(is_active=True),
            request.user,
            category_field="ride_category_id",
            requested_branch_id=branch_id,
        )
        if category_id:
            drv_qs = drv_qs.filter(ride_category_id=category_id)
        if search:
            drv_qs = drv_qs.filter(Q(name__icontains=search) | Q(mobile__icontains=search))

        drivers = list(drv_qs.order_by("name")[:500])
        driver_ids = [d.id for d in drivers]
        today = ist_today()

        shifts_today = (
            ShiftPunch.objects.filter(driver_id__in=driver_ids, business_date=today)
            .exclude(status=ShiftStatus.CANCELLED)
            .order_by("driver_id", "-punch_in_at")
        )
        latest_shift_by_driver: dict[int, ShiftPunch] = {}
        for s in shifts_today:
            if s.driver_id not in latest_shift_by_driver:
                latest_shift_by_driver[s.driver_id] = s

        latest_ping_by_driver: dict[int, dict] = {}
        if driver_ids:
            try:
                col = get_mongo_db()["driver_location_history"]
                pipeline = [
                    {"$match": {"driver_id": {"$in": driver_ids}}},
                    {"$sort": {"ts": -1}},
                    {"$group": {"_id": "$driver_id", "latest": {"$first": "$$ROOT"}}},
                ]
                for row in col.aggregate(pipeline):
                    latest_ping_by_driver[row["_id"]] = row["latest"]
            except Exception as exc:
                import logging
                logging.getLogger(__name__).warning("Mongo live ping lookup failed: %s", exc)

        items = []
        for d in drivers:
            s = latest_shift_by_driver.get(d.id)
            ping = latest_ping_by_driver.get(d.id)

            if s and s.status == ShiftStatus.OPEN:
                ping_status = ping.get("status") if ping else None
                live_status = ping_status if ping_status in ("Online", "On Trip") else "Online"
            else:
                live_status = "Offline"

            if status_filter and status_filter != "All Statuses" and live_status != status_filter:
                continue

            if ping and ping.get("lat") is not None and ping.get("lng") is not None:
                lat = float(ping["lat"])
                lng = float(ping["lng"])
            elif s and (s.out_lat or s.in_lat) is not None and (s.out_lng or s.in_lng) is not None:
                lat = float(s.out_lat if s.out_lat is not None else s.in_lat)
                lng = float(s.out_lng if s.out_lng is not None else s.in_lng)
            else:
                lat = None
                lng = None

            ping_ts = _to_utc(ping.get("ts")) if ping else None
            items.append({
                "id": str(d.id),
                "initials": _driver_initials(d.name),
                "name": d.name,
                "mobile": d.mobile,
                "vehicleNo": "—",
                "branch": d.branch.name if d.branch_id else "",
                "category": d.ride_category.name if d.ride_category_id else "",
                "status": live_status,
                "flagged": bool((s and (s.in_flagged or s.out_flagged)) or (ping and ping.get("is_mocked"))),
                "dateLabel": today.isoformat(),
                "shiftLabel": f"Shift #{s.shift_no}" if s else "No Shift",
                "punchIn": _format_ist(s.punch_in_at) if s else "—",
                "punchOut": _format_ist(s.punch_out_at) if s and s.punch_out_at else None,
                "lastUpdated": _format_ist(ping_ts) if ping_ts else (_format_ist(s.punch_in_at) if s else "—"),
                "lastUpdatedIso": ping_ts.isoformat() if ping_ts else None,
                "lat": lat,
                "lng": lng,
                "address": (ping.get("address") if ping else None) or "—",
                "speedKmh": float(ping.get("speed_kmh", 0.0)) if ping else 0.0,
                "heading": int(ping.get("heading", 0)) if ping else 0,
            })

        return Response({"total": len(items), "items": items})


class LiveDriverHistoryView(APIView):
    """GET /v1/admin/live/drivers/<driver_id>/history — up to 3 days of GPS breadcrumbs."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, driver_id: int):
        if not has_perm(request.user, "view_live"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        scoped_qs = apply_branch_and_category_scope(
            Driver.objects.filter(id=driver_id, is_active=True),
            request.user,
            category_field="ride_category_id",
        )
        if not scoped_qs.exists():
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)

        now_utc = datetime.now(timezone.utc)
        try:
            to_dt = _parse_iso_utc(request.query_params.get("to")) or now_utc
            from_raw = request.query_params.get("from")
            if from_raw:
                from_dt = _parse_iso_utc(from_raw)
            else:
                days = max(1, min(3, int(request.query_params.get("days", "1"))))
                from_dt = to_dt - timedelta(days=days)
        except (ValueError, TypeError):
            return Response({"detail": "Invalid date/days parameter."}, status=status.HTTP_400_BAD_REQUEST)

        if from_dt > to_dt:
            return Response({"detail": "'from' must be before 'to'."}, status=status.HTTP_400_BAD_REQUEST)
        if (to_dt - from_dt) > timedelta(days=3, hours=1):
            from_dt = to_dt - timedelta(days=3)

        col = get_mongo_db()["driver_location_history"]
        cursor = col.find(
            {"driver_id": driver_id, "ts": {"$gte": from_dt, "$lte": to_dt}},
            {"_id": 0, "ts": 1, "lat": 1, "lng": 1, "speed_kmh": 1, "heading": 1, "status": 1, "address": 1},
        ).sort("ts", 1)

        points = []
        for doc in cursor:
            ts = _to_utc(doc.get("ts"))
            if doc.get("lat") is None or doc.get("lng") is None:
                continue
            points.append({
                "ts": ts.isoformat() if ts else None,
                "lat": float(doc["lat"]),
                "lng": float(doc["lng"]),
                "speedKmh": float(doc.get("speed_kmh", 0.0)),
                "heading": int(doc.get("heading", 0)),
                "status": doc.get("status", "Online"),
                "address": doc.get("address") or "—",
            })

        return Response({
            "driver_id": str(driver_id),
            "from": from_dt.isoformat(),
            "to": to_dt.isoformat(),
            "total": len(points),
            "points": points,
        })


class DriverLivePingView(APIView):
    """POST /v1/driver/live/ping — ingest live GPS telemetry from driver app into MongoDB."""

    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        driver = request.user.driver_profile
        data = request.data or {}

        try:
            lat = float(data["lat"])
            lng = float(data["lng"])
        except (KeyError, TypeError, ValueError):
            return Response({"detail": "Valid numeric 'lat' and 'lng' are required."}, status=status.HTTP_400_BAD_REQUEST)

        if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lng <= 180.0):
            return Response({"detail": "Coordinates out of valid range."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            speed_kmh = max(0.0, float(data.get("speed_kmh", 0.0)))
            heading = int(float(data.get("heading", 0))) % 360
            accuracy_m = max(0.0, float(data.get("accuracy_m", 10.0)))
        except (TypeError, ValueError):
            return Response({"detail": "Invalid telemetry numeric fields."}, status=status.HTTP_400_BAD_REQUEST)

        is_mocked = bool(data.get("is_mocked", False))
        ping_status = data.get("status")
        if ping_status not in ("Online", "On Trip"):
            ping_status = "On Trip" if speed_kmh > 3.0 else "Online"
        address = str(data.get("address") or "").strip() or None

        open_shift = (
            ShiftPunch.objects.filter(driver=driver, business_date=ist_today(), status=ShiftStatus.OPEN)
            .order_by("-punch_in_at")
            .first()
        )

        now_utc = datetime.now(timezone.utc)
        doc = {
            "ts": now_utc,
            "driver_id": driver.id,
            "lat": round(lat, 6),
            "lng": round(lng, 6),
            "speed_kmh": round(speed_kmh, 1),
            "heading": heading,
            "accuracy_m": round(accuracy_m, 1),
            "is_mocked": is_mocked,
            "status": ping_status,
            "address": address,
            "shift_id": open_shift.id if open_shift else None,
        }
        if is_mongo_available():
            try:
                get_mongo_db()["driver_location_history"].insert_one(doc)
            except Exception:
                emit_outbox_event(
                    "LIVE",
                    driver.id,
                    "LOCATION_PING",
                    {**doc, "ts": now_utc.isoformat()},
                )
        else:
            emit_outbox_event(
                "LIVE",
                driver.id,
                "LOCATION_PING",
                {**doc, "ts": now_utc.isoformat()},
            )

        return Response(
            {
                "status": "ok",
                "driver_id": str(driver.id),
                "ts": now_utc.isoformat(),
                "live_status": ping_status,
            },
            status=status.HTTP_201_CREATED,
        )


class DriverLivePingBatchView(APIView):
    """POST /v1/driver/live/pings/batch — idempotent batch GPS ingestion from offline queue."""

    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        driver = request.user.driver_profile
        pings = (request.data or {}).get("pings")
        if not isinstance(pings, list) or not pings:
            return Response({"detail": "Non-empty 'pings' list is required."}, status=status.HTTP_400_BAD_REQUEST)

        open_shift = (
            ShiftPunch.objects.filter(driver=driver, business_date=ist_today(), status=ShiftStatus.OPEN)
            .order_by("-punch_in_at")
            .first()
        )
        shift_id = open_shift.id if open_shift else None

        docs_to_insert: list[dict] = []
        accepted_ids: list[str] = []
        seen_ids: set[str] = set()
        deduped = 0

        for item in pings[:100]:
            if not isinstance(item, dict):
                continue
            ping_id = str(item.get("client_ping_id") or "").strip()[:64]
            if ping_id:
                if ping_id in seen_ids:
                    deduped += 1
                    continue
                idem_key = f"ping_idem:{driver.id}:{ping_id}"
                if cache.get(idem_key):
                    deduped += 1
                    continue
                seen_ids.add(ping_id)
            try:
                lat = float(item["lat"])
                lng = float(item["lng"])
            except (KeyError, TypeError, ValueError):
                continue
            if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lng <= 180.0):
                continue

            speed_kmh = max(0.0, float(item.get("speed_kmh", 0.0)))
            heading = int(float(item.get("heading", 0))) % 360
            accuracy_m = max(0.0, float(item.get("accuracy_m", 10.0)))
            is_mocked = bool(item.get("is_mocked", False))
            ping_ts = _parse_iso_utc(item.get("ts")) or datetime.now(timezone.utc)
            ping_status = item.get("status")
            if ping_status not in ("Online", "On Trip"):
                ping_status = "On Trip" if speed_kmh > 3.0 else "Online"

            docs_to_insert.append({
                "ts": ping_ts,
                "driver_id": driver.id,
                "client_ping_id": ping_id or None,
                "lat": round(lat, 6),
                "lng": round(lng, 6),
                "speed_kmh": round(speed_kmh, 1),
                "heading": heading,
                "accuracy_m": round(accuracy_m, 1),
                "is_mocked": is_mocked,
                "status": ping_status,
                "address": None,
                "shift_id": shift_id,
            })
            if ping_id:
                accepted_ids.append(ping_id)

        if docs_to_insert:
            if is_mongo_available():
                try:
                    get_mongo_db()["driver_location_history"].insert_many(docs_to_insert, ordered=False)
                except Exception:
                    for d in docs_to_insert:
                        emit_outbox_event("LIVE", driver.id, "LOCATION_PING", {**d, "ts": d["ts"].isoformat()})
            else:
                for d in docs_to_insert:
                    emit_outbox_event("LIVE", driver.id, "LOCATION_PING", {**d, "ts": d["ts"].isoformat()})

            for pid in accepted_ids:
                cache.set(f"ping_idem:{driver.id}:{pid}", 1, timeout=86400)

        return Response(
            {"inserted": len(docs_to_insert), "deduped": deduped},
            status=status.HTTP_200_OK,
        )
