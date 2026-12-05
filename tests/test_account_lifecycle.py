from io import BytesIO
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib.parse import urlsplit,parse_qs
import json
from unittest.mock import Mock
import pytest
from cryptography.fernet import Fernet
from PIL import Image,PngImagePlugin
from pypdf import PdfWriter
from flask_migrate import upgrade
from sqlalchemy import text,inspect
from sqlalchemy.exc import SQLAlchemyError,IntegrityError
from extensions import db
from models import User,Wallet,KycSubmission,AccountToken,AdminAuditLog,Notification,MailOutbox,Transaction,EsimPurchase
from money import atomic,reserve
from reconciliation import report
import account_security as security
from tests.support import payment


def csrf(client):
    cookie=client.get_cookie('csrf_access_token')
    return {'X-CSRF-TOKEN':cookie.value} if cookie else {}


def challenge(app,purpose):
    with app.app_context():
        security.dispatch_mail()
        message=next(item for item in reversed(list(app.extensions['mail_adapter'].messages.values())) if item.get('purpose')==purpose)
        return parse_qs(urlsplit(message['url']).fragment)['token'][0]


def pending(app,actor,pdf_bytes):
    response=app.test_client().post('/api/kyc/submissions',headers=actor.headers,data={'kyc_document':(BytesIO(pdf_bytes),'fixture.pdf')})
    assert response.status_code==201,response.json
    return response.json['version']


@pytest.mark.parametrize('field,value',[
 ('password','weak'),('email','invalid'),('first_name','<img src=x onerror=alert(1)>'),('last_name',''),('country','ZZ'),('currency','USD'),('dob','2020-01-01'),('dob','not-a-date'),('phone','123'),('kyc_document_type','anything'),
])
def test_invalid_registration_is_atomic(app,registration,field,value):
    response=app.test_client().post('/api/auth/register',data=registration(**{field:value}))
    assert response.status_code==400
    with app.app_context():assert User.query.count()==Wallet.query.count()==KycSubmission.query.count()==MailOutbox.query.count()==0
    assert list(Path(app.config['UPLOAD_FOLDER']).rglob('*.enc'))==[]


def test_normalized_registration_uniqueness_and_no_duplicate_document(app,registration):
    first=app.test_client().post('/api/auth/register',data=registration(email=' Mixed@Example.invalid '))
    assert first.status_code==201 and 'token' not in first.json
    second=app.test_client().post('/api/auth/register',data=registration(email='mixed@example.invalid'))
    assert second.status_code in (400,409)
    with app.app_context():
        assert User.query.one().email_normalized=='mixed@example.invalid'
        assert Wallet.query.count()==KycSubmission.query.count()==MailOutbox.query.count()==1
    assert len(list(Path(app.config['UPLOAD_FOLDER']).rglob('*.enc')))==1


def test_registration_failure_after_file_write_cleans_database_and_file(app,registration,monkeypatch):
    monkeypatch.setattr('account_security.throttle',lambda *args,**kwargs:True)
    monkeypatch.setattr('money.commit_transaction',Mock(side_effect=SQLAlchemyError('synthetic failure')))
    assert app.test_client().post('/api/auth/register',data=registration()).status_code==503
    with app.app_context():assert User.query.count()==Wallet.query.count()==KycSubmission.query.count()==MailOutbox.query.count()==0
    assert not list(Path(app.config['UPLOAD_FOLDER']).rglob('*.enc'))


def test_cookie_session_csrf_and_logout_revokes_all_tokens(app,make_user):
    actor=make_user(app)
    client=app.test_client()
    login=client.post('/api/auth/login',json={'email':actor.email,'password':actor.password})
    assert login.status_code==200 and 'token' not in login.json
    assert any('HttpOnly' in cookie and 'SameSite=Lax' in cookie for cookie in login.headers.getlist('Set-Cookie'))
    assert client.post('/api/auth/profile/update',json={'display_currency':'USD'}).status_code==401
    assert client.post('/api/auth/profile/update',headers=csrf(client),json={'display_currency':'USD'}).status_code==200
    assert client.post('/api/auth/logout',headers=csrf(client),json={}).status_code==200
    assert client.get('/api/auth/profile').status_code==401
    assert app.test_client().get('/api/auth/profile',headers=actor.headers).status_code==401


