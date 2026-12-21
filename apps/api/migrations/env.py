from alembic import context
from app.settings import Settings
from app.tables import Base
from sqlalchemy import NullPool, create_engine

# Tests pass their own database; everything else uses the application settings.
url = context.config.attributes.get("url") or Settings().database_url.get_secret_value()

with create_engine(url, poolclass=NullPool).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
