from unittest.mock import Mock

import pytest
import requests
import stripe
from flask_migrate import upgrade
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from werkzeug.security import check_password_hash

from extensions import db
from models import User, Wallet, Transaction, AdminAuditLog, Notification
from tests.support import balance, payment, payment_status


def verify(app, actor, reference="synthetic-payment"):
    return app.test_client().get("/api/payments/paystack/verify", query_string={"reference": reference}, headers=actor.headers)


@pytest.mark.parametrize("reference,status", [("missing", 404), ("", 400), ("x" * 121, 400)])
def test_unknown_or_invalid_reference_never_contacts_provider(payment_app, make_user, paystack_double, reference, status):
    actor = make_user(payment_app)
    assert verify(payment_app, actor, reference).status_code == status
    paystack_double.get.assert_not_called()
    assert balance(payment_app, actor) == 0


def test_other_owner_is_rejected_before_provider_request(payment_app, make_user, paystack_double):
    owner, caller = make_user(payment_app), make_user(payment_app)
    payment(payment_app, owner)
    assert verify(payment_app, caller).status_code == 403
    paystack_double.get.assert_not_called()
    assert balance(payment_app, owner) == balance(payment_app, caller) == 0


@pytest.mark.parametrize("fields,status", [({"gateway": "stripe"}, 400), ({"type": "purchase"}, 400), ({"status": "failed"}, 409), ({"currency": "USD"}, 409), ({"amount": 0}, 409)])
def test_ineligible_local_payment_never_contacts_provider(payment_app, make_user, paystack_double, fields, status):
    actor = make_user(payment_app)
    payment(payment_app, actor, **fields)
    assert verify(payment_app, actor).status_code == status
    paystack_double.get.assert_not_called()
    assert balance(payment_app, actor) == 0


@pytest.mark.parametrize("payload", [[], None, {"status": False}, {"status": True, "data": None}, {"status": True, "data": {}}, {"status": True, "data": {"reference": "synthetic-payment", "currency": "NGN", "status": "success", "amount": True}}, {"status": True, "data": {"reference": "synthetic-payment", "currency": "NGN", "status": "success", "amount": "10000"}}])
def test_malformed_provider_response_preserves_payment(payment_app, make_user, paystack_double, payload):
    actor = make_user(payment_app)
    payment(payment_app, actor)
    paystack_double.get.return_value.json.return_value = payload
    assert verify(payment_app, actor).status_code == 502
    assert balance(payment_app, actor) == 0 and payment_status(payment_app, "synthetic-payment") == "pending"


@pytest.mark.parametrize("failure", [requests.Timeout("private-error-sentinel"), requests.ConnectionError("private-error-sentinel"), requests.HTTPError("private-error-sentinel")])
def test_provider_transport_errors_are_controlled_and_redacted(payment_app, make_user, paystack_double, failure):
    actor = make_user(payment_app)
    payment(payment_app, actor)
    paystack_double.get.side_effect = failure
    response = verify(payment_app, actor)
    assert response.status_code == 502
    assert "private-error-sentinel" not in response.get_data(as_text=True)
    assert balance(payment_app, actor) == 0 and payment_status(payment_app, "synthetic-payment") == "pending"
    assert paystack_double.get.call_args.kwargs["timeout"] == 10


def test_non_json_provider_response_preserves_payment(payment_app, make_user, paystack_double):
    actor = make_user(payment_app)
    payment(payment_app, actor)
    paystack_double.get.return_value.json.side_effect = ValueError("private-error-sentinel")
    assert verify(payment_app, actor).status_code == 502
    assert balance(payment_app, actor) == 0 and payment_status(payment_app, "synthetic-payment") == "pending"


def test_http_error_does_not_parse_or_credit_payment(payment_app, make_user, paystack_double):
    actor = make_user(payment_app)
    payment(payment_app, actor)
    paystack_double.get.return_value.raise_for_status.side_effect = requests.HTTPError("unavailable")
    assert verify(payment_app, actor).status_code == 502
    paystack_double.get.return_value.json.assert_not_called()
    assert balance(payment_app, actor) == 0


def test_provider_reference_must_match_local_transaction(payment_app, make_user, paystack_double):
    actor = make_user(payment_app)
    payment(payment_app, actor)
    paystack_double.verify(reference="another-payment")
    assert verify(payment_app, actor).status_code == 400
    assert balance(payment_app, actor) == 0 and payment_status(payment_app, "synthetic-payment") == "pending"


def test_repeated_owner_verification_does_not_credit_twice(payment_app, make_user, paystack_double):
    actor = make_user(payment_app)
    payment(payment_app, actor)
    assert verify(payment_app, actor).status_code == 200
    again = verify(payment_app, actor)
    assert again.status_code == 200 and again.json["already_verified"] is True
    assert balance(payment_app, actor) == 100
    paystack_double.get.assert_called_once()


def test_webhook_first_then_owner_verification_returns_success(payment_app, make_user, signed_webhook, paystack_double):
    actor = make_user(payment_app)
    payment(payment_app, actor)
    assert signed_webhook(payment_app).status_code == 200
    assert verify(payment_app, actor).status_code == 200
    assert balance(payment_app, actor) == 100
    paystack_double.get.assert_not_called()


