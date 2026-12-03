import os
from dataclasses import dataclass


@dataclass(frozen=True)
class CoreSettings:
    database_url: str
    service_token: str
    host: str = "127.0.0.1"
    port: int = 8100


def get_settings() -> CoreSettings:
    database_url = os.getenv(
        "CORE_DATABASE_URL",
        os.getenv("DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_bot"),
    )
    service_token = os.getenv("CORE_SERVICE_TOKEN", "")
    host = os.getenv("CORE_HOST", "127.0.0.1")
    port = int(os.getenv("CORE_PORT", "8100"))
    return CoreSettings(
        database_url=database_url,
        service_token=service_token,
        host=host,
        port=port,
    )
