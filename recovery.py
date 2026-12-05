"""Encrypted, bounded single-host snapshots and non-overwriting restore rehearsal."""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import tempfile
import time
from contextlib import closing
import click
from cryptography.fernet import Fernet
from flask import current_app
from sqlalchemy import select
from extensions import db
from money import atomic
from models import User, KycSubmission, MailOutbox, EsimOrder
from document_storage import path_for, read
from operations import SCHEMA

MAX_BUNDLE = 128*1024*1024


def backup_key(value=None):
    value = value or current_app.config.get('BACKUP_ENCRYPTION_KEY')
    try:
        encoded = value.decode() if isinstance(value, bytes) else value
        retained = [current_app.config['KYC_ENCRYPTION_KEY'], *current_app.config.get('KYC_DECRYPTION_KEYS', {}).values()]
        if encoded in [k.decode() if isinstance(k, bytes) else k for k in retained]:
            raise ValueError()
        return Fernet(value.encode() if isinstance(value, str) else value)
    except Exception:
        raise ValueError('A separate valid BACKUP_ENCRYPTION_KEY is required') from None


def validate_snapshot():
    """Read every retained encrypted reference; keys remain external to backups."""
    from reconciliation import report
    with db.engine.connect() as connection:
        if connection.scalar(__import__('sqlalchemy').text('SELECT version_num FROM alembic_version')) != SCHEMA:
            raise ValueError('Snapshot schema requires review')
        if connection.exec_driver_sql('PRAGMA integrity_check').scalar() != 'ok' or connection.exec_driver_sql('PRAGMA foreign_key_check').first():
            raise ValueError('Snapshot database integrity failed')
    for submission in db.session.scalars(select(KycSubmission).where(KycSubmission.document_path.is_not(None))):
        raw, _, _ = read(submission.document_path, submission.key_id)
        if submission.document_digest and hashlib.sha256(raw).hexdigest() != submission.document_digest:
            raise ValueError('Document evidence digest mismatch')
    for value in db.session.scalars(select(User.kyc_document_file).where(User.kyc_document_file.is_not(None))):
        # The latest retained submission identifies its key; old legacy fields
        # without a submission need the separately preserved legacy key.
        row = db.session.scalar(select(KycSubmission).where(KycSubmission.document_path == value).order_by(KycSubmission.version.desc()))
        read(value, row.key_id if row else 'legacy')
    keys = current_app.extensions['document_keys']
    for item in db.session.scalars(select(MailOutbox)):
        json.loads(keys[item.key_id].decrypt(item.encrypted_payload))
    for item in db.session.scalars(select(EsimOrder).where(EsimOrder.encrypted_activation.is_not(None))):
        json.loads(keys[item.key_id].decrypt(item.encrypted_activation))
    db.session.rollback()
    report_result = report()
    return {'integrity': 'ok', 'financial_exceptions': len(report_result['issues'])}


def snapshot(destination):
    destination = Path(destination).resolve()
    cipher = backup_key()
    if db.engine.dialect.name != 'sqlite' or db.engine.url.database == ':memory:':
        raise ValueError('Snapshot supports only the selected file-backed SQLite target')
    if destination.exists() or not destination.parent.is_dir():
        raise ValueError('Choose a new backup file in an existing private directory')
    data = {}
    with tempfile.TemporaryDirectory(prefix='fxport-snapshot-') as temporary:
        # This temporary DB contains private data and is removed on return.
        # The owner must secure the account's temporary volume.
        tmp = Path(temporary)/'snapshot.db'
        with atomic() as session:
            source = Path(db.engine.url.database).resolve()
            with closing(sqlite3.connect(source)) as reader, closing(sqlite3.connect(tmp)) as target:
                with target:
                    reader.backup(target)
            if tmp.stat().st_size > MAX_BUNDLE//3:
                raise ValueError('Snapshot exceeds supported single-host size')
            data['database'] = base64.b64encode(tmp.read_bytes()).decode()
            paths = set(session.scalars(select(User.kyc_document_file))) | set(session.scalars(select(KycSubmission.document_path)))
            files = {}
            total = tmp.stat().st_size
            root = Path(current_app.config['UPLOAD_FOLDER']).resolve()
            for value in sorted(p for p in paths if p):
                path = path_for(value)
                if not path.is_file() or path.stat().st_size > 10*1024*1024:
                    raise ValueError('Referenced encrypted document missing or oversized')
                raw = path.read_bytes()
                total += len(raw)
                if total > MAX_BUNDLE//3:
                    raise ValueError('Snapshot exceeds supported single-host size')
                files[path.relative_to(root).as_posix()] = base64.b64encode(raw).decode()
            origins = list(dict.fromkeys([*current_app.config.get('DOCUMENT_SOURCE_ROOTS', []), str(root)]))
            if len(origins) > 8:
                raise ValueError('Too many restore origins; review storage mapping')
            data.update(format=1, schema=SCHEMA, created_at=int(time.time()), files=files, document_source_roots=origins)
            encrypted = cipher.encrypt(json.dumps(data, separators=(',', ':')).encode())
            if len(encrypted) > MAX_BUNDLE:
                raise ValueError('Encrypted snapshot exceeds supported size')
            # Never replace an existing backup, even under a competing process.
            with os.fdopen(os.open(destination, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600), 'wb') as stream:
                stream.write(encrypted)
                stream.flush()
                os.fsync(stream.fileno())
    return {'format': 1, 'schema': SCHEMA, 'encrypted': True, 'documents': len(data['files'])}


