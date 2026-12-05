"""Reserved external refunds and linked purchase credits with durable recovery."""
import uuid
import json
import click
from flask import current_app,request
from flask_jwt_extended import jwt_required
from sqlalchemy import select,func,or_
from models import Refund,RefundJob,EsimOrder,Transaction,LedgerPosting,Wallet,Notification
from extensions import db
from money import atomic,reserve,finish_reservation,post,wallet_for,sync_legacy,integer
from payment_values import minor_units,major_units
from gateway_refunds import RefundResult,FixtureRefundProvider
from esim_providers import Result
import accounts
import account_security as security
import orders


def configure(app):
    app.extensions['refund_provider']=FixtureRefundProvider() if app.config['REFUND_PROVIDER_MODE']=='fixture' else None


def serialize(row):
    original=db.session.get(Transaction,row.transaction_id) if row.transaction_id else None
    return {'reference':row.reference,'kind':row.kind,'order_reference':row.order_reference,'payment_reference':original.reference if original else None,'state':row.state,'amount':format(major_units(row.amount_minor,row.currency),'.2f'),'amount_minor':str(row.amount_minor),'currency':row.currency,'created_at':row.created_at,'last_error':row.last_error}


@orders.controlled
def request_refund():
    if not current_app.config['PAYMENT_REFUNDS_ENABLED']:return {'error':'Refund operations are unavailable'},503
    body=request.get_json(silent=True)
    if not isinstance(body,dict) or body.get('kind') not in ('purchase_wallet','external_payment') or not isinstance(body.get('reason'),str) or not body['reason'].strip() or len(body['reason'])>500:raise ValueError()
    kind=body['kind'];amount=minor_units(body.get('amount'),'NGN');integer(amount)
    if kind=='purchase_wallet' and orders.provider() is None or kind=='external_payment' and current_app.extensions['refund_provider'] is None:return {'error':'Refund provider is unavailable'},503
    with atomic() as session:
        admin=accounts.actor(session,True)
        key=orders.key_for('refund',admin.id)
        previous=session.scalar(select(Refund).where(Refund.idempotency_key==key))
        if previous:
            target=previous.order_reference if kind=='purchase_wallet' else session.get(Transaction,previous.transaction_id).reference if previous.transaction_id else None
            if previous.kind!=kind or target!=body.get('reference') or previous.amount_minor!=amount:return {'error':'Idempotency key reused with different refund terms'},409
            return serialize(previous),200
        if kind=='purchase_wallet':
            order=session.get(EsimOrder,body.get('reference'))
            if order is None:return {'error':'Order not found'},404
            if order.snapshot['provider']!=orders.provider().name:return {'error':'The original provider must be configured to reconcile cancellation'},409
            if order.state not in ('succeeded','refund_pending','partially_refunded'):return {'error':'Delivery must be reconciled before a purchase refund'},409
            used=session.scalar(select(func.coalesce(func.sum(Refund.amount_minor),0)).where(Refund.order_reference==order.reference,Refund.state!='failed'))
            if used+amount>order.amount_minor:return {'error':'Refund exceeds the unrefunded purchase amount'},409
            wallet=session.get(Wallet,order.wallet_id);transaction=None
            original=session.scalar(select(LedgerPosting).where(LedgerPosting.operation_key=='capture:'+order.reference))
            if original is None:return {'error':'Capture posting requires review'},409
            if session.scalar(select(LedgerPosting.id).where(LedgerPosting.reverses_id==original.id)):return {'error':'Purchase already reversed'},409
            order.state='refund_pending'
        else:
            transaction=session.scalar(select(Transaction).where(Transaction.reference==body.get('reference')))
            if transaction is None:return {'error':'Payment not found'},404
            if transaction.type!='fund' or transaction.gateway!='paystack' or transaction.status!='success' or transaction.currency!='NGN':return {'error':'Only settled NGN Paystack funding can be externally refunded'},409
            original=session.scalar(select(LedgerPosting).where(LedgerPosting.operation_key==f'payment:{transaction.id}'))
            if original is None or original.amount_minor!=transaction.amount_minor:return {'error':'Payment posting requires review'},409
            if session.scalar(select(LedgerPosting.id).where(LedgerPosting.reverses_id==original.id)):return {'error':'Payment already reversed'},409
            used=session.scalar(select(func.coalesce(func.sum(Refund.amount_minor),0)).where(Refund.transaction_id==transaction.id,Refund.state!='failed'))
            if used+amount>transaction.amount_minor:return {'error':'Refund exceeds the original paid amount'},409
            wallets=session.scalars(select(Wallet).where(Wallet.user_id==transaction.user_id,Wallet.currency=='NGN')).all()
            if len(wallets)!=1:return {'error':'Wallet requires review'},409
            wallet=wallets[0];order=None
        reference='fxp_'+uuid.uuid4().hex
        row=Refund(reference=reference,kind=kind,order_reference=order.reference if order else None,transaction_id=transaction.id if transaction else None,user_id=wallet.user_id,wallet_id=wallet.id,amount_minor=amount,currency='NGN',idempotency_key=key,requested_by=admin.id,reason=body['reason'].strip(),state='pending',created_at=security.now())
        if kind=='external_payment':reserve(session,wallet.id,amount,'NGN',reference)
        session.add(row);session.flush();session.add(RefundJob(refund_reference=reference,state='ready'))
        accounts.audit(session,admin.id,'REFUND_REQUESTED',wallet.user_id,reference+' '+kind)
    return serialize(row),202


