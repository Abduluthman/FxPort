"""Revocable browser cookies, durable throttles and one-use email challenges."""
from datetime import timedelta
import hashlib
import json
import secrets
import time
from pathlib import Path
import re
import click
from cryptography.fernet import Fernet
from flask import current_app, request, jsonify
from flask_jwt_extended import create_access_token, set_access_cookies, unset_jwt_cookies
from sqlalchemy import select,delete,func
from extensions import db,jwt
from models import User,AccountToken,AuthThrottle,MailOutbox
from money import atomic


def now():return int(time.time())
def fingerprint(value):return hashlib.sha256(value.encode()).hexdigest()


class MemoryMailbox:
    def __init__(self):self.messages={}
    def send(self,message_id,payload):self.messages.setdefault(message_id,payload)


def configure(app):
    app.config.update(JWT_TOKEN_LOCATION=['cookies','headers'],JWT_COOKIE_CSRF_PROTECT=True,
                      JWT_COOKIE_SECURE=app.config['ENVIRONMENT']=='production',JWT_COOKIE_SAMESITE='Lax',
                      JWT_SESSION_COOKIE=True,JWT_ACCESS_TOKEN_EXPIRES=timedelta(minutes=30),
                      MAX_CONTENT_LENGTH=6*1024*1024,MAX_FORM_MEMORY_SIZE=256*1024)
    primary=app.config.get('KYC_KEY_ID','primary')
    app.config['KYC_KEY_ID']=primary
    app.extensions['document_keys']={'legacy':app.extensions['kyc_fernet'],primary:app.extensions['kyc_fernet']}
    for key_id,value in app.config.get('KYC_DECRYPTION_KEYS',{}).items():
        app.extensions['document_keys'][key_id]=Fernet(value.encode() if isinstance(value,str) else value)
    app.extensions['document_keys'][primary]=app.extensions['kyc_fernet']
    app.extensions['mail_adapter']=MemoryMailbox() if app.testing else None

    @jwt.token_in_blocklist_loader
    def revoked(header,payload):
        try:user=db.session.get(User,int(payload['sub']))
        except (ValueError,TypeError,KeyError):return True
        return user is None or user.account_state!='active' or payload.get('sv')!=user.session_version

    @jwt.revoked_token_loader
    def revoked_response(header,payload):return {'error':'Session expired or revoked','code':'SESSION_EXPIRED'},401

    @app.before_request
    def browser_origin():
        # Login/register/challenge POSTs also reject cross-origin browser requests.
        if request.path.startswith('/api/auth/') and request.method not in ('GET','HEAD','OPTIONS'):
            origin=request.headers.get('Origin')
            if origin and origin.rstrip('/')!=app.config['PUBLIC_BASE_URL']:
                return {'error':'Cross-origin request rejected'},403

    @app.after_request
    def private_headers(response):
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['X-Frame-Options']='DENY'
        if request.path.startswith('/api/'):
            response.headers['Cache-Control']='no-store'
        return response

    @app.errorhandler(413)
    def too_large(error):return {'error':'Upload exceeds the 6 MiB request limit'},413

    @app.cli.command('deliver-account-mail')
    def deliver_mail():
        """Retry durable mail via the explicitly configured adapter (test sink by default)."""
        result=dispatch_mail()
        click.echo(json.dumps(result))
        if result['pending']:raise click.exceptions.Exit(2)

    @app.cli.command('cleanup-auth-throttles')
    @click.option('--apply',is_flag=True)
    def cleanup_throttles(apply):
        expired=list(db.session.scalars(select(AuthThrottle.key).where(AuthThrottle.window_start<now()-THROTTLE_TTL).limit(500)))
        removed=0
        if apply and expired:
            with atomic() as session:removed=session.execute(delete(AuthThrottle).where(AuthThrottle.key.in_(expired),AuthThrottle.window_start<now()-THROTTLE_TTL)).rowcount
        click.echo(json.dumps({'eligible':len(expired),'removed':removed,'batch_limit':500,'dry_run':not apply}))

    @app.cli.command('cleanup-staged-documents')
    @click.option('--apply',is_flag=True,help='Remove only unreferenced opaque files older than 24 hours; default is a dry run.')
    def cleanup_documents(apply):
        """Recover abandoned new-upload staging without touching legacy/referenced files."""
        from models import KycSubmission
        from document_storage import path_for
        count=0
        with atomic() as session:
            references=set()
            values=list(session.scalars(select(User.kyc_document_file)))+list(session.scalars(select(KycSubmission.document_path)))
            for value in values:
                if value:
                    try:references.add(path_for(value))
                    except ValueError:pass
            for path in Path(app.config['UPLOAD_FOLDER']).iterdir():
                if path.is_symlink() or not path.is_file() or not re.fullmatch(r'd-[0-9a-f]{24}\.(tmp|enc)',path.name):continue
                if path.resolve() in references or path.stat().st_mtime>now()-86400:continue
                count+=1
                if apply:path.unlink()
        click.echo(json.dumps({'eligible_unreferenced_files':count,'removed':count if apply else 0,'dry_run':not apply}))


