"""Currency-bound quotes, durable order intent and leased provisioning recovery."""
from functools import wraps
from io import BytesIO
import json
import uuid
import click
from cryptography.fernet import InvalidToken
from flask import current_app,request,render_template,send_file
from flask_jwt_extended import jwt_required
from sqlalchemy import select,or_
from sqlalchemy.exc import SQLAlchemyError,IntegrityError
from extensions import db
from models import EsimOffer,EsimQuote,EsimOrder,OrderJob,Transaction,Wallet,Notification
from money import atomic,reserve,finish_reservation,MoneyError,integer
from payment_values import major_units,minor_units
from esim_providers import Result,activation_payload
import accounts
import account_security as security


def controlled(function):
    @wraps(function)
    def run(*args,**kwargs):
        try:return function(*args,**kwargs)
        except accounts.AuthenticationError:return {'error':'Session expired or revoked'},401
        except PermissionError:return {'error':'Access forbidden'},403
        except MoneyError as error:
            if str(error)=='Insufficient balance or denomination mismatch':
                return {'error':'Insufficient funds. Check your available wallet balance before trying again.','code':'INSUFFICIENT_FUNDS'},400
            return {'error':'Wallet operation unavailable. Check the existing order before trying again.'},400
        except ValueError:return {'error':'Invalid order request. Review the plan and price before trying again.'},400
        except IntegrityError:return {'error':'Conflicting order terms; reuse the original reference'},409
        except SQLAlchemyError:return {'error':'Order could not be recorded; retry with the same idempotency key'},503
    return run


def provider():return current_app.extensions.get('esim_provider')
def enabled():return provider() is not None


def key_for(kind,user_id):
    raw=request.headers.get('Idempotency-Key')
    if not isinstance(raw,str) or not raw.strip() or len(raw)>100:raise ValueError('Idempotency-Key required')
    return security.fingerprint(kind+':'+str(user_id)+':'+raw)


def serialize(order):
    return {'reference':order.reference,'state':order.state,'title':order.snapshot['title'],'country':order.snapshot['country'],'amount':format(major_units(order.amount_minor,order.currency),'.2f'),'amount_minor':str(order.amount_minor),'currency':order.currency,'created_at':order.created_at,'fixture':order.snapshot['provider']=='fixture','activation_available':order.state=='succeeded' and order.encrypted_activation is not None,'receipt_reference':order.reference,'last_error':order.last_error,'customer_terms':order.snapshot.get('customer_terms')}


def snapshot(offer):
    from customer_information import fixture_terms
    return {**{name:getattr(offer,name) for name in ('provider','package_code','title','country','data_mb','duration_days','cost_units','cost_currency','cost_exponent','version')},'customer_terms':fixture_terms(offer)}


@controlled
def quote():
    if not enabled():return {'error':'eSIM ordering is unavailable'},503
    body=request.get_json(silent=True)
    if not isinstance(body,dict) or not isinstance(body.get('offer_id'),str):raise ValueError()
    with atomic() as session:
        user=accounts.actor(session)
        if not accounts.approved(session,user):return {'error':'Verified email and approved KYC are required'},403
        offer=session.get(EsimOffer,body['offer_id'])
        if offer is None or not offer.active or offer.provider!=provider().name:return {'error':'Offer unavailable'},404
        if snapshot(offer)['customer_terms'] is None:return {'error':'Reviewed plan conditions are unavailable'},503
        if offer.cost_currency!='USD' or offer.cost_exponent!=4:return {'error':'Provider cost denomination requires review'},409
        row=EsimQuote(reference=uuid.uuid4().hex,user_id=user.id,offer_id=offer.id,snapshot=snapshot(offer),amount_minor=integer(offer.sell_minor),currency='NGN',expires_at=security.now()+900)
        session.add(row)
    return {'reference':row.reference,'amount':format(major_units(row.amount_minor,'NGN'),'.2f'),'currency':'NGN','expires_at':row.expires_at,'title':offer.title,'customer_terms':row.snapshot['customer_terms']},201


