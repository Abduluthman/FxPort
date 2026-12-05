"""Application factory: importing this module creates no app, folders or engine."""
from pathlib import Path

from flask import Flask

from config import Config, validate_config
from extensions import db, jwt, migrate


def create_app(test_config=None):
    settings = Config.from_env()
    if test_config is not None:
        settings.update(test_config)
    fernet = validate_config(settings)
    app = Flask(__name__, instance_path=settings["INSTANCE_PATH"])
    app.config.from_mapping(settings)

    # Model declarations are bound to the shared extension, not a global app.
    import models  # noqa: F401
    db.init_app(app)
    # The selected accounting target is local, file-backed SQLite. Every write
    # connection enforces referential integrity and waits briefly for a writer.
    from sqlalchemy import event
    with app.app_context():
        if db.engine.dialect.name == 'sqlite':
            @event.listens_for(db.engine, 'connect')
            def sqlite_settings(connection, record):
                connection.execute('PRAGMA foreign_keys=ON')
                connection.execute('PRAGMA busy_timeout=5000')
                connection.execute('PRAGMA journal_mode=WAL')
                connection.execute('PRAGMA synchronous=FULL')
    jwt.init_app(app)
    migrate.init_app(app, db, directory=str(Path(__file__).resolve().parent / "migrations"))
    app.extensions["kyc_fernet"] = fernet
    from account_security import configure
    configure(app)

    from routes import register_routes
    register_routes(app)
    from accounts import register_routes as register_accounts
    register_accounts(app)
    from esim_providers import configure as configure_provider
    from orders import register as register_orders
    from refunds import configure as configure_refunds,register as register_refunds
    configure_provider(app)
    configure_refunds(app)
    register_orders(app)
    register_refunds(app)
    from customer_information import register as register_information
    register_information(app)
    from history import register as register_history
    register_history(app)
    from record_lists import register as register_lists
    from content_policy import register as register_content_policy
    register_lists(app)
    register_content_policy(app)
    from reconciliation import register_commands
    register_commands(app)
    from operations import register as register_operations
    from recovery import register as register_recovery
    register_operations(app)
    register_recovery(app)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", debug=False)
