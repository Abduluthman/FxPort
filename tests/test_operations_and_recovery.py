from pathlib import Path
from io import StringIO
import hashlib
import json
import logging
import time
from unittest.mock import Mock
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text
from app import create_app
from extensions import db
from models import User, KycSubmission, MailOutbox, Wallet
import account_security
import document_storage
import operations
import recovery
from mail_provider import ResendMailAdapter
from tools.acceptance_report import evaluate


def test_readiness_requires_current_migrated_schema(app, migrated_app):
    assert app.test_client().get('/health/live').status_code == 200
    assert app.test_client().get('/health/ready').status_code == 503
    response = migrated_app.test_client().get('/health/ready')
    assert response.status_code == 200 and response.json == {'status':'ready'}
    assert response.headers['Cache-Control'] == 'no-store'
    with migrated_app.app_context():
        db.session.execute(text("UPDATE alembic_version SET version_num='old'")); db.session.commit()
    assert migrated_app.test_client().get('/health/ready').status_code == 503


def test_missing_retained_key_blocks_readiness(migrated_app, make_user):
    user = make_user(migrated_app)
    with migrated_app.app_context():
        db.session.add(MailOutbox(user_id=user.id, purpose='verify_email', encrypted_payload=b'opaque', key_id='missing', created_at=1))
        db.session.commit()
    assert migrated_app.test_client().get('/health/ready').status_code == 503


def test_logs_exclude_query_headers_bodies_and_exception_text(app):
    capture = StringIO()
    handler = logging.StreamHandler(capture); handler.setFormatter(operations.SafeFormatter())
    app.logger.handlers = [handler]
    response = app.test_client().get('/health/live?token=PRIVATE_SENTINEL', headers={'Authorization':'Bearer PRIVATE_SENTINEL', 'X-Request-ID':'PRIVATE_SENTINEL'})
    app.logger.error('PRIVATE_SENTINEL', exc_info=ValueError('PRIVATE_SENTINEL'))
    output = capture.getvalue()
    assert 'PRIVATE_SENTINEL' not in output
    rows = [json.loads(line) for line in output.splitlines()]
    assert rows[0]['endpoint'] == 'health_live' and rows[1]['event'] == 'runtime_error'
    assert len(response.headers['X-Request-ID']) == 32
    with app.app_context():
        operations.record_job('orders',{'reference':'a'*32,'status':'unknown','activation':'PRIVATE_SENTINEL'})
        operations.record_job('orders',{'reference':'PRIVATE_SENTINEL','status':'PRIVATE_SENTINEL'})
    events=[json.loads(line) for line in capture.getvalue().splitlines()]
    assert events[-2]['reference']=='a'*32 and events[-2]['job_state']=='unknown'
    assert 'reference' not in events[-1] and 'job_state' not in events[-1]
    assert 'PRIVATE_SENTINEL' not in capture.getvalue()


def test_operations_summary_is_read_only_and_alerts_on_old_mail(migrated_app, make_user):
    user = make_user(migrated_app, balance=25)
    with migrated_app.app_context():
        db.session.add(MailOutbox(user_id=user.id, purpose='verify_email', encrypted_payload=b'opaque', key_id='primary', created_at=1))
        db.session.commit()
        before = Wallet.query.one().balance_minor
        result = operations.status()
        assert result['attention_required'] and result['counts']['mail_overdue'] == 1
        assert Wallet.query.one().balance_minor == before
    assert migrated_app.test_cli_runner().invoke(args=['ops-check']).exit_code == 2


def seed_documents(app, user, pdf_bytes):
    with app.app_context():
        raw, _, _ = document_storage.validate(pdf_bytes)
        path = document_storage.save(raw)
        row = KycSubmission.query.filter_by(user_id=user.id).one()
        # New synthetic evidence is inserted, never altered after its commit.
        row.state = 'needs_resubmission'
        db.session.add(KycSubmission(user_id=user.id, version=2, state='approved', document_path=path,
            key_id='primary', document_digest=hashlib.sha256(raw).hexdigest(), submitted_at=int(time.time())))
        db.session.get(User, user.id).kyc_document_file = path
        account_security.queue_mail(db.session, db.session.get(User,user.id), 'verify_email', {'recipient':user.email,'purpose':'verify_email','url':'https://restore.example.invalid/account#token=synthetic-token'})
        db.session.commit()
        return path


