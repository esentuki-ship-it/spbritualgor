from hashlib import sha256
from hmac import compare_digest
from time import time

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as PasswordValidationError
from django.db import connection, transaction
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .access import Cap, require
from .models import HistoryEntry, StaffRole


TOKEN_DIGEST = "25795d9cfa2225b0e584e4a5ed3e57c5db5e62f12ffcbf84d813e5d21102c469"
EXPIRES_AT = 1796248627
LOCK_ID = 550960753228249468


class AdminBootstrapView(APIView):
    @transaction.atomic
    def post(self, request):
        token = request.headers.get("X-CRM-Bootstrap", "")
        if (
            not request.is_secure()
            or request.user.get_username() != "logistician"
            or time() >= EXPIRES_AT
            or not compare_digest(sha256(token.encode()).hexdigest(), TOKEN_DIGEST)
        ):
            raise NotFound()
        require(request.user, Cap.SETTINGS)

        users = get_user_model().objects
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [LOCK_ID])
        if (
            HistoryEntry.objects.filter(entity_type="staff_bootstrap", entity_id=str(LOCK_ID)).exists()
            or users.filter(username__iexact="admin").exists()
        ):
            return Response({"result": "already_exists"}, status=409)

        password = request.data.get("password")
        if not isinstance(password, str) or not 8 <= len(password) <= 128:
            raise ValidationError("Provide a password of 8 to 128 characters.")
        user = users.model(username="admin")
        try:
            validate_password(password, user)
        except PasswordValidationError:
            raise ValidationError("The password failed CRM password validation.") from None
        user.set_password(password)
        user.save()
        StaffRole.objects.create(user=user, role=StaffRole.Code.SUPERADMIN)
        HistoryEntry.objects.create(
            actor=request.user,
            entity_type="staff_bootstrap",
            entity_id=str(LOCK_ID),
            field="completed",
            field_label="Назначение суперадминистратора CRM",
            new_value=user.username,
        )
        return Response({"username": user.username, "role": StaffRole.Code.SUPERADMIN}, status=201)