def claim():
    with atomic() as session:
        job=session.scalar(select(RefundJob).where(RefundJob.state!='done',RefundJob.not_before<=security.now(),or_(RefundJob.lease_until<=security.now(),RefundJob.lease_token.is_(None))).order_by(RefundJob.id))
        if job is None:return None
        row=session.get(Refund,job.refund_reference)
        if row.state in ('succeeded','failed'):job.state='done';return None
        if row.order_reference:
            other=session.scalar(select(RefundJob.id).join(Refund,Refund.reference==RefundJob.refund_reference).where(Refund.order_reference==row.order_reference,RefundJob.id!=job.id,RefundJob.state=='running',RefundJob.lease_until>security.now()))
            if other is not None:return None
        token=uuid.uuid4().hex;submitted=job.submitted
        job.state='running';job.lease_token=token;job.lease_until=security.now()+60;job.attempts+=1;job.submitted=True
        order=session.get(EsimOrder,row.order_reference) if row.order_reference else None
        transaction=session.get(Transaction,row.transaction_id) if row.transaction_id else None
        return {'reference':row.reference,'kind':row.kind,'token':token,'submitted':submitted,'amount_minor':row.amount_minor,'currency':row.currency,
                'transaction_reference':transaction.reference if transaction else None,'order_reference':order.reference if order else None,
                'provider_order_id':order.provider_order_id if order else None,'provider_profile_id':order.provider_profile_id if order else None,'snapshot':dict(order.snapshot) if order else None}


def wallet_credit(session,row,order):
    original=session.scalar(select(LedgerPosting).where(LedgerPosting.operation_key=='capture:'+order.reference))
    if original is None:raise ValueError('Missing original capture')
    wallet=wallet_for(session,row.wallet_id)
    entry,created=post(session,'purchase-refund:'+row.reference,original.credit_account,f'wallet:{wallet.id}:available',row.amount_minor,row.currency,wallet_id=wallet.id,action='purchase_refund',compensates=original.id)
    if created:
        integer(wallet.balance_minor+row.amount_minor,positive=False);wallet.balance_minor+=row.amount_minor;sync_legacy(wallet)


def recompute_order(session,order):
    session.flush()
    refunded=session.scalar(select(func.coalesce(func.sum(Refund.amount_minor),0)).where(Refund.order_reference==order.reference,Refund.state=='succeeded'))
    pending=session.scalar(select(Refund.reference).where(Refund.order_reference==order.reference,Refund.state.in_(['pending','processing','unknown'])))
    order.state='refund_pending' if pending else 'refunded' if refunded==order.amount_minor else 'partially_refunded' if refunded else 'succeeded'


