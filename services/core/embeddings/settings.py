from psycopg import Connection
from pydantic import BaseModel, Field


class VectorSearchSettings(BaseModel):
    similarity_threshold: float = Field(ge=0, le=1)
    match_limit: int = Field(ge=1, le=200)


def get_vector_search_settings(conn: Connection, *, lock: bool = False) -> VectorSearchSettings:
    lock_clause = " FOR SHARE" if lock else ""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT similarity_threshold, match_limit FROM core_vector_search_settings WHERE id = 1"
            + lock_clause
        )
        row = cur.fetchone()
    if row is None:
        raise RuntimeError("core_vector_search_settings singleton row is missing")
    if isinstance(row, dict):
        return VectorSearchSettings.model_validate(row)
    return VectorSearchSettings(similarity_threshold=float(row[0]), match_limit=int(row[1]))


def save_vector_search_settings(conn: Connection, settings: VectorSearchSettings) -> VectorSearchSettings:
    with conn.transaction():
        row = conn.execute(
            """
            INSERT INTO core_vector_search_settings (id, similarity_threshold, match_limit)
            VALUES (1, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                similarity_threshold = EXCLUDED.similarity_threshold,
                match_limit = EXCLUDED.match_limit
            RETURNING similarity_threshold, match_limit
            """,
            (settings.similarity_threshold, settings.match_limit),
        ).fetchone()
    if isinstance(row, dict):
        return VectorSearchSettings.model_validate(row)
    return VectorSearchSettings(similarity_threshold=float(row[0]), match_limit=int(row[1]))