def test_encrypted_snapshot_restore_preserves_data_documents_and_journal(migrated_app, make_user, pdf_bytes, tmp_path):
    user = make_user(migrated_app, balance=123.45)
    original = seed_documents(migrated_app,user,pdf_bytes)
    backup = tmp_path/'private.fxpbak'; target = tmp_path/'recovered'
    migrated_app.config['BACKUP_ENCRYPTION_KEY'] = Fernet.generate_key().decode()
    with migrated_app.app_context():
        assert recovery.snapshot(backup)['documents'] == 1
        token = backup.read_bytes()
        assert b'SQLite format' not in token and user.email.encode() not in token
        result = recovery.restore(backup,target)
        assert result == {'restored':True,'providers_enabled':False,'integrity':'ok','financial_exceptions':0}
        assert not (target/'RESTORE_INCOMPLETE').exists()
        assert (target/'uploads'/Path(original).name).read_bytes() == Path(original).read_bytes()
        assert not any('KEY' in key for key in json.loads((target/'storage-map.json').read_text()))
        with pytest.raises(ValueError): recovery.restore(backup,target)
        with pytest.raises(ValueError): recovery.snapshot(backup)
        assert backup.read_bytes() == token


def test_wrong_backup_key_and_tamper_never_create_restore_directory(migrated_app,tmp_path):
    migrated_app.config['BACKUP_ENCRYPTION_KEY'] = Fernet.generate_key().decode()
    bundle = tmp_path/'state.fxpbak'
    with migrated_app.app_context():
        recovery.snapshot(bundle)
        migrated_app.config['BACKUP_ENCRYPTION_KEY'] = Fernet.generate_key().decode()
        with pytest.raises(ValueError): recovery.restore(bundle,tmp_path/'wrong')
        assert not (tmp_path/'wrong').exists()


def test_restore_without_document_key_is_quarantined(migrated_app,make_user,pdf_bytes,tmp_path):
    user = make_user(migrated_app)
    seed_documents(migrated_app,user,pdf_bytes)
    migrated_app.config['BACKUP_ENCRYPTION_KEY'] = Fernet.generate_key().decode()
    with migrated_app.app_context():
        recovery.snapshot(tmp_path/'state.fxpbak')
        migrated_app.config['KYC_ENCRYPTION_KEY'] = Fernet.generate_key().decode()
        with pytest.raises(ValueError,match='Restore validation failed'):
            recovery.restore(tmp_path/'state.fxpbak',tmp_path/'quarantine')
        assert (tmp_path/'quarantine/RESTORE_INCOMPLETE').exists()


def test_snapshot_requires_separate_key_and_all_referenced_documents(migrated_app,make_user,pdf_bytes,tmp_path):
    user = make_user(migrated_app)
    path = seed_documents(migrated_app,user,pdf_bytes)
    with migrated_app.app_context():
        migrated_app.config['BACKUP_ENCRYPTION_KEY'] = migrated_app.config['KYC_ENCRYPTION_KEY']
        with pytest.raises(ValueError): recovery.snapshot(tmp_path/'same.fxpbak')
        migrated_app.config['BACKUP_ENCRYPTION_KEY'] = Fernet.generate_key().decode()
        Path(path).unlink()
        with pytest.raises(ValueError): recovery.snapshot(tmp_path/'missing.fxpbak')
        assert not (tmp_path/'missing.fxpbak').exists()


def test_authenticated_bundle_cannot_escape_new_restore_root(migrated_app,tmp_path):
    key = Fernet.generate_key(); migrated_app.config['BACKUP_ENCRYPTION_KEY'] = key.decode()
    value = {'format':1,'schema':operations.SCHEMA,'database':'','files':{'../escape.enc':''},'document_source_roots':[]}
    bundle=tmp_path/'crafted.fxpbak';bundle.write_bytes(Fernet(key).encrypt(json.dumps(value).encode()))
    with migrated_app.app_context(), pytest.raises(ValueError): recovery.restore(bundle,tmp_path/'bad')
    assert not (tmp_path/'bad').exists() and not (tmp_path/'escape.enc').exists()


def test_document_relocation_requires_explicit_mapping(app,tmp_path):
    old = tmp_path/'old'/'d-evidence.enc'
    with app.app_context():
        with pytest.raises(ValueError): document_storage.path_for(str(old))
        app.config['DOCUMENT_SOURCE_ROOTS'] = [str(old.parent)]
        assert document_storage.path_for(str(old)) == Path(app.config['UPLOAD_FOLDER'])/old.name
        with pytest.raises(ValueError): document_storage.path_for(str(tmp_path/'unrelated.enc'))