def test_exact_minor_unit_credit_avoids_float_addition_artifacts(payment_app, make_user, paystack_double):
    actor = make_user(payment_app, balance=0.10)
    payment(payment_app, actor, amount=0.20)
    paystack_double.verify(amount=20)
    assert verify(payment_app, actor).status_code == 200
    wallet = payment_app.test_client().get("/api/wallet", headers=actor.headers).json
    assert wallet["balance"] == "0.30" and wallet["balance_minor"] == "30"


def test_verification_commit_failure_rolls_back_credit(payment_app, make_user, paystack_double, monkeypatch):
    actor = make_user(payment_app)
    payment(payment_app, actor)
    monkeypatch.setattr("money.commit_transaction", Mock(side_effect=SQLAlchemyError("synthetic failure")))
    assert verify(payment_app, actor).status_code == 503
    assert balance(payment_app, actor) == 0 and payment_status(payment_app, "synthetic-payment") == "pending"


def test_wallet_contract_is_owner_scoped_and_uses_wallet_currency(app, make_user, monkeypatch):
    owner, other = make_user(app, balance=125.50), make_user(app, balance=999)
    with app.app_context():
        db.session.get(User, owner.id).currency = "USD"
        db.session.commit()
    monkeypatch.setattr('account_security.now',lambda:1700000000)
    response = app.test_client().get("/api/wallet", headers=owner.headers)
    assert response.status_code == 200
    assert response.json == {"balance": "125.50", "balance_minor": "12550", "currency": "NGN", "balance_unit": "major", "minor_unit_exponent": 2,"reserved":"0.00","reserved_minor":"0","session_subject":str(owner.id),"checked_at":1700000000}
    assert app.test_client().get("/api/wallet").status_code == 401


def test_wallet_missing_or_ambiguous_is_not_silently_created(app, make_user):
    actor = make_user(app)
    with app.app_context():
        Wallet.query.filter_by(user_id=actor.id).delete(); db.session.commit()
    assert app.test_client().get("/api/wallet", headers=actor.headers).status_code == 404
    with app.app_context():
        db.session.add_all([Wallet(user_id=actor.id, currency="NGN", balance=0), Wallet(user_id=actor.id, currency="NGN", balance=10)])
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
    assert app.test_client().get("/api/wallet", headers=actor.headers).status_code == 404


@pytest.mark.parametrize("value", [-1, float("inf"), 0.001])
def test_invalid_legacy_wallet_amount_requires_review(app, make_user, value):
    # Invalid amounts are rejected before they can become stored financial data.
    with pytest.raises(ValueError):
        make_user(app, balance=value)


def admin_payload(**overrides):
    result = {"email": "created@example.invalid", "password": "synthetic-long-password", "first_name": "Created", "last_name": "Fixture", "country": "NG", "currency": "NGN"}
    result.update(overrides)
    return result


def test_admin_creation_creates_hashed_user_wallet_and_audit(app, make_user):
    admin = make_user(app, role="admin")
    response = app.test_client().post("/api/admin/users", headers=admin.headers, json=admin_payload(email=" CREATED@EXAMPLE.INVALID "))
    assert response.status_code == 201
    with app.app_context():
        user = db.session.get(User, response.json["id"])
        assert user.email == "created@example.invalid" and check_password_hash(user.password, "synthetic-long-password")
        assert user.role == "user" and user.kyc_completed is False
        assert Wallet.query.filter_by(user_id=user.id).one().balance == 0
        audit = AdminAuditLog.query.one()
        assert audit.admin_id == admin.id and audit.target_user_id == user.id and audit.action == "CREATED_USER"


def test_admin_creation_failure_rolls_back_all_rows(app, make_user, monkeypatch):
    admin = make_user(app, role="admin")
    monkeypatch.setattr("money.commit_transaction", Mock(side_effect=SQLAlchemyError("synthetic failure")))
    response = app.test_client().post("/api/admin/users", headers=admin.headers, json=admin_payload())
    assert response.status_code == 503
    with app.app_context():
        assert User.query.count() == Wallet.query.count() == 1
        assert AdminAuditLog.query.count() == 0


@pytest.mark.parametrize("data", [[], {"password": 123}, admin_payload(first_name=""), admin_payload(email="not-an-email"), admin_payload(currency="XYZ"), admin_payload(last_name="x"*51)])
def test_invalid_admin_creation_leaves_no_partial_account(app, make_user, data):
    admin = make_user(app, role="admin")
    assert app.test_client().post("/api/admin/users", headers=admin.headers, json=data).status_code == 400
    with app.app_context():
        assert User.query.count() == Wallet.query.count() == 1 and AdminAuditLog.query.count() == 0


def test_admin_duplicate_email_is_normalized_and_rejected(app, make_user):
    admin = make_user(app, role="admin")
    actor = make_user(app)
    response = app.test_client().post("/api/admin/users", headers=admin.headers, json=admin_payload(email=" " + actor.email.upper() + " "))
    assert response.status_code == 409
    with app.app_context():
        assert User.query.count() == Wallet.query.count() == 2