def apply_result(work,result):
    with atomic() as session:
        job=session.scalar(select(RefundJob).where(RefundJob.refund_reference==work['reference']))
        if job is None or job.lease_token!=work['token'] or job.state=='done':return 'stale_lease'
        row=session.get(Refund,work['reference'])
        job.lease_token=None;job.lease_until=0;job.not_before=security.now()+30;job.state='pending'
        order=session.get(EsimOrder,row.order_reference) if row.order_reference else None
        if row.kind=='external_payment':
            transaction=session.get(Transaction,row.transaction_id)
            valid=isinstance(result,RefundResult) and result.reference==row.reference and result.transaction_reference==transaction.reference and type(result.amount_minor) is int and result.amount_minor==row.amount_minor and result.currency==row.currency
            if not valid:row.state='unknown';row.last_error='refund_evidence_mismatch';return row.state
            if result.provider_id:
                if row.provider_refund_id and row.provider_refund_id!=result.provider_id:row.state='unknown';row.last_error='refund_identity_mismatch';return row.state
                row.provider_refund_id=result.provider_id
            if result.outcome=='processed' and row.provider_refund_id:
                original=session.scalar(select(LedgerPosting).where(LedgerPosting.operation_key==f'payment:{row.transaction_id}'))
                finish_reservation(session,row.reference,'capture',destination='clearing:paystack:NGN',posting_action='external_refund',compensates=original.id)
                row.state='succeeded'
            elif result.outcome=='failed':
                finish_reservation(session,row.reference,'release');row.state='failed'
            else:row.state='processing' if result.outcome=='processing' else 'unknown'
        else:
            valid=isinstance(result,Result) and result.client_reference==order.reference and result.order_id==order.provider_order_id and result.profile_id==order.provider_profile_id
            if not valid:row.state='unknown';row.last_error='cancellation_evidence_mismatch';return row.state
            if result.outcome=='cancelled':
                wallet_credit(session,row,order);row.state='succeeded';order.provider_status='cancelled'
                order.cancelled_cost_units=result.cost_units if type(result.cost_units) is int and 0<=result.cost_units<=9_000_000_000_000_000 else None
            elif result.outcome=='rejected':row.state='failed'
            else:row.state='unknown';row.last_error='cancellation_uncertain'
        if row.state in ('succeeded','failed'):
            job.state='done';row.completed_at=security.now();row.last_error=None
            session.add(Notification(user_id=row.user_id,title='Refund '+row.state,message=row.reference+(' was confirmed.' if row.state=='succeeded' else ' failed; any held funds were released.'),type='wallet'))
            accounts.audit(session,row.requested_by,'REFUND_'+row.state.upper(),row.user_id,row.reference+' '+row.kind)
        if order:recompute_order(session,order)
        return row.state


def run_one():
    if not current_app.config['PAYMENT_REFUNDS_ENABLED']:return {'status':'disabled'}
    work=claim()
    if work is None:return {'status':'idle'}
    try:
        if work['kind']=='external_payment':
            adapter=current_app.extensions.get('refund_provider')
            if adapter is None:raise ValueError()
            args=(work['reference'],work['transaction_reference'],work['amount_minor'],work['currency'])
            result=adapter.lookup(*args)
            if result.outcome=='not_found' and adapter.idempotent_create:result=adapter.create(*args)
        else:
            adapter=orders.provider()
            if adapter is None or adapter.name!=work['snapshot']['provider']:raise ValueError()
            result=adapter.lookup(work['order_reference'],work['provider_order_id'],work['snapshot'])
            if result.outcome=='ready':
                if work['submitted']:
                    result=Result('unknown',work['order_reference'],work['provider_order_id'],work['provider_profile_id'],code='cancellation_requires_review')
                else:result=adapter.cancel(work['order_reference'],work['provider_order_id'],work['provider_profile_id'],work['snapshot'])
    except Exception:
        result=None
    return {'reference':work['reference'],'status':apply_result(work,result)}


def wake(reference):
    if not isinstance(reference,str):return
    with atomic() as session:
        job=session.scalar(select(RefundJob).where(RefundJob.refund_reference==reference,RefundJob.state!='done'))
        if job:job.not_before=0


def register(app):
    @app.route('/api/admin/refunds',methods=['POST'])
    @jwt_required()
    def new_refund():return request_refund()

    @app.route('/api/refunds')
    @jwt_required()
    @orders.controlled
    def list_refunds():
        user=accounts.actor(db.session)
        return [serialize(row) for row in db.session.scalars(select(Refund).where(Refund.user_id==user.id).order_by(Refund.created_at.desc(),Refund.reference.desc()).limit(100))]

    @app.route('/api/admin/refunds')
    @jwt_required()
    @orders.controlled
    def admin_refunds():
        accounts.actor(db.session,True)
        return [serialize(row) for row in db.session.scalars(select(Refund).order_by(Refund.created_at.desc(),Refund.reference.desc()).limit(100))]

    @app.cli.command('work-refunds')
    @click.option('--limit',type=click.IntRange(1,100),default=10)
    def work_refunds(limit):
        from operations import record_job
        results=[]
        for _ in range(limit):
            result=run_one();results.append(result)
            record_job('refunds',result)
            if result['status'] in ('idle','disabled'):break
        click.echo(json.dumps(results))
