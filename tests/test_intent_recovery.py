"""Authoritative request recovery cannot expose another account or undo an order."""
from datetime import timedelta
from flask_jwt_extended import create_access_token
from extensions import db
from models import EsimOffer,Wallet,EsimOrder,Reservation


def quote(app,user):
    return app.test_client().post('/api/esim/quotes',headers=user.headers,json={'offer_id':'recovery-us'}).json['reference']


def shop(app_factory):
    app=app_factory(ESIM_PROVIDER_MODE='fixture')
    with app.app_context():
        db.session.add(EsimOffer(id='recovery-us',provider='fixture',package_code='TEST_US_1_7',title='Synthetic recovery',country='US',data_mb=1000,duration_days=7,sell_minor=50000,cost_units=15000,cost_currency='USD',cost_exponent=4,active=True));db.session.commit()
    return app


def test_session_metadata_is_safe_and_tracks_current_token(app,make_user):
    user=make_user(app)
    with app.app_context():token=create_access_token(identity=str(user.id),additional_claims={'sv':1},expires_delta=timedelta(seconds=180))
    response=app.test_client().get('/api/auth/profile',headers={'Authorization':'Bearer '+token})
    assert response.status_code==200
    data=response.json
    assert data['session_subject']==str(user.id) and 170<=data['session_expires_at']-data['server_time']<=180
    assert 'access_token' not in data and 'password' not in data


def test_owned_intent_lookup_before_arrival_and_expiry_cannot_spend(app_factory,make_user,monkeypatch):
    app=shop(app_factory);user=make_user(app,balance=1000);ref=quote(app,user)
    headers={**user.headers,'Idempotency-Key':'recovery-original','X-Quote-Reference':ref};client=app.test_client()
    lookup=client.get('/api/orders/intent',headers=headers)
    assert lookup.status_code==200 and lookup.json['order'] is None
    assert lookup.json['server_time'] < lookup.json['quote_expires_at']
    monkeypatch.setattr('account_security.now',lambda:lookup.json['quote_expires_at']+1)
    assert client.post('/api/orders',headers=headers,json={'quote_reference':ref}).status_code==409
    expired=client.get('/api/orders/intent',headers=headers)
    assert expired.json['order'] is None and expired.json['server_time'] > expired.json['quote_expires_at']
    with app.app_context():
        assert Wallet.query.filter_by(user_id=user.id).one().balance_minor==100000
        assert EsimOrder.query.count()==Reservation.query.count()==0


def test_lost_response_lookup_after_arrival_preserves_order(app_factory,make_user):
    app=shop(app_factory);user=make_user(app,balance=1000);other=make_user(app);ref=quote(app,user)
    headers={**user.headers,'Idempotency-Key':'recovery-original','X-Quote-Reference':ref};client=app.test_client()
    first=client.post('/api/orders',headers=headers,json={'quote_reference':ref});assert first.status_code==202
    found=client.get('/api/orders/intent',headers=headers);assert found.status_code==200 and found.json['order']['reference']==first.json['reference']
    retry=client.post('/api/orders',headers=headers,json={'quote_reference':ref});assert retry.status_code==200 and retry.json['reference']==first.json['reference']
    foreign={**other.headers,'Idempotency-Key':'recovery-original','X-Quote-Reference':ref}
    assert client.get('/api/orders/intent',headers=foreign).status_code==404
    with app.app_context():
        assert EsimOrder.query.count()==Reservation.query.count()==1
        wallet=Wallet.query.filter_by(user_id=user.id).one();assert (wallet.balance_minor,wallet.reserved_minor)==(50000,50000)


def test_intent_lookup_requires_authentication_and_valid_reference(app_factory,make_user):
    app=shop(app_factory);user=make_user(app);client=app.test_client()
    assert client.post('/api/auth/login',json={'email':user.email,'password':'synthetic-password-only'}).status_code==200
    assert app.test_client().get('/api/orders/intent').status_code==401
    assert client.get('/api/orders/intent').status_code==400
