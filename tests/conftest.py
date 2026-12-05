"""Default isolation, disposable apps/databases and explicit provider doubles."""
from io import BytesIO
import hashlib
import hmac
import itertools
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from cryptography.fernet import Fernet
from flask_jwt_extended import create_access_token
from flask_migrate import upgrade
import pytest
from reportlab.pdfgen.canvas import Canvas
from werkzeug.security import generate_password_hash

from sqlalchemy import inspect, text
from app import create_app
from extensions import db
from models import User, Wallet, KycSubmission
from tests.support import Actor, KNOWN_DEFECTS, UnexpectedNetworkAccess, UnsafeFixtureConfiguration

CONFIG_ENVIRONMENT = ("FXPORT_ENV", "FXPORT_INSTANCE_PATH", "UPLOAD_FOLDER", "DATABASE_URL", "PUBLIC_BASE_URL", "SECRET_KEY", "JWT_SECRET_KEY", "KYC_ENCRYPTION_KEY", "PAYSTACK_ENABLED", "PAYSTACK_SECRET_KEY", "STRIPE_ENABLED", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "ESIM_SIMULATION_ENABLED", "KYC_KEY_ID", "KYC_DECRYPTION_KEYS", "ESIM_PROVIDER_MODE", "REFUND_PROVIDER_MODE", "PAYMENT_REFUNDS_ENABLED", "BACKUP_ENCRYPTION_KEY", "DOCUMENT_SOURCE_ROOTS", "FXPORT_CUSTOMER_INFORMATION", "FXPORT_CSP_MODE")


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    for name in CONFIG_ENVIRONMENT:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FLASK_SKIP_DOTENV", "1")
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")


@pytest.fixture(autouse=True)
def network_guard(monkeypatch):
    attempts = []
    def denied(*args, **kwargs):
        attempts.append("blocked")
        raise UnexpectedNetworkAccess("Network access is forbidden in the regression suite; mock the provider explicitly")
    for name in ("connect", "connect_ex"):
        monkeypatch.setattr("socket.socket." + name, denied)
    monkeypatch.setattr("socket.create_connection", denied)
    monkeypatch.setattr("socket.getaddrinfo", denied)
    monkeypatch.setattr("requests.sessions.Session.request", denied)
    yield attempts
    if attempts:
        raise UnexpectedNetworkAccess("A test attempted network access, even if application error handling swallowed the exception")


@pytest.fixture
def app_factory(tmp_path_factory):
    fixture_root = tmp_path_factory.mktemp("fxp")
    engines = []
    sequence = itertools.count()
    def build(*, initialize=True, revision=None, **overrides):
        base = (fixture_root / f"app-{next(sequence)}").resolve()
        config = {
            "ENVIRONMENT": "testing", "TESTING": True,
            "INSTANCE_PATH": str(base / "instance"), "UPLOAD_FOLDER": str(base / "uploads"),
            "SQLALCHEMY_DATABASE_URI": "sqlite:///synthetic.db",
            "SECRET_KEY": "synthetic-regression-signing-key-" + str(next(sequence)),
            "KYC_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            "PUBLIC_BASE_URL": "https://fxp005.example.invalid",
            "PAYSTACK_ENABLED": False, "STRIPE_ENABLED": False, "ESIM_SIMULATION_ENABLED": False,
        }
        config.update(overrides)
        for name in ("INSTANCE_PATH", "UPLOAD_FOLDER"):
            if not Path(config[name]).resolve().is_relative_to(fixture_root.resolve()):
                raise UnsafeFixtureConfiguration("Fixture storage must remain under its temporary root")
        if config["SQLALCHEMY_DATABASE_URI"] != "sqlite:///synthetic.db":
            raise UnsafeFixtureConfiguration("Fixtures may use only their disposable SQLite database")
        app = create_app(config)
        with app.app_context():
            engines.append(db.engine)
            if revision is not None:
                upgrade(directory=str(Path(__file__).resolve().parents[1] / "migrations"), revision=revision)
            elif initialize:
                db.create_all()
        return app
    yield build
    for engine in engines:
        engine.dispose()


@pytest.fixture
def app(app_factory):
    return app_factory()


@pytest.fixture
def migrated_app(app_factory):
    return app_factory(revision="head")


@pytest.fixture
def payment_app(app_factory):
    return app_factory(PAYSTACK_ENABLED=True, PAYSTACK_SECRET_KEY="sk_test_fxp005_synthetic")


@pytest.fixture
def stripe_app(app_factory):
    return app_factory(STRIPE_ENABLED=True, STRIPE_SECRET_KEY="sk_test_fxp005_synthetic", STRIPE_WEBHOOK_SECRET="whsec_fxp005_synthetic")


