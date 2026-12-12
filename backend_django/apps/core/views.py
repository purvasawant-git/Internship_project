from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@extend_schema(tags=["Health"], summary="Root online status")
@api_view(["GET"])
@permission_classes([AllowAny])
def root_status(request):
    return Response(
        {
            "status": "online",
            "service": "AutoRiders Driver Attendance API",
            "docs_url": "/docs",
            "health_url": "/health",
        }
    )


@extend_schema(tags=["Health"], summary="Health check")
@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    return Response(
        {
            "status": "ok",
            "service": "AutoRiders Driver Attendance API",
        }
    )


@extend_schema(tags=["Health & Reachability"], summary="Zero-DB heartbeat")
@api_view(["GET"])
@permission_classes([AllowAny])
def heartbeat(request):
    return Response({"status": "ok"})


@extend_schema(tags=["Config"], summary="Mobile app polling & sync config")
@api_view(["GET"])
@permission_classes([AllowAny])
def app_config(request):
    return Response(
        {
            "heartbeat_seconds": settings.APP_HEARTBEAT_SECONDS,
            "sync_seconds": settings.APP_SYNC_SECONDS,
        }
    )
