import json

from django.db import IntegrityError, transaction
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from .models import IdempotencyRecord


def _json_body(data):
    if data is None:
        return {}
    rendered = JSONRenderer().render(data)
    return json.loads(rendered)


class Idempotency:
    def __init__(self, request):
        self.request = request
        self.key = (request.headers.get("Idempotency-Key") or "").strip()[:128]
        self.record = None
        self.replay = None

    def reserve(self):
        if not self.key:
            return None
        try:
            with transaction.atomic():
                self.record = IdempotencyRecord.objects.create(
                    user=self.request.user,
                    key=self.key,
                    path=self.request.path[:255],
                    status_code=0,
                    response_body={},
                )
        except IntegrityError:
            existing = IdempotencyRecord.objects.get(user=self.request.user, key=self.key)
            if existing.status_code:
                self.replay = Response(existing.response_body, status=existing.status_code)
            else:
                self.replay = Response(
                    {"detail": "Такой запрос уже выполняется. Обновите список через несколько секунд."},
                    status=409,
                )
        return self.replay

    def finish(self, response):
        if self.record is None or not (200 <= response.status_code < 300):
            self.abort()
            return response
        self.record.status_code = response.status_code
        self.record.response_body = _json_body(response.data)
        self.record.save(update_fields=["status_code", "response_body"])
        return response

    def abort(self):
        if self.record is not None and self.record.status_code == 0 and self.record.pk:
            self.record.delete()
            self.record = None


def guarded(request, callback):
    slot = Idempotency(request)
    replay = slot.reserve()
    if replay is not None:
        return replay
    try:
        with transaction.atomic():
            response = callback()
            slot.finish(response)
            return response
    except Exception:
        slot.abort()
        raise


class IdempotentCreateMixin:
    def create(self, request, *args, **kwargs):
        slot = Idempotency(request)
        replay = slot.reserve()
        if replay is not None:
            return replay
        try:
            with transaction.atomic():
                response = super().create(request, *args, **kwargs)
                slot.finish(response)
                return response
        except Exception:
            slot.abort()
            raise
