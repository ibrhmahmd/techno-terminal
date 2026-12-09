"""Count SQL statements executed on the test engine (N+1 regression guards)."""
from contextlib import contextmanager

from sqlalchemy import event

from app.db.connection import get_engine


@contextmanager
def count_queries():
    """Yield a list that collects every statement executed inside the block."""
    statements: list[str] = []

    def _on_execute(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    engine = get_engine()
    event.listen(engine, "before_cursor_execute", _on_execute)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", _on_execute)
