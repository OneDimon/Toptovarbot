from typing import Annotated

from psycopg import Connection
from pydantic import BaseModel, Field, StringConstraints, model_validator


SurveyTime = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]


class SurveySettings(BaseModel):
    start_time: SurveyTime
    end_time: SurveyTime
    cache_ttl_hours: int = Field(ge=24, le=120)
    batch_size: int = Field(ge=1, le=1000)

    @model_validator(mode="after")
    def validate_window(self) -> "SurveySettings":
        if self.start_time >= self.end_time:
            raise ValueError("start_time must be earlier than end_time")
        return self


def get_survey_settings(conn: Connection, *, lock: bool = False) -> SurveySettings:
    lock_clause = " FOR SHARE" if lock else ""
    row = conn.execute(
        "SELECT start_time, end_time, cache_ttl_hours, batch_size FROM core_survey_settings WHERE id = 1"
        + lock_clause
    ).fetchone()
    if row is None:
        raise RuntimeError("core_survey_settings singleton row is missing")
    return SurveySettings.model_validate(row)


def save_survey_settings(conn: Connection, settings: SurveySettings) -> SurveySettings:
    with conn.transaction():
        row = conn.execute(
            """
            INSERT INTO core_survey_settings (id, start_time, end_time, cache_ttl_hours, batch_size)
            VALUES (1, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                start_time = EXCLUDED.start_time,
                end_time = EXCLUDED.end_time,
                cache_ttl_hours = EXCLUDED.cache_ttl_hours,
                batch_size = EXCLUDED.batch_size
            RETURNING start_time, end_time, cache_ttl_hours, batch_size
            """,
            (settings.start_time, settings.end_time, settings.cache_ttl_hours, settings.batch_size),
        ).fetchone()
    return SurveySettings.model_validate(row)
