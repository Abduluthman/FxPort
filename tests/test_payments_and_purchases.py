from unittest.mock import Mock

import pytest

from extensions import db
from models import Transaction, EsimPurchase
from tests.support import balance, known_defect, payment, payment_status


def test_unverified_user_cannot_start_funding(payment_app, make_user, paystack_double):
    actor = make_user(payment_app, verified=False)
    response = payment_app.test_client().post("/api/payments/initiate", headers=actor.headers, json={"amount": 100})
    assert response.status_code == 403
    paystack_double.post.assert_not_called()


@pytest.mark.parametrize("amount", [0, -10, "not-a-number"])
def test_invalid_funding_amounts_do_not_start_checkout(payment_app, make_user, paystack_double, amount):
    actor = make_user(payment_app)
    response = payment_app.test_client().post("/api/payments/initiate", headers=actor.headers, json={"amount": amount})
    assert response.status_code == 400
    assert balance(payment_app, actor) == 0
    paystack_double.post.assert_not_called()


def test_checkout_records_pending_payment_and_sends_kobo(payment_app, make_user, paystack_double):
    actor = make_user(payment_app)
    response = payment_app.test_client().post("/api/payments/initiate", headers=actor.headers, json={"amount": 100})
    assert response.status_code == 200
    assert payment_status(payment_app, response.json["reference"]) == "pending"
    assert balance(payment_app, actor) == 0
    args = paystack_double.post.call_args
    assert args.args[0] == "https://api.paystack.co/transaction/initialize"
    assert args.kwargs["json"]["amount"] == 10000
    assert args.kwargs["json"]["currency"] == "NGN"


def test_correct_owner_verification_credits_expected_payment(payment_app, make_user, paystack_double):
    actor = make_user(payment_app)
    reference = payment(payment_app, actor)
    response = payment_app.test_client().get("/api/payments/paystack/verify?reference=" + reference, headers=actor.headers)
    assert response.status_code == 200
    assert balance(payment_app, actor) == 100 and payment_status(payment_app, reference) == "success"


def test_failed_provider_verification_cannot_credit(payment_app, make_user, paystack_double):
    actor = make_user(payment_app)
    reference = payment(payment_app, actor)
    paystack_double.verify(status="failed")
    assert payment_app.test_client().get("/api/payments/paystack/verify?reference=" + reference, headers=actor.headers).status_code == 400
    assert balance(payment_app, actor) == 0 and payment_status(payment_app, reference) == "pending"


@pytest.mark.parametrize("event,valid_signature,expected_status", [("charge.success", False, 403), ("irrelevant.event", True, 200)])
def test_invalid_or_irrelevant_webhook_cannot_credit(payment_app, make_user, signed_webhook, event, valid_signature, expected_status):
    actor = make_user(payment_app)
    reference = payment(payment_app, actor)
    assert signed_webhook(payment_app, event=event, valid_signature=valid_signature).status_code == expected_status
    assert balance(payment_app, actor) == 0 and payment_status(payment_app, reference) == "pending"


def test_sequential_duplicate_webhooks_credit_once(payment_app, make_user, signed_webhook):
    actor = make_user(payment_app)
    reference = payment(payment_app, actor)
    assert signed_webhook(payment_app).status_code == 200
    assert signed_webhook(payment_app).status_code == 200
    assert balance(payment_app, actor) == 100 and payment_status(payment_app, reference) == "success"


def test_webhook_after_verification_does_not_double_credit(payment_app, make_user, paystack_double, signed_webhook):
    actor = make_user(payment_app)
    reference = payment(payment_app, actor)
    assert payment_app.test_client().get("/api/payments/paystack/verify?reference=" + reference, headers=actor.headers).status_code == 200
    assert signed_webhook(payment_app).status_code == 200
    assert balance(payment_app, actor) == 100


def test_other_user_cannot_claim_payment_reference(payment_app, make_user, paystack_double):
    owner, other = make_user(payment_app), make_user(payment_app)
    reference = payment(payment_app, owner)
    response = payment_app.test_client().get("/api/payments/paystack/verify?reference=" + reference, headers=other.headers)
    assert balance(payment_app, other) == 0
    assert balance(payment_app, owner) == 0
    assert response.status_code in (403, 404)


def test_verification_rejects_wrong_provider_amount(payment_app, make_user, paystack_double):
    actor = make_user(payment_app)
    reference = payment(payment_app, actor)
    paystack_double.verify(amount=1)
    payment_app.test_client().get("/api/payments/paystack/verify?reference=" + reference, headers=actor.headers)
    assert balance(payment_app, actor) == 0 and payment_status(payment_app, reference) != "success"


