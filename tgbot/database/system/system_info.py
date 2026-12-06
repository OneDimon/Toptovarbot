from database import base

class SystemInfoDatabase(base.BaseDatabase):

    @staticmethod
    async def create_table() -> None:
        query = """CREATE TABLE IF NOT EXISTS system_info
        (
            ID BIGSERIAL PRIMARY KEY NOT NULL,
            NAME VARCHAR(100) NOT NULL UNIQUE,
            VALUE VARCHAR(1000) NOT NULL
        )"""
        await SystemInfoDatabase.query_database(SystemInfoDatabase(), query)

    @staticmethod
    async def get_system_info(name: str) -> str | None:
        query = "SELECT VALUE FROM system_info WHERE NAME = %s"
        result = await SystemInfoDatabase.query_database(SystemInfoDatabase(), query, (name,), my_error=True)
        if not result:
            return None
        return result[0]['value']
    
    @staticmethod
    async def set_system_info(name: str, value: str) -> None:
        query = "INSERT INTO system_info (NAME, VALUE) VALUES (%s, %s) ON CONFLICT (NAME) DO UPDATE SET VALUE = EXCLUDED.VALUE"
        await SystemInfoDatabase.query_database(SystemInfoDatabase(), query, (name, value), my_error=True)

    @staticmethod
    async def update_system_balance()->None:
        query = """SELECT balance, points FROM referral"""
        result = await SystemInfoDatabase.query_database(SystemInfoDatabase(), query, my_error=True)
        system_balance = 0
        for i in result or []:
            balance = i['balance'] if isinstance(i, dict) else i[0]
            points = i['points'] if isinstance(i, dict) else i[1]
            system_balance += (balance or 0) + (points or 0)
        await SystemInfoDatabase.set_system_info('system_balance', str(system_balance))
            