"""Validated accounts, versioned identity review and nondestructive lifecycle."""
from functools import wraps
from io import BytesIO
from flask import request,current_app,send_file,has_request_context
from flask_jwt_extended import get_jwt_identity,get_jwt,jwt_required
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError,SQLAlchemyError
from werkzeug.security import generate_password_hash,check_password_hash
from extensions import db
from models import User,Wallet,KycSubmission,AdminAuditLog,Notification,Transaction,Reservation,EsimPurchase,EsimOrder,Refund
from money import atomic
import identity_validation as valid
import document_storage as storage
import account_security as security
from upload_policy import UploadLimit,check_capacity
_dummy_hash=generate_password_hash('synthetic-dummy-login-'+__import__('secrets').token_hex(32))


class AuthenticationError(ValueError):pass


def controlled(function):
    @wraps(function)
    def run(*args,**kwargs):
        try:return function(*args,**kwargs)
        except UploadLimit as error:return {'error':str(error),'code':'UPLOAD_LIMIT'},429
        except AuthenticationError:return {'error':'Session expired or revoked'},401
        except PermissionError:return {'error':'Admin access required'},403
        except ValueError as error:return {'error':str(error)},400
        except IntegrityError:
            db.session.rollback();return {'error':'Account details conflict with an existing record'},409
        except SQLAlchemyError:
            db.session.rollback();return {'error':'Account action could not be recorded; try again'},503
        except OSError:return {'error':'Document storage is temporarily unavailable'},503
    return run


def latest(session,user_id):
    return session.scalar(select(KycSubmission).where(KycSubmission.user_id==user_id).order_by(KycSubmission.version.desc()))


def approved(session,user):
    item=latest(session,user.id)
    return bool(user.account_state=='active' and user.email_verified and user.kyc_completed and item and item.state=='approved')


def actor(session,admin=False):
    user=session.get(User,int(get_jwt_identity()))
    if user is None or user.account_state!='active' or user.session_version!=get_jwt().get('sv'):raise AuthenticationError('Active current session required')
    if admin and user.role!='admin':raise PermissionError('Admin access required')
    return user


def audit(session,admin_id,action,user_id,details=None):
    session.add(AdminAuditLog(admin_id=admin_id,action=action,target_user_id=user_id,details=details,ip_address=request.remote_addr if has_request_context() else None))


def note(session,user,title,message):
    session.add(Notification(user_id=user.id,title=title,message=message,type='kyc' if title.startswith('KYC') else 'account'))


def snapshot(user):
    return {key:getattr(user,key) for key in ('first_name','middle_name','last_name','dob','phone','country','kyc_document_type')}


def submission(session,user,path,media,digest):
    previous=latest(session,user.id)
    item=KycSubmission(user_id=user.id,version=1 if previous is None else previous.version+1,state='pending',document_path=path,media_type=media,key_id=current_app.config['KYC_KEY_ID'],document_digest=digest,identity_snapshot=snapshot(user),submitted_at=security.now())
    session.add(item);user.kyc_completed=False;user.kyc_document_file=path
    return item


def invalidate_kyc(session,user):
    previous=latest(session,user.id)
    user.kyc_completed=False
    session.add(KycSubmission(user_id=user.id,version=1 if previous is None else previous.version+1,state='needs_resubmission',identity_snapshot=snapshot(user),reason='Identity details changed; submit a new document',submitted_at=security.now(),key_id=current_app.config['KYC_KEY_ID']))


@controlled
def register():
    from customer_information import collection_blocked
    if collection_blocked():return {'error':'Identity collection is unavailable until the privacy notice is reviewed','code':'PRIVACY_NOT_READY'},503
    from upload_policy import admission
    with admission():return register_admitted()


