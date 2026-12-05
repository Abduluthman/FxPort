"""Public customer facts and owner-reviewed publication inputs; no legal defaults."""
import re
from copy import deepcopy
from flask import current_app,request,render_template
from flask_jwt_extended import jwt_required
from sqlalchemy import select
from extensions import db
from models import Transaction,EsimOrder
import accounts
from orders import controlled

FIELDS=('version','business_name','country','business_address','privacy_email','support_email','purposes','lawful_basis','recipients','transfers','identity_retention','financial_retention','backup_retention','rights_process','complaints','support_expectations')
DEFAULTS={'business_name':'FxPort','country':'Nigeria','privacy_email':'info@fxport.com','support_email':'support@fxport.com','support_expectations':'Support hours: Monday–Friday, 9:00 a.m.–5:00 p.m. Nigeria time (WAT). We aim to respond within 48 hours. This is a response target, not a resolution deadline; payment and provider investigations can take longer.'}

def validate(value):
    if not isinstance(value,dict) or set(value)-set(FIELDS)-{'reviewed'}:raise ValueError()
    if type(value.get('reviewed',False)) is not bool:raise ValueError()
    for key in FIELDS:
        text=value.get(key,'')
        if not isinstance(text,str) or len(text)>4000 or any(ord(c)<32 and c not in '\n\t' for c in text):raise ValueError()
        if key.endswith('_email') and text and not re.fullmatch(r'[A-Za-z0-9.!#$%&\'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+',text):raise ValueError()
    if value.get('reviewed') and not all(value.get(key,'').strip() for key in FIELDS):raise ValueError()
    return deepcopy(value)

def information():return {**DEFAULTS,**current_app.config.get('CUSTOMER_INFORMATION',{})}
def collection_ready():return information().get('reviewed',False)
def collection_blocked():return current_app.config['ENVIRONMENT']=='production' and not collection_ready()

def fixture_terms(offer):
    if offer.provider!='fixture':return None
    return {'version':'fixture-terms-2026-12-04','scope':'test_only','coverage':f'Synthetic {offer.country} plan. No live network coverage is supplied.',
            'activation':'No real activation or validity clock starts. These test credentials cannot install an eSIM.',
            'allowance':f'{offer.data_mb} MB and {offer.duration_days} days are synthetic catalog values, not a live service entitlement.',
            'compatibility':'A real purchase will require an eSIM-capable, network-unlocked device. Device compatibility must be checked before purchase.',
            'delivery':'Fixture results exercise the order workflow only. Ready to install does not prove installation or network activation.',
            'refunds':'Only synthetic reservation release and reviewed wallet compensation are exercised. No real refund eligibility or completion time is promised.',
            'policy_url':'/purchase-terms'}

def register(app):
    @app.context_processor
    def public_information():return {'customer_information':information(),'collection_blocked':collection_blocked()}
    @app.get('/privacy')
    def privacy():return render_template('privacy.html')
    @app.get('/purchase-terms')
    def purchase_terms():return render_template('purchase_terms.html')
    @app.get('/support')
    def support():return render_template('support.html')
    @app.get('/api/support/context')
    @jwt_required()
    @controlled
    def support_context():
        user=accounts.actor(db.session)
        kind=request.headers.get('X-Support-Kind');reference=request.headers.get('X-Support-Reference','')
        if kind not in ('order','transaction') or not 1<=len(reference)<=100 or any(ord(c)<33 or ord(c)>126 for c in reference):return {'error':'Choose an order or transaction and enter its original reference'},400
        model=EsimOrder if kind=='order' else Transaction
        row=db.session.scalar(select(model).where(model.reference==reference,model.user_id==user.id))
        if row is None:return {'error':'Record not found in your account'},404
        return {'kind':kind,'reference':row.reference,'state':row.state if kind=='order' else row.status}
