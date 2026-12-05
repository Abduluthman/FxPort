from html.parser import HTMLParser
import re
import pytest
from flask_migrate import upgrade
from sqlalchemy import text,inspect
from extensions import db
from models import User,Notification,Transaction,KycSubmission
from read_indexes import INDEXES
from config import ConfigurationError

class Scripts(HTMLParser):
    def __init__(self):super().__init__();self.scripts=[];self.inline_styles=[]
    def handle_starttag(self,tag,attrs):
        values=dict(attrs)
        if tag=='script':self.scripts.append(values)
        if 'style' in values:self.inline_styles.append(values['style'])

def test_fixture_routes_never_enter_application_and_csp_cannot_be_disabled(app_factory):
    app=app_factory()
    assert not any(rule.rule.startswith('/__test/') for rule in app.url_map.iter_rules())
    with pytest.raises(ConfigurationError):app_factory(CSP_MODE='off')

def test_csp_nonces_report_only_and_existing_document_sandbox(app_factory):
    app=app_factory();client=app.test_client();one=client.get('/dashboard');two=client.get('/dashboard')
    policy=one.headers['Content-Security-Policy'];assert 'unsafe-inline' not in policy and "object-src 'none'" in policy and "form-action 'self'" in policy
    nonce=re.search(r"'nonce-([^']+)'",policy).group(1)
    parsed=Scripts();parsed.feed(one.text);assert parsed.scripts and all(item['nonce']==nonce for item in parsed.scripts)
    assert nonce not in two.headers['Content-Security-Policy'] and one.headers['Cache-Control']=='no-store'
    for path in ('/','/register','/login','/profile','/wallet','/fund-wallet','/admin','/admin/orders','/support','/account','/payment-success'):
        parser=Scripts();response=client.get(path);parser.feed(response.text);assert not parser.inline_styles
        assert all('nonce' in item for item in parser.scripts)
    report=app_factory(CSP_MODE='report-only').test_client().get('/login')
    assert 'Content-Security-Policy-Report-Only' in report.headers and 'Content-Security-Policy' not in report.headers

@pytest.mark.parametrize('kind',['users','transactions','audit','orders','refunds'])
def test_admin_pages_require_current_admin_role(app,make_user,kind):
    user=make_user(app);client=app.test_client()
    assert client.get('/api/v2/admin/'+kind).status_code==401
    assert client.get('/api/v2/admin/'+kind,headers=user.headers).status_code==403

def test_admin_pages_complete_filtered_and_cursor_scope(app,make_user):
    admin=make_user(app,role='admin');second=make_user(app,role='admin')
    with app.app_context():
        for n in range(44):db.session.add(User(email=f'list-{n}@example.invalid',password='synthetic-not-a-login-hash',first_name='Synthetic',last_name='List',currency='NGN',country='NG'))
        db.session.commit()
    client=app.test_client();page=client.get('/api/v2/admin/users?limit=20',headers=admin.headers).json
    assert len(page['items'])==20 and page['next_cursor']
    assert all(not ({'password','kyc_document_file','phone','dob'} & set(row)) for row in page['items'])
    seen={row['id'] for row in page['items']};cursor=page['next_cursor']
    while cursor:
        part=client.get('/api/v2/admin/users',query_string={'cursor':cursor},headers=admin.headers).json
        assert not seen.intersection(row['id'] for row in part['items']);seen.update(row['id'] for row in part['items']);cursor=part['next_cursor']
    assert len(seen)==46
    for url,headers,extra in [('/api/v2/admin/users',second.headers,{}),('/api/v2/admin/transactions',admin.headers,{}),('/api/v2/admin/users',admin.headers,{'status':'active'})]:
        assert client.get(url,headers=headers,query_string={'cursor':page['next_cursor'],**extra}).status_code==400
    result=client.get('/api/v2/admin/users?email=list-42@example.invalid',headers=admin.headers).json
    assert [row['email'] for row in result['items']]==['list-42@example.invalid']
    assert client.get('/api/v2/admin/users?limit=1001',headers=admin.headers).status_code==400
    assert client.get('/api/v2/admin/notifications',headers=admin.headers).status_code==404

