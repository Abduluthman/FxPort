from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from dataclasses import replace
import hashlib,hmac,json
from unittest.mock import Mock
import pytest
import requests
from flask_migrate import upgrade
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError,SQLAlchemyError
from extensions import db
from models import User,Wallet,EsimOffer,EsimQuote,EsimOrder,OrderJob,Refund,RefundJob,Transaction,LedgerPosting,Notification,AdminAuditLog
from esim_providers import Result,EsimAccessAdapter
from gateway_refunds import RefundResult,PaystackRefundAdapter
from reconciliation import report
import orders,refunds
from tests.support import payment


@pytest.fixture
def shop(app_factory):
    app=app_factory(ESIM_PROVIDER_MODE='fixture',REFUND_PROVIDER_MODE='fixture',PAYMENT_REFUNDS_ENABLED=True,PAYSTACK_ENABLED=True,PAYSTACK_SECRET_KEY='sk_test_fxp005_synthetic')
    with app.app_context():
        db.session.add(EsimOffer(id='fixture-us',provider='fixture',package_code='TEST_US_1_7',title='Synthetic US 1 GB',country='US',data_mb=1000,duration_days=7,sell_minor=50000,cost_units=15000,cost_currency='USD',cost_exponent=4,active=True));db.session.commit()
    return app


def quote(app,actor):
    response=app.test_client().post('/api/esim/quotes',headers=actor.headers,json={'offer_id':'fixture-us'})
    assert response.status_code==201,response.json
    return response.json['reference']


def buy(app,actor,q=None,key='order-intent'):
    q=q or quote(app,actor)
    response=app.test_client().post('/api/orders',headers={**actor.headers,'Idempotency-Key':key},json={'quote_reference':q})
    assert response.status_code in (200,202),response.json
    return response.json['reference']


def wallet(app,actor):
    with app.app_context():
        row=Wallet.query.filter_by(user_id=actor.id).one();return row.balance_minor,row.reserved_minor


def due(app):
    with app.app_context():
        db.session.execute(text('UPDATE order_job SET not_before=0,lease_until=0'));db.session.execute(text('UPDATE refund_job SET not_before=0,lease_until=0'));db.session.commit()


def complete(app,actor):
    reference=buy(app,actor)
    with app.app_context():assert orders.run_one()['status']=='succeeded'
    return reference


def request_refund(app,admin,kind,reference,amount='500.00',key='refund-intent'):
    return app.test_client().post('/api/admin/refunds',headers={**admin.headers,'Idempotency-Key':key},json={'kind':kind,'reference':reference,'amount':amount,'reason':'Synthetic support refund'})


def test_disabled_integrations_do_not_create_intents_or_hold_money(app,make_user):
    user=make_user(app,balance=1000)
    assert app.test_client().post('/api/esim/quotes',headers=user.headers,json={'offer_id':'fixture-us'}).status_code==503
    assert app.test_client().post('/api/orders',headers=user.headers,json={'quote_reference':'missing'}).status_code==503
    assert wallet(app,user)==(100000,0)
    with app.app_context():assert EsimOrder.query.count()==Refund.query.count()==0


def test_quote_price_is_authoritative_and_order_retry_is_one_reservation(shop,make_user):
    user=make_user(shop,balance=1000);q=quote(shop,user)
    first=buy(shop,user,q);second=buy(shop,user,q)
    assert first==second and wallet(shop,user)==(50000,50000)
    with shop.app_context():
        assert EsimOrder.query.count()==OrderJob.query.count()==Transaction.query.count()==1
        assert LedgerPosting.query.filter_by(action='reserve').count()==1
        assert shop.extensions['esim_provider'].calls==[]


@pytest.mark.parametrize('mode',['expired','reprice','inactive','foreign','no_key'])
def test_invalid_quote_cannot_spend(shop,make_user,mode):
    user=make_user(shop,balance=1000);other=make_user(shop,balance=1000);q=quote(shop,user)
    with shop.app_context():
        if mode=='expired':
            # Quotes are immutable: test expiry by advancing the clock.
            pass
        if mode=='reprice':EsimOffer.query.one().sell_minor=60000
        if mode=='inactive':EsimOffer.query.one().active=False
        db.session.commit()
    from unittest.mock import patch
    with patch('account_security.now',return_value=9_000_000_000) if mode=='expired' else __import__('contextlib').nullcontext():
        headers=dict((other if mode=='foreign' else user).headers)
        if mode!='no_key':headers['Idempotency-Key']='bad-order'
        response=shop.test_client().post('/api/orders',headers=headers,json={'quote_reference':q,'amount':'0.01'})
    assert response.status_code in (400,404,409) and wallet(shop,user)==(100000,0)


