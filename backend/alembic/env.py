"""Alembic migration environment supporting PostgreSQL and SQLite test runs."""

from logging.config import fileConfig
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, pool

from alembic import context
from app.core.database import Base, build_migration_database_url
from app.modules.admin import models as _admin_models  # noqa: F401
from app.modules.claims import models as _claims_models  # noqa: F401
from app.modules.dashboard import models as _dashboard_models  # noqa: F401
from app.modules.documents import models as _documents_models  # noqa: F401
from app.modules.fraud import models as _fraud_models  # noqa: F401
from app.modules.identity import models as _identity_models  # noqa: F401
from app.modules.insurance import models as _insurance_models  # noqa: F401
from app.modules.intelligence import models as _intelligence_models  # noqa: F401
from app.modules.motor.assessments import models as _motor_assess_models  # noqa: F401
from app.modules.motor.decisions import models as _motor_dec_models  # noqa: F401
from app.modules.motor.ml import models as _motor_ml_models  # noqa: F401
from app.modules.phase9 import models as _phase9_models  # noqa: F401
from app.modules.staff import models as _staff_models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _get_url() -> URL | str:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    return build_migration_database_url()


def run_migrations_offline() -> None:
    context.configure(
        url=_get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(
        _get_url(),
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