def register_admitted():
    data=request.form
    address=valid.email(data.get('email'));password=valid.password(data.get('password'))
    identity=valid.identity(data)
    if data.get('currency','NGN')!='NGN':raise ValueError('New accounts use an NGN wallet')
    if not security.throttle('register',address,limit=5):return {'error':'Too many requests; try later'},429
    check_capacity()
    raw,media,digest=storage.prepare(request.files.get('kyc_document'))
    path=None
    committed=False
    try:
        path=storage.save(raw)
        with atomic() as session:
            if session.scalar(select(User.id).where(User.email_normalized==address)):
                raise ValueError('Email already exists')
            user=User(email=address,email_normalized=address,password=generate_password_hash(password),currency='NGN',display_currency='NGN',role='user',**identity)
            session.add(user);session.flush()
            session.add(Wallet(user_id=user.id,balance=0,currency='NGN'))
            submission(session,user,path,media,digest)
            security.issue_token(session,user,'verify_email')
        committed=True
        return security.response_session(user,201)
    except BaseException:
        if path and not committed:storage.discard(path)
        raise


@controlled
def login():
    data=request.get_json(silent=True)
    if not isinstance(data,dict) or not isinstance(data.get('password'),str) or len(data['password'])>128:raise ValueError('Email and password are required')
    address=valid.email(data.get('email'))
    if not security.throttle('login',address):return {'error':'Too many requests; try later'},429
    user=db.session.scalar(select(User).where(User.email_normalized==address))
    matches=check_password_hash(user.password if user else _dummy_hash,data['password'])
    if user is None or not matches or user.account_state!='active':
        return {'error':'Invalid credentials'},401
    return security.response_session(user)


@controlled
def create_user():
    data=request.get_json(silent=True)
    if not isinstance(data,dict):raise ValueError('A JSON object is required')
    address=valid.email(data.get('email'));password=valid.password(data.get('password'))
    first=valid.name(data.get('first_name'));last=valid.name(data.get('last_name'));middle=valid.name(data.get('middle_name'),True)
    country=data.get('country')
    if not isinstance(country,str) or country not in valid.COUNTRIES:raise ValueError('Choose a supported country')
    if data.get('currency','NGN')!='NGN':raise ValueError('New accounts use an NGN wallet')
    with atomic() as session:
        admin=actor(session,True)
        user=User(email=address,password=generate_password_hash(password),first_name=first,middle_name=middle,last_name=last,country=country,currency='NGN',role='user')
        session.add(user);session.flush()
        session.add(Wallet(user_id=user.id,balance=0,currency='NGN'))
        audit(session,admin.id,'CREATED_USER',user.id)
        security.issue_token(session,user,'verify_email')
    return {'success':True,'id':user.id},201


def profile_data(user):
    item=latest(db.session,user.id)
    wallets=db.session.scalars(select(Wallet).where(Wallet.user_id==user.id)).all()
    return {'id':user.id,'email':user.email,'email_verified':user.email_verified,'country':user.country,'currency':user.currency,'display_currency':user.display_currency,'wallet_currency':wallets[0].currency if len(wallets)==1 else None,'role':user.role,'account_state':user.account_state,'kyc_completed':user.kyc_completed,'kyc':{'version':item.version,'state':item.state,'reason':item.reason} if item else {'version':0,'state':'needs_resubmission','reason':None},**snapshot(user)}


@controlled
def update_profile(target_id=None):
    data=request.get_json(silent=True)
    if not isinstance(data,dict):raise ValueError('A JSON object is required')
    identity=valid.identity(data,complete=False)
    with atomic() as session:
        caller=actor(session,admin=target_id is not None)
        user=session.get(User,target_id or caller.id)
        if user is None:return {'error':'User not found'},404
        if user.account_state!='active':return {'error':'Account is not active'},409
        if 'password' in data or 'email' in data and data['email']!=user.email:
            if target_id:return {'error':'Customers must change their own email/password'},400
            return {'error':'Use the verified email-change or password-change flow'},400
        if 'currency' in data and data['currency']!=user.currency:return {'error':'Wallet denomination cannot be changed'},409
        if 'display_currency' in data:user.display_currency=valid.currency(data['display_currency'])
        changed=any(getattr(user,key)!=value for key,value in identity.items())
        for key,value in identity.items():setattr(user,key,value)
        if changed:invalidate_kyc(session,user)
        if target_id:audit(session,caller.id,'UPDATED_USER',user.id,'Identity fields changed' if changed else 'Display details updated')
    return {'success':True,'kyc_resubmission_required':changed}


