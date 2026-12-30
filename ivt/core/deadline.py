"""Share a monotonic deadline between the CLI and its worker."""

from time import monotonic


class DeadlineExceeded(Exception):
    """Stop scheduling work once the execution budget expires."""


def remaining(deadline):
    """Return the remaining seconds or interrupt an expired execution."""
    if deadline is None:
        return None
    seconds = deadline - monotonic()
    if seconds <= 0:
        raise DeadlineExceeded
    return seconds