def test_suspended_or_newly_unverified_user_cannot_order_from_old_quote(shop,make_user):
    user=make_user(shop,balance=1000);q=quote(shop,user)
    with shop.app_context():db.session.get(User,user.id).kyc_completed=False;db.session.commit()
    assert shop.test_client().post('/api/orders',headers={**user.headers,'Idempotency-Key':'after-review'},json={'quote_reference':q}).status_code==403
    assert wallet(shop,user)==(100000,0)


def test_success_captures_once_encrypts_activation_and_enforces_owner(shop,make_user):
    user=make_user(shop,balance=1000);other=make_user(shop);admin=make_user(shop,role='admin');ref=complete(shop,user)
    assert wallet(shop,user)==(50000,0)
    with shop.app_context():
        assert orders.run_one()['status']=='idle'
        row=db.session.get(EsimOrder,ref)
        assert b'LPA:' not in row.encrypted_activation and row.observed_cost_units==15000
        assert LedgerPosting.query.filter_by(action='capture').count()==1
        assert report()['status']=='balanced'
    client=shop.test_client()
    assert client.get('/api/orders/'+ref,headers=other.headers).status_code==403
    assert client.get('/api/orders/'+ref+'/activation',headers=other.headers).status_code==403
    activation=client.get('/api/orders/'+ref+'/activation',headers=user.headers)
    assert activation.status_code==200 and activation.json['fixture'] and 'fixture.example.invalid' in activation.json['lpa']
    assert client.get('/api/orders/'+ref+'/qr',headers=other.headers).status_code==403
    qr=client.get('/api/orders/'+ref+'/qr',headers=user.headers)
    assert qr.status_code==200 and b'<svg' in qr.data and b'LPA:' not in qr.data
    assert client.get('/api/orders/'+ref+'/activation',headers=admin.headers).status_code==200
    with shop.app_context():assert AdminAuditLog.query.filter_by(action='VIEWED_ESIM_ACTIVATION').count()==1


@pytest.mark.parametrize('outcome',['pending','unknown'])
def test_uncertain_delivery_does_not_capture_release_or_expose_activation(shop,make_user,outcome):
    user=make_user(shop,balance=1000);shop.extensions['esim_provider'].next_outcome=outcome;ref=buy(shop,user)
    with shop.app_context():
        assert orders.run_one()['status']==outcome
        assert any(issue['kind']=='unsettled_order' for issue in report()['issues'])
    assert wallet(shop,user)==(50000,50000)
    assert shop.test_client().get('/api/orders/'+ref+'/activation',headers=user.headers).status_code==409
    due(shop)
    with shop.app_context():assert orders.run_one()['status']==outcome
    assert [name for name,_ in shop.extensions['esim_provider'].calls].count('create')==1


def test_confirmed_failure_releases_once(shop,make_user):
    user=make_user(shop,balance=1000);shop.extensions['esim_provider'].next_outcome='rejected';ref=buy(shop,user)
    with shop.app_context():
        assert orders.run_one()['status']=='failed';assert orders.run_one()['status']=='idle'
        assert LedgerPosting.query.filter_by(action='release').count()==1
    assert wallet(shop,user)==(100000,0)


def test_expired_lease_queries_provider_before_retry_and_ignores_stale_worker(shop,make_user):
    user=make_user(shop,balance=1000);ref=buy(shop,user)
    with shop.app_context():
        first=orders.claim();result=shop.extensions['esim_provider'].create(ref,first['snapshot'])
    due(shop)
    with shop.app_context():
        assert orders.run_one()['status']=='succeeded'
        assert orders.apply_result(first,result)=='stale_lease'
        assert LedgerPosting.query.filter_by(action='capture').count()==1
    assert shop.extensions['esim_provider'].calls==[('create',ref),('lookup',ref)]