@pytest.fixture
def simulation_app(app_factory):
    return app_factory(ESIM_SIMULATION_ENABLED=True)


@pytest.fixture
def make_user():
    sequence = itertools.count()
    def create(app, *, email=None, role="user", verified=True, currency="NGN", balance=0):
        email = email or f"synthetic-{next(sequence)}@example.invalid"
        password = "synthetic-password-only"
        with app.app_context():
            # Low-cost fixture hashing only; application registration retains its own policy.
            current = 'email_normalized' in {c['name'] for c in inspect(db.engine).get_columns('user')}
            if current:
                user = User(email=email, password=generate_password_hash(password, method="pbkdf2:sha256:1000"), first_name="Synthetic", last_name="Fixture", country="NG", currency=currency, kyc_completed=verified, role=role, email_verified=True, dob="1990-01-01", phone="+10000000000", kyc_document_type="passport")
                db.session.add(user)
                db.session.flush()
                if verified:
                    db.session.add(KycSubmission(user_id=user.id,version=1,state='approved',key_id='legacy',submitted_at=1,legacy_imported=True))
            else:
                result=db.session.execute(text("INSERT INTO user(email,password,first_name,last_name,country,currency,kyc_completed,role) VALUES (:email,:password,'Synthetic','Fixture','NG',:currency,:kyc,:role)"),{'email':email,'password':generate_password_hash(password,method='pbkdf2:sha256:1000'),'currency':currency,'kyc':verified,'role':role})
                user=SimpleNamespace(id=result.lastrowid)
            if 'balance_minor' in {c['name'] for c in inspect(db.engine).get_columns('wallet')}:
                db.session.add(Wallet(user_id=user.id, currency=currency, balance=balance))
            else:
                db.session.execute(text('INSERT INTO wallet(user_id,currency,balance) VALUES (:user,:currency,:balance)'), {'user':user.id,'currency':currency,'balance':balance})
            db.session.commit()
            return Actor(user.id, email, {"Authorization": "Bearer " + create_access_token(identity=str(user.id),additional_claims={"sv":1})})
    return create


@pytest.fixture
def pdf_bytes():
    buffer = BytesIO()
    canvas = Canvas(buffer, invariant=1)
    canvas.drawString(40, 750, "Synthetic FXP-005 test fixture, not an identity document")
    canvas.save()
    return buffer.getvalue()


@pytest.fixture
def registration(pdf_bytes):
    def payload(**overrides):
        fields = {"email": "registered@example.invalid", "password": "synthetic-long-password", "country": "NG", "currency": "NGN", "first_name": "Synthetic", "last_name": "Fixture", "dob": "1990-01-01", "phone": "+10000000000", "kyc_document_type": "passport", "kyc_document": (BytesIO(pdf_bytes), "synthetic.pdf")}
        fields.update(overrides)
        return fields
    return payload


@pytest.fixture
def paystack_double(monkeypatch):
    post = Mock(name="paystack_initialize")
    get = Mock(name="paystack_verify")
    post.return_value.json.return_value = {"status": True, "data": {"authorization_url": "https://checkout.example.invalid/synthetic"}}
    def verify(reference="synthetic-payment", *, amount=10000, currency="NGN", status="success"):
        get.return_value.json.return_value = {"status": True, "data": {"reference": reference, "amount": amount, "currency": currency, "status": status}}
    verify()
    monkeypatch.setattr("payments.requests.post", post)
    monkeypatch.setattr("payments.requests.get", get)
    return SimpleNamespace(post=post, get=get, verify=verify)


@pytest.fixture
def signed_webhook():
    def send(app, reference="synthetic-payment", *, amount=10000, currency="NGN", event="charge.success", valid_signature=True):
        body = json.dumps({"event": event, "data": {"reference": reference, "amount": amount, "currency": currency}}, sort_keys=True).encode()
        signature = hmac.new(app.config["PAYSTACK_SECRET_KEY"].encode(), body, hashlib.sha512).hexdigest() if valid_signature else "invalid"
        return app.test_client().post("/api/payments/paystack/webhook", data=body, content_type="application/json", headers={"X-Paystack-Signature": signature})
    return send


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config, items):
    seen = set()
    for item in items:
        for marker in item.iter_markers("known_defect"):
            if len(marker.args) != 1 or marker.args[0] not in KNOWN_DEFECTS:
                raise pytest.UsageError("Known-defect marker is missing its registry entry")
            seen.add(marker.args[0])
    full_collection = len(config.args) == 1 and Path(config.args[0]).resolve() == Path(__file__).resolve().parent
    missing = set(KNOWN_DEFECTS) - seen
    if full_collection and missing:
        raise pytest.UsageError("Known defects without collected reproductions: " + ", ".join(sorted(missing)))
