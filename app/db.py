from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from . import config


@contextmanager
def transaction():
    # READ COMMITTED по умолчанию. Выход без исключения = COMMIT, с исключением = ROLLBACK.
    with psycopg.connect(
        config.database_url(), row_factory=dict_row, connect_timeout=3
    ) as conn:
        yield conn