@controlled
def create():
    if not enabled():return {'error':'eSIM ordering is unavailable'},503
    body=request.get_json(silent=True)
    if not isinstance(body,dict) or not isinstance(body.get('quote_reference'),str):raise ValueError()
    with atomic() as session:
        user=accounts.actor(session)
        if not accounts.approved(session,user):return {'error':'Verified email and current KYC approval are required'},403
        key=key_for('order',user.id)
        previous=session.scalar(select(EsimOrder).where(EsimOrder.idempotency_key==key))
        if previous:
            if previous.quote_reference!=body['quote_reference']:return {'error':'Idempotency key reused with different quote'},409
            return serialize(previous),200
        quote=session.get(EsimQuote,body['quote_reference'])
        if quote is None or quote.user_id!=user.id:return {'error':'Quote not found'},404
        existing=session.scalar(select(EsimOrder).where(EsimOrder.quote_reference==quote.reference))
        if existing:return {'error':'Quote already ordered','reference':existing.reference},409
        if not quote.snapshot.get('customer_terms'):return {'error':'Review a fresh quote with plan conditions'},409
        offer=session.get(EsimOffer,quote.offer_id)
        if quote.expires_at<=security.now() or not offer.active or offer.provider!=provider().name or quote.snapshot!=snapshot(offer) or quote.amount_minor!=offer.sell_minor:return {'error':'Quote expired or changed; request a new quote'},409
        wallets=session.scalars(select(Wallet).where(Wallet.user_id==user.id)).all()
        if len(wallets)!=1 or wallets[0].currency!='NGN':return {'error':'An NGN wallet is required'},409
        reference=uuid.uuid4().hex
        order=EsimOrder(reference=reference,user_id=user.id,wallet_id=wallets[0].id,quote_reference=quote.reference,idempotency_key=key,snapshot=quote.snapshot,amount_minor=quote.amount_minor,currency='NGN',state='reserved',created_at=security.now(),updated_at=security.now())
        reserve(session,order.wallet_id,order.amount_minor,'NGN',reference)
        session.add(order);session.flush()
        session.add(Transaction(reference=reference,user_id=user.id,type='purchase',gateway=order.snapshot['provider'],amount=float(major_units(order.amount_minor,'NGN')),amount_minor=order.amount_minor,currency='NGN',status='pending'))
        session.add(OrderJob(order_reference=reference,state='ready'))
    return serialize(order),202


def claim():
    with atomic() as session:
        job=session.scalar(select(OrderJob).where(OrderJob.state!='done',OrderJob.not_before<=security.now(),or_(OrderJob.lease_until<=security.now(),OrderJob.lease_token.is_(None))).order_by(OrderJob.id))
        if job is None:return None
        order=session.get(EsimOrder,job.order_reference)
        if order.state in ('succeeded','failed','refund_pending','partially_refunded','refunded'):job.state='done';return None
        token=uuid.uuid4().hex
        was_submitted=job.submitted
        job.submitted=True;job.state='running';job.lease_token=token;job.lease_until=security.now()+60;job.attempts+=1
        order.state='provisioning';order.updated_at=security.now()
        return {'reference':order.reference,'token':token,'submitted':was_submitted,'provider_order_id':order.provider_order_id,'snapshot':dict(order.snapshot)}


