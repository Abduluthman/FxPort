import socket

import pytest
import requests
from flask_migrate import upgrade
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import Transaction, Wallet, User
from tests.support import known_defect, payment, UnexpectedNetworkAccess, UnsafeFixtureConfiguration


def test_default_guard_blocks_network_even_without_provider_fixtures(network_guard):
    with pytest.raises(UnexpectedNetworkAccess):
        requests.get("https://example.invalid/must-not-connect")
    with pytest.raises(UnexpectedNetworkAccess):
        socket.create_connection(("example.invalid", 443))
    assert len(network_guard) == 2
    # Only this guard self-check acknowledges deliberately tested blocked attempts.
    network_guard.clear()


def test_fixture_rejects_storage_outside_temporary_root(app_factory, tmp_path):
    outside = tmp_path.parent / "outside-fxp005-fixture"
    with pytest.raises(UnsafeFixtureConfiguration):
        app_factory(UPLOAD_FOLDER=str(outside))
    assert not outside.exists()


def test_fixture_rejects_non_disposable_database(app_factory):
    with pytest.raises(UnsafeFixtureConfiguration):
        app_factory(SQLALCHEMY_DATABASE_URI="sqlite:///another.db")


def test_known_failures_are_strict(pytestconfig):
    assert pytestconfig.getini("xfail_strict") is True


def test_fresh_migrations_create_the_expected_revision(migrated_app):
    with migrated_app.app_context():
        assert db.session.execute(text("select version_num from alembic_version")).scalar_one() == "g03020261204"
        assert db.session.execute(text("pragma integrity_check")).scalar_one() == "ok"
        assert User.query.count() == Wallet.query.count() == Transaction.query.count() == 0


def test_registration_works_on_a_migrated_database(migrated_app, registration):
    response = migrated_app.test_client().post("/api/auth/register", data=registration())
    assert response.status_code == 201
    with migrated_app.app_context():
        assert User.query.count() == Wallet.query.count() == 1


def test_notifications_upgrade_preserves_existing_rows(app_factory, make_user):
    app = app_factory(revision="6b8bdcb0ab1d")
    actor = make_user(app, balance=321)
    with app.app_context():
        # Seed the actual predecessor schema, before the new Stripe column exists.
        db.session.execute(text("INSERT INTO transactions(user_id,reference,gateway,type,amount,currency,status) VALUES (:id,'preserved-synthetic-payment','paystack','fund',123,'NGN','success')"), {"id": actor.id})
        db.session.commit()
        db.session.remove()
        upgrade(directory=app.extensions["migrate"].directory, revision="head")
        assert db.session.get(User, actor.id).email == actor.email
        assert Wallet.query.filter_by(user_id=actor.id).one().balance == 321
        assert Transaction.query.filter_by(reference="preserved-synthetic-payment").one().amount == 123


def test_historical_table_replacement_preserves_transactions(app_factory, make_user):
    app = app_factory(revision="634ce2db6ed6")
    actor = make_user(app)
    with app.app_context():
        db.session.execute(text("INSERT INTO 'transaction' (reference,type,amount,status,user_id,currency) VALUES ('historical-fixture','fund',100,'success',:id,'NGN')"), {"id": actor.id})
        db.session.commit()
        assert db.session.execute(text("SELECT COUNT(*) FROM 'transaction'")).scalar_one() == 1
        db.session.remove()
        upgrade(directory=app.extensions["migrate"].directory, revision="f02520261125")
        assert Transaction.query.filter_by(reference="historical-fixture").count() == 1


def test_database_rejects_duplicate_user_currency_wallets(app, make_user):
    actor = make_user(app)
    with app.app_context():
        db.session.add(Wallet(user_id=actor.id, currency="NGN", balance=0))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
        assert Wallet.query.filter_by(user_id=actor.id, currency="NGN").count() == 1
