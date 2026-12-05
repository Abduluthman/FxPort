"""Load configuration at factory invocation, never from committed credentials."""
import os
import json
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from sqlalchemy.engine import make_url


class ConfigurationError(ValueError):
    """A configuration field is missing or unsafe; values are never echoed."""


def _keyring():
    try:
        value=json.loads(os.environ.get('KYC_DECRYPTION_KEYS','{}'))
        if not isinstance(value,dict):raise ValueError()
        return value
    except (ValueError,TypeError):raise ConfigurationError('KYC_DECRYPTION_KEYS must be a JSON object') from None


def _source_roots():
    try:
        return json.loads(os.environ.get('DOCUMENT_SOURCE_ROOTS', '[]'))
    except ValueError:
        raise ConfigurationError('DOCUMENT_SOURCE_ROOTS must be a JSON array') from None


def _customer_information():
    try:return json.loads(os.environ.get('FXPORT_CUSTOMER_INFORMATION', '{}'))
    except (ValueError,TypeError):raise ConfigurationError('FXPORT_CUSTOMER_INFORMATION must be a JSON object') from None


class Config:
    @staticmethod
    def from_env():
        environment = os.environ.get("FXPORT_ENV", "development")
        return {
            "ENVIRONMENT": environment,
            "TESTING": environment == "testing",
            "DEBUG": False,
            "INSTANCE_PATH": os.environ.get("FXPORT_INSTANCE_PATH"),
            "SQLALCHEMY_DATABASE_URI": os.environ.get("DATABASE_URL"),
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
            "UPLOAD_FOLDER": os.environ.get("UPLOAD_FOLDER"),
            "PUBLIC_BASE_URL": os.environ.get("PUBLIC_BASE_URL", "http://127.0.0.1:5000"),
            "SECRET_KEY": os.environ.get("SECRET_KEY"),
            "JWT_SECRET_KEY": os.environ.get("JWT_SECRET_KEY"),
            "KYC_ENCRYPTION_KEY": os.environ.get("KYC_ENCRYPTION_KEY"),
            "KYC_KEY_ID": os.environ.get("KYC_KEY_ID", "primary"),
            "KYC_DECRYPTION_KEYS": _keyring(),
            "PAYSTACK_ENABLED": os.environ.get("PAYSTACK_ENABLED", "false"),
            "PAYSTACK_SECRET_KEY": os.environ.get("PAYSTACK_SECRET_KEY"),
            "STRIPE_ENABLED": os.environ.get("STRIPE_ENABLED", "false"),
            "STRIPE_SECRET_KEY": os.environ.get("STRIPE_SECRET_KEY"),
            "STRIPE_WEBHOOK_SECRET": os.environ.get("STRIPE_WEBHOOK_SECRET"),
            "ESIM_SIMULATION_ENABLED": os.environ.get("ESIM_SIMULATION_ENABLED", "false"),
            "ESIM_PROVIDER_MODE": os.environ.get("ESIM_PROVIDER_MODE", "disabled"),
            "PAYMENT_REFUNDS_ENABLED": os.environ.get("PAYMENT_REFUNDS_ENABLED", "false"),
            "REFUND_PROVIDER_MODE": os.environ.get("REFUND_PROVIDER_MODE", "disabled"),
            "DOCUMENT_SOURCE_ROOTS": _source_roots(),
            "BACKUP_ENCRYPTION_KEY": os.environ.get("BACKUP_ENCRYPTION_KEY"),
            "CUSTOMER_INFORMATION": _customer_information(),
            "CSP_MODE": os.environ.get("FXPORT_CSP_MODE","enforce"),
        }


def _boolean(value, name):
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.lower() in ("true", "false", "1", "0"):
        return value.lower() in ("true", "1")
    raise ConfigurationError(f"{name} must be true or false")


def _required(settings, name):
    value = settings.get(name)
    if not isinstance(value, (str, bytes)) or not value.strip():
        raise ConfigurationError(f"{name} is required")
    return value


