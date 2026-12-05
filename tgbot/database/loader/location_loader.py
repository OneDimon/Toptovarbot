from contextlib import closing

from database import base


class LocationLoaderDatabase(base.BaseDatabase):

    @staticmethod
    async def create_table_location_loader() -> None:
        """
        Создает таблицу для хранения данных о местоположениях загрузчиков в базе данных.
        Таблица определена в миграции update_system/migrations/14032025_create_location_loader.sql
        Эта функция не принимает параметры и ничего не возвращает.
        """
        # Создаем основную таблицу location_loader
        query_main = """CREATE TABLE IF NOT EXISTS location_loader
                      (ID BIGSERIAL PRIMARY KEY NOT NULL,
                       USER_ID BIGINT NOT NULL,
                       NAME_OF_PLACE VARCHAR(50),
                       SECTOR VARCHAR(50),
                       BUILDING VARCHAR(50),
                       FLOAR VARCHAR(50),
                       ADDRESS VARCHAR(50),
                       FOREIGN KEY (USER_ID) REFERENCES users (USER_ID));"""
        
        await LocationLoaderDatabase.query_database(LocationLoaderDatabase(), query_main)
        
        # Создаем таблицу для строк (линий) местоположений
        query_lines = """CREATE TABLE IF NOT EXISTS location_loader_lines
                       (ID BIGSERIAL PRIMARY KEY NOT NULL,
                        LOCATION_LOADER_ID BIGINT NOT NULL,
                        LINE VARCHAR(50),
                        FOREIGN KEY (LOCATION_LOADER_ID) REFERENCES location_loader (ID));"""
        
        await LocationLoaderDatabase.query_database(LocationLoaderDatabase(), query_lines)

    @staticmethod
    async def get_location(user_id : int) -> list:
        query = """SELECT 
                    ll.ID as location_id,
                    ll.USER_ID,
                    ll.NAME_OF_PLACE,
                    ll.SECTOR,
                    ll.BUILDING,
                    ll.FLOAR,
                    ll.ADDRESS,
                    ARRAY_AGG(lll.LINE ORDER BY lll.ID) as lines
                FROM location_loader ll
                LEFT JOIN location_loader_lines lll ON lll.LOCATION_LOADER_ID = ll.ID
                WHERE ll.USER_ID = %s
                GROUP BY ll.ID
                ORDER BY ll.ID DESC LIMIT 1;
                """
        return await LocationLoaderDatabase.query_database(LocationLoaderDatabase(), query, user_id)
    
    @staticmethod
    async def add_or_update_location(
        user_id: int, name_of_place: str, sector: str, building: str, floar: int,
        lines: list, address: str,
    ) -> None:
        fields = (name_of_place, sector, building, floar, address)
        with closing(LocationLoaderDatabase.connect()) as conn, conn, conn.cursor() as cur:
            # The cabinet uses the same user-row lock when saving the loader profile.
            cur.execute("SELECT user_id FROM users WHERE user_id = %s FOR NO KEY UPDATE", (user_id,))
            if cur.fetchone() is None:
                raise ValueError(f"User {user_id} not found")
            cur.execute(
                "SELECT id FROM location_loader WHERE user_id = %s ORDER BY id DESC LIMIT 1",
                (user_id,),
            )
            existing = cur.fetchone()
            if existing:
                (location_id,) = existing
                cur.execute(
                    """
                    UPDATE location_loader SET name_of_place = %s, sector = %s, building = %s,
                        floar = %s, address = %s WHERE id = %s
                    """,
                    (*fields, location_id),
                )
            else:
                cur.execute(
                    """
                    INSERT INTO location_loader (user_id, name_of_place, sector, building, floar, address)
                    VALUES (%s, %s, %s, %s, %s, %s) RETURNING id
                    """,
                    (user_id, *fields),
                )
                (location_id,) = cur.fetchone()
            cur.execute("DELETE FROM location_loader_lines WHERE location_loader_id = %s", (location_id,))
            cur.executemany(
                "INSERT INTO location_loader_lines (location_loader_id, line) VALUES (%s, %s)",
                [(location_id, line) for line in lines],
            )