def apply_result(work,result):
    with atomic() as session:
        job=session.scalar(select(OrderJob).where(OrderJob.order_reference==work['reference']))
        if job is None or job.lease_token!=work['token'] or job.state=='done':return 'stale_lease'
        order=session.get(EsimOrder,work['reference'])
        tx=session.scalar(select(Transaction).where(Transaction.reference==order.reference))
        if not isinstance(result,Result) or result.client_reference!=order.reference:
            result=Result('unknown',order.reference,code='provider_identity_mismatch')
        if result.order_id:
            if not isinstance(result.order_id,str) or len(result.order_id)>120 or order.provider_order_id and order.provider_order_id!=result.order_id:
                result=Result('unknown',order.reference,code='provider_identity_mismatch')
            else:order.provider_order_id=result.order_id
        job.lease_token=None;job.lease_until=0;job.not_before=security.now()+30
        order.provider_status=result.outcome;order.updated_at=security.now()
        order.last_error=result.code
        if result.outcome=='ready':
            try:
                activation=activation_payload(result.activation)
                if not order.provider_order_id or not isinstance(result.profile_id,str) or not 1<=len(result.profile_id)<=120 or (result.cost_units is not None and (type(result.cost_units) is not int or result.cost_units!=order.snapshot['cost_units'])) or result.cost_currency!=order.snapshot['cost_currency'] or result.cost_exponent!=order.snapshot['cost_exponent']:raise ValueError()
            except ValueError:
                order.state='unknown';order.last_error='delivery_evidence_invalid';job.state='pending';return 'unknown'
            order.provider_profile_id=result.profile_id
            order.encrypted_activation=current_app.extensions['kyc_fernet'].encrypt(json.dumps(activation).encode())
            order.key_id=current_app.config['KYC_KEY_ID'];order.observed_cost_units=result.cost_units
            finish_reservation(session,order.reference,'capture')
            order.state='succeeded';tx.status='success';job.state='done'
            session.add(Notification(user_id=order.user_id,title='eSIM order ready',message='Your order '+order.reference+' is ready for installation'+(' in test fixtures only.' if order.snapshot['provider']=='fixture' else '.'),type='esim'))
        elif result.outcome in ('rejected','cancelled'):
            if result.outcome=='cancelled':order.cancelled_cost_units=result.cost_units
            finish_reservation(session,order.reference,'release');order.state='failed';tx.status='failed';job.state='done'
            session.add(Notification(user_id=order.user_id,title='eSIM order failed',message='Reserved funds for '+order.reference+' were released.',type='esim'))
        else:
            order.state='pending' if result.outcome=='pending' else 'unknown';job.state='pending'
        return order.state


def run_one():
    adapter=provider()
    if adapter is None:return {'status':'disabled'}
    work=claim()
    if work is None:return {'status':'idle'}
    if work['snapshot']['provider']!=adapter.name:
        return {'reference':work['reference'],'status':apply_result(work,Result('unknown',work['reference'],code='provider_configuration_mismatch'))}
    try:
        if work['submitted']:
            result=adapter.lookup(work['reference'],work['provider_order_id'],work['snapshot'])
            if result.outcome=='not_found' and adapter.idempotent_create:
                result=adapter.create(work['reference'],work['snapshot'])
        else:result=adapter.create(work['reference'],work['snapshot'])
    except Exception:
        result=Result('unknown',work['reference'],code='provider_unavailable')
    return {'reference':work['reference'],'status':apply_result(work,result)}


def get_owned(session,reference):
    user=accounts.actor(session)
    order=session.get(EsimOrder,reference)
    if order is None:return None,user
    if order.user_id!=user.id and user.role!='admin':raise PermissionError()
    return order,user


