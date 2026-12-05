from io import BytesIO
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import pytest
from sqlalchemy import select
from extensions import db
from models import AuthThrottle,KycSubmission,Wallet,Transaction,EsimOffer
from money import atomic,reserve,finish_reservation
from tests.test_intent_recovery import shop
import account_security as security
import identity_validation as valid


def upload(app,user,raw):return app.test_client().post('/api/kyc/submissions',headers=user.headers,data={'kyc_document':(BytesIO(raw),'fixture.pdf')})


def test_exact_reserved_balance_capture_release_and_ownership(app,make_user):
    owner=make_user(app,balance=1000);other=make_user(app,balance=7)
    with app.app_context():
        wallet=Wallet.query.filter_by(user_id=owner.id).one();wid=wallet.id
        with atomic() as session:reserve(session,wid,12500,'NGN','one');reserve(session,wid,17500,'NGN','two')
    client=app.test_client();value=client.get('/api/wallet',headers=owner.headers).json
    assert (value['balance_minor'],value['reserved_minor'],value['balance'],value['reserved'])==('70000','30000','700.00','300.00')
    assert type(value['checked_at']) is int
    assert client.get('/api/wallet',headers=other.headers).json['reserved_minor']=='0'
    with app.app_context():
        with atomic() as session:finish_reservation(session,'one','capture');finish_reservation(session,'two','release')
    value=client.get('/api/wallet',headers=owner.headers).json
    assert (value['balance_minor'],value['reserved_minor'])==('87500','0')


def test_public_catalog_safe_and_private_actions_remain_protected(app_factory,make_user):
    disabled=app_factory();assert disabled.test_client().get('/api/public/catalog').json=={'available':False,'offers':[],'more':False}
    app=shop(app_factory);client=app.test_client();result=client.get('/api/public/catalog')
    assert result.status_code==200 and result.json['available']
    offer=result.json['offers'][0]
    assert set(offer)=={'id','title','country','data_mb','duration_days','amount','currency','fixture','customer_terms'}
    assert offer['fixture'] and offer['customer_terms']['scope']=='test_only'
    for path in ('/api/orders','/api/esim/quotes'):
        assert client.post(path,json={'offer_id':'recovery-us'}).status_code==401
    assert client.get('/api/orders/open').status_code==401


def test_upload_duplicate_rate_and_retained_evidence(app,make_user,pdf_bytes,monkeypatch):
    user=make_user(app);first=upload(app,user,pdf_bytes);assert first.status_code==201
    second=upload(app,user,pdf_bytes);assert second.status_code==200 and second.json['duplicate'] and second.json['version']==first.json['version']
    for _ in range(3):assert upload(app,user,pdf_bytes).status_code==200
    monkeypatch.setattr('document_storage.prepare',lambda *a:pytest.fail('Rate rejection must precede parsing'))
    assert upload(app,user,pdf_bytes).status_code==429
    with app.app_context():assert KycSubmission.query.filter_by(user_id=user.id).filter(KycSubmission.document_path.is_not(None)).count()==1
    assert len(list(Path(app.config['UPLOAD_FOLDER']).glob('*.enc')))==1


def test_document_count_and_global_quota_precede_parse(app_factory,make_user,pdf_bytes,monkeypatch):
    app=app_factory(KYC_MAX_DOCUMENTS_PER_ACCOUNT=1);user=make_user(app)
    assert upload(app,user,pdf_bytes).status_code==201
    monkeypatch.setattr('document_storage.prepare',lambda *a:pytest.fail('Quota rejection must precede parsing'))
    assert upload(app,user,pdf_bytes).status_code==429
    global_app=app_factory(KYC_GLOBAL_STORAGE_BYTES=7340032);actor=make_user(global_app)
    (Path(global_app.config['UPLOAD_FOLDER'])/'retained.enc').write_bytes(b'retained evidence')
    assert upload(global_app,actor,pdf_bytes).status_code==429
    assert (Path(global_app.config['UPLOAD_FOLDER'])/'retained.enc').read_bytes()==b'retained evidence'


def test_upload_admission_cross_thread_limit_does_not_create_extra_versions(app,make_user,pdf_bytes):
    user=make_user(app);gate=Barrier(2)
    def send():gate.wait();return upload(app,user,pdf_bytes).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:send(),range(2)))
    assert 201 in results and all(code in (200,201,429) for code in results)
    with app.app_context():assert KycSubmission.query.filter_by(user_id=user.id).filter(KycSubmission.document_path.is_not(None)).count()==1
    assert len(list(Path(app.config['UPLOAD_FOLDER']).glob('*.enc')))==1


