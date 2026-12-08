"""Database access: connect, and retry a whole transaction on SQLSTATE 40001."""

import sys
from collections.abc import Callable

import psycopg

MAX_ATTEMPTS = 4


def connect(dsn: str) -> psycopg.Connection:
    """Open a connection with autocommit off. The isolation level is the
    role's default, SERIALIZABLE for writing roles (ADR-007)."""
    return psycopg.connect(dsn, autocommit=False)


def retry_serializable[T](
    work: Callable[[], T],
    attempts: int = MAX_ATTEMPTS,
    on_retry: Callable[[], None] | None = None,
) -> T:
    """Run work (one whole transaction), retrying on a serialization failure.

    on_retry runs before each retry: pass the connection's rollback, because
    the failed transaction is otherwise left aborted (InFailedSqlTransaction).
    """
    for attempt in range(1, attempts + 1):
        try:
            return work()
        except psycopg.errors.SerializationFailure:
            if attempt == attempts:
                raise
            if on_retry:
                on_retry()
            print(f"  serialization failure, retry {attempt}", file=sys.stderr)
    raise AssertionError("unreachable")
