"""Errors the CLI prints and the API returns. The message is meant for a person to read."""


class OutreachError(Exception):
    status_code = 400


class Invalid(OutreachError):
    status_code = 400


class NotFound(OutreachError):
    status_code = 404


class Conflict(OutreachError):
    status_code = 409


class Unavailable(OutreachError):
    status_code = 503
