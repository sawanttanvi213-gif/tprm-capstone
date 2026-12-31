"""
Small helpers around flask-mysqldb so routes don't repeat
cursor / commit / close boilerplate.
"""
from contextlib import contextmanager

from app.extensions import mysql


def query_all(sql, params=None):
    """Run a SELECT and return all rows as a list of dicts."""
    cur = mysql.connection.cursor()
    cur.execute(sql, params or ())
    rows = cur.fetchall()
    cur.close()
    return list(rows)


def query_one(sql, params=None):
    """Run a SELECT and return the first row as a dict (or None)."""
    cur = mysql.connection.cursor()
    cur.execute(sql, params or ())
    row = cur.fetchone()
    cur.close()
    return row


def execute(sql, params=None):
    """Run an INSERT/UPDATE/DELETE, commit, and return the new row id."""
    cur = mysql.connection.cursor()
    cur.execute(sql, params or ())
    mysql.connection.commit()
    last_id = cur.lastrowid
    cur.close()
    return last_id


@contextmanager
def transaction():
    """
    Run several statements as one unit: commit if the block finishes,
    roll back if it raises. Yields a cursor, so use cur.execute(...)
    and cur.lastrowid inside the block.
    """
    conn = mysql.connection
    cur = conn.cursor()
    try:
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
