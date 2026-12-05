"""Loopback-only synthetic fixture, invoked explicitly by run_browser_checks.py."""
from pathlib import Path
import argparse,json,os,secrets,socket,sys,tempfile,threading
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--ready-file',type=Path,required=True);parser.add_argument('--csp-mode',choices=('enforce','report-only'),required=True);args=parser.parse_args()
    from tests.conftest import CONFIG_ENVIRONMENT
    for field in CONFIG_ENVIRONMENT:os.environ.pop(field,None)
    os.environ['FLASK_SKIP_DOTENV']='1'
    from cryptography.fernet import Fernet
    from flask import jsonify
    from flask_jwt_extended import jwt_required,get_jwt_identity,get_jwt,create_access_token,set_access_cookies
    from flask_migrate import upgrade
    from werkzeug.security import generate_password_hash
    from werkzeug.serving import make_server
    from datetime import timedelta
    from app import create_app
    from extensions import db
    from models import User,Wallet,KycSubmission,EsimOffer,Transaction,Notification,Reservation,EsimOrder
    import orders,account_security,requests
    with tempfile.TemporaryDirectory(prefix='fxport-browser-synthetic-') as private:
        private=Path(private).resolve()
        app=create_app({'ENVIRONMENT':'testing','TESTING':True,'INSTANCE_PATH':str(private/'instance'),'UPLOAD_FOLDER':str(private/'uploads'),'SQLALCHEMY_DATABASE_URI':'sqlite:///synthetic.db','SECRET_KEY':secrets.token_urlsafe(48),'KYC_ENCRYPTION_KEY':Fernet.generate_key().decode(),'PAYSTACK_ENABLED':False,'STRIPE_ENABLED':False,'ESIM_PROVIDER_MODE':'fixture','REFUND_PROVIDER_MODE':'fixture','PAYMENT_REFUNDS_ENABLED':True,'PUBLIC_BASE_URL':'http://127.0.0.1','CSP_MODE':args.csp_mode})
        outbound=[]
        def deny(*a,**k):outbound.append('blocked');raise RuntimeError('External network denied in synthetic fixture')
        requests.sessions.Session.request=deny
        original_connect=socket.socket.connect;original_address=socket.getaddrinfo
        def connect(stream,address):
            if not isinstance(address,tuple) or address[0] not in ('127.0.0.1','::1','localhost'):return deny()
            return original_connect(stream,address)
        def address(host,*a,**k):
            if host not in ('127.0.0.1','::1','localhost'):return deny()
            return original_address(host,*a,**k)
        socket.socket.connect=connect;socket.getaddrinfo=address;socket.create_connection=deny
        with app.app_context():
            upgrade(directory=str(ROOT/'migrations'))
            password=generate_password_hash('synthetic-browser-password-42')
            for n,(email,role) in enumerate([('traveller@example.invalid','user'),('admin@example.invalid','admin'),('foreign@example.invalid','user')]+[(f'list-{i}@example.invalid','user') for i in range(24)]):
                user=User(email=email,password=password,first_name='Synthetic',last_name='Traveller',country='NG',currency='NGN',email_verified=True,kyc_completed=True,dob='1990-01-01',phone='+15550000001',kyc_document_type='passport',role=role)
                db.session.add(user);db.session.flush();db.session.add(Wallet(user_id=user.id,balance=200000,currency='NGN'));db.session.add(KycSubmission(user_id=user.id,version=1,state='approved',key_id='primary',submitted_at=1,legacy_imported=True))
            db.session.add(EsimOffer(id='fixture-us',provider='fixture',package_code='TEST_US_1_7',title='Synthetic United States 1 GB',country='US',data_mb=1000,duration_days=7,sell_minor=50000,cost_units=15000,cost_currency='USD',cost_exponent=4,active=True))
            for n in range(45):db.session.add(Notification(user_id=1,title=f'Synthetic notification {n}',message='Browser fixture only',type='account',is_read=False))
            for n in range(26):db.session.add(Transaction(reference=f'synthetic-history-{n}',user_id=1,type='topup',gateway='paystack',amount=1,amount_minor=100,currency='NGN',status='success'))
            db.session.commit()
            token=create_access_token(identity='1',additional_claims={'sv':1})
        @app.get('/__test/document')
        def document():
            from io import BytesIO
            from flask import send_file
            from reportlab.pdfgen.canvas import Canvas
            raw=BytesIO();canvas=Canvas(raw);canvas.drawString(40,750,'Synthetic browser fixture. Not an identity document.');canvas.save();raw.seek(0)
            return send_file(raw,mimetype='application/pdf')
        @app.get('/__test/state')
        @jwt_required()
        def state():
            return {'orders':EsimOrder.query.filter_by(user_id=int(get_jwt_identity())).count(),'reservations':Reservation.query.count(),'outbound_attempts':len(outbound)}
        @app.get('/__test/mail')
        def mail():account_security.dispatch_mail();return jsonify(list(app.extensions['mail_adapter'].messages.values()))
        @app.post('/__test/short-session')
        @jwt_required()
        def short_session():
            response=jsonify({'synthetic':True});set_access_cookies(response,create_access_token(identity=get_jwt_identity(),additional_claims={'sv':get_jwt()['sv']},expires_delta=timedelta(seconds=8)));return response
        @app.post('/__test/provision')
        @jwt_required()
        def provision():
            with app.app_context():app.extensions['esim_provider'].next_outcome='ready';orders.run_one()
            return {'synthetic':True}
        client=app.test_client();headers={'Authorization':'Bearer '+token}
        for outcome in ('ready','pending','rejected'):
            quote=client.post('/api/esim/quotes',headers=headers,json={'offer_id':'fixture-us'});assert quote.status_code==201
            result=client.post('/api/orders',headers={**headers,'Idempotency-Key':'synthetic-'+outcome},json={'quote_reference':quote.json['reference']});assert result.status_code==202
            with app.app_context():app.extensions['esim_provider'].next_outcome=outcome;orders.run_one()
        server=make_server('127.0.0.1',0,app,threaded=True);base=f'http://127.0.0.1:{server.server_port}';app.config['PUBLIC_BASE_URL']=base
        def parent_closed():sys.stdin.readline();server.shutdown()
        threading.Thread(target=parent_closed,daemon=True).start()
        temporary=args.ready_file.with_suffix('.tmp');temporary.write_text(json.dumps({'base_url':base,'synthetic':True,'pid':os.getpid()}),encoding='utf-8');temporary.replace(args.ready_file)
        try:server.serve_forever()
        finally:
            server.server_close()
            with app.app_context():db.session.remove();db.engine.dispose()

if __name__=='__main__':main()