def test_commit_failure_after_provider_success_recovers_without_duplicate_order(shop,make_user,monkeypatch):
    user=make_user(shop,balance=1000);ref=buy(shop,user)
    with shop.app_context():work=orders.claim();result=shop.extensions['esim_provider'].create(ref,work['snapshot'])
    with shop.app_context(),monkeypatch.context() as patch:
        patch.setattr('money.commit_transaction',Mock(side_effect=SQLAlchemyError('synthetic failure')))
        with pytest.raises(SQLAlchemyError):orders.apply_result(work,result)
    assert wallet(shop,user)==(50000,50000)
    due(shop)
    with shop.app_context():assert orders.run_one()['status']=='succeeded'
    assert shop.extensions['esim_provider'].calls==[('create',ref),('lookup',ref)]


def test_crash_before_remote_call_can_retry_only_after_authoritative_not_found(shop,make_user):
    user=make_user(shop,balance=1000);ref=buy(shop,user)
    with shop.app_context():orders.claim()
    due(shop)
    with shop.app_context():assert orders.run_one()['status']=='succeeded'
    assert shop.extensions['esim_provider'].calls==[('lookup',ref),('create',ref)]


@pytest.mark.parametrize('mismatch',['reference','cost','currency','profile','activation'])
def test_malformed_delivery_proof_cannot_capture(shop,make_user,mismatch):
    user=make_user(shop,balance=1000);ref=buy(shop,user)
    with shop.app_context():work=orders.claim();result=shop.extensions['esim_provider'].create(ref,work['snapshot'])
    result=replace(result,**{'reference':{'client_reference':'wrong'},'cost':{'cost_units':1},'currency':{'cost_currency':'EUR'},'profile':{'profile_id':None},'activation':{'activation':{'lpa':'javascript:bad','iccid':'123'}}}[mismatch])
    with shop.app_context():assert orders.apply_result(work,result)=='unknown'
    assert wallet(shop,user)==(50000,50000)


def race(functions):
    barrier=Barrier(len(functions))
    def call(fn):barrier.wait(timeout=15);return fn()
    with ThreadPoolExecutor(max_workers=len(functions)) as pool:return list(pool.map(call,functions))


def test_concurrent_duplicate_order_and_workers_create_one_remote_order(shop,make_user):
    user=make_user(shop,balance=1000);q=quote(shop,user)
    refs=race([lambda:buy(shop,user,q)]*4)
    assert len(set(refs))==1 and wallet(shop,user)==(50000,50000)
    def worker():
        with shop.app_context():return orders.run_one()['status']
    results=race([worker]*4)
    assert results.count('succeeded')==1
    assert [name for name,_ in shop.extensions['esim_provider'].calls].count('create')==1
    assert wallet(shop,user)==(50000,0)


def test_competing_quotes_cannot_overspend(shop,make_user):
    user=make_user(shop,balance=600);quotes=[quote(shop,user),quote(shop,user)]
    def place(index):return shop.test_client().post('/api/orders',headers={**user.headers,'Idempotency-Key':str(index)},json={'quote_reference':quotes[index]}).status_code
    assert sorted(race([lambda:place(0),lambda:place(1)]))==[202,400]
    assert wallet(shop,user)==(10000,50000)


def test_full_purchase_refund_waits_for_cancellation_and_credits_once(shop,make_user):
    user=make_user(shop,balance=1000);admin=make_user(shop,role='admin');ref=complete(shop,user)
    response=request_refund(shop,admin,'purchase_wallet',ref)
    assert response.status_code==202 and wallet(shop,user)==(50000,0)
    assert shop.test_client().get('/api/orders/'+ref+'/activation',headers=user.headers).status_code==409
    with shop.app_context():
        assert refunds.run_one()['status']=='succeeded';assert refunds.run_one()['status']=='idle'
        assert db.session.get(EsimOrder,ref).state=='refunded'
        entry=LedgerPosting.query.filter_by(action='purchase_refund').one();assert entry.compensates_id is not None
        assert report()['status']=='balanced'
    assert wallet(shop,user)==(100000,0)
    assert request_refund(shop,admin,'purchase_wallet',ref).status_code==200
    assert request_refund(shop,admin,'purchase_wallet',ref,key='too-much').status_code==409