def test_notifications_all_reachable_unread_total_owner_and_mark_read(app,make_user):
    owner=make_user(app);other=make_user(app)
    with app.app_context():
        for n in range(45):db.session.add(Notification(user_id=owner.id,title='Synthetic '+str(n),message='Fixture',type='account',is_read=n%2==0))
        db.session.commit()
    client=app.test_client();first=client.get('/api/v2/notifications',headers=owner.headers).json
    assert len(first['items'])==20 and first['total_unread']==22
    assert client.get('/api/v2/notifications',query_string={'cursor':first['next_cursor']},headers=other.headers).status_code==400
    count=len(first['items']);cursor=first['next_cursor']
    while cursor:
        value=client.get('/api/v2/notifications',query_string={'cursor':cursor},headers=owner.headers).json;count+=len(value['items']);cursor=value['next_cursor']
    assert count==45
    unread=next(row for row in first['items'] if not row['is_read'])
    assert client.post(f'/api/notifications/{unread["id"]}/read',headers=other.headers).status_code==404
    assert client.post(f'/api/notifications/{unread["id"]}/read',headers=owner.headers).status_code==200
    assert client.get('/api/v2/notifications',headers=owner.headers).json['total_unread']==21

def test_additive_indexes_preserve_populated_old_head_and_query_plans(app_factory,make_user):
    app=app_factory(revision='f02520261125');user=make_user(app,balance=100);other=make_user(app)
    with app.app_context():
        db.session.add(Transaction(reference='preserved-index-fixture',user_id=user.id,gateway='paystack',type='topup',amount=1,amount_minor=100,currency='NGN',status='success'));db.session.commit()
        db.session.execute(text("INSERT INTO transactions(reference,user_id,gateway,type,amount,amount_minor,currency,status,legacy_imported) VALUES (:reference,:owner,'paystack','topup',1,100,'NGN','success',0)"),[{'reference':'scale-'+str(n),'owner':user.id if n%5==0 else other.id} for n in range(5000)]);db.session.commit()
        before=db.session.execute(text('SELECT * FROM transactions ORDER BY id')).all()
        db.session.remove();upgrade(directory=app.extensions['migrate'].directory,revision='head')
        assert db.session.execute(text('SELECT * FROM transactions ORDER BY id')).all()==before
        assert db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one()=='g03020261204'
        for name,table,columns in INDEXES:assert name in {index['name'] for index in inspect(db.engine).get_indexes(table)}
        probes=[('SELECT * FROM transactions WHERE user_id=1 ORDER BY id DESC LIMIT 20','ix_transactions_owner_id'),('SELECT * FROM notification WHERE user_id=1 ORDER BY id DESC LIMIT 20','ix_notifications_owner_id'),('SELECT count(*) FROM notification WHERE user_id=1 AND is_read=0','ix_notifications_unread'),('SELECT key FROM auth_throttle WHERE window_start<1 LIMIT 500','ix_throttle_expiry'),('SELECT * FROM esim_order WHERE user_id=1 ORDER BY created_at DESC,reference DESC LIMIT 20','ix_orders_owner_created_ref'),('SELECT * FROM refund ORDER BY created_at DESC,reference DESC LIMIT 20','ix_refunds_created_ref')]
        for sql,index in probes:
            plan=' '.join(str(row) for row in db.session.execute(text('EXPLAIN QUERY PLAN '+sql)));assert index in plan,plan
        assert db.session.execute(text('PRAGMA integrity_check')).scalar_one()=='ok'

def test_latest_kyc_filter_does_not_match_obsolete_review(app,make_user):
    admin=make_user(app,role='admin');user=make_user(app)
    with app.app_context():
        old=KycSubmission.query.filter_by(user_id=user.id).one()
        db.session.add(KycSubmission(user_id=user.id,version=old.version+1,state='needs_resubmission',key_id='primary',submitted_at=2));db.session.commit()
    client=app.test_client()
    approved=client.get('/api/v2/admin/users?kyc_state=approved',headers=admin.headers).json['items']
    assert user.id not in [row['id'] for row in approved]
    created=client.post('/api/admin/users',headers=admin.headers,json={'email':'no-document@example.invalid','password':'synthetic-password-no-document-yet','first_name':'Pending','last_name':'Fixture','country':'NG','currency':'NGN'})
    assert created.status_code==201
    waiting=client.get('/api/v2/admin/users?kyc_state=needs_resubmission',headers=admin.headers).json['items'];assert user.id in [row['id'] for row in waiting]
    assert created.json['id'] in [row['id'] for row in waiting]
