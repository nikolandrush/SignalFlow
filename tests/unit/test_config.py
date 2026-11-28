from __future__ import annotations

from signalflow.core.config import Settings


def test_database_url_built_from_parts():
    settings = Settings(
        db_host="dbhost", db_port=5432, db_name="sf", db_user="u", db_password="p"
    )
    assert settings.database_url == "postgresql+asyncpg://u:p@dbhost:5432/sf"


def test_scheduler_run_times_parsed_as_list():
    settings = Settings(scheduler_run_times="02:00, 13:30")
    assert settings.scheduler_run_times_list == ["02:00", "13:30"]


def test_gpu_ids_parsed_as_int_list():
    settings = Settings(gpu_ids="0,1,2,3")
    assert settings.gpu_ids_list == [0, 1, 2, 3]
