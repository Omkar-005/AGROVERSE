"""Validation errors that a Marathi or Hindi screen can translate.

DRF writes field errors as English sentences and discards the machine code it knew
(`required`, `max_length`...). The sentences cannot be translated reliably, so this handler keeps
the shape the clients already read and adds a parallel `_codes` map with the same keys:

    {"quantity": ["This field is required."], "_codes": {"quantity": ["required"]}}

Clients translate by code and fall back to the English sentence for any code they do not know.
"""

from rest_framework.exceptions import ValidationError
from rest_framework.views import exception_handler as drf_exception_handler


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is not None and isinstance(exc, ValidationError):
        codes = exc.get_codes()
        if isinstance(response.data, dict) and isinstance(codes, dict) and codes:
            response.data["_codes"] = codes
    return response