def test_admin_edit_contract_preserves_denomination_and_role(app, make_user):
    admin, customer = make_user(app, role="admin"), make_user(app, balance=100)
    client = app.test_client()
    response = client.patch(f"/api/admin/users/{customer.id}", headers=admin.headers, json={"first_name": "Changed", "last_name": "Name", "middle_name": None, "country": "NG", "currency": "NGN", "role": "admin"})
    assert response.status_code == 200
    listed = next(u for u in client.get("/api/admin/users", headers=admin.headers).json if u["id"] == customer.id)
    assert listed["first_name"] == "Changed" and listed["last_name"] == "Name" and listed["middle_name"] is None
    assert client.patch(f"/api/admin/users/{customer.id}", headers=admin.headers, json={"currency": "USD"}).status_code == 409
    with app.app_context():
        assert db.session.get(User, customer.id).role == "user"
    assert balance(app, customer) == 100


@pytest.mark.parametrize("value", ["false", "true", 0, 1, None, [], {}])
def test_kyc_requires_actual_json_boolean_without_side_effects(app, make_user, value):
    admin, customer = make_user(app, role="admin"), make_user(app, verified=False)
    response = app.test_client().post(f"/api/admin/users/{customer.id}/kyc", headers=admin.headers, json={"kyc_completed": value})
    assert response.status_code == 400
    with app.app_context():
        assert db.session.get(User, customer.id).kyc_completed is False
        assert AdminAuditLog.query.count() == Notification.query.count() == 0


def test_actual_false_revokes_kyc(app, make_user):
    admin, customer = make_user(app, role="admin"), make_user(app)
    response = app.test_client().post(f"/api/admin/users/{customer.id}/kyc", headers=admin.headers, json={"kyc_completed": False,"version":1,"reason":"Synthetic revocation"})
    assert response.status_code == 200
    with app.app_context():
        assert db.session.get(User, customer.id).kyc_completed is False
        assert AdminAuditLog.query.one().action == "KYC_REVOKED"


def test_unavailable_esim_ui_does_not_load_simulated_purchase_script(app, simulation_app):
    html = app.test_client().get("/esim").get_data(as_text=True)
    assert "eSIM purchases are not available yet" in html and "js/esim.js" not in html
    simulated = simulation_app.test_client().get("/esim").get_data(as_text=True)
    assert "Test simulation only" in simulated and "js/esim.js" in simulated


@pytest.mark.parametrize("amount", [True, [], {}, "NaN", "Infinity", "1.001"])
def test_funding_rejects_invalid_or_inexact_values(payment_app, make_user, paystack_double, amount):
    actor = make_user(payment_app)
    assert payment_app.test_client().post("/api/payments/initiate", headers=actor.headers, json={"amount": amount}).status_code == 400
    paystack_double.post.assert_not_called()


def test_profile_wallet_currency_mismatch_cannot_start_checkout(payment_app, make_user, paystack_double):
    actor = make_user(payment_app)
    with payment_app.app_context():
        db.session.get(User, actor.id).currency = "USD"; db.session.commit()
    assert payment_app.test_client().post("/api/payments/paystack/initiate", headers=actor.headers, json={"amount": 100}).status_code == 409
    paystack_double.post.assert_not_called()


def test_stripe_checkout_failure_cannot_mark_payment_paid(stripe_app, make_user, monkeypatch):
    actor = make_user(stripe_app, currency="USD")
    monkeypatch.setattr("payments.stripe.checkout.Session.create", Mock(side_effect=stripe.StripeError("private-error-sentinel")))
    response = stripe_app.test_client().post("/api/payments/initiate", headers=actor.headers, json={"amount": 100})
    assert response.status_code == 502 and "private-error-sentinel" not in response.get_data(as_text=True)
    assert balance(stripe_app, actor) == 0
    with stripe_app.app_context():
        assert Transaction.query.one().status == "unknown" and Transaction.query.one().stripe_session_id is None


def test_additive_stripe_migration_preserves_preexisting_records(app_factory, make_user):
    app = app_factory(revision="2044dec08b37")
    actor = make_user(app, balance=250)
    with app.app_context():
        db.session.execute(text("INSERT INTO transactions(user_id,reference,gateway,type,amount,currency,status) VALUES (:user,'before-stripe-column','paystack','fund',100,'NGN','success')"), {"user": actor.id})
        db.session.commit(); db.session.remove()
        upgrade(directory=app.extensions["migrate"].directory, revision="head")
        transaction = Transaction.query.filter_by(reference="before-stripe-column").one()
        assert transaction.user_id == actor.id and transaction.amount == 100 and transaction.status == "success"
        assert transaction.stripe_session_id is None
        assert Wallet.query.filter_by(user_id=actor.id).one().balance == 250
        transaction.stripe_session_id = "cs_persistent_synthetic"; db.session.commit(); db.session.remove()
        assert Transaction.query.filter_by(reference="before-stripe-column").one().stripe_session_id == "cs_persistent_synthetic"