@controlled
def submit_kyc():
    from customer_information import collection_blocked
    from upload_policy import admission,check_capacity
    if collection_blocked():return {'error':'Identity collection is unavailable until the privacy notice is reviewed','code':'PRIVACY_NOT_READY'},503
    user=actor(db.session)
    if not security.throttle('kyc-upload',str(user.id),limit=5,window=86400,ip_limit=50):return {'error':'Identity upload limit reached. Try later or contact support.','code':'UPLOAD_RATE_LIMIT'},429
    with admission():
        check_capacity(user.id)
        identity=valid.identity(request.form,complete=False)
        raw,media,digest=storage.prepare(request.files.get('kyc_document'))
        current=latest(db.session,user.id)
        effective={**snapshot(user),**identity}
        if current and current.state=='pending' and current.document_digest==digest and current.identity_snapshot==effective:
            return {'success':True,'version':current.version,'state':'pending','duplicate':True},200
        path=storage.save(raw)
        try:
            with atomic() as session:
                user=actor(session)
                for key,value in identity.items():setattr(user,key,value)
                valid.identity(snapshot(user))
                item=submission(session,user,path,media,digest)
                session.flush();version=item.version
                note(session,user,'KYC submitted','Your identity submission is pending review.')
        except BaseException:
            storage.discard(path);raise
        return {'success':True,'version':version,'state':'pending'},201


@controlled
def review_kyc(user_id):
    data=request.get_json(silent=True)
    if not isinstance(data,dict):raise ValueError('A JSON object is required')
    state=data.get('state')
    if 'kyc_completed' in data:
        if type(data['kyc_completed']) is not bool:raise ValueError('kyc_completed must be a Boolean')
        state='approved' if data['kyc_completed'] else 'rejected'
    if state not in ('approved','rejected') or type(data.get('version')) is not int:raise ValueError('An explicit submission version and approved/rejected decision are required')
    reason=data.get('reason','')
    if not isinstance(reason,str) or len(reason)>500 or state=='rejected' and not reason.strip():raise ValueError('A rejection reason is required (maximum 500 characters)')
    with atomic() as session:
        reviewer=actor(session,admin=True);user=session.get(User,user_id)
        if user is None:return {'error':'User not found'},404
        if reviewer.id==user.id:return {'error':'Self-review is forbidden'},403
        if user.account_state!='active':return {'error':'Account is not active'},409
        item=latest(session,user.id)
        if item is None or item.version!=data['version']:return {'error':'Submission changed; reload before reviewing'},409
        if item.state==state and item.reason==(reason.strip() or None):return {'success':True,'already_reviewed':True}
        if state=='approved':
            if item.state!='pending' or not item.document_path:return {'error':'A current pending document is required'},409
            try:storage.read(item.document_path,item.key_id)
            except (ValueError,FileNotFoundError):return {'error':'Document unavailable; cannot approve'},409
        elif item.state not in ('pending','approved'):
            return {'error':'Submission is already finalized'},409
        was_approved=item.state=='approved'
        item.state=state;item.reason=reason.strip() or None;item.reviewer_id=reviewer.id;item.reviewed_at=security.now()
        user.kyc_completed=state=='approved'
        audit(session,reviewer.id,'KYC_APPROVED' if user.kyc_completed else ('KYC_REVOKED' if was_approved else 'KYC_REJECTED'),user.id,f'Submission version {item.version}')
        note(session,user,'KYC '+state,'Your identity review is '+state+('. '+reason.strip() if reason else '.'))
    return {'success':True,'state':state}