def test_exhausted_ip_does_not_allocate_subjects_ttl_and_subject_protection(app,monkeypatch):
    stamp=security.now()
    monkeypatch.setattr(security,'now',lambda:stamp)
    with app.test_request_context(environ_base={'REMOTE_ADDR':'192.0.2.1'}):
        for n in range(10):assert security.throttle('login','unique-'+str(n))
        before=AuthThrottle.query.count()
        for n in range(100):assert not security.throttle('login','blocked-'+str(n))
        assert AuthThrottle.query.count()==before
    with app.test_request_context(environ_base={'REMOTE_ADDR':'192.0.2.2'}):
        for _ in range(10):assert security.throttle('password-test','same')
    with app.test_request_context(environ_base={'REMOTE_ADDR':'192.0.2.3'}):assert not security.throttle('password-test','same')
    monkeypatch.setattr(security,'now',lambda:stamp+security.THROTTLE_TTL+1)
    result=app.test_cli_runner().invoke(args=['cleanup-auth-throttles','--apply']);assert result.exit_code==0
    with app.app_context():assert AuthThrottle.query.count()==0


@pytest.mark.parametrize('value',['passwordpassword','Password123456789!','aaaaaaaaaaaaaaa','abcabcabcabcabcabc','12345678901234567890','qwertyuiopqwertyuiop','FxPort1234567890123'])
def test_common_whole_passwords_are_rejected_without_echo(value):
    with pytest.raises(ValueError) as error:valid.password(value)
    assert value not in str(error.value)


@pytest.mark.parametrize('value',['violet rivers carry lanterns safely','艱難的旅程也需要安全通行密碼和保護','tW7!pnL9_fR2@xQ6jY5#bH8'])
def test_passphrases_unicode_and_password_manager_values_remain_accepted(value):assert valid.password(value)==value


def test_cursor_pages_complete_stable_scoped_and_legacy_bound(app,make_user):
    owner=make_user(app);other=make_user(app)
    with app.app_context():
        for n in range(125):db.session.add(Transaction(reference='page-'+str(n),user_id=owner.id,type='topup',gateway='paystack',amount=1,amount_minor=100,currency='NGN',status='success'))
        db.session.commit()
    client=app.test_client();first=client.get('/api/v2/history/transactions?limit=20',headers=owner.headers).json
    assert len(first['items'])==20 and first['next_cursor']
    cursor=first['next_cursor'];seen=[r['reference'] for r in first['items']]
    while cursor:
        response=client.get('/api/v2/history/transactions',query_string={'cursor':cursor,'limit':20},headers=owner.headers)
        assert response.status_code==200;page=response.json;seen.extend(r['reference'] for r in page['items']);cursor=page['next_cursor']
    assert len(seen)==len(set(seen))==125
    for url,headers in [('/api/v2/history/transactions',other.headers),('/api/v2/history/orders',owner.headers)]:
        assert client.get(url,query_string={'cursor':first['next_cursor']},headers=headers).status_code==400
    assert client.get('/api/v2/history/transactions?limit=101',headers=owner.headers).status_code==400
    legacy=client.get('/api/transactions',headers=owner.headers);assert len(legacy.json)==100 and 'v2/history/transactions' in legacy.headers['Link']


def test_throttle_cardinality_cap_is_atomic_and_fails_closed(app,monkeypatch):
    monkeypatch.setattr(security,'MAX_THROTTLE_KEYS',5)
    def attempt(n):
        with app.test_request_context(environ_base={'REMOTE_ADDR':'192.0.2.'+str(n+1)}):return security.throttle('cap-test','subject-'+str(n))
    with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(attempt,range(12)))
    assert any(results) and not all(results)
    with app.app_context():assert AuthThrottle.query.count()<=5


def test_public_catalog_continuation_and_inert_preference_removed(app_factory):
    app=shop(app_factory)
    with app.app_context():
        for n in range(104):db.session.add(EsimOffer(id=f'page-{n:03}',provider='fixture',package_code='TEST_US_1_7',title='Synthetic public plan',country='US',data_mb=1000,duration_days=7,sell_minor=100,cost_units=1,cost_currency='USD',cost_exponent=4,active=True))
        db.session.commit()
    client=app.test_client();first=client.get('/api/public/catalog').json;assert len(first['offers'])==100 and first['more']
    second=client.get('/api/public/catalog',query_string={'after':first['next_after']}).json
    ids=[row['id'] for row in first['offers']+second['offers']];assert len(ids)==len(set(ids))==105
    assert b'id="display_currency"' not in client.get('/profile').data
    class Unreviewed:name='not-reviewed'
    app.extensions['esim_provider']=Unreviewed()
    assert client.get('/api/public/catalog').json['offers']==[]
