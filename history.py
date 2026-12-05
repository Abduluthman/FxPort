"""Bounded customer history with signed, account/resource-bound keyset cursors."""
from flask import current_app,request
from flask_jwt_extended import jwt_required
from itsdangerous import URLSafeSerializer,BadData
from sqlalchemy import select,and_,or_
from extensions import db
from models import Transaction,EsimOrder,Refund
from payment_values import major_units
import accounts,orders,refunds
import account_security as security

def register(app):
    @app.after_request
    def legacy_history_headers(response):
        kind={'/api/transactions':'transactions','/api/orders':'orders','/api/refunds':'refunds'}.get(request.path)
        if kind and request.method=='GET' and response.status_code==200:
            response.headers['X-Result-Limit']='100'
            response.headers['Link']=f'</api/v2/history/{kind}>; rel="alternate"'
        return response
    @app.get('/api/v2/history/<kind>')
    @jwt_required()
    @orders.controlled
    def history(kind):
        user=accounts.actor(db.session)
        if kind not in ('transactions','orders','refunds'):return {'error':'History not found'},404
        text=request.args.get('limit','20')
        if not text.isascii() or not text.isdigit() or not 1<=int(text)<=100:raise ValueError()
        limit=int(text);signer=URLSafeSerializer(current_app.config['SECRET_KEY'],salt='history-v1')
        model={'transactions':Transaction,'orders':EsimOrder,'refunds':Refund}[kind]
        key=model.id if kind=='transactions' else model.reference
        query=select(model).where(model.user_id==user.id)
        cursor=request.args.get('cursor')
        if cursor:
            if len(cursor)>1024:raise ValueError()
            try:payload=signer.loads(cursor)
            except BadData:raise ValueError() from None
            if not isinstance(payload,dict) or payload.get('owner')!=user.id or payload.get('kind')!=kind:raise ValueError()
            value=payload.get('key')
            if kind=='transactions':
                if type(value) is not int or value<1:raise ValueError()
            elif not isinstance(value,str) or not 1<=len(value)<=100:raise ValueError()
            if kind=='transactions':query=query.where(key<value)
            else:
                stamp=payload.get('created_at')
                if type(stamp) is not int:raise ValueError()
                query=query.where(or_(model.created_at<stamp,and_(model.created_at==stamp,key<value)))
        ordering=[key.desc()] if kind=='transactions' else [model.created_at.desc(),key.desc()]
        rows=list(db.session.scalars(query.order_by(*ordering).limit(limit+1)));more=len(rows)>limit;rows=rows[:limit]
        if kind=='transactions':items=[{'reference':row.reference,'type':row.type,'amount':format(major_units(row.amount_minor,row.currency),'.2f'),'amount_minor':str(row.amount_minor),'currency':row.currency,'status':row.status} for row in rows]
        else:items=[(orders.serialize if kind=='orders' else refunds.serialize)(row) for row in rows]
        next_cursor=signer.dumps({'owner':user.id,'kind':kind,'key':getattr(rows[-1],key.key),**({'created_at':rows[-1].created_at} if kind!='transactions' else {})}) if more else None
        return {'items':items,'next_cursor':next_cursor,'checked_at':security.now()}