def register(app):
    @app.route('/orders')
    def order_page():return render_template('orders.html')

    @app.route('/admin/orders')
    def admin_order_page():return render_template('admin_orders.html')

    @app.route('/api/admin/esim/offers',methods=['POST'])
    @jwt_required()
    @controlled
    def save_offer():
        import re
        body=request.get_json(silent=True)
        if not isinstance(body,dict):raise ValueError()
        for field,limit in [('id',80),('package_code',120),('title',120)]:
            if not isinstance(body.get(field),str) or not body[field].strip() or len(body[field])>limit:raise ValueError()
        if not re.fullmatch(r'[A-Za-z0-9_-]+',body['id']) or not isinstance(body.get('country'),str) or not re.fullmatch(r'[A-Z]{2}',body['country']):raise ValueError()
        if body.get('provider') not in ('fixture','esimaccess') or type(body.get('active')) is not bool:raise ValueError()
        for field in ('data_mb','duration_days'):
            if type(body.get(field)) is not int or not 1<=body[field]<=1000000:raise ValueError()
        price=minor_units(body.get('sell_amount'),'NGN');integer(price);integer(body.get('cost_units'),positive=False)
        with atomic() as session:
            admin=accounts.actor(session,True)
            row=session.get(EsimOffer,body['id'])
            if row:
                if type(body.get('expected_version')) is not int or body['expected_version']!=row.version:return {'error':'Offer changed; reload before editing'},409
                row.version+=1
            else:row=EsimOffer(id=body['id'],version=1);session.add(row)
            for field in ('provider','package_code','title','country','data_mb','duration_days','active'):setattr(row,field,body[field])
            row.sell_minor=price;row.cost_units=body['cost_units'];row.cost_currency='USD';row.cost_exponent=4
            accounts.audit(session,admin.id,'ESIM_OFFER_REVIEWED',admin.id,'Offer '+row.id+' version '+str(row.version))
        return {'success':True,'id':row.id,'version':row.version},201

    @app.route('/api/admin/orders')
    @jwt_required()
    @controlled
    def admin_orders():
        accounts.actor(db.session,True)
        return [{**serialize(row),'user_id':row.user_id,'provider_order_id':row.provider_order_id,'expected_cost_units':str(row.snapshot['cost_units']),'observed_cost_units':str(row.observed_cost_units) if row.observed_cost_units is not None else None,'cost_currency':row.snapshot['cost_currency'],'cost_exponent':row.snapshot['cost_exponent']} for row in db.session.scalars(select(EsimOrder).order_by(EsimOrder.created_at.desc(),EsimOrder.reference.desc()).limit(100))]

    @app.route('/api/admin/orders/<reference>/reconcile',methods=['POST'])
    @jwt_required()
    @controlled
    def reconcile_order(reference):
        with atomic() as session:
            admin=accounts.actor(session,True)
            order=session.get(EsimOrder,reference)
            if order is None:return {'error':'Order not found'},404
            if order.state in ('succeeded','failed','refund_pending','partially_refunded','refunded'):return {'error':'No pending provisioning job; use the refund workflow for completed orders'},409
            job=session.scalar(select(OrderJob).where(OrderJob.order_reference==reference));job.not_before=0
            accounts.audit(session,admin.id,'ESIM_RECONCILIATION_QUEUED',order.user_id,'Order '+reference)
        return {'success':True,'message':'Status lookup queued; no replacement order was created.'},202

    @app.route('/api/esim/catalog')
    @jwt_required()
    @controlled
    def catalog():
        if not enabled():return {'error':'eSIM ordering is unavailable'},503
        rows=db.session.scalars(select(EsimOffer).where(EsimOffer.active.is_(True),EsimOffer.provider==provider().name).limit(100)).all()
        return [{'id':row.id,'title':row.title,'country':row.country,'data_mb':row.data_mb,'duration_days':row.duration_days,'amount':format(major_units(row.sell_minor,'NGN'),'.2f'),'currency':'NGN','fixture':row.provider=='fixture','customer_terms':snapshot(row)['customer_terms']} for row in rows]

    @app.get('/api/public/catalog')
    def public_catalog():
        if not enabled():return {'available':False,'offers':[],'more':False}
        if provider().name!='fixture':return {'available':False,'offers':[],'more':False}
        from customer_information import fixture_terms
        after=request.args.get('after','')
        if len(after)>80:return {'error':'Invalid catalog page'},400
        query=select(EsimOffer).where(EsimOffer.active.is_(True),EsimOffer.provider==provider().name)
        if after:query=query.where(EsimOffer.id>after)
        rows=list(db.session.scalars(query.order_by(EsimOffer.id).limit(101)))
        offers=[{'id':row.id,'title':row.title,'country':row.country,'data_mb':row.data_mb,'duration_days':row.duration_days,'amount':format(major_units(row.sell_minor,'NGN'),'.2f'),'currency':'NGN','fixture':row.provider=='fixture','customer_terms':fixture_terms(row)} for row in rows[:100] if fixture_terms(row)]
        return {'available':bool(offers),'offers':offers,'more':len(rows)>100,'next_after':rows[99].id if len(rows)>100 else None}

    @app.get('/api/orders/open')
    @jwt_required()
    @controlled
    def open_orders():
        user=accounts.actor(db.session)
        rows=list(db.session.scalars(select(EsimOrder).where(EsimOrder.user_id==user.id,EsimOrder.state.in_(['reserved','provisioning','pending','unknown','refund_pending'])).order_by(EsimOrder.created_at.desc(),EsimOrder.reference.desc()).limit(101)))
        return {'items':[serialize(row) for row in rows[:100]],'overflow':len(rows)>100}

    @app.route('/api/esim/quotes',methods=['POST'])
    @jwt_required()
    def new_quote():return quote()

    @app.route('/api/orders',methods=['POST'])
    @jwt_required()
    def new_order():return create()

    @app.route('/api/orders',methods=['GET'])
    @jwt_required()
    @controlled
    def list_orders():
        user=accounts.actor(db.session)
        return [serialize(row) for row in db.session.scalars(select(EsimOrder).where(EsimOrder.user_id==user.id).order_by(EsimOrder.created_at.desc(),EsimOrder.reference.desc()).limit(100))]

    @app.route('/api/orders/<reference>')
    @jwt_required()
    @controlled
    def order_detail(reference):
        order,user=get_owned(db.session,reference)
        if order is None:return {'error':'Order not found'},404
        return serialize(order)

    @app.route('/api/orders/intent')
    @jwt_required()
    @controlled
    def lookup_order_intent():
        # Serialize the absence check with creation; never infer failure from a stale read.
        with atomic() as session:
            user=accounts.actor(session)
            key=key_for('order',user.id)
            reference=request.headers.get('X-Quote-Reference')
            quote=session.get(EsimQuote,reference) if isinstance(reference,str) and len(reference)<=100 else None
            if quote is None or quote.user_id!=user.id:return {'error':'Quote not found'},404
            order=session.scalar(select(EsimOrder).where(EsimOrder.user_id==user.id,EsimOrder.idempotency_key==key))
            if order is not None and order.quote_reference!=quote.reference:raise ValueError()
            return {'order':serialize(order) if order is not None else None,
                    'quote_expires_at':quote.expires_at,'server_time':security.now()}


    @app.route('/api/orders/<reference>/activation')
    @app.route('/api/orders/<reference>/qr')
    @jwt_required()
    @controlled
    def activation(reference):
        with atomic() as session:
            order,user=get_owned(session,reference)
            if order is None:return {'error':'Order not found'},404
            if order.state!='succeeded' or not order.encrypted_activation:return {'error':'Activation is not available'},409
            if user.role=='admin' and order.user_id!=user.id:accounts.audit(session,user.id,'VIEWED_ESIM_ACTIVATION',order.user_id,'Order '+order.reference)
            try:data=activation_payload(json.loads(current_app.extensions['document_keys'][order.key_id].decrypt(order.encrypted_activation)))
            except (ValueError,KeyError,InvalidToken):return {'error':'Activation requires key recovery'},409
        if request.path.endswith('/qr'):
            from reportlab.graphics.barcode.qr import QrCodeWidget
            from reportlab.graphics.shapes import Drawing
            from reportlab.graphics import renderSVG
            code=QrCodeWidget(data['lpa']);drawing=Drawing(100,100);drawing.add(code)
            response=send_file(BytesIO(renderSVG.drawToString(drawing).encode()),mimetype='image/svg+xml',as_attachment=True,download_name='esim-installation.svg')
            response.headers['Content-Security-Policy']="sandbox; default-src 'none'"
            return response
        return {**data,'fixture':order.snapshot['provider']=='fixture','instructions':['Use a compatible unlocked eSIM device and an internet connection.','Add an eSIM in the device cellular/mobile settings and scan the QR code or enter the SM-DP+ address and activation code.','Follow the provider plan activation/roaming instructions; do not delete a profile during troubleshooting.']}

    @app.cli.command('work-esim-orders')
    @click.option('--limit',type=click.IntRange(1,100),default=10)
    def work_orders(limit):
        from operations import record_job
        results=[]
        for _ in range(limit):
            result=run_one();results.append(result)
            record_job('orders',result)
            if result['status'] in ('idle','disabled'):break
        click.echo(json.dumps(results))