def test_verification_rejects_wrong_provider_currency(payment_app, make_user, paystack_double):
    actor = make_user(payment_app)
    reference = payment(payment_app, actor)
    paystack_double.verify(currency="USD")
    payment_app.test_client().get("/api/payments/paystack/verify?reference=" + reference, headers=actor.headers)
    assert balance(payment_app, actor) == 0 and payment_status(payment_app, reference) != "success"


def test_verification_rejects_another_gateway(payment_app, make_user, paystack_double):
    actor = make_user(payment_app)
    reference = payment(payment_app, actor, gateway="stripe")
    payment_app.test_client().get("/api/payments/paystack/verify?reference=" + reference, headers=actor.headers)
    assert balance(payment_app, actor) == 0


def test_verification_cannot_treat_a_purchase_as_funding(payment_app, make_user, paystack_double):
    actor = make_user(payment_app)
    reference = payment(payment_app, actor, type="purchase")
    payment_app.test_client().get("/api/payments/paystack/verify?reference=" + reference, headers=actor.headers)
    assert balance(payment_app, actor) == 0


def test_webhook_rejects_mismatched_amount(payment_app, make_user, signed_webhook):
    actor = make_user(payment_app)
    reference = payment(payment_app, actor)
    signed_webhook(payment_app, amount=1)
    assert balance(payment_app, actor) == 0 and payment_status(payment_app, reference) != "success"


def test_webhook_rejects_mismatched_currency(payment_app, make_user, signed_webhook):
    actor = make_user(payment_app)
    reference = payment(payment_app, actor)
    signed_webhook(payment_app, currency="USD")
    assert balance(payment_app, actor) == 0 and payment_status(payment_app, reference) != "success"


def test_paystack_webhook_cannot_settle_a_stripe_payment(payment_app, make_user, signed_webhook):
    actor = make_user(payment_app)
    payment(payment_app, actor, gateway="stripe")
    signed_webhook(payment_app)
    assert balance(payment_app, actor) == 0


@pytest.mark.parametrize("fields,balance_value,verified,expected", [({}, 1000, True, 400), ({"plan_id": "unknown"}, 1000, True, 400), ({"plan_id": "plan_us_1"}, 100, True, 400), ({"plan_id": "plan_us_1"}, 1000, False, 403)])
def test_invalid_simulated_purchase_cannot_spend(simulation_app, make_user, fields, balance_value, verified, expected):
    actor = make_user(simulation_app, balance=balance_value, verified=verified)
    response = simulation_app.test_client().post("/api/esim/buy", headers=actor.headers, json=fields)
    assert response.status_code == expected
    assert balance(simulation_app, actor) == balance_value
    with simulation_app.app_context():
        assert Transaction.query.count() == EsimPurchase.query.count() == 0


def test_stripe_session_identifier_survives_session_reload(stripe_app, make_user, monkeypatch):
    actor = make_user(stripe_app, currency="USD")
    monkeypatch.setattr("payments.stripe.checkout.Session.create", Mock(return_value=Mock(id="cs_synthetic", url="https://checkout.example.invalid")))
    response = stripe_app.test_client().post("/api/payments/initiate", headers=actor.headers, json={"amount": 100})
    assert response.status_code == 200
    with stripe_app.app_context():
        db.session.remove()
        transaction = Transaction.query.filter_by(reference=response.json["reference"]).one()
        assert getattr(transaction, "stripe_session_id", None) == "cs_synthetic"


def test_stripe_completed_but_unpaid_event_cannot_credit(stripe_app, make_user, monkeypatch):
    actor = make_user(stripe_app, currency="USD")
    reference = payment(stripe_app, actor, currency="USD", gateway="stripe")
    event = {"type": "checkout.session.completed", "data": {"object": {"metadata": {"reference": reference}, "payment_status": "unpaid", "amount_total": 10000, "currency": "usd"}}}
    monkeypatch.setattr("payments.stripe.Webhook.construct_event", Mock(return_value=event))
    stripe_app.test_client().post("/api/payments/stripe/webhook", data=b"synthetic event")
    assert balance(stripe_app, actor) == 0 and payment_status(stripe_app, reference) != "success"


def test_simulation_does_not_write_a_different_transaction_currency(simulation_app, make_user):
    actor = make_user(simulation_app, currency="USD", balance=600)
    response = simulation_app.test_client().post("/api/esim/buy", headers=actor.headers, json={"plan_id": "plan_us_1"})
    assert response.status_code == 200
    with simulation_app.app_context():
        assert Transaction.query.one().currency == "USD"
