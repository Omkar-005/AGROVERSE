"""Retry-safe mutations. Mobile connections drop mid-submit; the client resends with the same
`Idempotency-Key` and must get the first outcome back, not a second booking.

    @idempotent
    def create(self, request, *args, **kwargs): ...

The key row is inserted inside the same transaction as the work. A concurrent duplicate blocks on
the unique index until the first commits, then replays its stored response. Error responses are
not stored (the whole transaction rolls back), so a corrected retry with the same key works.
"""

import functools
import json

from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from .models import IdempotencyRecord

HEADER = "Idempotency-Key"


def idempotent(method):
    @functools.wraps(method)
    def wrapper(self, request, *args, **kwargs):
        key = request.headers.get(HEADER, "").strip()
        if not key:
            return method(self, request, *args, **kwargs)
        if len(key) > 80:
            return Response(
                {"detail": "Idempotency-Key is too long."}, status=status.HTTP_400_BAD_REQUEST
            )
        path = request.path[:200]
        with transaction.atomic():
            try:
                with transaction.atomic():  # savepoint: only a duplicate key lands in the except
                    record = IdempotencyRecord.objects.create(user=request.user, key=key, path=path)
            except IntegrityError:
                stored = IdempotencyRecord.objects.get(user=request.user, key=key, path=path)
                replay = Response(stored.body, status=stored.status_code)
                replay["Idempotent-Replay"] = "true"
                return replay
            response = method(self, request, *args, **kwargs)
            if response.status_code >= 400:
                transaction.set_rollback(
                    True
                )  # nothing is kept; a corrected retry can reuse the key
                return response
            # Round-trip through the JSON encoder so what we store is exactly what the client got.
            record.status_code = response.status_code
            record.body = json.loads(JSONRenderer().render(response.data))
            record.save(update_fields=["status_code", "body", "updated_at"])
            return response

    return wrapper
