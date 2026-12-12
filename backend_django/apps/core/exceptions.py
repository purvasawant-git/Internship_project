from rest_framework.views import exception_handler


def _flatten_detail(data) -> str:
    """Flatten DRF dict/list validation errors into a single string for Flutter/FastAPI parity."""
    if isinstance(data, str):
        return data
    if isinstance(data, list):
        return "; ".join(_flatten_detail(item) for item in data)
    if isinstance(data, dict):
        if "detail" in data and len(data) == 1:
            return _flatten_detail(data["detail"])
        parts = []
        for key, val in data.items():
            msg = _flatten_detail(val)
            parts.append(msg if key == "non_field_errors" else f"{key}: {msg}")
        return "; ".join(parts)
    return str(data)


def fastapi_compatible_exception_handler(exc, context):
    """
    Ensures all DRF error responses match FastAPI's {"detail": "<string>"} contract
    expected by driver-app/lib/services/api_service.dart.
    """
    response = exception_handler(exc, context)
    if response is None:
        return None

    detail_msg = _flatten_detail(response.data)
    response.data = {"detail": detail_msg}
    return response
