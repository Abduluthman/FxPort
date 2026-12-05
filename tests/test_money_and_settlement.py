"""Integer accounting, preserved upgrades, real SQLite races and crash recovery."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import hashlib
import hmac
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import Mock
import pytest
from flask_migrate import upgrade
from sqlalchemy import select, text, inspect
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from extensions import db
from models import Wallet, Transaction, LedgerPosting, Reservation, PaymentEvent, Notification
from money import atomic, credit, reserve, finish_reservation, reverse, MoneyError
from reconciliation import report
from tests.support import payment, balance, payment_status


def wallet_id(app, actor):
    with app.app_context():
        return Wallet.query.filter_by(user_id=actor.id).one().id


def test_fresh_schema_creation_is_idempotent(app):
    with app.app_context():
        db.create_all()
        assert report()['status']=='balanced'


def amounts(app, actor):
    with app.app_context():
        wallet=Wallet.query.filter_by(user_id=actor.id).one()
        return wallet.balance_minor,wallet.reserved_minor


def test_reserve_capture_release_and_reversal_are_balanced_and_idempotent(app, make_user):
    actor=make_user(app,balance=100)
    wid=wallet_id(app,actor)
    with app.app_context():
        with atomic() as session:
            reserve(session,wid,3000,'NGN','order-one')
        assert amounts(app,actor)==(7000,3000)
        with atomic() as session:
            reserve(session,wid,3000,'NGN','order-one')
            finish_reservation(session,'order-one','capture')
            finish_reservation(session,'order-one','capture')
        assert amounts(app,actor)==(7000,0)
        posting=LedgerPosting.query.filter_by(operation_key='capture:order-one').one().id
        with atomic() as session:
            reverse(session,posting,'capture-refund')
        with atomic() as session:
            reverse(session,posting,'capture-refund')
        assert amounts(app,actor)==(10000,0)
        with atomic() as session:
            reserve(session,wid,2000,'NGN','order-two')
            finish_reservation(session,'order-two','release')
            finish_reservation(session,'order-two','release')
        assert amounts(app,actor)==(10000,0)
        assert report()['status']=='balanced'
        with pytest.raises(MoneyError),atomic() as session:
            finish_reservation(session,'order-two','capture')
        with pytest.raises(MoneyError),atomic() as session:
            reverse(session,posting,'second-refund-key')


def test_credit_reversal_cannot_overdraw_and_different_key_cannot_refund_twice(app,make_user):
    actor=make_user(app)
    wid=wallet_id(app,actor)
    with app.app_context():
        with atomic() as session:
            entry=credit(session,wid,10000,'NGN','fund-one')
            eid=entry.id
        with atomic() as session:
            reserve(session,wid,8000,'NGN','held')
        with pytest.raises(MoneyError),atomic() as session:
            reverse(session,eid,'fund-reverse')
        assert amounts(app,actor)==(2000,8000)
        with atomic() as session:
            finish_reservation(session,'held','release')
            reverse(session,eid,'fund-reverse')
        assert amounts(app,actor)==(0,0)
        assert report()['status']=='balanced'


@pytest.mark.parametrize('value',[True,0,-1,1.5,'100',9_000_000_000_000_001])
def test_service_rejects_invalid_minor_unit_inputs(app,make_user,value):
    actor=make_user(app)
    with app.app_context(),pytest.raises(MoneyError),atomic() as session:
        credit(session,wallet_id(app,actor),value,'NGN','bad')
    assert amounts(app,actor)==(0,0)


def test_same_operation_key_requires_identical_terms(app,make_user):
    actor=make_user(app)
    wid=wallet_id(app,actor)
    with app.app_context():
        with atomic() as session:
            credit(session,wid,100,'NGN','credit-once')
        with atomic() as session:
            credit(session,wid,100,'NGN','credit-once')
        with pytest.raises(MoneyError),atomic() as session:
            credit(session,wid,200,'NGN','credit-once')
        assert amounts(app,actor)==(100,0)
        assert report()['status']=='balanced'


def test_exception_after_flushed_posting_rolls_back_everything(app,make_user):
    actor=make_user(app,balance=10)
    with app.app_context():
        with pytest.raises(RuntimeError),atomic() as session:
            reserve(session,wallet_id(app,actor),500,'NGN','rollback-order')
            session.flush()
            raise RuntimeError('synthetic crash before commit')
        assert amounts(app,actor)==(1000,0)
        assert Reservation.query.count()==0
        assert LedgerPosting.query.count()==1  # opening only
        assert report()['status']=='balanced'


@pytest.mark.parametrize('sql',[
    "UPDATE wallet SET currency='USD'",
    "UPDATE wallet SET balance_minor=-1",
    "UPDATE wallet SET balance_minor=1.5",
    "UPDATE ledger_posting SET amount_minor=1",
    "DELETE FROM ledger_posting",
    "UPDATE ledger_account SET currency='USD'",
])
def test_database_invariants_cannot_be_bypassed_by_sql(app,make_user,sql):
    make_user(app,balance=10)
    with app.app_context():
        with pytest.raises(IntegrityError):
            db.session.execute(text(sql));db.session.commit()
        db.session.rollback()
        assert report()['status']=='balanced'


def test_transaction_terms_and_cross_currency_postings_are_rejected(app,make_user):
    actor=make_user(app)
    payment(app,actor)
    with app.app_context():
        with pytest.raises(IntegrityError):
            db.session.execute(text("UPDATE transactions SET amount_minor=1"));db.session.commit()
        db.session.rollback()
        with pytest.raises(IntegrityError),atomic() as session:
            session.execute(text("INSERT INTO ledger_account(key,currency) VALUES ('usd','USD'),('ngn','NGN')"))
            session.execute(text("INSERT INTO ledger_posting(operation_key,debit_account,credit_account,currency,amount_minor,action) VALUES ('bad','usd','ngn','NGN',100,'credit')"))


def test_idempotent_checkout_reuses_existing_intent_without_second_provider_call(payment_app,make_user,paystack_double):
    actor=make_user(payment_app)
    headers={**actor.headers,'Idempotency-Key':'same-checkout'}
    client=payment_app.test_client()
    first=client.post('/api/payments/initiate',headers=headers,json={'amount':'100.01'})
    second=client.post('/api/payments/initiate',headers=headers,json={'amount':'100.01'})
    assert first.status_code==second.status_code==200
    assert first.json['reference']==second.json['reference']
    assert paystack_double.post.call_count==1
    assert client.post('/api/payments/initiate',headers=headers,json={'amount':'100.02'}).status_code==409
    assert amounts(payment_app,actor)==(0,0)


def test_uncertain_checkout_is_durable_and_reported_and_late_success_settles(payment_app,make_user,paystack_double,signed_webhook):
    import requests
    actor=make_user(payment_app)
    headers={**actor.headers,'Idempotency-Key':'timeout-intent'}
    paystack_double.post.side_effect=requests.Timeout('synthetic provider timeout')
    client=payment_app.test_client()
    assert client.post('/api/payments/initiate',headers=headers,json={'amount':100}).status_code==502
    assert client.post('/api/payments/initiate',headers=headers,json={'amount':100}).status_code==409
    assert paystack_double.post.call_count==1
    with payment_app.app_context():
        tx=Transaction.query.one()
        reference=tx.reference
        assert tx.status=='unknown'
        assert report()['issues'][0]['kind']=='unsettled_payment'
    assert signed_webhook(payment_app,reference=reference).status_code==200
    with payment_app.app_context():
        assert report()['status']=='balanced'


@pytest.mark.parametrize('field,value',[('amount_total',999),('currency','eur'),('id','cs_wrong'),('payment_status','unpaid'),('mode','subscription')])
def test_stripe_validates_all_settlement_terms(stripe_app,make_user,monkeypatch,field,value):
    actor=make_user(stripe_app,currency='USD')
    payment(stripe_app,actor,gateway='stripe',currency='USD')
    with stripe_app.app_context():
        Transaction.query.one().stripe_session_id='cs_expected';db.session.commit()
    data={'id':'cs_expected','metadata':{'reference':'synthetic-payment'},'payment_status':'paid','mode':'payment','amount_total':10000,'currency':'usd'}
    data[field]=value
    monkeypatch.setattr('payments.stripe.Webhook.construct_event',Mock(return_value={'id':'evt_synthetic','type':'checkout.session.completed','data':{'object':data}}))
    assert stripe_app.test_client().post('/api/payments/stripe/webhook',data=b'synthetic').status_code in (400,409)
    assert amounts(stripe_app,actor)==(0,0)


def test_paid_stripe_duplicate_and_delayed_event_credit_once(stripe_app,make_user,monkeypatch):
    actor=make_user(stripe_app,currency='USD')
    payment(stripe_app,actor,gateway='stripe',currency='USD')
    with stripe_app.app_context():
        Transaction.query.one().stripe_session_id='cs_expected';db.session.commit()
    event={'id':'evt_synthetic','type':'checkout.session.async_payment_succeeded','data':{'object':{'id':'cs_expected','metadata':{'reference':'synthetic-payment'},'payment_status':'paid','mode':'payment','amount_total':10000,'currency':'usd'}}}
    monkeypatch.setattr('payments.stripe.Webhook.construct_event',Mock(return_value=event))
    client=stripe_app.test_client()
    assert client.post('/api/payments/stripe/webhook',data=b'synthetic').status_code==200
    assert client.post('/api/payments/stripe/webhook',data=b'synthetic').status_code==200
    event['id']='evt_different_delivery'
    assert client.post('/api/payments/stripe/webhook',data=b'synthetic').status_code==200
    assert amounts(stripe_app,actor)==(10000,0)
    with stripe_app.app_context():
        assert Notification.query.count()==1
        assert report()['status']=='balanced'


def test_event_identifier_collision_is_visible_without_extra_credit(payment_app,make_user):
    actor=make_user(payment_app)
    payment(payment_app,actor)
    def send(amount):
        body=json.dumps({'event':'charge.success','data':{'id':1,'reference':'synthetic-payment','amount':amount,'currency':'NGN'}}).encode()
        signature=hmac.new(payment_app.config['PAYSTACK_SECRET_KEY'].encode(),body,hashlib.sha512).hexdigest()
        return payment_app.test_client().post('/api/payments/paystack/webhook',data=body,content_type='application/json',headers={'X-Paystack-Signature':signature})
    assert send(10000).status_code==200
    assert send(20000).status_code==409
    assert amounts(payment_app,actor)==(10000,0)
    with payment_app.app_context():
        assert any(i['kind']=='payment_event_exception' for i in report()['issues'])


def race(callables):
    gate=Barrier(len(callables))
    def run(function):
        gate.wait(timeout=10)
        return function()
    with ThreadPoolExecutor(max_workers=len(callables)) as pool:
        return list(pool.map(run,callables))


@pytest.mark.parametrize('round_number',range(3))
def test_callback_verification_race_posts_exactly_once(payment_app,make_user,paystack_double,signed_webhook,round_number):
    actor=make_user(payment_app)
    payment(payment_app,actor)
    actions=[lambda:signed_webhook(payment_app).status_code for _ in range(4)]
    actions += [lambda:payment_app.test_client().get('/api/payments/paystack/verify?reference=synthetic-payment',headers=actor.headers).status_code for _ in range(4)]
    assert race(actions)==[200]*8
    assert amounts(payment_app,actor)==(10000,0)
    with payment_app.app_context():
        assert LedgerPosting.query.filter_by(action='credit').count()==1
        assert Notification.query.count()==1
        assert report()['status']=='balanced'


def test_concurrent_purchases_cannot_overspend_and_duplicate_clicks_share_one_purchase(simulation_app,make_user):
    actor=make_user(simulation_app,balance=600,currency='USD')
    def buy(key):
        return simulation_app.test_client().post('/api/esim/buy',headers={**actor.headers,'Idempotency-Key':key},json={'plan_id':'plan_us_1'}).status_code
    assert sorted(race([lambda:buy('a'),lambda:buy('b')]))==[200,400]
    assert amounts(simulation_app,actor)==(10000,0)
    with simulation_app.app_context():
        assert Transaction.query.count()==1
        assert report()['status']=='balanced'


def test_read_only_reconciliation_detects_corruption_and_does_not_repair(app,make_user):
    actor=make_user(app,balance=10)
    with app.app_context():
        db.session.execute(text('UPDATE wallet SET balance_minor=999'));db.session.commit()
        before=amounts(app,actor)
        result=app.test_cli_runner().invoke(args=['reconcile-money'])
        assert result.exit_code==2
        assert json.loads(result.output)['issues'][0]['kind']=='wallet_ledger_mismatch'
        assert amounts(app,actor)==before


def test_duplicate_simulated_purchase_clicks_share_one_capture(simulation_app,make_user):
    actor=make_user(simulation_app,balance=600)
    def buy():
        return simulation_app.test_client().post('/api/esim/buy',headers={**actor.headers,'Idempotency-Key':'same-click'},json={'plan_id':'plan_us_1'}).status_code
    assert race([buy,buy,buy,buy])==[200]*4
    assert amounts(simulation_app,actor)==(10000,0)
    with simulation_app.app_context():
        assert Transaction.query.count()==Reservation.query.count()==1
        assert LedgerPosting.query.filter_by(action='capture').count()==1
        assert report()['status']=='balanced'


def test_concurrent_distinct_credits_do_not_lose_balance_updates(payment_app,make_user,signed_webhook):
    actor=make_user(payment_app)
    for number in range(8):
        payment(payment_app,actor,reference=f'credit-{number}',amount=1)
    functions=[lambda n=n:signed_webhook(payment_app,reference=f'credit-{n}',amount=100).status_code for n in range(8)]
    assert race(functions)==[200]*8
    assert amounts(payment_app,actor)==(800,0)
    with payment_app.app_context():
        assert LedgerPosting.query.count()==Notification.query.count()==8
        assert report()['status']=='balanced'


def test_settlement_storage_failure_rolls_back_event_posting_balance_status_and_notification(payment_app,make_user,signed_webhook,monkeypatch):
    actor=make_user(payment_app)
    payment(payment_app,actor)
    with monkeypatch.context() as patch:
        patch.setattr('money.commit_transaction',Mock(side_effect=SQLAlchemyError('synthetic storage failure')))
        assert signed_webhook(payment_app).status_code==503
    assert amounts(payment_app,actor)==(0,0)
    with payment_app.app_context():
        assert LedgerPosting.query.count()==PaymentEvent.query.count()==Notification.query.count()==0
    assert signed_webhook(payment_app).status_code==200
    assert amounts(payment_app,actor)==(10000,0)


def test_provider_rejection_is_failed_and_delayed_authoritative_success_is_not_lost(payment_app,make_user,paystack_double,signed_webhook):
    actor=make_user(payment_app)
    paystack_double.post.return_value.json.return_value={'status':False,'message':'synthetic rejection'}
    response=payment_app.test_client().post('/api/payments/initiate',headers=actor.headers,json={'amount':100})
    assert response.status_code==502
    reference=response.json['reference']
    assert payment_status(payment_app,reference)=='failed'
    assert amounts(payment_app,actor)==(0,0)
    assert signed_webhook(payment_app,reference=reference).status_code==200
    assert amounts(payment_app,actor)==(10000,0)


def test_concurrent_same_key_initiation_makes_one_provider_request(payment_app,make_user,paystack_double):
    actor=make_user(payment_app)
    def start():
        return payment_app.test_client().post('/api/payments/initiate',headers={**actor.headers,'Idempotency-Key':'simultaneous-start'},json={'amount':100}).status_code
    statuses=race([start]*6)
    assert all(status in (200,409) for status in statuses) and 200 in statuses
    assert paystack_double.post.call_count==1
    with payment_app.app_context():
        assert Transaction.query.count()==1


def test_stripe_webhook_before_session_persistence_is_retryable(stripe_app,make_user,monkeypatch):
    from stripe import Event
    actor=make_user(stripe_app,currency='USD')
    payment(stripe_app,actor,gateway='stripe',currency='USD')
    event=Event.construct_from({'id':'evt_early','type':'checkout.session.completed','data':{'object':{'id':'cs_early','metadata':{'reference':'synthetic-payment'},'mode':'payment','payment_status':'paid','amount_total':10000,'currency':'usd'}}},'sk_test_synthetic')
    monkeypatch.setattr('payments.stripe.Webhook.construct_event',Mock(return_value=event))
    assert stripe_app.test_client().post('/api/payments/stripe/webhook',data=b'synthetic').status_code==503
    assert amounts(stripe_app,actor)==(0,0)
    with stripe_app.app_context():
        Transaction.query.one().stripe_session_id='cs_early';db.session.commit()
    assert stripe_app.test_client().post('/api/payments/stripe/webhook',data=b'synthetic').status_code==200
    assert amounts(stripe_app,actor)==(10000,0)
    with stripe_app.app_context():
        assert report()['status']=='balanced'


@pytest.mark.parametrize('revision',['634ce2db6ed6','6b8bdcb0ab1d','2044dec08b37','c7f00825a001'])
def test_populated_supported_revisions_preserve_records_and_opening_totals(app_factory,make_user,revision):
    app=app_factory(revision=revision)
    actor=make_user(app,balance=321.25)
    table='"transaction"' if revision=='634ce2db6ed6' else 'transactions'
    with app.app_context():
        db.session.execute(text(f"INSERT INTO {table}(id,user_id,reference,type,amount,currency,status,created_at) VALUES (81,:user,'preserve-id-and-time','fund',123.45,'NGN','success','2026-01-01 12:30:00')"),{'user':actor.id})
        db.session.execute(text("INSERT INTO esim_purchase(user_id,plan_id,amount,status) VALUES (:user,'old',5,'active')"),{'user':actor.id})
        db.session.commit();db.session.remove()
        upgrade(directory=app.extensions['migrate'].directory,revision='head')
        tx=Transaction.query.one()
        assert tx.id==81 and tx.amount==123.45 and tx.amount_minor==12345 and tx.currency=='NGN'
        assert str(tx.created_at)=='2026-01-01 12:30:00'
        assert tx.legacy_imported
        assert amounts(app,actor)==(32125,0)
        assert db.session.execute(text('SELECT money_review_required FROM esim_purchase')).scalar_one()==1
        assert LedgerPosting.query.one().amount_minor==32125
        assert report()['status']=='balanced'
        assert db.session.execute(text('PRAGMA foreign_key_check')).all()==[]


@pytest.mark.parametrize('problem',['duplicate','precision','negative','missing_currency'])
def test_ambiguous_conversion_stops_without_schema_or_value_loss(app_factory,make_user,problem):
    app=app_factory(revision='2044dec08b37')
    actor=make_user(app,balance=10)
    with app.app_context():
        if problem=='duplicate':
            db.session.execute(text("INSERT INTO wallet(user_id,currency,balance) VALUES (:id,'NGN',5)"),{'id':actor.id})
        else:
            sql={'precision':'UPDATE wallet SET balance=0.001','negative':'UPDATE wallet SET balance=-1','missing_currency':'UPDATE wallet SET currency=NULL'}[problem]
            db.session.execute(text(sql))
        db.session.commit()
        before=db.session.execute(text('SELECT id,user_id,currency,balance FROM wallet ORDER BY id')).all()
        db.session.remove()
        from migration_safety import money_preflight
        assert money_preflight(db.session.connection())
        db.session.remove()
        with pytest.raises(SystemExit) as rejected:
            upgrade(directory=app.extensions['migrate'].directory,revision='head')
        assert rejected.value.code == 1
        assert db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one()=='2044dec08b37'
        assert 'balance_minor' not in {c['name'] for c in inspect(db.engine).get_columns('wallet')}
        assert db.session.execute(text('SELECT id,user_id,currency,balance FROM wallet ORDER BY id')).all()==before


def process_config(app,tmp_path):
    keys=['ENVIRONMENT','TESTING','INSTANCE_PATH','UPLOAD_FOLDER','SECRET_KEY','JWT_SECRET_KEY','KYC_ENCRYPTION_KEY','PUBLIC_BASE_URL']
    config={key:app.config[key] for key in keys}
    config['SQLALCHEMY_DATABASE_URI']='sqlite:///'+str(Path(app.instance_path)/'synthetic.db').replace('\\','/')
    path=tmp_path/'worker-config.json';path.write_text(json.dumps(config))
    return path


def test_independent_processes_serialize_writes_and_retries(app,make_user,tmp_path):
    actor=make_user(app)
    wid=wallet_id(app,actor)
    config=process_config(app,tmp_path)
    root=Path(__file__).resolve().parents[1]
    gate=tmp_path/'race-gate';gate.mkdir()
    workers=[subprocess.Popen([sys.executable,'-m','tests.financial_worker',str(config),'credit',str(wid),str(gate)],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for _ in range(4)]
    try:
        try:
            deadline=time.monotonic()+20
            while len(list(gate.glob('ready-*')))<4:
                assert time.monotonic()<deadline,'Workers did not reach the race gate'
                time.sleep(0.01)
        finally:
            (gate/'go').touch()
        for worker in workers:
            stdout,stderr=worker.communicate(timeout=25)
            assert worker.returncode==0,(stdout,stderr)
    finally:
        # A failed readiness/exit assertion must not leak children or their pipes.
        for worker in workers:
            if worker.poll() is None:
                worker.kill()
            worker.communicate()
    assert amounts(app,actor)==(1000,0)  # four workers retry the SAME operation
    with app.app_context():
        assert LedgerPosting.query.count()==1
        assert report()['status']=='balanced'


def test_process_crash_after_flush_rolls_back_then_same_key_can_retry(app,make_user,tmp_path):
    actor=make_user(app)
    wid=wallet_id(app,actor)
    config=process_config(app,tmp_path)
    root=Path(__file__).resolve().parents[1]
    crashed=subprocess.run([sys.executable,'-m','tests.financial_worker',str(config),'crash',str(wid)],cwd=root,capture_output=True,text=True,timeout=25)
    assert crashed.returncode==73,crashed.stderr
    assert amounts(app,actor)==(0,0)
    retry=subprocess.run([sys.executable,'-m','tests.financial_worker',str(config),'credit',str(wid)],cwd=root,capture_output=True,text=True,timeout=25)
    assert retry.returncode==0,retry.stderr
    assert amounts(app,actor)==(1000,0)
    with app.app_context():
        assert report()['status']=='balanced'


def test_conversion_totals_reconcile_separately_per_currency(app_factory,make_user):
    app=app_factory(revision='2044dec08b37')
    first=make_user(app,balance=125.50)
    second=make_user(app,balance=10.23,currency='USD')
    with app.app_context():
        db.session.remove()
        upgrade(directory=app.extensions['migrate'].directory,revision='head')
        totals=dict(db.session.execute(text('SELECT currency,sum(balance_minor) FROM wallet GROUP BY currency')).all())
        opening=dict(db.session.execute(text("SELECT currency,sum(amount_minor) FROM ledger_posting WHERE action='opening' GROUP BY currency")).all())
        assert totals==opening=={'NGN':12550,'USD':1023}
        assert amounts(app,first)==(12550,0) and amounts(app,second)==(1023,0)
        assert report()['status']=='balanced'


def test_large_exact_funding_amount_keeps_minor_units_in_provider_payload(payment_app,make_user,paystack_double,signed_webhook):
    actor=make_user(payment_app)
    response=payment_app.test_client().post('/api/payments/initiate',headers=actor.headers,json={'amount':'89999999999999.99'})
    assert response.status_code==200
    assert paystack_double.post.call_args.kwargs['json']['amount']==8_999_999_999_999_999
    assert signed_webhook(payment_app,reference=response.json['reference'],amount=8_999_999_999_999_999).status_code==200
    wallet=payment_app.test_client().get('/api/wallet',headers=actor.headers).json
    assert wallet['balance']=='89999999999999.99' and wallet['balance_minor']=='8999999999999999'
    with payment_app.app_context():
        assert report()['status']=='balanced'
        from migration_safety import money_preflight
        assert money_preflight(db.session.connection())==[]
