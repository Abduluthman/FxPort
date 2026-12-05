from io import BytesIO
from pathlib import Path

import pytest
from werkzeug.security import check_password_hash

from extensions import db
from models import User, Wallet, Notification, Transaction, AdminAuditLog, KycSubmission
from tests.support import known_defect, payment, require_response


def test_registration_creates_encrypted_document_user_and_wallet(app, registration, pdf_bytes):
    response = app.test_client().post("/api/auth/register", data=registration(), content_type="multipart/form-data")
    assert response.status_code == 201
    assert "token" not in response.json and "access_token_cookie=" in str(response.headers.getlist("Set-Cookie"))
    with app.app_context():
        user = User.query.one()
        assert user.role == "user" and not user.kyc_completed
        assert check_password_hash(user.password, "synthetic-long-password")
        assert Wallet.query.one().user_id == user.id
        assert Wallet.query.one().currency == "NGN"
        path = Path(user.kyc_document_file)
        assert path.is_relative_to(Path(app.config["UPLOAD_FOLDER"]))
        assert path.read_bytes() != pdf_bytes
        assert app.extensions["kyc_fernet"].decrypt(path.read_bytes()) == pdf_bytes


def test_duplicate_registration_does_not_create_another_wallet_or_document(app, registration):
    client = app.test_client()
    assert client.post("/api/auth/register", data=registration()).status_code == 201
    before = list(Path(app.config["UPLOAD_FOLDER"]).rglob("*.enc"))
    assert client.post("/api/auth/register", data=registration()).status_code == 400
    assert list(Path(app.config["UPLOAD_FOLDER"]).rglob("*.enc")) == before
    with app.app_context():
        assert User.query.count() == Wallet.query.count() == 1


@pytest.mark.parametrize("missing", ["email", "password", "first_name", "kyc_document"])
def test_missing_registration_fields_leave_no_account(app, registration, missing):
    fields = registration()
    fields.pop(missing)
    assert app.test_client().post("/api/auth/register", data=fields).status_code == 400
    with app.app_context():
        assert User.query.count() == Wallet.query.count() == 0


def test_disallowed_extension_is_rejected(app, registration):
    response = app.test_client().post("/api/auth/register", data=registration(kyc_document=(BytesIO(b"synthetic"), "file.exe")))
    assert response.status_code == 400
    assert not list(Path(app.config["UPLOAD_FOLDER"]).rglob("*.enc"))


def test_login_and_profile_access(app, make_user):
    actor = make_user(app)
    client = app.test_client()
    response = client.post("/api/auth/login", json={"email": actor.email, "password": actor.password})
    assert response.status_code == 200 and response.json["role"] == "user"
    profile = client.get("/api/auth/profile", )
    assert profile.status_code == 200 and profile.json["email"] == actor.email
    assert "password" not in profile.json


@pytest.mark.parametrize("payload,status", [({"email": "unknown@example.invalid", "password": "wrong"}, 401), ({"email": "synthetic-0@example.invalid", "password": "wrong"}, 401), ({"email": "synthetic-0@example.invalid"}, 400)])
def test_invalid_login_is_rejected(app, make_user, payload, status):
    make_user(app)
    assert app.test_client().post("/api/auth/login", json=payload).status_code == status


@pytest.mark.parametrize("path", ["/api/auth/profile", "/api/transactions", "/api/notifications", "/api/admin/users", "/api/admin/audit-logs"])
def test_anonymous_data_access_is_rejected(app, path):
    assert app.test_client().get(path).status_code == 401


@pytest.mark.parametrize("method,path", [("GET", "/api/admin/users"), ("POST", "/api/admin/users"), ("GET", "/api/admin/transactions"), ("GET", "/api/admin/audit-logs"), ("GET", "/api/admin/kyc/1/document"), ("POST", "/api/admin/users/1/kyc"), ("PATCH", "/api/admin/users/1"), ("DELETE", "/api/admin/users/1")])
def test_customer_cannot_call_admin_endpoints(app, make_user, method, path):
    actor = make_user(app)
    assert app.test_client().open(path, method=method, headers=actor.headers, json={}).status_code == 403


def test_profile_cannot_promote_its_role(app, make_user):
    actor = make_user(app)
    response = app.test_client().post("/api/auth/profile/update", headers=actor.headers, json={"role": "admin"})
    assert response.status_code == 200
    with app.app_context():
        assert db.session.get(User, actor.id).role == "user"


def test_transaction_history_and_pdf_are_owner_scoped(app, make_user):
    owner, other = make_user(app), make_user(app)
    payment(app, owner, reference="owner-payment", status="success")
    payment(app, other, reference="other-payment", status="success")
    client = app.test_client()
    history = client.get("/api/transactions", headers=owner.headers)
    assert [item["reference"] for item in history.json] == ["owner-payment"]
    receipt = client.get("/api/transactions/owner-payment/receipt", headers=owner.headers)
    assert receipt.status_code == 200 and receipt.data.startswith(b"%PDF-")
    assert receipt.mimetype == "application/pdf"
    assert client.get("/api/transactions/owner-payment/receipt", headers=other.headers).status_code == 403


