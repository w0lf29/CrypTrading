"""Bornes et horodatages UTC des sessions."""

from datetime import UTC, date, datetime


def stamp(day):
    if type(day) is not date:
        raise ValueError("Dates TOML attendues au format AAAA-MM-JJ")
    return (day - date(1970, 1, 1)).days * 86400


def iso(ts):
    return datetime.fromtimestamp(ts, UTC).isoformat()
