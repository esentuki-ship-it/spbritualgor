from hashlib import sha256
from hmac import compare_digest
from time import time

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as PasswordValidationError
from django.db import connection, transaction
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import HistoryEntry, StaffRole


RECOVERY_ID = "a0879fd815880858e73803083bdf6a21"
TOKEN_DIGEST = "c3ce300fba5d46ea7cca64960f31f3eb39dd05e7577ae4f8acfe5754baffa6d4"
EXPIRES_AT = 1796248113
STAFF_ROSTER = {
    "director": StaffRole.Code.DIRECTOR,
    "dispatcher": StaffRole.Code.DISPATCHER,
    "dispatcher2": StaffRole.Code.DISPATCHER,
    "logistician": StaffRole.Code.ADMIN_LOGISTICIAN,
    "agent1": StaffRole.Code.AGENT,
    "agent2": StaffRole.Code.AGENT,
}


class StaffRecoveryView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        if (
            not request.is_secure()
            or time() >= EXPIRES_AT
            or not compare_digest(sha256(token.encode()).hexdigest(), TOKEN_DIGEST)
        ):
            raise NotFound()

        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [int(RECOVERY_ID[:15], 16)])
        audit = HistoryEntry.objects.filter(entity_type="staff_recovery", entity_id=RECOVERY_ID)
        if audit.exists():
            return Response({"already_completed": True})

        passwords = request.data
        if not isinstance(passwords, dict) or passwords.keys() != STAFF_ROSTER.keys():
            raise ValidationError("Provide passwords for exactly the six approved accounts.")
        if any(not isinstance(value, str) or not 8 <= len(value) <= 128 for value in passwords.values()):
            raise ValidationError("Each password must be a string of 8 to 128 characters.")
        if len(set(passwords.values())) != len(passwords):
            raise ValidationError("Use a different password for each account.")

        users = get_user_model().objects
        created = []
        reset = []
        for username, role in STAFF_ROSTER.items():
            matches = list(users.select_for_update().filter(username__iexact=username))
            user = matches[0] if matches else users.model(username=username)
            if matches and (
                len(matches) != 1
                or user.username != username
                or not user.is_active
                or user.is_staff
                or user.is_superuser
                or set(user.staff_roles.values_list("role", flat=True)) != {role}
            ):
                raise ValidationError({"conflicting_account": username})
            try:
                validate_password(passwords[username], user)
            except PasswordValidationError:
                raise ValidationError({"invalid_password_for": username}) from None

            user.set_password(passwords[username])
            if not matches:
                user.save()
                StaffRole.objects.create(user=user, role=role)
                created.append(username)
            else:
                user.save(update_fields=["password"])
                Token.objects.filter(user=user).delete()
                reset.append(username)

        HistoryEntry.objects.create(
            entity_type="staff_recovery",
            entity_id=RECOVERY_ID,
            field="completed",
            field_label="Восстановление сотрудников",
            new_value=", ".join(STAFF_ROSTER),
        )
        return Response({"created": created, "passwords_reset": reset})