def test_notifications_are_owner_scoped(app, make_user):
    owner, other = make_user(app), make_user(app)
    with app.app_context():
        note = Notification(user_id=owner.id, title="Synthetic", message="Fixture", type="kyc")
        db.session.add(note); db.session.commit(); identifier = note.id
    client = app.test_client()
    assert client.get("/api/notifications", headers=other.headers).json == []
    assert client.post(f"/api/notifications/{identifier}/read", headers=other.headers).status_code == 404
    assert client.post(f"/api/notifications/{identifier}/read", headers=owner.headers).status_code == 200
    assert client.get("/api/notifications", headers=owner.headers).json[0]["is_read"] is True


def test_document_retrieval_and_review_are_audited(app, make_user, pdf_bytes):
    customer = make_user(app, verified=False)
    admin = make_user(app, role="admin")
    path = Path(app.config["UPLOAD_FOLDER"]) / "synthetic.enc"
    path.write_bytes(app.extensions["kyc_fernet"].encrypt(pdf_bytes))
    with app.app_context():
        db.session.get(User, customer.id).kyc_document_file = str(path)
        db.session.add(KycSubmission(user_id=customer.id,version=1,state="pending",document_path=str(path),key_id="legacy",submitted_at=1))
        db.session.commit()
    client = app.test_client()
    assert client.get(f"/api/admin/kyc/{customer.id}/document", headers=customer.headers).status_code == 403
    response = client.get(f"/api/admin/kyc/{customer.id}/document", headers=admin.headers)
    assert response.status_code == 200 and response.data == pdf_bytes
    assert client.post(f"/api/admin/users/{customer.id}/kyc", headers=admin.headers, json={"kyc_completed": True,"version":1}).status_code == 200
    with app.app_context():
        assert db.session.get(User, customer.id).kyc_completed is True
        assert {entry.action for entry in AdminAuditLog.query.all()} == {"VIEWED_KYC_DOCUMENT", "KYC_APPROVED"}
        assert Notification.query.filter_by(user_id=customer.id).count() == 1


def test_wallet_api_returns_the_authenticated_wallet(app, make_user):
    actor = make_user(app, balance=120)
    response = app.test_client().get("/api/wallet", headers=actor.headers)
    assert response.status_code == 200
    assert response.json["currency"] == "NGN" and "balance" in response.json


def test_admin_can_create_a_user_with_a_wallet(app, make_user):
    admin = make_user(app, role="admin")
    try:
        response = app.test_client().post("/api/admin/users", headers=admin.headers, json={"email": "new@example.invalid", "password": "synthetic-long-password", "first_name": "New", "last_name": "Fixture", "country": "NG", "currency": "NGN"})
    except TypeError as error:
        if any(str(error) == f"'{field}' is an invalid keyword argument for User" for field in ("password_hash", "must_set_password")):
            raise AssertionError("Admin creation still uses an undefined User field") from error
        raise
    require_response(response, (201,))
    assert response.status_code == 201
    with app.app_context():
        created = User.query.filter_by(email="new@example.invalid").one()
        assert Wallet.query.filter_by(user_id=created.id).count() == 1


def test_admin_listing_supplies_fields_required_by_editing(app, make_user):
    admin = make_user(app, role="admin")
    response = app.test_client().get("/api/admin/users", headers=admin.headers)
    assert response.status_code == 200
    assert {"first_name", "middle_name", "last_name"}.issubset(response.json[0])


def test_kyc_rejects_string_booleans(app, make_user):
    admin, customer = make_user(app, role="admin"), make_user(app, verified=False)
    response = app.test_client().post(f"/api/admin/users/{customer.id}/kyc", headers=admin.headers, json={"kyc_completed": "false"})
    assert response.status_code in (400, 422)
    with app.app_context():
        assert db.session.get(User, customer.id).kyc_completed is False


def test_registration_rejects_a_one_character_password(app, registration):
    response = app.test_client().post("/api/auth/register", data=registration(password="x"))
    require_response(response, (201, 400, 422))
    assert response.status_code in (400, 422)
    with app.app_context():
        assert User.query.count() == 0


def test_profile_changes_do_not_relabel_financial_denomination(app, make_user):
    actor = make_user(app, balance=100)
    app.test_client().post("/api/auth/profile/update", headers=actor.headers, json={"currency": "USD"})
    with app.app_context():
        assert db.session.get(User, actor.id).currency == Wallet.query.filter_by(user_id=actor.id).one().currency == "NGN"


def test_upload_extension_cannot_disguise_invalid_document_content(app, registration):
    response = app.test_client().post("/api/auth/register", data=registration(kyc_document=(BytesIO(b"not a PDF document"), "fake.pdf")))
    require_response(response, (201, 400, 415, 422))
    assert response.status_code in (400, 415, 422)