def validate_config(settings):
    """Validate before directory creation or extension/database initialization."""
    if settings["ENVIRONMENT"] not in ("development", "testing", "production"):
        raise ConfigurationError("FXPORT_ENV must be development, testing or production")
    if settings.get('CSP_MODE') not in ('enforce','report-only'):raise ConfigurationError('FXPORT_CSP_MODE must be enforce or report-only')
    from password_screening import blocklist
    blocklist()
    for field,default,minimum,maximum in [('KYC_GLOBAL_STORAGE_BYTES',1073741824,7340032,1099511627776),('KYC_ACCOUNT_STORAGE_BYTES',67108864,7340032,1073741824),('KYC_MAX_DOCUMENTS_PER_ACCOUNT',20,1,1000)]:
        value=settings.get(field,default)
        if type(value) is not int or not minimum<=value<=maximum:raise ConfigurationError(field+' is outside its supported bounds')
        settings[field]=value
    from customer_information import validate as validate_information
    try:settings['CUSTOMER_INFORMATION']=validate_information(settings.get('CUSTOMER_INFORMATION',{}))
    except (ValueError,TypeError):raise ConfigurationError('CUSTOMER_INFORMATION requires bounded, complete reviewed information') from None
    settings["TESTING"] = _boolean(settings.get("TESTING", False), "TESTING")
    settings['PAYMENT_REFUNDS_ENABLED']=_boolean(settings.get('PAYMENT_REFUNDS_ENABLED',False),'PAYMENT_REFUNDS_ENABLED')
    mode=settings.get('ESIM_PROVIDER_MODE','disabled')
    if mode not in ('disabled','fixture'):raise ConfigurationError('Real eSIM provisioning requires reviewed provider sandbox acceptance; only disabled/fixture modes are available')
    if mode=='fixture' and (not settings['TESTING'] or settings['ENVIRONMENT']=='production'):raise ConfigurationError('Fixture eSIM provider is test-only')
    refund_mode=settings.get('REFUND_PROVIDER_MODE','disabled')
    if refund_mode not in ('disabled','fixture'):raise ConfigurationError('Real refund transport requires sandbox acceptance; only disabled/fixture modes are available')
    if refund_mode=='fixture' and (not settings['TESTING'] or settings['ENVIRONMENT']=='production'):raise ConfigurationError('Fixture refund provider is test-only')
    for name in ("PAYSTACK_ENABLED", "STRIPE_ENABLED", "ESIM_SIMULATION_ENABLED"):
        settings[name] = _boolean(settings[name], name)
    for name in ("INSTANCE_PATH", "UPLOAD_FOLDER"):
        value = _required(settings, name)
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ConfigurationError(f"{name} must be an absolute path")
        settings[name] = str(Path(value).resolve())
    uri = _required(settings, "SQLALCHEMY_DATABASE_URI")
    source_roots = settings.get('DOCUMENT_SOURCE_ROOTS', [])
    if not isinstance(source_roots, list) or len(source_roots) > 8 or any(not isinstance(p, str) or not Path(p).is_absolute() or Path(p).resolve().parent == Path(p).resolve() for p in source_roots):
        raise ConfigurationError('DOCUMENT_SOURCE_ROOTS requires at most eight absolute original upload roots, excluding filesystem roots')
    try:
        make_url(uri)
    except Exception:
        raise ConfigurationError("DATABASE_URL must be a valid SQLAlchemy database URL") from None
    secret = _required(settings, "SECRET_KEY")
    if len(secret) < 32:
        raise ConfigurationError("SECRET_KEY must contain at least 32 characters")
    if not settings.get("JWT_SECRET_KEY"):
        settings["JWT_SECRET_KEY"] = secret
    if len(_required(settings, "JWT_SECRET_KEY")) < 32:
        raise ConfigurationError("JWT_SECRET_KEY must contain at least 32 characters")
    key = _required(settings, "KYC_ENCRYPTION_KEY")
    import re
    if not isinstance(settings.get('KYC_KEY_ID'),str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',settings['KYC_KEY_ID']) or settings['KYC_KEY_ID']=='legacy':
        raise ConfigurationError('KYC_KEY_ID must be an opaque non-legacy key identifier')
    ring=settings.get('KYC_DECRYPTION_KEYS',{})
    if not isinstance(ring,dict):raise ConfigurationError('KYC_DECRYPTION_KEYS must be an object')
    for key_id,old_key in ring.items():
        try:
            if not isinstance(key_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',key_id):raise ValueError()
            if key_id==settings['KYC_KEY_ID']:raise ValueError()
            Fernet(old_key.encode() if isinstance(old_key,str) else old_key)
        except Exception:raise ConfigurationError('KYC_DECRYPTION_KEYS contains an invalid key entry') from None
    try:
        fernet = Fernet(key.encode() if isinstance(key, str) else key)
    except Exception:
        raise ConfigurationError("KYC_ENCRYPTION_KEY must be a valid Fernet key") from None
    base = _required(settings, "PUBLIC_BASE_URL")
    try:
        parsed = urlsplit(base)
        valid = parsed.scheme in ("http", "https") and parsed.hostname and not any((parsed.username, parsed.password, parsed.query, parsed.fragment))
        parsed.port
    except (TypeError, ValueError):
        valid = False
    if not valid:
        raise ConfigurationError("PUBLIC_BASE_URL must be an HTTP(S) URL without credentials, query or fragment")
    if settings["ENVIRONMENT"] == "production" and (parsed.scheme != "https" or parsed.hostname in ("localhost", "127.0.0.1", "::1")):
        raise ConfigurationError("Production PUBLIC_BASE_URL must use HTTPS and a public hostname")
    settings["PUBLIC_BASE_URL"] = base.rstrip("/")
    if settings['ENVIRONMENT'] == 'production':
        settings['TRUSTED_HOSTS'] = [parsed.hostname]
    for flag, key_name in (("PAYSTACK_ENABLED", "PAYSTACK_SECRET_KEY"), ("STRIPE_ENABLED", "STRIPE_SECRET_KEY")):
        if settings[flag]:
            provider_key = _required(settings, key_name)
            if not isinstance(provider_key, str):
                raise ConfigurationError(f"{key_name} must be a string")
            if provider_key.startswith("sk_live_"):
                raise ConfigurationError("Live payments remain disabled pending financial settlement acceptance")
    if settings["STRIPE_ENABLED"]:
        _required(settings, "STRIPE_WEBHOOK_SECRET")
    if settings["ESIM_SIMULATION_ENABLED"] and (not settings["TESTING"] or settings["ENVIRONMENT"] == "production"):
        raise ConfigurationError("ESIM_SIMULATION_ENABLED is restricted to explicit test configurations")
    if settings['ENVIRONMENT'] == 'production' and (settings['TESTING'] or settings.get('DEBUG')):
        raise ConfigurationError('Production must disable testing and debug')
    return fernet