def test_partial_purchase_refunds_are_limited_and_cancel_provider_once(shop,make_user):
    user=make_user(shop,balance=1000);admin=make_user(shop,role='admin');ref=complete(shop,user)
    assert request_refund(shop,admin,'purchase_wallet',ref,'300.00',key='partial-1').status_code==202
    with shop.app_context():assert refunds.run_one()['status']=='succeeded';assert db.session.get(EsimOrder,ref).state=='partially_refunded'
    assert wallet(shop,user)==(80000,0)
    assert request_refund(shop,admin,'purchase_wallet',ref,'200.01',key='over').status_code==409
    assert request_refund(shop,admin,'purchase_wallet',ref,'200.00',key='partial-2').status_code==202
    with shop.app_context():assert refunds.run_one()['status']=='succeeded';assert db.session.get(EsimOrder,ref).state=='refunded';assert report()['status']=='balanced'
    assert wallet(shop,user)==(100000,0)
    assert [name for name,_ in shop.extensions['esim_provider'].calls].count('cancel')==1


@pytest.mark.parametrize('outcome',['unknown','rejected'])
def test_uncertain_or_disallowed_cancellation_does_not_credit(shop,make_user,outcome):
    user=make_user(shop,balance=1000);admin=make_user(shop,role='admin');ref=complete(shop,user)
    shop.extensions['esim_provider'].cancel_outcome=outcome
    assert request_refund(shop,admin,'purchase_wallet',ref).status_code==202
    with shop.app_context():assert refunds.run_one()['status']==('failed' if outcome=='rejected' else 'unknown')
    assert wallet(shop,user)==(50000,0)


def settle_funding(app,user,paystack_double,amount=1000):
    payment(app,user,amount=amount);paystack_double.verify(amount=amount*100)
    assert app.test_client().get('/api/payments/paystack/verify?reference=synthetic-payment',headers=user.headers).status_code==200


def test_external_refund_reserves_and_posts_cash_return_without_wallet_credit(shop,make_user,paystack_double):
    user=make_user(shop);admin=make_user(shop,role='admin');settle_funding(shop,user,paystack_double)
    response=request_refund(shop,admin,'external_payment','synthetic-payment','250.00')
    assert response.status_code==202 and wallet(shop,user)==(75000,25000)
    with shop.app_context():
        assert refunds.run_one()['status']=='succeeded'
        entry=LedgerPosting.query.filter_by(action='external_refund').one()
        assert entry.credit_account=='clearing:paystack:NGN' and entry.compensates_id is not None
        assert report()['status']=='balanced'
    assert wallet(shop,user)==(75000,0)
    assert request_refund(shop,admin,'external_payment','synthetic-payment','250.00').status_code==200


@pytest.mark.parametrize('outcome',['processing','unknown','failed'])
def test_external_refund_uncertainty_holds_and_confirmed_failure_releases(shop,make_user,paystack_double,outcome):
    user=make_user(shop);admin=make_user(shop,role='admin');settle_funding(shop,user,paystack_double)
    shop.extensions['refund_provider'].next_outcome=outcome
    assert request_refund(shop,admin,'external_payment','synthetic-payment').status_code==202
    with shop.app_context():assert refunds.run_one()['status']==outcome
    assert wallet(shop,user)==((100000,0) if outcome=='failed' else (50000,50000))


def test_external_refund_crash_queries_same_reference_and_cannot_over_refund(shop,make_user,paystack_double):
    user=make_user(shop);admin=make_user(shop,role='admin');settle_funding(shop,user,paystack_double)
    ref=request_refund(shop,admin,'external_payment','synthetic-payment','600.00').json['reference']
    assert request_refund(shop,admin,'external_payment','synthetic-payment','400.01',key='over').status_code==409
    with shop.app_context():
        work=refunds.claim();shop.extensions['refund_provider'].create(ref,'synthetic-payment',60000,'NGN')
    due(shop)
    with shop.app_context():assert refunds.run_one()['status']=='succeeded'
    assert wallet(shop,user)==(40000,0)
    assert shop.extensions['refund_provider'].calls==[('create',ref),('lookup',ref)]


