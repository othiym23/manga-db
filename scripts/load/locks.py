"""Named, session-level Postgres advisory locks for runs that must not overlap.

A run takes its lock with try_lock on its own database connection and holds
it for the life of that connection: Postgres releases a session-level advisory
lock when the session ends, so a crash or a dropped tunnel frees it too.

AUTHORITY keeps two load:authority runs apart (#193). #182 will widen this to
one lock shared by every client that talks to NDL.
"""

import psycopg

AUTHORITY = "load:authority"


def try_lock(conn: psycopg.Connection, name: str) -> bool:
    """Take the advisory lock called name for this session; False if another
    session holds it. Never waits."""
    row = conn.execute(
        "SELECT pg_try_advisory_lock(hashtextextended(%s, 0))", (name,)
    ).fetchone()
    if not conn.autocommit:
        conn.commit()
    return bool(row and row[0])
