"""Small, read-only operational checks and deliberately restricted event logs."""
import json
import logging
import time
import uuid
import os
import re
import click
from flask import current_app, g, request
from sqlalchemy import text, select, func
from extensions import db

SCHEMA = 'g03020261204'
REFERENCE = re.compile(r'(?:fxp_)?(?:[0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})')
JOB_STATES = {'idle','disabled','succeeded','failed','pending','unknown','processing','stale_lease','reserved','provisioning'}


class SafeFormatter(logging.Formatter):
    def format(self, record):
        # Never serialize arbitrary message text, exception repr, URLs or payloads.
        event = getattr(record, 'fxport_event', None)
        data = {'event': 'runtime_error' if record.levelno >= logging.ERROR else 'runtime_message',
                'level': record.levelname, 'time': int(time.time())}
        if isinstance(event, dict):
            for key in ('event', 'request_id', 'endpoint', 'method', 'status', 'duration_ms'):
                if key in event:
                    data[key] = event[key]
            reference = event.get('reference')
            if isinstance(reference, str) and REFERENCE.fullmatch(reference):
                data['reference'] = reference
            if event.get('worker') in ('orders', 'refunds'):
                data['worker'] = event['worker']
            if event.get('job_state') in JOB_STATES:
                data['job_state'] = event['job_state']
        return json.dumps(data, separators=(',', ':'))


def record_job(worker, result):
    """Call only after the worker's committed result; no provider payload logging."""
    current_app.logger.info('worker', extra={'fxport_event': {
        'event':'worker_result', 'worker':worker,
        'reference':result.get('reference'), 'job_state':result.get('status')}})


def readiness():
    try:
        if db.engine.dialect.name != 'sqlite' or not db.engine.url.database or db.engine.url.database == ':memory:':
            return False
        with db.engine.connect() as connection:
            if connection.scalar(text('SELECT version_num FROM alembic_version')) != SCHEMA:
                return False
            if connection.scalar(text('PRAGMA foreign_keys')) != 1:
                return False
            if connection.scalar(text('PRAGMA journal_mode')).lower() != 'wal':
                return False
            # Check all encrypted record key IDs without disclosing any IDs.
            for table, column in (('kyc_submission', 'document_path'), ('mail_outbox', 'encrypted_payload'), ('esim_order', 'encrypted_activation')):
                keys = connection.execute(text(f'SELECT DISTINCT key_id FROM {table} WHERE {column} IS NOT NULL'))
                if any(row[0] not in current_app.extensions['document_keys'] for row in keys):
                    return False
        return all(os.access(p, os.R_OK | os.W_OK) for p in (current_app.instance_path, current_app.config['UPLOAD_FOLDER']))
    except Exception:
        return False


def status(max_age=900):
    from models import OrderJob, RefundJob, EsimOrder, Refund, MailOutbox, Transaction
    from reconciliation import report
    cutoff = int(time.time()) - max_age
    # Uses existing durable state; no provider calls or repairs.
    counts = {}
    for name, model, parent, link in (('orders', OrderJob, EsimOrder, OrderJob.order_reference), ('refunds', RefundJob, Refund, RefundJob.refund_reference)):
        counts[name + '_overdue'] = db.session.scalar(select(func.count()).select_from(model).join(parent, link == parent.reference).where(model.state != 'done', parent.created_at < cutoff))
        counts[name + '_expired_leases'] = db.session.scalar(select(func.count()).select_from(model).where(model.lease_token.is_not(None), model.lease_until < int(time.time()), model.state != 'done'))
    counts['mail_overdue'] = db.session.scalar(select(func.count()).select_from(MailOutbox).where(MailOutbox.state != 'sent', MailOutbox.created_at < cutoff))
    counts['unsettled_payments'] = db.session.scalar(select(func.count()).select_from(Transaction).where(Transaction.type == 'fund', Transaction.status != 'success'))
    db.session.rollback()
    result = report()
    counts['financial_exceptions'] = len(result['issues'])
    return {'ready': readiness(), 'counts': counts, 'attention_required': any(counts.values())}


def register(app):
    # Alembic's legacy fileConfig disables registered loggers. A per-app logger
    # keeps request events available after a migration without global changes.
    app.logger = logging.Logger('fxport', logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(SafeFormatter())
    app.logger.handlers = [handler]
    app.logger.propagate = False
    app.logger.setLevel(logging.INFO)

    @app.before_request
    def request_start():
        g.fxport_request_id = uuid.uuid4().hex
        g.fxport_started = time.monotonic()

    @app.after_request
    def request_end(response):
        # Earlier authentication/origin hooks may return before request_start.
        identifier = getattr(g, 'fxport_request_id', None) or uuid.uuid4().hex
        response.headers['X-Request-ID'] = identifier
        if request.path.startswith('/health/'):
            response.headers['Cache-Control'] = 'no-store'
        event = {'event': 'http_request', 'request_id': identifier,
                 'endpoint': request.endpoint or 'unmatched', 'method': request.method,
                 'status': response.status_code, 'duration_ms': round((time.monotonic()-getattr(g, 'fxport_started', time.monotonic()))*1000)}
        # Only known financial response contracts are inspected. Never inspect
        # auth/challenge, upload, activation, query-string or arbitrary bodies.
        if request.endpoint in ('new_order','new_refund','initiate_payment','paystack_initiate','paystack_verify') and response.is_json:
            payload = response.get_json(silent=True)
            if isinstance(payload, dict):
                event['reference'] = payload.get('reference')
        app.logger.info('request', extra={'fxport_event': event})
        if app.config['ENVIRONMENT'] == 'production':
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        return response

    @app.get('/health/live')
    def health_live():
        return {'status': 'alive'}

    @app.get('/health/ready')
    def health_ready():
        ok = readiness()
        return {'status': 'ready' if ok else 'unavailable'}, 200 if ok else 503

    @app.cli.command('ops-check')
    @click.option('--max-age', type=click.IntRange(60, 86400), default=900)
    def ops_check(max_age):
        """Read-only attention summary for a local service monitor; exit 2 alerts."""
        result = status(max_age)
        click.echo(json.dumps(result))
        if not result['ready'] or result['attention_required']:
            raise click.exceptions.Exit(2)