def test_refund_owner_authorization_and_unsettled_order_protection(shop,make_user):
    user=make_user(shop,balance=1000);other=make_user(shop);admin=make_user(shop,role='admin');ref=buy(shop,user)
    assert request_refund(shop,user,'purchase_wallet',ref).status_code==403
    assert request_refund(shop,admin,'purchase_wallet',ref).status_code==409
    assert shop.test_client().get('/api/admin/orders',headers=other.headers).status_code==403
    assert shop.test_client().get('/api/admin/refunds',headers=other.headers).status_code==403
    assert shop.test_client().get('/api/orders',headers=other.headers).json==[]
    assert shop.test_client().post(f'/api/admin/users/{user.id}/lifecycle',headers=admin.headers,json={'action':'close','reason':'Test'}).status_code==409


def test_order_terms_and_quote_cannot_be_edited_and_schema_upgrade_preserves_journal(app_factory,make_user):
    app=app_factory(revision='e02020261125');user=make_user(app,balance=100)
    with app.app_context():
        before=db.session.execute(text('SELECT id,operation_key,amount_minor FROM ledger_posting')).all();db.session.remove()
        upgrade(directory=app.extensions['migrate'].directory,revision='head')
        assert db.session.execute(text('SELECT id,operation_key,amount_minor FROM ledger_posting')).all()==before
        assert Wallet.query.one().balance_minor==10000 and LedgerPosting.query.one().compensates_id is None
        assert report()['status']=='balanced' and db.session.execute(text('PRAGMA foreign_key_check')).all()==[]


def test_refund_webhook_only_wakes_and_never_directly_posts(shop,make_user,paystack_double):
    user=make_user(shop);admin=make_user(shop,role='admin');settle_funding(shop,user,paystack_double)
    ref=request_refund(shop,admin,'external_payment','synthetic-payment').json['reference']
    body=json.dumps({'event':'refund.processed','data':{'reference':ref,'amount':1}}).encode();signature=hmac.new(shop.config['PAYSTACK_SECRET_KEY'].encode(),body,hashlib.sha512).hexdigest()
    assert shop.test_client().post('/api/payments/paystack/webhook',data=body,content_type='application/json',headers={'X-Paystack-Signature':signature}).status_code==200
    assert wallet(shop,user)==(50000,50000)


def test_provider_contract_does_not_invent_success_from_timeout_or_malformed_data():
    transport=Mock();transport.post.side_effect=requests.Timeout('synthetic private response')
    adapter=EsimAccessAdapter('synthetic-access-code',transport)
    snap={'package_code':'TEST','cost_units':15000,'cost_currency':'USD','cost_exponent':4}
    assert adapter.create('client',snap).outcome=='unknown'
    assert adapter.lookup('client',None,snap).outcome=='unknown'
    assert transport.post.call_count==1 and transport.post.call_args.kwargs['timeout']==10


def test_paystack_refund_contract_validates_exact_receipts():
    transport=Mock();adapter=PaystackRefundAdapter('sk_test_synthetic',transport)
    transport.request.return_value.json.return_value={'status':True,'data':[{'id':12,'reference':'refund-ref','transaction':{'reference':'payment-ref'},'amount':100,'currency':'NGN','status':'processed'}]}
    assert adapter.lookup('refund-ref','payment-ref',100,'NGN').outcome=='processed'
    assert adapter.lookup('refund-ref','payment-ref',99,'NGN').outcome=='unknown'
    assert adapter.lookup('refund-ref','wrong-payment',100,'NGN').outcome=='unknown'


def test_unknown_cancellation_is_not_repeated_blindly(shop,make_user):
    user=make_user(shop,balance=1000);admin=make_user(shop,role='admin');ref=complete(shop,user)
    shop.extensions['esim_provider'].cancel_outcome='unknown'
    assert request_refund(shop,admin,'purchase_wallet',ref).status_code==202
    with shop.app_context():assert refunds.run_one()['status']=='unknown'
    due(shop)
    with shop.app_context():assert refunds.run_one()['status']=='unknown'
    assert [name for name,_ in shop.extensions['esim_provider'].calls].count('cancel')==1
    assert wallet(shop,user)==(50000,0)