def mail_adapter():
    transport=Mock();transport.post.return_value=Mock(status_code=200,json=Mock(return_value={'id':'synthetic-email-id'}))
    return ResendMailAdapter(transport,'synthetic-mail-key','test@example.invalid','https://fxport.example.invalid',{'recipient@example.invalid'}),transport


def test_mail_uses_stable_idempotency_and_bounded_contract():
    adapter,transport=mail_adapter()
    payload={'recipient':'recipient@example.invalid','purpose':'verify_email','url':'https://fxport.example.invalid/account#token=synthetic','_queued_at':int(time.time())}
    adapter.send('durable-mail-id',payload);adapter.send('durable-mail-id',payload)
    for call in transport.post.call_args_list:
        assert call.kwargs['headers']['Idempotency-Key']=='durable-mail-id'
        assert call.kwargs['timeout']==10 and call.kwargs['allow_redirects'] is False
        assert '_queued_at' not in call.kwargs['json']


@pytest.mark.parametrize('change',[{'_queued_at':1},{'recipient':'unapproved@example.invalid'},{'url':'https://attacker.invalid/account#token=synthetic'}])
def test_mail_window_recipient_and_link_validation_prevents_network(change):
    adapter,transport=mail_adapter()
    payload={'recipient':'recipient@example.invalid','purpose':'verify_email','url':'https://fxport.example.invalid/account#token=synthetic','_queued_at':int(time.time())}
    payload.update(change)
    with pytest.raises(ValueError): adapter.send('durable-mail-id',payload)
    transport.post.assert_not_called()


def test_unconfirmed_mail_response_does_not_acknowledge_delivery():
    adapter,transport=mail_adapter();transport.post.return_value=Mock(status_code=200,json=Mock(return_value={}))
    with pytest.raises(ValueError): adapter.send('durable-mail-id',{'recipient':'recipient@example.invalid','_queued_at':int(time.time())})


def test_synthetic_green_suite_cannot_approve_release(tmp_path):
    junit=tmp_path/'passed.xml';junit.write_text('<testsuites><testsuite tests="4" failures="0" errors="0" skipped="0"/></testsuites>')
    result=evaluate(junit)
    assert result['decision']=='HOLD' and result['local_suite']=='pass' and result['release_blockers']
    junit.write_text('<testsuites><testsuite tests="4" failures="1"/></testsuites>')
    assert evaluate(junit)['local_suite']=='fail'


def test_production_host_rejection_and_secure_headers(app_factory):
    app=app_factory(ENVIRONMENT='production',TESTING=False,PUBLIC_BASE_URL='https://fxport.example.invalid')
    response=app.test_client().get('/health/live',base_url='https://fxport.example.invalid')
    assert response.status_code==200 and 'max-age=' in response.headers['Strict-Transport-Security']
    assert app.test_client().get('/health/live',base_url='https://attacker.invalid').status_code==400


def test_snapshot_holds_concurrent_writer_and_restores_the_prior_balance(migrated_app,make_user,pdf_bytes,tmp_path,monkeypatch):
    from threading import Thread, Event
    from money import atomic, credit
    user=make_user(migrated_app,balance=10)
    original=Path(seed_documents(migrated_app,user,pdf_bytes))
    migrated_app.config['BACKUP_ENCRYPTION_KEY']=Fernet.generate_key().decode()
    started=Event();finished=Event();errors=[]
    def writer():
        try:
            with migrated_app.app_context():
                started.set()
                with atomic() as session:
                    wallet=session.query(Wallet).filter_by(user_id=user.id).one()
                    credit(session,wallet.id,500,'NGN','synthetic-concurrent-backup-credit')
        except BaseException as error:errors.append(error)
        finally:finished.set()
    thread=Thread(target=writer)
    real_read=Path.read_bytes
    def read(path):
        if path==original and not started.is_set():
            thread.start();assert started.wait(2)
            assert not finished.wait(.2),'Writer crossed snapshot boundary'
        return real_read(path)
    monkeypatch.setattr(Path,'read_bytes',read)
    with migrated_app.app_context():
        recovery.snapshot(tmp_path/'consistent.fxpbak')
    assert finished.wait(5);thread.join();assert not errors
    with migrated_app.app_context():
        db.session.remove()
        assert Wallet.query.one().balance_minor==1500
        result=recovery.restore(tmp_path/'consistent.fxpbak',tmp_path/'prior')
        assert result['financial_exceptions']==0
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(tmp_path/'prior/instance/restored.db')) as connection:
        assert connection.execute('SELECT balance_minor FROM wallet').fetchone()[0]==1000
