"""Customer disclosures fail closed without inventing commercial or privacy terms."""
from copy import deepcopy
import pytest
from extensions import db
from models import User,EsimOrder,EsimQuote,EsimOffer
from config import ConfigurationError
from tests.test_intent_recovery import shop,quote
from customer_information import FIELDS,validate


def reviewed():
    value={key:'Synthetic reviewed disclosure' for key in FIELDS}
    value.update(reviewed=True,privacy_email='privacy@example.invalid',support_email='support@example.invalid')
    return value


def test_public_information_contacts_and_precollection_links(app):
    client=app.test_client()
    for path in ('/privacy','/support','/purchase-terms'):
        response=client.get(path);assert response.status_code==200
        assert b'pre-release' in response.data or b'Real purchases are not available' in response.data
    assert b'info@fxport.com' in client.get('/privacy').data
    for address in ('support@fxport.com','billing@fxport.com','sales@fxport.com'):
        assert address.encode() in client.get('/support').data
    assert b'48 hours' in client.get('/support').data and b'9:00 a.m.' in client.get('/support').data
    for path in ('/register','/profile'):
        page=client.get(path).data
        assert b'href="/privacy"' in page and b'do not upload real identity information' in page


def test_reviewed_publication_requires_complete_valid_inputs(app_factory):
    for value in ({'reviewed':True},{'support_email':'support@example.invalid?bcc=other@example.invalid'},{'reviewed':'yes'},{'unexpected':'value'}):
        with pytest.raises(ConfigurationError):app_factory(CUSTOMER_INFORMATION=value)
    source=reviewed();safe=validate(source);source['business_name']='Changed';assert safe['business_name']!='Changed'
    app=app_factory(CUSTOMER_INFORMATION=reviewed())
    page=app.test_client().get('/privacy').data
    assert b'Synthetic reviewed disclosure' in page and b'privacy@example.invalid' in page
    assert b'privacy notice is awaiting review' not in page


def test_production_unreviewed_collection_is_blocked_before_document_io(app_factory,make_user,monkeypatch):
    app=app_factory(ENVIRONMENT='production',TESTING=False,PUBLIC_BASE_URL='https://fxp005.example.invalid')
    user=make_user(app)
    def forbidden(*args,**kwargs):raise AssertionError('Document processing must not start')
    monkeypatch.setattr('document_storage.prepare',forbidden)
    client=app.test_client()
    for path,headers in [('/api/auth/register',{}),('/api/kyc/submissions',user.headers)]:
        response=client.post(path,headers=headers,base_url='https://fxp005.example.invalid')
        assert response.status_code==503 and response.json['code']=='PRIVACY_NOT_READY'
    with app.app_context():assert User.query.count()==1


def test_support_context_is_owned_minimal_readonly_and_not_admin_bypass(app_factory,make_user):
    app=shop(app_factory);owner=make_user(app,balance=1000);other=make_user(app);admin=make_user(app,role='admin');ref=quote(app,owner)
    client=app.test_client();order=client.post('/api/orders',headers={**owner.headers,'Idempotency-Key':'support-owned'},json={'quote_reference':ref}).json
    for kind in ('order','transaction'):
        headers={'X-Support-Kind':kind,'X-Support-Reference':order['reference']}
        assert client.get('/api/support/context',headers=headers).status_code==401
        for actor in (other,admin):assert client.get('/api/support/context',headers={**headers,**actor.headers}).status_code==404
        response=client.get('/api/support/context',headers={**headers,**owner.headers})
        assert response.status_code==200 and set(response.json)=={'kind','reference','state'}
    assert client.get('/api/support/context',headers={**owner.headers,'X-Support-Kind':'user','X-Support-Reference':str(owner.id)}).status_code==400
    with app.app_context():assert EsimOrder.query.count()==1


def test_terms_are_bound_to_quote_and_order_and_change_requires_fresh_review(app_factory,make_user,monkeypatch):
    app=shop(app_factory);owner=make_user(app,balance=1000);ref=quote(app,owner);client=app.test_client()
    with app.app_context():original=deepcopy(db.session.get(EsimQuote,ref).snapshot['customer_terms'])
    assert original['scope']=='test_only' and 'No live network' in original['coverage']
    headers={**owner.headers,'Idempotency-Key':'terms-owned'}
    first=client.post('/api/orders',headers=headers,json={'quote_reference':ref})
    assert first.status_code==202 and first.json['customer_terms']==original
    second_ref=quote(app,owner)
    def changed(offer):return {**original,'version':'fixture-new-version'}
    monkeypatch.setattr('customer_information.fixture_terms',changed)
    assert client.post('/api/orders',headers=headers,json={'quote_reference':ref}).json['customer_terms']==original
    assert client.post('/api/orders',headers={**owner.headers,'Idempotency-Key':'changed-terms'},json={'quote_reference':second_ref}).status_code==409
    with app.app_context():assert db.session.get(EsimQuote,ref).snapshot['customer_terms']==original


def test_unreviewed_nonfixture_plan_cannot_be_quoted(app_factory,make_user):
    app=shop(app_factory);owner=make_user(app,balance=1000)
    class UnreviewedProvider:name='unreviewed'
    app.extensions['esim_provider']=UnreviewedProvider()
    with app.app_context():
        offer=db.session.get(EsimOffer,'recovery-us');offer.provider='unreviewed';db.session.commit()
    response=app.test_client().post('/api/esim/quotes',headers=owner.headers,json={'offer_id':'recovery-us'})
    assert response.status_code==503
    with app.app_context():assert EsimQuote.query.count()==0
