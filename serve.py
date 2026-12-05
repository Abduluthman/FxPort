"""Single-host Windows/Linux WSGI entry point behind one local TLS proxy."""
import logging
from app import create_app
from operations import SafeFormatter


def main():
    from waitress import serve
    app = create_app()
    if app.config['ENVIRONMENT'] != 'production':
        raise RuntimeError('The service entry point requires production configuration')
    from operations import readiness
    with app.app_context():
        if not readiness():
            raise RuntimeError('Service not ready; review schema, storage and encryption-key configuration')
    handler = logging.StreamHandler()
    handler.setFormatter(SafeFormatter())
    logger = logging.getLogger('waitress')
    logger.handlers = [handler]
    logger.propagate = False
    # The local proxy must overwrite these headers and restrict upstream access.
    serve(app, host='127.0.0.1', port=8080, threads=4,
          trusted_proxy='127.0.0.1', trusted_proxy_count=1,
          trusted_proxy_headers={'x-forwarded-proto', 'x-forwarded-for'},
          clear_untrusted_proxy_headers=True, max_request_body_size=6*1024*1024,
          channel_timeout=30, expose_tracebacks=False)


if __name__ == '__main__':
    main()
