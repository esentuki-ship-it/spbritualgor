import re
from decimal import Decimal, ROUND_HALF_UP

MONEY = Decimal("0.01")


def money(value):
    if value is None or value == "":
        return None
    return Decimal(str(value)).quantize(MONEY, rounding=ROUND_HALF_UP)


def format_money(value):
    quantized = money(value)
    if quantized is None:
        return ""
    return f"{quantized:.2f}"


def format_quantity(value):
    if value is None or value == "":
        return ""
    quantized = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{quantized:.2f}"


PHONE_TEXT = re.compile(r"\+?\d[\d\-\s()]{4,}\d")


def scrub_phones(value):
    if not value:
        return "" if value is None else value
    return PHONE_TEXT.sub("номер скрыт", str(value))


def normalize_phone(value):
    digits = re.sub(r"\D", "", value or "")
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    return digits


def display_user(user):
    if not user:
        return ""
    name = f"{user.last_name} {user.first_name}".strip()
    return name or user.get_username()


def intervals_overlap(start, end, other_start, other_end):
    if not start or not end or not other_start or not other_end:
        return False
    return start < other_end and end > other_start
