"""Contact phone for payments. NOT a login credential: sign-in is username + PIN only, and nothing
here sends an SMS. Stored as the 10 digit Indian mobile number, without +91."""

import re

_MOBILE = re.compile(r"[6-9][0-9]{9}")
# Same rule, enforced again by a CHECK constraint in PostgreSQL.
DB_REGEX = r"^[6-9][0-9]{9}$"


def normalize_contact_phone(raw: str) -> str | None:
    """'+91 98765-43210' or '98765 43210' -> '9876543210'; None if not a mobile number."""
    text = re.sub(r"[\s-]", "", str(raw or ""))
    if text.startswith("+91"):
        text = text[3:]
    return text if _MOBILE.fullmatch(text) else None
