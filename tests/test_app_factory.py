"""Factory/configuration checks use disposable data and forbid network access."""
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from cryptography.fernet import Fernet, InvalidToken
from flask import url_for
from flask_jwt_extended import create_access_token

from app import create_app
from config import ConfigurationError
from extensions import db
from models import User, Wallet, Transaction, KycSubmission


class AppFactoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="fxport-factory-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)
        for key in ("FXPORT_ENV", "FXPORT_INSTANCE_PATH", "UPLOAD_FOLDER", "DATABASE_URL", "PUBLIC_BASE_URL", "SECRET_KEY", "JWT_SECRET_KEY", "KYC_ENCRYPTION_KEY", "PAYSTACK_ENABLED", "PAYSTACK_SECRET_KEY", "STRIPE_ENABLED", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "ESIM_SIMULATION_ENABLED"):
            os.environ.pop(key, None)
        self.network = patch("socket.socket.connect", side_effect=AssertionError("Tests must not use network"))
        self.network.start()
        self.addCleanup(self.network.stop)

    def config(self, name="a", **overrides):
        result = {
            "ENVIRONMENT": "testing", "TESTING": True,
            "INSTANCE_PATH": str(self.root / name / "instance"),
            "UPLOAD_FOLDER": str(self.root / name / "uploads"),
            "SQLALCHEMY_DATABASE_URI": "sqlite:///synthetic.db",
            "SECRET_KEY": "synthetic-signing-secret-" + name * 32,
            "KYC_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            "PUBLIC_BASE_URL": "https://" + name + ".example.invalid",
        }
        result.update(overrides)
        return result

    def application(self, name="a", **overrides):
        app = create_app(self.config(name, **overrides))
        with app.app_context():
            db.create_all()
            engine = db.engine
        self.addCleanup(engine.dispose)
        return app

    def user(self, app, email="synthetic@example.invalid", currency="NGN", admin=False):
        with app.app_context():
            user = User(email=email, password="unused", first_name="Synthetic", last_name="Fixture", role="admin" if admin else "user", kyc_completed=True, currency=currency, email_verified=True)
            db.session.add(user)
            db.session.flush()
            db.session.add(Wallet(user_id=user.id, currency=currency, balance=0))
            db.session.add(KycSubmission(user_id=user.id,version=1,state="approved",key_id="legacy",submitted_at=1,legacy_imported=True))
            db.session.commit()
            return {"Authorization": "Bearer " + create_access_token(identity=str(user.id),additional_claims={"sv":1})}

    def test_import_does_not_create_application_or_runtime_paths(self):
        instance = self.root / "import-instance"
        uploads = self.root / "import-uploads"
        environment = os.environ.copy()
        environment.update(FXPORT_INSTANCE_PATH=str(instance), UPLOAD_FOLDER=str(uploads), PYTHONDONTWRITEBYTECODE="1")
        command = "import app; assert callable(app.create_app); assert not hasattr(app, 'app'); from extensions import db; assert len(db._app_engines) == 0"
        result = subprocess.run([sys.executable, "-c", command], cwd=Path(__file__).resolve().parents[1], env=environment, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(instance.exists())
        self.assertFalse(uploads.exists())

    def test_missing_configuration_is_clear_and_does_not_create_paths(self):
        config = self.config()
        config["SECRET_KEY"] = None
        with self.assertRaisesRegex(ConfigurationError, "SECRET_KEY is required"):
            create_app(config)
        self.assertFalse(Path(config["INSTANCE_PATH"]).exists())
        self.assertFalse(Path(config["UPLOAD_FOLDER"]).exists())
        with self.assertRaisesRegex(ConfigurationError, "INSTANCE_PATH is required"):
            create_app()

    def test_invalid_configuration_never_echoes_values(self):
        for overrides, field in [
            ({"SECRET_KEY": "short-secret"}, "SECRET_KEY"),
            ({"KYC_ENCRYPTION_KEY": "invalid-private-value"}, "KYC_ENCRYPTION_KEY"),
            ({"UPLOAD_FOLDER": "relative/path"}, "UPLOAD_FOLDER"),
            ({"SQLALCHEMY_DATABASE_URI": "invalid-private-value"}, "DATABASE_URL"),
            ({"PUBLIC_BASE_URL": "https://user:private-value@example.invalid"}, "PUBLIC_BASE_URL"),
            ({"PAYSTACK_ENABLED": "sometimes"}, "PAYSTACK_ENABLED"),
        ]:
            with self.subTest(field=field):
                with self.assertRaises(ConfigurationError) as caught:
                    create_app(self.config(**overrides))
                self.assertIn(field, str(caught.exception))
                for value in overrides.values():
                    self.assertNotIn(str(value), str(caught.exception))

    def test_production_requires_https_public_callback(self):
        with self.assertRaisesRegex(ConfigurationError, "HTTPS"):
            create_app(self.config(ENVIRONMENT="production", TESTING=False, PUBLIC_BASE_URL="http://127.0.0.1:5000"))

    def test_environment_is_read_for_each_factory_call(self):
        for name in ("a", "b"):
            config = self.config(name)
            os.environ.update(FXPORT_ENV="testing", FXPORT_INSTANCE_PATH=config["INSTANCE_PATH"], UPLOAD_FOLDER=config["UPLOAD_FOLDER"], DATABASE_URL="sqlite:///from-env.db", SECRET_KEY=config["SECRET_KEY"], KYC_ENCRYPTION_KEY=config["KYC_ENCRYPTION_KEY"], PUBLIC_BASE_URL=config["PUBLIC_BASE_URL"])
            app = create_app()
            self.assertEqual(Path(app.config["UPLOAD_FOLDER"]).resolve(), Path(config["UPLOAD_FOLDER"]).resolve())
            self.assertEqual(app.config["PUBLIC_BASE_URL"], config["PUBLIC_BASE_URL"])
            self.assertFalse(app.config["PAYSTACK_ENABLED"])
            with app.app_context():
                db.engine.dispose()

    def test_apps_have_separate_databases_and_uploads(self):
        a, b = self.application("a"), self.application("b")
        from reportlab.pdfgen.canvas import Canvas
        buffer=BytesIO();canvas=Canvas(buffer);canvas.drawString(40,750,"Synthetic fixture");canvas.save();document_bytes=buffer.getvalue()
        response = a.test_client().post("/api/auth/register", data={
            "email": "synthetic@example.invalid", "password": "synthetic-only-password", "country": "NG", "currency": "NGN",
            "first_name": "Synthetic", "last_name": "Fixture", "dob": "1990-01-01", "phone": "+10000000000",
            "kyc_document_type": "passport", "kyc_document": (BytesIO(document_bytes), "fixture.pdf"),
        }, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 201)
        with a.app_context():
            self.assertEqual(User.query.count(), 1)
            document = Path(User.query.first().kyc_document_file)
            self.assertTrue(document.is_relative_to(Path(a.config["UPLOAD_FOLDER"])))
            self.assertEqual(a.extensions["kyc_fernet"].decrypt(document.read_bytes()), document_bytes)
        with b.app_context():
            self.assertEqual(User.query.count(), 0)
            self.assertEqual(Wallet.query.count(), 0)
            self.assertEqual(list(Path(b.config["UPLOAD_FOLDER"]).rglob("*.enc")), [])
            with self.assertRaises(InvalidToken):
                b.extensions["kyc_fernet"].decrypt(document.read_bytes())
        a_token = self.user(a, email="another@example.invalid")
        self.assertEqual(b.test_client().get("/api/auth/profile", headers=a_token).status_code, 422)

    def test_document_paths_are_resolved_per_app(self):
        from document_storage import path_for as document_path
        a, b = self.application("a"), self.application("b")
        with a.app_context():
            expected = Path(a.config["UPLOAD_FOLDER"]) / "person" / "file.enc"
            self.assertEqual(document_path("uploads/kyc/person/file.enc"), expected)
        with b.app_context():
            with self.assertRaises(ValueError):
                document_path(str(expected))
            with self.assertRaises(ValueError):
                document_path("../../outside")

    def test_disabled_integrations_do_not_call_providers_or_mutate_data(self):
        app = self.application()
        paths = [
            ("POST", "/api/payments/paystack/initiate"), ("GET", "/api/payments/paystack/verify?reference=synthetic"),
            ("POST", "/api/payments/paystack/webhook"), ("POST", "/api/payments/stripe/initiate"),
            ("POST", "/api/payments/stripe/webhook"), ("POST", "/api/esim/buy"),
        ]
        with patch("payments.requests.post") as post, patch("payments.requests.get") as get, patch("payments.stripe.checkout.Session.create") as stripe:
            for method, path in paths:
                response = app.test_client().open(path, method=method, json={"amount": 100, "plan_id": "plan_us_1"})
                self.assertEqual(response.status_code, 503, path)
                self.assertEqual(response.json["code"], "INTEGRATION_DISABLED")
            post.assert_not_called(); get.assert_not_called(); stripe.assert_not_called()
        with app.app_context():
            self.assertEqual(Transaction.query.count(), 0)
        headers = self.user(app)
        response = app.test_client().post("/api/payments/initiate", headers=headers, json={"amount": 100})
        self.assertEqual(response.status_code, 503)

    def test_enabled_integrations_require_their_settings(self):
        for overrides, required in [
            ({"PAYSTACK_ENABLED": True}, "PAYSTACK_SECRET_KEY"),
            ({"STRIPE_ENABLED": True}, "STRIPE_SECRET_KEY"),
            ({"STRIPE_ENABLED": True, "STRIPE_SECRET_KEY": "sk_test_synthetic"}, "STRIPE_WEBHOOK_SECRET"),
        ]:
            with self.subTest(required=required):
                with self.assertRaisesRegex(ConfigurationError, required):
                    create_app(self.config(**overrides))

    def test_live_payments_and_non_test_simulation_are_rejected(self):
        for flag, key in (("PAYSTACK_ENABLED", "PAYSTACK_SECRET_KEY"), ("STRIPE_ENABLED", "STRIPE_SECRET_KEY")):
            with self.assertRaisesRegex(ConfigurationError, "Live payments remain disabled"):
                create_app(self.config(**{flag: True, key: "sk_live_synthetic"}))
        for overrides in ({"TESTING": False}, {"ENVIRONMENT": "production"}):
            with self.assertRaisesRegex(ConfigurationError, "restricted to explicit test"):
                create_app(self.config(ESIM_SIMULATION_ENABLED=True, **overrides))

    def test_paystack_config_and_callback_do_not_leak_between_apps(self):
        a = self.application("a", PAYSTACK_ENABLED=True, PAYSTACK_SECRET_KEY="sk_test_synthetic_a")
        b = self.application("b", PAYSTACK_ENABLED=True, PAYSTACK_SECRET_KEY="sk_test_synthetic_b")
        for app in (a, b, a):
            headers = self.user(app, email=f"person-{os.urandom(4).hex()}@example.invalid")
            with patch("payments.requests.post", return_value=Mock(json=lambda: {"status": True, "data": {"authorization_url": "https://checkout.example.invalid"}})) as post:
                response = app.test_client().post("/api/payments/initiate", headers=headers, json={"amount": 100})
            self.assertEqual(response.status_code, 200)
            arguments = post.call_args.kwargs
            self.assertEqual(arguments["headers"]["Authorization"], "Bearer " + app.config["PAYSTACK_SECRET_KEY"])
            self.assertTrue(arguments["json"]["callback_url"].startswith(app.config["PUBLIC_BASE_URL"] + "/fund-wallet?"))

    def test_stripe_key_is_request_local_not_a_module_global(self):
        import stripe
        original_global = stripe.api_key
        a = self.application("a", STRIPE_ENABLED=True, STRIPE_SECRET_KEY="sk_test_synthetic_a", STRIPE_WEBHOOK_SECRET="whsec_synthetic_a")
        b = self.application("b", STRIPE_ENABLED=True, STRIPE_SECRET_KEY="sk_test_synthetic_b", STRIPE_WEBHOOK_SECRET="whsec_synthetic_b")
        for app in (a, b, a):
            headers = self.user(app, currency="USD", email=f"person-{os.urandom(4).hex()}@example.invalid")
            with patch("payments.stripe.checkout.Session.create", return_value=Mock(id="cs_synthetic_" + os.urandom(4).hex(), url="https://checkout.example.invalid")) as create:
                response = app.test_client().post("/api/payments/initiate", headers=headers, json={"amount": 100})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(create.call_args.kwargs["api_key"], app.config["STRIPE_SECRET_KEY"])
            self.assertEqual(create.call_args.kwargs["cancel_url"], app.config["PUBLIC_BASE_URL"] + "/fund-wallet")
            self.assertEqual(stripe.api_key, original_global)

    def test_all_original_route_endpoints_and_templates_remain(self):
        app = self.application()
        baseline = Path(__file__).with_name("original_routes.json")
        routes = json.loads(baseline.read_text())
        actual = {(r.rule, r.endpoint): set(r.methods) for r in app.url_map.iter_rules() if r.endpoint != "static"}
        self.assertGreaterEqual(len(actual), len(routes))
        for route in routes:
            self.assertTrue(set(route["methods"]).issubset(actual[(route["rule"], route["endpoint"])]))
        with app.test_request_context():
            self.assertEqual(url_for("fund-wallet"), "/fund-wallet")
        for path in ("/", "/login", "/register", "/dashboard", "/wallet", "/fund-wallet", "/esim", "/transactions", "/profile", "/admin"):
            self.assertEqual(app.test_client().get(path).status_code, 200, path)

    def test_migrations_remain_discoverable_through_the_factory(self):
        from alembic.script import ScriptDirectory
        app = self.application()
        result = app.test_cli_runner().invoke(args=["db", "--help"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("upgrade", result.output)
        with app.app_context():
            migration_config = app.extensions["migrate"].migrate.get_config()
            scripts = ScriptDirectory.from_config(migration_config)
            self.assertEqual(scripts.get_current_head(), "g03020261204")


if __name__ == "__main__":
    unittest.main()