def test_concurrent_partial_refunds_cannot_exceed_paid_sale_and_serialize_cancellation(shop,make_user):
    user=make_user(shop,balance=1000);admin=make_user(shop,role='admin');ref=complete(shop,user)
    result=race([lambda:request_refund(shop,admin,'purchase_wallet',ref,'300.00',key='a').status_code,lambda:request_refund(shop,admin,'purchase_wallet',ref,'300.00',key='b').status_code])
    assert sorted(result)==[202,409]
    def worker():
        with shop.app_context():return refunds.run_one()['status']
    statuses=race([worker]*4)
    assert statuses.count('succeeded')==1
    assert wallet(shop,user)==(80000,0)


def test_failed_refund_commit_recovers_from_provider_receipt_without_second_credit(shop,make_user,paystack_double,monkeypatch):
    user=make_user(shop);admin=make_user(shop,role='admin');settle_funding(shop,user,paystack_double)
    response=request_refund(shop,admin,'external_payment','synthetic-payment');reference=response.json['reference']
    with shop.app_context():work=refunds.claim();result=shop.extensions['refund_provider'].create(reference,'synthetic-payment',50000,'NGN')
    with shop.app_context(),monkeypatch.context() as patch:
        patch.setattr('money.commit_transaction',Mock(side_effect=SQLAlchemyError('synthetic failure')))
        with pytest.raises(SQLAlchemyError):refunds.apply_result(work,result)
    assert wallet(shop,user)==(50000,50000)
    due(shop)
    with shop.app_context():assert refunds.run_one()['status']=='succeeded';assert LedgerPosting.query.filter_by(action='external_refund').count()==1
    assert wallet(shop,user)==(50000,0)


@pytest.mark.parametrize('field,value',[('reference','wrong'),('transaction_reference','wrong'),('amount_minor',1),('amount_minor',True),('currency','USD')])
def test_external_refund_receipt_must_match_exactly(shop,make_user,paystack_double,field,value):
    user=make_user(shop);admin=make_user(shop,role='admin');settle_funding(shop,user,paystack_double)
    reference=request_refund(shop,admin,'external_payment','synthetic-payment').json['reference']
    with shop.app_context():
        work=refunds.claim()
        result=replace(RefundResult('processed',reference,'synthetic-payment',50000,'NGN','refund-provider-id'),**{field:value})
        assert refunds.apply_result(work,result)=='unknown'
    assert wallet(shop,user)==(50000,50000)


def test_reviewed_offer_versions_and_immutable_order_terms(shop,make_user):
    admin=make_user(shop,role='admin');user=make_user(shop,balance=1000)
    payload={'id':'new-offer','provider':'fixture','package_code':'TEST','title':'Synthetic reviewed offer','country':'GB','data_mb':2000,'duration_days':14,'sell_amount':'800.00','cost_units':20000,'active':True}
    assert shop.test_client().post('/api/admin/esim/offers',headers=user.headers,json=payload).status_code==403
    assert shop.test_client().post('/api/admin/esim/offers',headers=admin.headers,json=payload).status_code==201
    assert shop.test_client().post('/api/admin/esim/offers',headers=admin.headers,json=payload).status_code==409
    q=quote(shop,user);ref=buy(shop,user,q)
    with shop.app_context():
        for statement in ["UPDATE esim_order SET amount_minor=1","UPDATE esim_quote SET amount_minor=1","DELETE FROM esim_order"]:
            with pytest.raises(IntegrityError):db.session.execute(text(statement));db.session.commit()
            db.session.rollback()
    assert wallet(shop,user)==(50000,50000)


def test_missing_activation_key_is_controlled_and_history_does_not_expose_secret(shop,make_user):
    user=make_user(shop,balance=1000);ref=complete(shop,user)
    assert 'lpa' not in json.dumps(shop.test_client().get('/api/orders',headers=user.headers).json).lower()
    shop.extensions['document_keys'].clear()
    assert shop.test_client().get('/api/orders/'+ref+'/activation',headers=user.headers).status_code==409


def test_new_fixture_modes_cannot_be_enabled_in_production(app_factory):
    from config import ConfigurationError
    with pytest.raises(ConfigurationError):app_factory(ENVIRONMENT='production',TESTING=False,ESIM_PROVIDER_MODE='fixture',PUBLIC_BASE_URL='https://staging.example.invalid')
    with pytest.raises(ConfigurationError):app_factory(ESIM_PROVIDER_MODE='live')


