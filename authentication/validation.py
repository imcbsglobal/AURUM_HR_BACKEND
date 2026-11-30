"""Shared request validation for the AURUM API."""
from rest_framework import status
from rest_framework.response import Response


class InputError(Exception):
    def __init__(self, message, field='', code='validation_error'):
        super().__init__(message)
        self.message = message
        self.field = field
        self.code = code


def invalid_input(exc):
    payload = {'detail': exc.message, 'code': exc.code}
    if exc.field:
        payload['field'] = exc.field
    return Response(payload, status=status.HTTP_400_BAD_REQUEST)


def input_data(request):
    return request.data if isinstance(request.data, dict) else {}


def read_text(data, field, *, required=True, max_length=None, default=''):
    value = data.get(field, default)
    if value is None:
        value = ''
    if not isinstance(value, str):
        raise InputError(f'{field} must be text.', field)
    value = value.strip()
    if required and not value:
        raise InputError(f'{field.replace("_", " ").capitalize()} is required.', field)
    if max_length and len(value) > max_length:
        raise InputError(f'{field.replace("_", " ").capitalize()} is too long.', field)
    return value


def read_secret(data, field, *, min_length=1):
    value = data.get(field, '')
    if not isinstance(value, str) or len(value) < min_length:
        label = field.replace('_', ' ').capitalize()
        raise InputError(f'{label} must be at least {min_length} characters.', field)
    return value