def test_cross_origin_login_is_rejected(app,make_user):
    actor=make_user(app)
    assert app.test_client().post('/api/auth/login',headers={'Origin':'https://evil.example.invalid'},json={'email':actor.email,'password':actor.password}).status_code==403


def test_cookie_get_verification_also_requires_csrf(payment_app,make_user,paystack_double):
    actor=make_user(payment_app);payment(payment_app,actor)
    client=payment_app.test_client();client.post('/api/auth/login',json={'email':actor.email,'password':actor.password})
    assert client.get('/api/payments/paystack/verify?reference=synthetic-payment').status_code==401
    assert client.get('/api/payments/paystack/verify?reference=synthetic-payment',headers=csrf(client)).status_code==200


def test_email_verification_is_one_use_and_financially_required(payment_app,make_user,paystack_double):
    actor=make_user(payment_app)
    with payment_app.app_context():db.session.get(User,actor.id).email_verified=False;db.session.commit()
    client=payment_app.test_client()
    assert client.post('/api/payments/initiate',headers=actor.headers,json={'amount':100}).status_code==403
    assert client.post('/api/auth/request-link',json={'email':actor.email,'purpose':'verify_email'}).status_code==202
    token=challenge(payment_app,'verify_email')
    with payment_app.app_context():
        assert AccountToken.query.one().digest!=token
        assert token.encode() not in MailOutbox.query.one().encrypted_payload
    assert client.post('/api/auth/consume-link',json={'purpose':'verify_email','token':token}).status_code==200
    assert client.post('/api/auth/consume-link',json={'purpose':'verify_email','token':token}).status_code==400
    assert client.post('/api/payments/initiate',headers=actor.headers,json={'amount':100}).status_code==401
    client.post('/api/auth/login',json={'email':actor.email,'password':actor.password})
    assert client.post('/api/payments/initiate',headers=csrf(client),json={'amount':100}).status_code==200


@pytest.mark.parametrize('mode',['expired','consumed','wrong-purpose','invalid'])
def test_invalid_recovery_links_cannot_change_password(app,make_user,mode):
    actor=make_user(app)
    client=app.test_client();client.post('/api/auth/request-link',json={'email':actor.email,'purpose':'reset_password'})
    token=challenge(app,'reset_password')
    with app.app_context():
        before=db.session.get(User,actor.id).password
        if mode=='expired':AccountToken.query.one().expires_at=0
        if mode=='consumed':AccountToken.query.one().consumed_at=1
        db.session.commit()
    response=client.post('/api/auth/consume-link',json={'purpose':'verify_email' if mode=='wrong-purpose' else 'reset_password','token':'invalid' if mode=='invalid' else token,'password':'a newly secure long password'})
    assert response.status_code==400
    with app.app_context():assert db.session.get(User,actor.id).password==before