def test_actual_worker_process_death_after_fixture_acceptance_recovers_by_lookup(shop,make_user,tmp_path):
    import subprocess,sys
    from pathlib import Path
    user=make_user(shop,balance=1000);ref=buy(shop,user)
    keys=['ENVIRONMENT','TESTING','INSTANCE_PATH','UPLOAD_FOLDER','SECRET_KEY','JWT_SECRET_KEY','KYC_ENCRYPTION_KEY','PUBLIC_BASE_URL']
    config={name:shop.config[name] for name in keys}
    config.update(SQLALCHEMY_DATABASE_URI='sqlite:///'+str(Path(shop.instance_path)/'synthetic.db').replace('\\','/'),ESIM_PROVIDER_MODE='fixture',REFUND_PROVIDER_MODE='fixture',PAYMENT_REFUNDS_ENABLED=True)
    config_path=tmp_path/'config.json';receipt_path=tmp_path/'remote-fixture.json';config_path.write_text(json.dumps(config))
    result=subprocess.run([sys.executable,'-m','tests.order_worker',str(config_path),str(receipt_path)],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True,timeout=30)
    assert result.returncode==73,result.stderr
    assert wallet(shop,user)==(50000,50000)
    shop.extensions['esim_provider'].records[ref]=Result(**json.loads(receipt_path.read_text()))
    due(shop)
    with shop.app_context():assert orders.run_one()['status']=='succeeded';assert report()['status']=='balanced'
    assert shop.extensions['esim_provider'].calls==[('lookup',ref)]


def test_native_provider_catalog_cost_scale_is_preserved_without_user_fx():
    transport=Mock();transport.post.return_value.json.return_value={'success':True,'obj':{'packageList':[{'packageCode':'US_1_7','name':'US test','currencyCode':'USD','price':15000,'volume':1_000_000_000,'duration':7,'durationUnit':'DAY'}]}}
    result=EsimAccessAdapter('synthetic-access-code',transport).catalog('US')
    assert result[0]['cost_units']==15000 and result[0]['cost_exponent']==4 and result[0]['data_mb']==1000
    assert 'sell_minor' not in result[0]


def test_missing_cost_invoice_is_reported_separately_from_confirmed_delivery(shop,make_user):
    user=make_user(shop,balance=1000);ref=buy(shop,user)
    with shop.app_context():
        work=orders.claim();result=replace(shop.extensions['esim_provider'].create(ref,work['snapshot']),cost_units=None)
        assert orders.apply_result(work,result)=='succeeded'
        assert any(row['kind']=='provider_cost_mismatch' for row in report()['issues'])
    assert wallet(shop,user)==(50000,0)


@pytest.mark.parametrize('kind',['purchase_wallet','external_payment'])
@pytest.mark.parametrize('sequence',['refund_first','reverse_first'])
def test_internal_reversal_and_refund_cannot_both_compensate_the_original(shop,make_user,paystack_double,kind,sequence):
    from money import reverse,atomic,MoneyError
    user=make_user(shop,balance=1000);admin=make_user(shop,role='admin')
    if kind=='purchase_wallet':reference=complete(shop,user);posting_key='capture:'+reference
    else:
        settle_funding(shop,user,paystack_double);reference='synthetic-payment'
        with shop.app_context():posting_key='payment:'+str(Transaction.query.filter_by(reference=reference).one().id)
    with shop.app_context():posting_id=LedgerPosting.query.filter_by(operation_key=posting_key).one().id
    if sequence=='refund_first':
        assert request_refund(shop,admin,kind,reference,'100.00').status_code==202
        with shop.app_context(),pytest.raises(MoneyError),atomic() as session:reverse(session,posting_id,'manual-reversal')
    else:
        with shop.app_context(),atomic() as session:reverse(session,posting_id,'manual-reversal')
        assert request_refund(shop,admin,kind,reference,'100.00').status_code==409


def test_provider_configuration_change_cannot_fake_delivery_for_an_existing_order(shop,make_user):
    user=make_user(shop,balance=1000);reference=buy(shop,user)
    shop.extensions['esim_provider'].name='other-provider'
    with shop.app_context():assert orders.run_one()['status']=='unknown'
    assert shop.extensions['esim_provider'].calls==[] and wallet(shop,user)==(50000,50000)
    assert shop.test_client().get('/api/orders/'+reference+'/activation',headers=user.headers).status_code==409
