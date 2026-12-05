"""Role/owner-scoped, filtered keyset pages for operational records."""
import hashlib,json
from flask import current_app,request
from flask_jwt_extended import jwt_required
from itsdangerous import URLSafeSerializer,BadData
from sqlalchemy import select,func,and_,or_
from extensions import db
from models import User,Transaction,Notification,AdminAuditLog,KycSubmission,EsimOrder,Refund
from payment_values import major_units
import accounts,orders,refunds,identity_validation
import account_security as security

def user_data(row):
    item=accounts.latest(db.session,row.id)
    return {'id':row.id,'email':row.email,'first_name':row.first_name,'middle_name':row.middle_name,'last_name':row.last_name,'country':row.country,'currency':row.currency,'account_state':row.account_state,'email_verified':row.email_verified,'kyc_completed':row.kyc_completed,'kyc_document_type':row.kyc_document_type,'has_kyc_document':bool(row.kyc_document_file),'kyc':{'version':item.version,'state':item.state,'reason':item.reason} if item else {'version':0,'state':'needs_resubmission','reason':None}}

def page(kind,admin):
    caller=accounts.actor(db.session,admin)
    models={'users':User,'transactions':Transaction,'audit':AdminAuditLog,'orders':EsimOrder,'refunds':Refund,'notifications':Notification}
    if kind not in models or (not admin and kind!='notifications') or (admin and kind=='notifications'):return {'error':'List not found'},404
    model=models[kind];key=model.reference if kind in ('orders','refunds') else model.id
    query=select(model)
    if not admin:query=query.where(Notification.user_id==caller.id)
    allowed={'users':{'email','status','kyc_state'},'transactions':{'reference','status','user_id'},'audit':{'action','user_id'},'orders':{'reference','status','user_id'},'refunds':{'reference','status','user_id'},'notifications':set()}[kind]
    if set(request.args)-allowed-{'limit','cursor'}:raise ValueError()
    filters={}
    for name in sorted(allowed):
        value=request.args.get(name,'').strip()
        if not value:continue
        if len(value)>120 or any(ord(c)<32 for c in value):raise ValueError()
        if name=='email':
            value=identity_validation.email(value);query=query.where(User.email_normalized==value)
        elif name=='user_id':
            if not value.isascii() or not value.isdigit() or not 1<=int(value)<=9223372036854775807:raise ValueError()
            query=query.where((model.target_user_id if kind=='audit' else model.user_id)==int(value))
        elif name=='kyc_state':
            if value not in ('pending','approved','rejected','needs_resubmission'):raise ValueError()
            newest=select(func.max(KycSubmission.version)).where(KycSubmission.user_id==User.id).correlate(User).scalar_subquery()
            matching=User.id.in_(select(KycSubmission.user_id).where(KycSubmission.state==value,KycSubmission.version==newest))
            if value=='needs_resubmission':matching=or_(matching,~User.id.in_(select(KycSubmission.user_id)))
            query=query.where(matching)
        elif name=='status':query=query.where((User.account_state if kind=='users' else model.state if kind in ('orders','refunds') else model.status)==value)
        else:query=query.where(getattr(model,name)==value)
        filters[name]=value
    fingerprint=hashlib.sha256(json.dumps(filters,sort_keys=True).encode()).hexdigest()
    limit=request.args.get('limit','20')
    if not limit.isascii() or not limit.isdigit() or not 1<=int(limit)<=100:raise ValueError()
    limit=int(limit);signer=URLSafeSerializer(current_app.config['SECRET_KEY'],salt='operational-lists-v1')
    cursor=request.args.get('cursor');timed=kind in ('orders','refunds')
    if cursor:
        if len(cursor)>1024:raise ValueError()
        try:edge=signer.loads(cursor)
        except BadData:raise ValueError() from None
        if not isinstance(edge,dict) or edge.get('owner')!=caller.id or edge.get('kind')!=kind or edge.get('admin')!=admin or edge.get('filters')!=fingerprint:raise ValueError()
        value=edge.get('key')
        if timed:
            stamp=edge.get('time')
            if type(stamp) is not int or not isinstance(value,str) or not 1<=len(value)<=120:raise ValueError()
            query=query.where(or_(model.created_at<stamp,and_(model.created_at==stamp,key<value)))
        else:
            if type(value) is not int or value<1:raise ValueError()
            query=query.where(key<value)
    rows=list(db.session.scalars(query.order_by(*([model.created_at.desc(),key.desc()] if timed else [key.desc()])).limit(limit+1)))
    more=len(rows)>limit;rows=rows[:limit]
    email_ids={getattr(row,'admin_id',None) if kind=='audit' else getattr(row,'user_id',None) for row in rows}
    emails=dict(db.session.execute(select(User.id,User.email).where(User.id.in_([id for id in email_ids if id is not None]))).all()) if kind in ('audit','transactions') else {}
    items=[]
    for row in rows:
        if kind=='users':item=user_data(row)
        elif kind=='transactions':item={'id':row.id,'user_id':row.user_id,'email':emails.get(row.user_id),'reference':row.reference,'type':row.type,'amount':format(major_units(row.amount_minor,row.currency),'.2f'),'amount_minor':str(row.amount_minor),'currency':row.currency,'status':row.status}
        elif kind=='audit':item={'id':row.id,'admin_email':emails.get(row.admin_id),'action':row.action,'target_user_id':row.target_user_id,'details':row.details,'ip':row.ip_address,'created_at':row.created_at.isoformat()}
        elif kind=='notifications':item={'id':row.id,'title':row.title,'message':row.message,'type':row.type,'is_read':row.is_read,'created_at':row.created_at.isoformat()}
        elif kind=='orders':item={**orders.serialize(row),'user_id':row.user_id,'provider_order_id':row.provider_order_id,'expected_cost_units':str(row.snapshot['cost_units']),'observed_cost_units':str(row.observed_cost_units) if row.observed_cost_units is not None else None,'cost_currency':row.snapshot['cost_currency'],'cost_exponent':row.snapshot['cost_exponent']}
        else:item=refunds.serialize(row)
        items.append(item)
    next_cursor=signer.dumps({'owner':caller.id,'kind':kind,'admin':admin,'filters':fingerprint,'key':getattr(rows[-1],key.key),**({'time':rows[-1].created_at} if timed else {})}) if more else None
    result={'items':items,'next_cursor':next_cursor,'checked_at':security.now()}
    if kind=='notifications':result['total_unread']=db.session.scalar(select(func.count()).select_from(Notification).where(Notification.user_id==caller.id,Notification.is_read.is_(False)))
    return result

def register(app):
    def respond(kind,admin):
        try:return page(kind,admin)
        except accounts.AuthenticationError:raise
        except ValueError:return {'error':'Check the filter values and reload the list.'},400
    @app.get('/api/v2/admin/<kind>')
    @jwt_required()
    @orders.controlled
    def admin_page(kind):return respond(kind,True)
    @app.get('/api/v2/notifications')
    @jwt_required()
    @orders.controlled
    def notification_page():return respond('notifications',False)
    @app.after_request
    def legacy_limits(response):
        kind={'/api/admin/users':'users','/api/admin/transactions':'transactions','/api/admin/audit-logs':'audit','/api/admin/orders':'orders','/api/admin/refunds':'refunds','/api/notifications':'notifications'}.get(request.path)
        if kind and request.method=='GET' and response.status_code==200:
            response.headers['X-Result-Limit']='100'
            response.headers['Link']=f'</api/v2/{"notifications" if kind=="notifications" else "admin/"+kind}>; rel="alternate"'
        return response