def response_session(user,status=200):
    response=jsonify({'success':True,'role':user.role,'email_verified':user.email_verified,'kyc_completed':user.kyc_completed})
    response.status_code=status
    set_access_cookies(response,create_access_token(identity=str(user.id),additional_claims={'sv':user.session_version}))
    return response


def clear_session(body=None):
    response=jsonify(body or {'success':True})
    unset_jwt_cookies(response)
    return response


THROTTLE_TTL=172800
MAX_THROTTLE_KEYS=20000

def throttle(scope,subject='',limit=10,window=900,ip_limit=None):
    if not 1<=window<=86400 or not 1<=limit<=1000:raise ValueError('Invalid throttle policy')
    ip_limit=limit if ip_limit is None else ip_limit
    if type(ip_limit) is not int or not 1<=ip_limit<=1000:raise ValueError('Invalid throttle policy')
    keys=[fingerprint(scope+':ip:'+str(request.remote_addr)),fingerprint(scope+':subject:'+subject)]
    stamp=now()
    with atomic() as session:
        expired=list(session.scalars(select(AuthThrottle.key).where(AuthThrottle.window_start<stamp-THROTTLE_TTL).limit(500)))
        if expired:session.execute(delete(AuthThrottle).where(AuthThrottle.key.in_(expired)))
        # Reject an exhausted IP before allocating any new subject key.
        for position,key in enumerate(keys):
            budget=ip_limit if position==0 else limit
            row=session.get(AuthThrottle,key)
            if row is None:
                if session.scalar(select(func.count()).select_from(AuthThrottle))>=MAX_THROTTLE_KEYS:return False
                row=AuthThrottle(key=key,window_start=stamp,attempts=0);session.add(row)
            if stamp-row.window_start>=window:row.window_start=stamp;row.attempts=0
            row.attempts=min(row.attempts+1,budget+1)
            if row.attempts>budget:return False
    return True


def queue_mail(session,user,purpose,payload):
    session.add(MailOutbox(user_id=user.id,purpose=purpose,encrypted_payload=current_app.extensions['kyc_fernet'].encrypt(json.dumps(payload).encode()),key_id=current_app.config['KYC_KEY_ID'],state='pending',created_at=now()))


def issue_token(session,user,purpose,target=None):
    for old in session.scalars(select(AccountToken).where(AccountToken.user_id==user.id,AccountToken.purpose==purpose,AccountToken.consumed_at.is_(None))):
        old.consumed_at=now()
    raw=secrets.token_urlsafe(32)
    target=target or user.email_normalized
    session.add(AccountToken(digest=fingerprint(raw),user_id=user.id,purpose=purpose,target_email=target,session_version=user.session_version,expires_at=now()+(1800 if purpose=='reset_password' else 86400)))
    # Fragment keeps the challenge out of web-server request/query logs.
    queue_mail(session,user,purpose,{'recipient':target,'purpose':purpose,'url':current_app.config['PUBLIC_BASE_URL']+'/account#purpose='+purpose+'&token='+raw})


def consume_token(session,raw,purpose):
    if not isinstance(raw,str) or not 32<=len(raw)<=128:raise ValueError('Invalid or expired link')
    item=session.get(AccountToken,fingerprint(raw))
    if item is None or item.purpose!=purpose or item.consumed_at is not None or item.expires_at<=now():raise ValueError('Invalid or expired link')
    user=session.get(User,item.user_id)
    if user is None or user.account_state!='active' or item.session_version!=user.session_version:raise ValueError('Invalid or expired link')
    item.consumed_at=now()
    return user,item


def dispatch_mail():
    adapter=current_app.extensions['mail_adapter']
    if adapter is None:
        return {'sent':0,'pending':db.session.query(MailOutbox).filter(MailOutbox.state!='sent').count()}
    ids=list(db.session.scalars(select(MailOutbox.id).where(MailOutbox.state!='sent').order_by(MailOutbox.id)))
    db.session.rollback()
    sent=0
    for identifier in ids:
        # No network call while holding the accounting write lock. Adapter must
        # deduplicate by durable message ID on retries after send/ack failure.
        with atomic() as session:
            row=session.get(MailOutbox,identifier)
            if row.state=='sent':continue
            row.attempts+=1
            encrypted=row.encrypted_payload
            key_id=row.key_id
            queued_at=row.created_at
        try:
            payload=json.loads(current_app.extensions['document_keys'][key_id].decrypt(encrypted))
            payload['_queued_at']=queued_at
            # Ciphertext is durable and unique across databases/restores. A row
            # number alone could collide at an external account shared by apps.
            adapter.send('fxport-mail/'+hashlib.sha256(encrypted).hexdigest(),payload)
        except Exception:
            with atomic() as session:session.get(MailOutbox,identifier).last_error='delivery_unavailable'
            continue
        with atomic() as session:
            row=session.get(MailOutbox,identifier);row.state='sent';row.last_error=None
        sent+=1
    return {'sent':sent,'pending':db.session.query(MailOutbox).filter(MailOutbox.state!='sent').count()}
