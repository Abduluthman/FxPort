"""Per-response script nonces; JSON/download policies remain independent."""
import secrets
from flask import g

def register(app):
    def get_nonce():
        if not g.get('csp_nonce'):g.csp_nonce=secrets.token_urlsafe(24)
        return g.csp_nonce
    @app.before_request
    def nonce():get_nonce()
    @app.context_processor
    def nonce_context():return {'csp_nonce':get_nonce()}
    @app.after_request
    def policy(response):
        if response.mimetype=='text/html':
            value="; ".join(("default-src 'none'",f"script-src 'self' 'nonce-{get_nonce()}'","script-src-attr 'none'","style-src 'self'","style-src-attr 'none'","img-src 'self'","font-src 'self'","connect-src 'self'","form-action 'self'","base-uri 'none'","frame-ancestors 'none'","frame-src 'none'","object-src 'none'","worker-src 'none'","manifest-src 'self'"))
            header='Content-Security-Policy' if app.config['CSP_MODE']=='enforce' else 'Content-Security-Policy-Report-Only'
            response.headers[header]=value
            # A nonce-bearing document must never be reused from an intermediary cache.
            response.headers['Cache-Control']='no-store'
        return response
