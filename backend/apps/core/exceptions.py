from rest_framework.views import exception_handler


def _flatten_detail(data) -> str:
    """Flatten DRF dict/list validation errors into a single string."""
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


def drf_flat_detail_exception_handler(exc, context):
    """
    Standard DRF exception handler that normalizes error payloads to
    {"detail": "<string>"} for consistent client handling.
    """
    response = exception_handler(exc, context)
    if response is None:
        return None

    response.data = {"detail": _flatten_detail(response.data)}
    return response
