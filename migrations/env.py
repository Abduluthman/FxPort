import logging
from logging.config import fileConfig

from flask import current_app

from alembic import context

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
fileConfig(config.config_file_name)
logger = logging.getLogger('alembic.env')


def get_engine():
    # The locked Flask-SQLAlchemy 3.x runtime exposes the current app engine.
    return current_app.extensions['migrate'].db.engine


def get_engine_url():
    try:
        return get_engine().url.render_as_string(hide_password=False).replace(
            '%', '%%')
    except AttributeError:
        return str(get_engine().url).replace('%', '%%')


# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
config.set_main_option('sqlalchemy.url', get_engine_url())
target_db = current_app.extensions['migrate'].db

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def get_metadata():
    if hasattr(target_db, 'metadatas'):
        return target_db.metadatas[None]
    return target_db.metadata


def run_migrations_offline():
    raise RuntimeError('Financial migrations require an online SQLite rehearsal; offline SQL generation is unsupported')


def run_migrations_online():
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """

    # this callback is used to prevent an auto-migration from being generated
    # when there are no changes to the schema
    # reference: http://alembic.zzzcomputing.com/en/latest/cookbook.html
    def process_revision_directives(context, revision, directives):
        if getattr(config.cmd_opts, 'autogenerate', False):
            script = directives[0]
            if script.upgrade_ops.is_empty():
                directives[:] = []
                logger.info('No changes in schema detected.')

    conf_args = current_app.extensions['migrate'].configure_args
    if conf_args.get("process_revision_directives") is None:
        conf_args["process_revision_directives"] = process_revision_directives

    connectable = get_engine()

    with connectable.connect() as connection:
        from migration_safety import preserve_legacy, restore_legacy
        # Explicit SQLite DDL transaction: a failed validation/upgrade rolls back
        # schema changes AND revision state, including the historical bridge.
        if connection.dialect.name != 'sqlite':
            raise RuntimeError('This migration chain is verified for SQLite only')
        connection.exec_driver_sql('BEGIN IMMEDIATE')
        context.configure(
            connection=connection,
            target_metadata=get_metadata(),
            on_version_apply=restore_legacy,
            transactional_ddl=True,
            **conf_args
        )

        destination = context.get_context().opts.get('destination_rev')
        if destination in {'head', 'heads', 'fe61849b54c3', '6b8bdcb0ab1d', '2044dec08b37', 'c7f00825a001', 'd01420261125', 'e02020261125', 'f02520261125', 'g03020261204'}:
            preserve_legacy(connection)

        with context.begin_transaction():
            context.run_migrations()
        connection.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