@controlled
def document(user_id):
    reviewer=actor(db.session,admin=True)
    user=db.session.get(User,user_id)
    if user is None:return {'error':'Document not found'},404
    version=request.args.get('version',type=int)
    item=db.session.scalar(select(KycSubmission).where(KycSubmission.user_id==user_id,KycSubmission.version==version)) if version else latest(db.session,user_id)
    value=item.document_path if item else user.kyc_document_file
    key_id=item.key_id if item else 'legacy'
    if not value:return {'error':'Document not found'},404
    try:raw,media,extension=storage.read(value,key_id)
    except FileNotFoundError:return {'error':'Document not found'},404
    except ValueError:return {'error':'Document requires recovery review'},409
    admin_id=reviewer.id;version=item.version if item else 0
    db.session.rollback()
    with atomic() as session:
        actor(session,admin=True)
        audit(session,admin_id,'VIEWED_KYC_DOCUMENT',user_id,f'Submission version {version}')
    response=send_file(BytesIO(raw),mimetype=media,as_attachment=True,download_name=f'document-{user_id}-v{version}.{extension}')
    response.headers['Content-Security-Policy']="sandbox; default-src 'none'"
    return response


@controlled
def lifecycle(user_id,default_action=None):
    data=request.get_json(silent=True)
    if not isinstance(data,dict):raise ValueError('A JSON object is required')
    action=default_action or data.get('action');reason=data.get('reason')
    if action not in ('close','suspend','reactivate') or not isinstance(reason,str) or not reason.strip() or len(reason)>500:raise ValueError('Choose close, suspend or reactivate and give a reason (maximum 500 characters)')
    with atomic() as session:
        admin=actor(session,admin=True);user=session.get(User,user_id)
        if user is None:return {'error':'User not found'},404
        if user.role=='admin' or user.id==admin.id:return {'error':'Admin accounts cannot be closed or suspended here'},403
        target={'close':'closed','suspend':'suspended','reactivate':'active'}[action]
        if user.account_state==target:return {'success':True,'state':target,'already_applied':True}
        if user.account_state=='closed':return {'error':'Closed accounts cannot be reopened'},409
        if action=='close':
            if session.scalar(select(EsimOrder.reference).where(EsimOrder.user_id==user.id,EsimOrder.state.in_(['reserved','provisioning','pending','unknown','refund_pending']))):return {'error':'Reconcile pending eSIM orders before closure'},409
            if session.scalar(select(Refund.reference).where(Refund.user_id==user.id,Refund.state.in_(['pending','unknown','processing']))):return {'error':'Reconcile pending refunds before closure'},409
            wallets=session.scalars(select(Wallet).where(Wallet.user_id==user.id)).all()
            if any(w.balance_minor or w.reserved_minor for w in wallets):return {'error':'Resolve all balances and reservations before closure'},409
            if session.scalar(select(Transaction.id).where(Transaction.user_id==user.id,Transaction.status.in_(['pending','unknown']))):return {'error':'Reconcile pending payments before closure'},409
            if session.scalar(select(EsimPurchase.id).where(EsimPurchase.user_id==user.id,EsimPurchase.status.in_(['pending','active']))):return {'error':'Resolve outstanding orders before closure'},409
            if any(session.scalar(select(Reservation.reference).where(Reservation.wallet_id==w.id,Reservation.state=='reserved')) for w in wallets):return {'error':'Resolve reservations before closure'},409
        user.account_state=target;user.session_version+=1
        if action=='close':user.closed_at=security.now();user.closure_reason=reason.strip();user.document_retention='retain_for_review'
        audit(session,admin.id,'ACCOUNT_'+target.upper(),user.id,reason.strip())
        note(session,user,'Account '+target,'Your account is '+target+'. Contact support if you need help.')
        security.queue_mail(session,user,'account_state',{'recipient':user.email_normalized,'purpose':'account_state','state':target})
    return {'success':True,'state':target}


