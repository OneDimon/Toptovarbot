import logging
import os
import sys

sys.path.append(os.getcwd())
import psycopg2
from psycopg2 import Error
from psycopg2.extras import RealDictCursor
from config_data.config import *

logger = logging.getLogger(__name__)


def _is_write_dml(query: str) -> bool:
    head = query.lstrip().split(None, 1)[0].upper() if query and query.strip() else ""
    return head in {"INSERT", "UPDATE", "DELETE"}


def _is_ddl(query: str) -> bool:
    head = query.lstrip().split(None, 1)[0].upper() if query and query.strip() else ""
    return head in {"CREATE", "ALTER", "DROP", "TRUNCATE"}


class BaseDatabase:
    @staticmethod
    def connect():
        return psycopg2.connect(
            user=USER, password=PASSWORD, host=HOST, port=PORT, database=DATABASE
        )

    async def query_database(self, query, *params, my_error=None):
        should_raise = _is_write_dml(query) if my_error is None else bool(my_error)
        result = False
        try:
            result = await self.__query_database(query, *params)
        except (Exception, Error) as error:
            await self.__exeption_database(error)
            if should_raise:
                raise
        finally:
            await self.__finally_database(result)
        return result

    async def __query_database(self, query, *params):
        connection = None
        cursor = None
        try:
            connection = self.connect()
            cursor = connection.cursor(cursor_factory=RealDictCursor)

            if params:
                exec_params = (
                    params[0]
                    if len(params) == 1 and isinstance(params[0], (tuple, list, dict))
                    else params
                )
                cursor.execute(query, exec_params)
            else:
                cursor.execute(query)

            connection.commit()
            if cursor.description is not None:
                record = cursor.fetchall()
                return record if record else []
            if _is_ddl(query):
                return True
            return cursor.rowcount
        except Exception:
            if connection is not None:
                connection.rollback()
            raise
        finally:
            if cursor is not None:
                cursor.close()
            if connection is not None:
                connection.close()

    async def __exeption_database(self, error):
        logger.error("Error while working with PostgreSQL: %s", error)

    async def __finally_database(self, result):
        if result:
            logger.debug("Запрос выполнен")
        else:
            logger.debug("Запрос не выполнен или ответ пустой")
