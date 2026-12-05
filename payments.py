"""Provider boundaries and one durable, idempotent payment settlement path."""
import hashlib
import hmac
import json
import uuid
from functools import wraps
from urllib.parse import quote
import requests
import stripe
from flask import current_app, request
from flask_jwt_extended import get_jwt_identity,get_jwt,get_jwt_request_location
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from extensions import db
from models import User, Wallet, Transaction, PaymentEvent, Notification
from money import atomic, credit, MoneyError
from payment_values import minor_units, major_units


class PaymentError(ValueError):
    def __init__(self, message, status=400, code='PAYMENT_REJECTED', reference=None):
        self.message, self.status, self.code = message, status, code
        self.reference = reference


def controlled(function):
    @wraps(function)
    def call(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except PaymentError as error:
            body={'error':error.message,'code':error.code}
            if error.reference:
                body['reference']=error.reference
            return body, error.status
        except MoneyError:
            return {'error':'Financial records require review','code':'MONEY_REVIEW_REQUIRED'}, 409
        except SQLAlchemyError:
            db.session.rollback()
            return {'error':'Payment could not be recorded; retry with the same reference/key','code':'STORAGE_UNAVAILABLE'}, 503
    return call


def owned_payment(session, reference, gateway, user_id=None):
    if user_id is not None:
        caller=session.get(User,user_id)
        if caller is None or caller.account_state!='active' or caller.session_version!=get_jwt().get('sv'):
            raise PaymentError('Session expired or revoked',401)
    tx = session.scalar(select(Transaction).where(Transaction.reference == reference))
    if tx is None:
        raise PaymentError('Transaction not found',404)
    if user_id is not None and tx.user_id != user_id:
        raise PaymentError('Forbidden',403)
    if tx.type != 'fund' or tx.gateway != gateway:
        raise PaymentError('Not a funding transaction for this gateway')
    wallets = session.scalars(select(Wallet).where(Wallet.user_id==tx.user_id)).all()
    if len(wallets) != 1 or wallets[0].currency != tx.currency:
        raise PaymentError('Wallet requires review',409,'WALLET_REVIEW_REQUIRED')
    if type(tx.amount_minor) is not int or tx.amount_minor <= 0:
        raise PaymentError('Transaction amount requires review',409)
    return tx, wallets[0]


def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def settle(gateway, evidence, event_key, *, user_id=None):
    """Only validated provider evidence enters here; recheck all local terms under lock."""
    fingerprint = digest(evidence)
    reference = evidence.get('reference')
    with atomic() as session:
        previous = session.scalar(select(PaymentEvent).where(PaymentEvent.gateway==gateway,PaymentEvent.event_key==event_key))
        if previous:
            if previous.payload_digest != fingerprint:
                # Do not overwrite the original evidence; retain a collision report.
                collision_key = 'collision:' + digest({'key':event_key,'digest':fingerprint})
                if not session.scalar(select(PaymentEvent).where(PaymentEvent.gateway==gateway,PaymentEvent.event_key==collision_key)):
                    session.add(PaymentEvent(gateway=gateway,event_key=collision_key,payload_digest=fingerprint,reference=reference,outcome='event_key_conflict'))
                return {'error':'Provider event identifier conflict'},409
            if previous.outcome in ('settled','duplicate'):
                return {'success':True,'already_verified':True},200
            if previous.outcome != 'SESSION_NOT_RECORDED':
                return {'error':'Provider evidence requires review','code':previous.outcome},400
        event = previous or PaymentEvent(gateway=gateway,event_key=event_key,payload_digest=fingerprint,reference=reference,outcome='received')
        if previous is None:
            session.add(event)
        try:
            tx,wallet = owned_payment(session,reference,gateway,user_id)
            if type(evidence.get('amount')) is not int or evidence.get('amount') != tx.amount_minor or evidence.get('currency') != tx.currency or evidence.get('status') != 'success':
                raise PaymentError('Payment details do not match the funding request',400,'PAYMENT_MISMATCH')
            if gateway == 'stripe':
                if not tx.stripe_session_id:
                    raise PaymentError('Stripe session is not recorded yet; retry delivery',503,'SESSION_NOT_RECORDED')
                if evidence.get('session_id') != tx.stripe_session_id:
                    raise PaymentError('Stripe session requires reconciliation',409,'SESSION_MISMATCH')
            if tx.status == 'success':
                event.outcome='duplicate'
                return {'success':True,'already_verified':True},200
            if tx.status not in ('pending','unknown','failed'):
                raise PaymentError('Transaction requires review',409)
        except PaymentError as error:
            event.outcome=error.code
            return {'error':error.message,'code':error.code},error.status
        credit(session,wallet.id,tx.amount_minor,tx.currency,f'payment:{tx.id}',source='clearing:'+gateway)
        tx.status='success'
        tx.last_error=None
        event.outcome='settled'
        session.add(Notification(user_id=tx.user_id,title='Wallet Funded',message=f'{tx.currency} {major_units(tx.amount_minor,tx.currency):.2f} credited successfully.',type='wallet'))
        return {'success':True},200


def save_initiation(reference, *, status=None, error=None, checkout=None, session_id=None):
    with atomic() as session:
        tx=session.scalar(select(Transaction).where(Transaction.reference==reference))
        if tx.status != 'success':
            if status:
                tx.status=status
            tx.last_error=error
        if checkout:
            tx.checkout_url=checkout
        if session_id:
            tx.stripe_session_id=session_id


@controlled
def initiate(gateway):
    body=request.get_json(silent=True)
    if not isinstance(body,dict):
        raise PaymentError('A JSON object is required')
    raw_key=request.headers.get('Idempotency-Key')
    if raw_key is not None and (not raw_key.strip() or len(raw_key)>100):
        raise PaymentError('A valid Idempotency-Key is required')
    user_id=int(get_jwt_identity())
    key=digest({'user':user_id,'gateway':gateway,'key':raw_key or str(uuid.uuid4())})
    with atomic() as session:
        user=session.get(User,user_id)
        import accounts
        if user is None or user.session_version!=get_jwt().get('sv') or not accounts.approved(session,user):
            raise PaymentError('Verified email, current session and approved KYC are required',403)
        wallets=session.scalars(select(Wallet).where(Wallet.user_id==user_id)).all()
        if user is None or len(wallets)!=1 or user.currency!=wallets[0].currency:
            raise PaymentError('Wallet requires review',409,'WALLET_REVIEW_REQUIRED')
        wallet=wallets[0]
        if not user.kyc_completed:
            raise PaymentError('KYC approval required',403)
        currency=wallet.currency
        if gateway=='paystack' and currency!='NGN':
            raise PaymentError('Paystack launch funding supports NGN only')
        try:
            amount=minor_units(body.get('amount'),currency)
            if amount<=0:
                raise ValueError()
        except ValueError:
            raise PaymentError('A positive exact amount is required') from None
        prior=session.scalar(select(Transaction).where(Transaction.initiation_key==key))
        if prior:
            if prior.amount_minor!=amount or prior.currency!=currency:
                raise PaymentError('Idempotency key reused with different terms',409)
            if prior.checkout_url and prior.status=='pending':
                return {'checkout_url':prior.checkout_url,'reference':prior.reference,'reused':True}
            return {'reference':prior.reference,'status':prior.status,'error':'Existing payment requires confirmation; do not create a replacement'},409
        reference=str(uuid.uuid4())
        email=user.email
        session.add(Transaction(user_id=user_id,reference=reference,gateway=gateway,type='fund',currency=currency,amount=float(major_units(amount,currency)),amount_minor=amount,status='pending',initiation_key=key,last_error='initiation_in_progress'))
    # Committed intent survives timeout/crash; no database lock held over I/O.
    if gateway=='paystack':
        try:
            response=requests.post('https://api.paystack.co/transaction/initialize',json={'email':email,'amount':amount,'currency':currency,'reference':reference,'callback_url':f"{current_app.config['PUBLIC_BASE_URL']}/fund-wallet?reference={reference}"},headers={'Authorization':f"Bearer {current_app.config['PAYSTACK_SECRET_KEY']}",'Content-Type':'application/json'},timeout=10)
            response.raise_for_status()
            data=response.json()
        except (requests.RequestException,ValueError):
            save_initiation(reference,status='unknown',error='provider_unavailable')
            raise PaymentError('Checkout is temporarily unavailable; retain this payment reference',502,'PROVIDER_UNAVAILABLE',reference) from None
        if isinstance(data,dict) and data.get('status') is False:
            save_initiation(reference,status='failed',error='provider_rejected')
            raise PaymentError('Checkout was rejected',502,'PROVIDER_REJECTED',reference)
        checkout=data.get('data',{}).get('authorization_url') if isinstance(data,dict) and data.get('status') is True and isinstance(data.get('data'),dict) else None
        session_id=None
    else:
        try:
            result=stripe.checkout.Session.create(api_key=current_app.config['STRIPE_SECRET_KEY'],idempotency_key=reference,payment_method_types=['card'],mode='payment',customer_email=email,line_items=[{'price_data':{'currency':currency.lower(),'product_data':{'name':'Wallet Funding'},'unit_amount':amount},'quantity':1}],success_url=f"{current_app.config['PUBLIC_BASE_URL']}/fund-wallet?session_id={{CHECKOUT_SESSION_ID}}",cancel_url=f"{current_app.config['PUBLIC_BASE_URL']}/fund-wallet",metadata={'reference':reference})
        except stripe.StripeError:
            save_initiation(reference,status='unknown',error='provider_unavailable')
            raise PaymentError('Checkout is temporarily unavailable',502,'PROVIDER_UNAVAILABLE',reference) from None
        session_id=getattr(result,'id',None)
        checkout=getattr(result,'url',None)
        if not isinstance(session_id,str) or not session_id or len(session_id)>255:
            checkout=None
    if not isinstance(checkout,str) or not checkout.startswith('https://') or len(checkout)>2048:
        save_initiation(reference,status='unknown',error='provider_response_invalid')
        raise PaymentError('Invalid checkout response',502,'PROVIDER_RESPONSE_INVALID',reference)
    save_initiation(reference,checkout=checkout,session_id=session_id)
    return {'checkout_url':checkout,'reference':reference}


@controlled
def verify():
    if get_jwt_request_location()=='cookies' and not hmac.compare_digest(request.headers.get('X-CSRF-TOKEN',''),get_jwt().get('csrf','')):
        raise PaymentError('CSRF token required',401)
    reference=request.args.get('reference','')
    if not reference or len(reference)>120:
        raise PaymentError('A valid reference is required')
    try:
        user_id=int(get_jwt_identity())
    except (TypeError,ValueError):
        raise PaymentError('Unauthorized',401) from None
    if not db.session.get(User,user_id):
        raise PaymentError('Unauthorized',401)
    tx,wallet=owned_payment(db.session,reference,'paystack',user_id)
    if tx.status=='success':
        return {'success':True,'already_verified':True}
    if tx.status not in ('pending','unknown'):
        raise PaymentError('Transaction requires review',409)
    db.session.rollback()  # End read snapshot before provider I/O and serialized settlement.
    try:
        response=requests.get('https://api.paystack.co/transaction/verify/'+quote(reference,safe=''),headers={'Authorization':f"Bearer {current_app.config['PAYSTACK_SECRET_KEY']}"},timeout=10)
        response.raise_for_status()
        data=response.json()
    except requests.RequestException:
        raise PaymentError('Payment verification is temporarily unavailable',502,'PROVIDER_UNAVAILABLE') from None
    except ValueError:
        raise PaymentError('Invalid payment verification response',502,'PROVIDER_RESPONSE_INVALID') from None
    result=data.get('data') if isinstance(data,dict) and data.get('status') is True else None
    if not isinstance(result,dict) or any(not isinstance(result.get(k),str) for k in ('reference','currency','status')) or type(result.get('amount')) is not int:
        raise PaymentError('Invalid payment verification response',502,'PROVIDER_RESPONSE_INVALID')
    if result['reference']!=reference or result['status']!='success':
        raise PaymentError('Payment not successful or reference mismatch')
    evidence={k:result[k] for k in ('reference','currency','status','amount')}
    return settle('paystack',evidence,'verify:'+digest(evidence),user_id=user_id)


@controlled
def paystack_webhook():
    raw=request.get_data()
    expected=hmac.new(current_app.config['PAYSTACK_SECRET_KEY'].encode(),raw,hashlib.sha512).hexdigest()
    if not hmac.compare_digest(request.headers.get('X-Paystack-Signature',''),expected):
        return '',403
    body=request.get_json(silent=True)
    if not isinstance(body,dict):
        raise PaymentError('Invalid webhook')
    if body.get('event') in ('refund.pending','refund.processing','refund.needs-attention','refund.failed','refund.processed'):
        data=body.get('data')
        if isinstance(data,dict):
            from refunds import wake
            wake(data.get('reference'))
        # Signed notifications only wake the job. Exact authoritative refund
        # receipts are queried before any cash movement is posted.
        return '',200
    if body.get('event')!='charge.success':
        return '',200
    data=body.get('data')
    if not isinstance(data,dict) or not isinstance(data.get('reference'),str) or len(data['reference'])>120 or type(data.get('amount')) is not int or not isinstance(data.get('currency'),str) or data.get('status','success')!='success':
        raise PaymentError('Invalid webhook payment details')
    evidence={'reference':data['reference'],'amount':data['amount'],'currency':data['currency'],'status':'success'}
    event_key='charge:'+str(data['id']) if type(data.get('id')) in (str,int) else 'charge:'+digest(evidence)
    return settle('paystack',evidence,event_key[:200])


@controlled
def stripe_webhook():
    try:
        event=stripe.Webhook.construct_event(request.data,request.headers.get('Stripe-Signature'),current_app.config['STRIPE_WEBHOOK_SECRET'])
    except (ValueError,stripe.StripeError):
        return '',400
    if not isinstance(event,dict) or event.get('type') not in ('checkout.session.completed','checkout.session.async_payment_succeeded'):
        return '',200
    data=event.get('data',{}).get('object',{}) if isinstance(event.get('data'),dict) else {}
    metadata=data.get('metadata') if isinstance(data,dict) else None
    if not isinstance(metadata,dict) or not isinstance(metadata.get('reference'),str) or not isinstance(data.get('id'),str) or data.get('payment_status')!='paid' or data.get('mode')!='payment' or type(data.get('amount_total')) is not int or not isinstance(data.get('currency'),str):
        raise PaymentError('Stripe payment is not confirmed paid or is malformed')
    evidence={'reference':metadata['reference'],'session_id':data['id'],'amount':data['amount_total'],'currency':data['currency'].upper(),'status':'success'}
    return settle('stripe',evidence,'event:'+str(event.get('id') or digest(evidence)))