def test_concurrent_password_reset_consumes_once_and_revokes_prior_sessions(app,make_user):
    actor=make_user(app)
    app.test_client().post('/api/auth/request-link',json={'email':actor.email,'purpose':'reset_password'})
    token=challenge(app,'reset_password');gate=Barrier(2)
    def reset():
        gate.wait(timeout=10)
        return app.test_client().post('/api/auth/consume-link',json={'purpose':'reset_password','token':token,'password':'a newly secure long password'}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:assert sorted(pool.map(lambda _:reset(),range(2)))==[200,400]
    assert app.test_client().get('/api/auth/profile',headers=actor.headers).status_code==401
    assert app.test_client().post('/api/auth/login',json={'email':actor.email,'password':'a newly secure long password'}).status_code==200


def test_password_change_requires_current_password_and_clears_sessions(app,make_user):
    actor=make_user(app)
    client=app.test_client()
    assert client.post('/api/auth/password',headers=actor.headers,json={'password':'new and quite secure password','current_password':'wrong'}).status_code==403
    assert client.post('/api/auth/password',headers=actor.headers,json={'password':'new and quite secure password','current_password':actor.password}).status_code==200
    assert client.get('/api/auth/profile',headers=actor.headers).status_code==401


def test_email_change_waits_for_new_address_proof_and_revokes_sessions(app,make_user):
    actor=make_user(app);client=app.test_client()
    assert client.post('/api/auth/email',headers=actor.headers,json={'email':'new@example.invalid','current_password':'wrong'}).status_code==403
    assert client.post('/api/auth/email',headers=actor.headers,json={'email':' New@Example.invalid ','current_password':actor.password}).status_code==202
    with app.app_context():assert db.session.get(User,actor.id).email==actor.email
    token=challenge(app,'change_email')
    assert client.post('/api/auth/consume-link',json={'purpose':'change_email','token':token}).status_code==200
    assert client.get('/api/auth/profile',headers=actor.headers).status_code==401
    with app.app_context():assert db.session.get(User,actor.id).email_normalized=='new@example.invalid'


def test_auth_throttling_persists_and_unknown_recovery_response_is_generic(app,make_user):
    actor=make_user(app)
    client=app.test_client()
    known=client.post('/api/auth/request-link',json={'email':actor.email,'purpose':'reset_password'})
    unknown=client.post('/api/auth/request-link',json={'email':'missing@example.invalid','purpose':'reset_password'})
    assert known.status_code==unknown.status_code==202 and known.json==unknown.json
    responses=[client.post('/api/auth/login',json={'email':actor.email,'password':'wrong'}).status_code for _ in range(11)]
    assert responses[:10]==[401]*10 and responses[-1]==429


def test_display_preferences_do_not_relabel_money_and_identity_edits_invalidate_kyc(app,make_user):
    actor=make_user(app,balance=100)
    client=app.test_client()
    assert client.post('/api/auth/profile/update',headers=actor.headers,json={'currency':'USD'}).status_code==409
    assert client.post('/api/auth/profile/update',headers=actor.headers,json={'display_currency':'USD'}).status_code==200
    with app.app_context():assert db.session.get(User,actor.id).kyc_completed
    assert client.post('/api/auth/profile/update',headers=actor.headers,json={'first_name':'Changed'}).status_code==200
    with app.app_context():
        user=db.session.get(User,actor.id);wallet=Wallet.query.filter_by(user_id=actor.id).one()
        assert user.currency==wallet.currency=='NGN' and wallet.balance_minor==10000
        assert user.display_currency=='USD' and not user.kyc_completed
        assert KycSubmission.query.filter_by(user_id=actor.id).order_by(KycSubmission.version.desc()).first().state=='needs_resubmission'


def test_kyc_rejection_resubmission_and_stale_review_are_versioned(payment_app,make_user,pdf_bytes,paystack_double):
    user=make_user(payment_app,verified=False);admin=make_user(payment_app,role='admin')
    client=payment_app.test_client();v1=pending(payment_app,user,pdf_bytes)
    path=f'/api/admin/users/{user.id}/kyc'
    assert client.post(path,headers=admin.headers,json={'version':v1,'state':'rejected'}).status_code==400
    assert client.post(path,headers=admin.headers,json={'version':v1,'state':'rejected','reason':'Please submit a clearer document'}).status_code==200
    v2=pending(payment_app,user,pdf_bytes)
    assert v2==v1+1
    assert client.post(path,headers=admin.headers,json={'version':v1,'state':'approved'}).status_code==409
    assert client.post(path,headers=admin.headers,json={'version':v2,'state':'approved'}).status_code==200
    assert client.post(path,headers=admin.headers,json={'version':v2,'state':'approved'}).status_code==200
    assert client.post('/api/payments/initiate',headers=user.headers,json={'amount':100}).status_code==200
    with payment_app.app_context():
        entries=KycSubmission.query.filter_by(user_id=user.id).order_by(KycSubmission.version).all()
        assert [item.state for item in entries]==['rejected','approved']
        assert entries[0].reason=='Please submit a clearer document' and entries[1].reviewer_id==admin.id
        assert AdminAuditLog.query.filter_by(action='KYC_APPROVED',target_user_id=user.id).count()==1


def test_customer_cannot_self_review_or_fetch_someone_elses_document(app,make_user,pdf_bytes):
    user=make_user(app,verified=False);admin=make_user(app,role='admin',verified=False)
    v=pending(app,admin,pdf_bytes)
    assert app.test_client().post(f'/api/admin/users/{admin.id}/kyc',headers=admin.headers,json={'version':v,'state':'approved'}).status_code==403
    assert app.test_client().get(f'/api/admin/kyc/{admin.id}/document',headers=user.headers).status_code==403


@pytest.mark.parametrize('filename,raw',[('../bad.pdf',b'%PDF-bad'),('C:\\bad.pdf',b'%PDF-bad'),('file.pdf:stream',b'%PDF-bad'),('fake.pdf',b'not a pdf'),('fake.png',b'not an image')])
def test_unsafe_or_invalid_documents_are_rejected(app,registration,filename,raw):
    assert app.test_client().post('/api/auth/register',data=registration(kyc_document=(BytesIO(raw),filename))).status_code==400
    assert not list(Path(app.config['UPLOAD_FOLDER']).rglob('*.enc'))


def test_pdf_active_content_is_rejected(app,registration):
    from pypdf.generic import NameObject,DictionaryObject,TextStringObject
    writer=PdfWriter();writer.add_blank_page(width=100,height=100)
    writer.root_object[NameObject('/OpenAction')]=DictionaryObject({NameObject('/S'):NameObject('/JavaScript'),NameObject('/JS'):TextStringObject('app.alert("test")')})
    buffer=BytesIO();writer.write(buffer)
    assert app.test_client().post('/api/auth/register',data=registration(kyc_document=(BytesIO(buffer.getvalue()),'active.pdf'))).status_code==400


def test_image_metadata_is_removed_and_opaque_paths_do_not_include_email(app,registration):
    image=Image.new('RGB',(4,4));metadata=PngImagePlugin.PngInfo();metadata.add_text('private','private-metadata-marker');buffer=BytesIO();image.save(buffer,format='PNG',pnginfo=metadata)
    assert app.test_client().post('/api/auth/register',data=registration(kyc_document=(BytesIO(buffer.getvalue()),'identity.png'))).status_code==201
    with app.app_context():
        user=User.query.one();path=Path(user.kyc_document_file)
        assert path.name.startswith('d-') and user.email not in str(path)
        assert b'private-metadata-marker' not in app.extensions['kyc_fernet'].decrypt(path.read_bytes())


def test_oversized_request_is_rejected_before_registration(app,registration):
    response=app.test_client().post('/api/auth/register',data=registration(kyc_document=(BytesIO(b'x'*(6*1024*1024)),'too-big.pdf')))
    try:
        assert response.status_code==413
        with app.app_context():assert User.query.count()==0
    finally:
        # The test client owns the large multipart body's temporary input file;
        # the rejected request never consumes it as an uploaded document.
        response.request.input_stream.close()
        response.close()


def test_legacy_document_key_mapping_and_corrupt_missing_handling(app_factory,make_user,pdf_bytes):
    old=Fernet.generate_key();app=app_factory(KYC_DECRYPTION_KEYS={'legacy':old.decode()},KYC_KEY_ID='version2')
    user=make_user(app,verified=False);admin=make_user(app,role='admin')
    path=Path(app.config['UPLOAD_FOLDER'])/'legacy.enc';encrypted=Fernet(old).encrypt(pdf_bytes);path.write_bytes(encrypted)
    with app.app_context():db.session.get(User,user.id).kyc_document_file=str(path);db.session.commit()
    client=app.test_client();url=f'/api/admin/kyc/{user.id}/document'
    response=client.get(url,headers=admin.headers)
    assert response.status_code==200 and response.data==pdf_bytes and 'attachment;' in response.headers['Content-Disposition']
    assert response.headers['X-Content-Type-Options']=='nosniff' and path.read_bytes()==encrypted
    path.write_bytes(b'corrupt');assert client.get(url,headers=admin.headers).status_code==409
    path.unlink();assert client.get(url,headers=admin.headers).status_code==404


@pytest.mark.parametrize('obligation',['balance','reservation','payment','order'])
def test_closure_refuses_outstanding_obligations(app,make_user,obligation):
    user=make_user(app,balance=10 if obligation in ('balance','reservation') else 0);admin=make_user(app,role='admin')
    if obligation=='payment':payment(app,user)
    with app.app_context():
        if obligation=='reservation':
            with atomic() as session:reserve(session,Wallet.query.filter_by(user_id=user.id).one().id,1000,'NGN','held')
        if obligation=='order':db.session.add(EsimPurchase(user_id=user.id,status='active'));db.session.commit()
    assert app.test_client().post(f'/api/admin/users/{user.id}/lifecycle',headers=admin.headers,json={'action':'close','reason':'Customer requested closure'}).status_code==409
    with app.app_context():assert db.session.get(User,user.id).account_state=='active'


def test_closure_retains_history_revokes_access_and_is_idempotent(app,make_user):
    user=make_user(app);admin=make_user(app,role='admin')
    payment(app,user,status='failed')
    client=app.test_client();url=f'/api/admin/users/{user.id}'
    for _ in range(2):assert client.delete(url,headers=admin.headers,json={'reason':'Customer requested closure'}).status_code==200
    assert client.get('/api/auth/profile',headers=user.headers).status_code==401
    assert client.post('/api/auth/login',json={'email':user.email,'password':user.password}).status_code==401
    with app.app_context():
        assert User.query.count()==Wallet.query.count()==2
        assert Transaction.query.count()==1
        assert AdminAuditLog.query.filter_by(action='ACCOUNT_CLOSED',target_user_id=user.id).count()==1
        assert db.session.get(User,user.id).document_retention=='retain_for_review'
        with pytest.raises(IntegrityError):db.session.execute(text('DELETE FROM user WHERE id=:id'),{'id':user.id});db.session.commit()
        db.session.rollback()


def test_suspend_reactivate_keeps_old_sessions_revoked(app,make_user):
    user=make_user(app,balance=10);admin=make_user(app,role='admin');client=app.test_client();url=f'/api/admin/users/{user.id}/lifecycle'
    for action in ('suspend','reactivate'):assert client.post(url,headers=admin.headers,json={'action':action,'reason':'Support review'}).status_code==200
    assert client.get('/api/auth/profile',headers=user.headers).status_code==401
    assert client.post('/api/auth/login',json={'email':user.email,'password':user.password}).status_code==200


def test_closure_audit_failure_rolls_back_state_and_notifications(app,make_user,monkeypatch):
    user=make_user(app);admin=make_user(app,role='admin')
    monkeypatch.setattr('money.commit_transaction',Mock(side_effect=SQLAlchemyError('synthetic commit failure')))
    assert app.test_client().post(f'/api/admin/users/{user.id}/lifecycle',headers=admin.headers,json={'action':'close','reason':'Test'}).status_code==503
    with app.app_context():
        assert db.session.get(User,user.id).account_state=='active'
        assert AdminAuditLog.query.count()==Notification.query.count()==MailOutbox.query.count()==0


def test_mail_retry_does_not_repeat_closure_or_duplicate_delivery(app,make_user):
    user=make_user(app);admin=make_user(app,role='admin')
    assert app.test_client().post(f'/api/admin/users/{user.id}/lifecycle',headers=admin.headers,json={'action':'close','reason':'Customer request'}).status_code==200
    adapter=app.extensions['mail_adapter'];send=adapter.send;attempts=[]
    def uncertain(message_id,payload):
        send(message_id,payload)
        if not attempts:attempts.append(1);raise RuntimeError('Sent but acknowledgment lost')
    adapter.send=uncertain
    with app.app_context():
        assert security.dispatch_mail()['pending']==1
        assert security.dispatch_mail()['pending']==0
        assert len(adapter.messages)==1 and AdminAuditLog.query.count()==1


def test_late_paid_event_for_closed_account_is_retained_and_reported(payment_app,make_user,signed_webhook):
    user=make_user(payment_app);admin=make_user(payment_app,role='admin');payment(payment_app,user,status='failed')
    assert payment_app.test_client().post(f'/api/admin/users/{user.id}/lifecycle',headers=admin.headers,json={'action':'close','reason':'Customer request'}).status_code==200
    assert signed_webhook(payment_app).status_code==200
    with payment_app.app_context():assert any(item['kind']=='inactive_account_with_funds' for item in report()['issues'])


def test_accounts_migration_preserves_original_contact_document_and_money(app_factory,make_user):
    app=app_factory(revision='d01420261125');user=make_user(app,email='Mixed@Example.invalid',balance=125.50)
    with app.app_context():
        db.session.execute(text("UPDATE user SET kyc_completed=1,kyc_document_file='uploads/kyc/legacy/file.enc' WHERE id=:id"),{'id':user.id});db.session.commit();db.session.remove()
        upgrade(directory=app.extensions['migrate'].directory,revision='head')
        saved=db.session.get(User,user.id)
        assert saved.email=='Mixed@Example.invalid' and saved.email_normalized=='mixed@example.invalid'
        assert saved.legacy_kyc_completed and not saved.kyc_completed and not saved.email_verified
        assert KycSubmission.query.one().document_path=='uploads/kyc/legacy/file.enc'
        assert Wallet.query.one().balance_minor==12550 and report()['status']=='balanced'


def test_normalized_email_collision_aborts_upgrade_without_loss(app_factory,make_user):
    app=app_factory(revision='d01420261125');make_user(app,email='Case@example.invalid');make_user(app,email='case@example.invalid')
    with app.app_context():
        before=db.session.execute(text('SELECT id,email FROM user ORDER BY id')).all();db.session.remove()
        with pytest.raises(SystemExit):upgrade(directory=app.extensions['migrate'].directory,revision='head')
        assert db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one()=='d01420261125'
        assert 'email_normalized' not in {c['name'] for c in inspect(db.engine).get_columns('user')}
        assert db.session.execute(text('SELECT id,email FROM user ORDER BY id')).all()==before


def test_abandoned_upload_cleanup_preserves_referenced_and_legacy_files(app,registration):
    import os,time
    assert app.test_client().post('/api/auth/register',data=registration()).status_code==201
    root=Path(app.config['UPLOAD_FOLDER']);orphan=root/('d-'+'a'*24+'.tmp');orphan.write_bytes(b'synthetic encrypted staging')
    legacy=root/'legacy.enc';legacy.write_bytes(b'synthetic legacy ciphertext')
    with app.app_context():referenced=Path(User.query.one().kyc_document_file);before=referenced.read_bytes()
    for path in [orphan,legacy,referenced]:os.utime(path,(time.time()-90000,)*2)
    dry=app.test_cli_runner().invoke(args=['cleanup-staged-documents'])
    assert dry.exit_code==0 and json.loads(dry.output)['eligible_unreferenced_files']==1 and orphan.exists()
    applied=app.test_cli_runner().invoke(args=['cleanup-staged-documents','--apply'])
    assert applied.exit_code==0 and not orphan.exists() and legacy.exists() and referenced.read_bytes()==before


def test_image_pixel_limit_and_pdf_page_limit_are_enforced(app,registration,monkeypatch):
    import document_storage
    monkeypatch.setattr(document_storage,'MAX_PIXELS',10)
    image=Image.new('RGB',(4,4));buffer=BytesIO();image.save(buffer,format='PNG')
    assert app.test_client().post('/api/auth/register',data=registration(kyc_document=(BytesIO(buffer.getvalue()),'large.png'))).status_code==400
    writer=PdfWriter()
    for _ in range(21):writer.add_blank_page(width=100,height=100)
    buffer=BytesIO();writer.write(buffer)
    assert app.test_client().post('/api/auth/register',data=registration(kyc_document=(BytesIO(buffer.getvalue()),'too-many-pages.pdf'))).status_code==400


def test_production_uses_secure_cookies_and_old_expired_tokens_are_rejected(app_factory,make_user):
    from datetime import timedelta
    from flask_jwt_extended import create_access_token
    app=app_factory(ENVIRONMENT='production',TESTING=False,PUBLIC_BASE_URL='https://staging.example.invalid')
    actor=make_user(app)
    login=app.test_client().post('/api/auth/login',base_url='https://staging.example.invalid',json={'email':actor.email,'password':actor.password})
    assert login.status_code==200 and any('Secure' in item and 'HttpOnly' in item for item in login.headers.getlist('Set-Cookie'))
    with app.app_context():token=create_access_token(identity=str(actor.id),additional_claims={'sv':1},expires_delta=timedelta(seconds=-1))
    assert app.test_client().get('/api/auth/profile',base_url='https://staging.example.invalid',headers={'Authorization':'Bearer '+token}).status_code==401
    assert app.extensions['mail_adapter'] is None


@pytest.mark.parametrize('suffix',['tmp','enc'])
def test_storage_identifier_collision_never_deletes_or_overwrites_existing_file(app,registration,monkeypatch,suffix):
    from types import SimpleNamespace
    monkeypatch.setattr('document_storage.uuid.uuid4',lambda:SimpleNamespace(hex='a'*32))
    retained=Path(app.config['UPLOAD_FOLDER'])/('d-'+'a'*24+'.'+suffix)
    retained.write_bytes(b'synthetic retained ciphertext')
    assert app.test_client().post('/api/auth/register',data=registration()).status_code==503
    assert retained.read_bytes()==b'synthetic retained ciphertext'
    with app.app_context():assert User.query.count()==0
