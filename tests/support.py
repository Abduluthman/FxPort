"""Shared behavior expectations; no original application data is loaded."""
from dataclasses import dataclass
import json
from pathlib import Path

import pytest

from extensions import db
from models import Wallet, Transaction

KNOWN_DEFECTS = json.loads(Path(__file__).with_name("known_defects.json").read_text())


class UnexpectedNetworkAccess(RuntimeError):
    pass


class UnsafeFixtureConfiguration(RuntimeError):
    pass


class UnexpectedRegression(RuntimeError):
    pass


def require_response(response, allowed):
    if response.status_code not in allowed:
        raise UnexpectedRegression("Unexpected response while reproducing a known defect")
    return response


def known_defect(identifier):
    entry = KNOWN_DEFECTS[identifier]
    def decorate(function):
        function = pytest.mark.known_defect(identifier)(function)
        return pytest.mark.xfail(strict=True, raises=AssertionError, reason=f"{identifier} {entry['owner']}: {entry['reason']}")(function)
    return decorate


@dataclass(frozen=True)
class Actor:
    id: int
    email: str
    headers: dict
    password: str = "synthetic-password-only"


def balance(app, actor):
    with app.app_context():
        return Wallet.query.filter_by(user_id=actor.id).one().balance


def payment(app, actor, reference="synthetic-payment", amount=100, currency="NGN", gateway="paystack", type="fund", status="pending"):
    with app.app_context():
        db.session.add(Transaction(user_id=actor.id, reference=reference, amount=amount, currency=currency, gateway=gateway, type=type, status=status))
        db.session.commit()
    return reference


def payment_status(app, reference):
    with app.app_context():
        return Transaction.query.filter_by(reference=reference).one().status
