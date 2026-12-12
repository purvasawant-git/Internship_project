import csv
from typing import Iterable
from django.http import StreamingHttpResponse


class _Echo:
    def write(self, value):
        return value


def stream_csv_response(filename: str, headers: list[str], rows_iter: Iterable[list]) -> StreamingHttpResponse:
    """
    Memory-safe streaming CSV generator shared across all export endpoints
    (admins, drivers, categories, shifts, attendance, payroll).
    """
    writer = csv.writer(_Echo())

    def _row_generator():
        yield writer.writerow(headers)
        for row in rows_iter:
            yield writer.writerow(row)

    response = StreamingHttpResponse(_row_generator(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
