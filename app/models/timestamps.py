"""Shared timestamp helper used by every mapped table.

This lives in its own module so both models can import it without either model
importing the other, which would create a circular import at class-definition
time.
"""

from datetime import datetime, timezone


def utcnow() -> datetime:
    """Return the current instant as a timezone-aware UTC value.

    Every timestamp in the schema goes through this helper.  A naive local time
    would compare incorrectly against a token expiry generated on a server in a
    different zone, which is the class of bug that only appears in deployment.
    """

    return datetime.now(timezone.utc)