def restore(bundle, destination):
    bundle = Path(bundle).resolve()
    destination = Path(destination).resolve()
    if destination.exists() or not destination.parent.is_dir():
        raise ValueError('Restore requires a new directory under an existing private parent')
    if bundle.stat().st_size > MAX_BUNDLE:
        raise ValueError('Snapshot exceeds supported size')
    try:
        data = json.loads(backup_key().decrypt(bundle.read_bytes()))
        if data['format'] != 1 or data['schema'] != SCHEMA or not isinstance(data['files'], dict):
            raise ValueError()
        database = base64.b64decode(data['database'], validate=True)
        files = {}
        for name, value in data['files'].items():
            path = Path(name)
            if name in ('', '.') or path.is_absolute() or '..' in path.parts or ':' in name or '\\' in name or path.as_posix() != name:
                raise ValueError()
            files[name] = base64.b64decode(value, validate=True)
        if len(database) + sum(map(len, files.values())) > MAX_BUNDLE//3:
            raise ValueError()
    except Exception:
        raise ValueError('Snapshot authentication or structure validation failed') from None
    destination.mkdir(mode=0o700)
    marker = destination/'RESTORE_INCOMPLETE'
    marker.write_text('Do not serve or run workers from this restore until validation succeeds.')
    instance = destination/'instance'
    uploads = destination/'uploads'
    instance.mkdir(); uploads.mkdir()
    (instance/'restored.db').write_bytes(database)
    for name, raw in files.items():
        path = uploads/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    settings = {
        'ENVIRONMENT': 'testing', 'TESTING': True, 'INSTANCE_PATH': str(instance),
        'UPLOAD_FOLDER': str(uploads), 'SQLALCHEMY_DATABASE_URI': 'sqlite:///restored.db',
        'SECRET_KEY': secrets.token_hex(32), 'PUBLIC_BASE_URL': 'https://restore.example.invalid',
        'KYC_ENCRYPTION_KEY': current_app.config['KYC_ENCRYPTION_KEY'],
        'KYC_KEY_ID': current_app.config['KYC_KEY_ID'],
        'KYC_DECRYPTION_KEYS': current_app.config.get('KYC_DECRYPTION_KEYS', {}),
        'DOCUMENT_SOURCE_ROOTS': data['document_source_roots'],
        'PAYSTACK_ENABLED': False, 'STRIPE_ENABLED': False, 'ESIM_SIMULATION_ENABLED': False,
        'ESIM_PROVIDER_MODE': 'disabled', 'REFUND_PROVIDER_MODE': 'disabled', 'PAYMENT_REFUNDS_ENABLED': False,
    }
    from app import create_app
    recovered = create_app(settings)
    try:
        with recovered.app_context():
            result = validate_snapshot()
    except Exception:
        raise ValueError('Restore validation failed; retain the incomplete directory for private review') from None
    finally:
        with recovered.app_context():
            db.session.remove(); db.engine.dispose()
    # No key material, credentials or signing secret is persisted in this map.
    (destination/'storage-map.json').write_text(json.dumps({'DOCUMENT_SOURCE_ROOTS': data['document_source_roots']}, indent=2))
    marker.unlink()
    return {'restored': True, 'providers_enabled': False, **result}


def register(app):
    @app.cli.command('backup-state')
    @click.argument('destination', type=click.Path())
    def backup_state(destination):
        """Encrypt a consistent SQLite + referenced-document snapshot; keys stay separate."""
        try: click.echo(json.dumps(snapshot(destination)))
        except Exception: raise click.ClickException('Backup failed; inspect private storage/key configuration; no existing backup was replaced') from None

    @app.cli.command('restore-state')
    @click.argument('bundle', type=click.Path(exists=True))
    @click.argument('destination', type=click.Path())
    def restore_state(bundle, destination):
        """Restore to a NEW private directory, validate keys/data, leave providers off."""
        try: click.echo(json.dumps(restore(bundle, destination)))
        except ValueError as error: raise click.ClickException(str(error)) from None