def register_routes(app):
    @app.route('/account')
    def account_page():
        from flask import render_template
        return render_template('account.html')

    @app.route('/api/auth/logout',methods=['POST'])
    @jwt_required()
    @controlled
    def logout():
        with atomic() as session:actor(session).session_version+=1
        return security.clear_session()

    @app.route('/api/auth/request-link',methods=['POST'])
    @controlled
    def request_link():
        data=request.get_json(silent=True)
        if not isinstance(data,dict):raise ValueError('A JSON object is required')
        address=valid.email(data.get('email'));purpose=data.get('purpose')
        if purpose not in ('verify_email','reset_password'):raise ValueError('Invalid link purpose')
        if not security.throttle('request-link',address,limit=5):return {'error':'Too many requests; try later'},429
        with atomic() as session:
            user=session.scalar(select(User).where(User.email_normalized==address))
            if user and user.account_state=='active' and (purpose!='verify_email' or not user.email_verified):security.issue_token(session,user,purpose)
        return {'success':True,'message':'If eligible, an email has been queued.'},202

    @app.route('/api/auth/consume-link',methods=['POST'])
    @controlled
    def consume_link():
        data=request.get_json(silent=True)
        if not isinstance(data,dict):raise ValueError('A JSON object is required')
        purpose=data.get('purpose')
        if purpose not in ('verify_email','reset_password','change_email'):raise ValueError('Invalid link purpose')
        if not security.throttle('consume-link',str(request.remote_addr),limit=20):return {'error':'Too many requests; try later'},429
        password=valid.password(data.get('password')) if purpose=='reset_password' else None
        with atomic() as session:
            user,item=security.consume_token(session,data.get('token'),purpose)
            if purpose=='verify_email':
                if item.target_email!=user.email_normalized:raise ValueError('Invalid or expired link')
                user.email_verified=True
                user.session_version+=1
            elif purpose=='change_email':
                user.email=user.email_normalized=item.target_email;user.email_verified=True;user.session_version+=1
            else:user.password=generate_password_hash(password);user.session_version+=1
        return security.clear_session({'success':True,'message':'Link accepted. Sign in again.'})

    @app.route('/api/auth/password',methods=['POST'])
    @jwt_required()
    @controlled
    def change_password():
        data=request.get_json(silent=True)
        if not isinstance(data,dict):raise ValueError('A JSON object is required')
        password=valid.password(data.get('password'))
        if not security.throttle('password-change',str(get_jwt_identity()),limit=5):return {'error':'Too many requests; try later'},429
        with atomic() as session:
            user=actor(session)
            if not isinstance(data.get('current_password'),str) or len(data['current_password'])>128 or not check_password_hash(user.password,data['current_password']):return {'error':'Current password is incorrect'},403
            user.password=generate_password_hash(password);user.session_version+=1
        return security.clear_session()

    @app.route('/api/auth/email',methods=['POST'])
    @jwt_required()
    @controlled
    def change_email():
        data=request.get_json(silent=True)
        if not isinstance(data,dict):raise ValueError('A JSON object is required')
        address=valid.email(data.get('email'))
        if not security.throttle('email-change',str(get_jwt_identity()),limit=5):return {'error':'Too many requests; try later'},429
        with atomic() as session:
            user=actor(session)
            if not isinstance(data.get('current_password'),str) or len(data['current_password'])>128 or not check_password_hash(user.password,data['current_password']):return {'error':'Current password is incorrect'},403
            if session.scalar(select(User.id).where(User.email_normalized==address)):return {'error':'Email is unavailable'},409
            security.issue_token(session,user,'change_email',address)
        return {'success':True,'message':'A confirmation link has been queued.'},202

    @app.route('/api/kyc/submissions',methods=['POST'])
    @jwt_required()
    def resubmit():return submit_kyc()

    @app.route('/api/admin/users/<int:user_id>/lifecycle',methods=['POST'])
    @jwt_required()
    def admin_lifecycle(user_id):
        if actor(db.session).role!='admin':return {'error':'Admin access required'},403
        return lifecycle(user_id)
