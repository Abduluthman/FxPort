"""Existing ORM models, shared through the unbound database extension."""
from extensions import db
from sqlalchemy import event
from payment_values import minor_units
from money_schema import attach_invariants

# DATABASE MODELS
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    country = db.Column(db.String(10))
    currency = db.Column(db.String(5))
    # KYC
    first_name = db.Column(db.String(50), nullable=False)
    middle_name = db.Column(db.String(50))
    last_name = db.Column(db.String(50), nullable=False)
    dob = db.Column(db.String(20))
    phone = db.Column(db.String(20))
    kyc_document_type = db.Column(db.String(50))
    kyc_document_file = db.Column(db.String(200))
    role = db.Column(db.String(20), default="user")
    kyc_completed = db.Column(db.Boolean, default=False)
    email_normalized = db.Column(db.String(120), unique=True, nullable=False)
    email_verified = db.Column(db.Boolean, nullable=False, default=False)
    session_version = db.Column(db.Integer, nullable=False, default=1)
    account_state = db.Column(db.String(20), nullable=False, default='active')
    display_currency = db.Column(db.String(5), nullable=True)
    closed_at = db.Column(db.BigInteger, nullable=True)
    closure_reason = db.Column(db.String(500), nullable=True)
    document_retention = db.Column(db.String(40), nullable=False, default='retain_for_review')
    legacy_kyc_completed = db.Column(db.Boolean, nullable=True)
    __table_args__ = (db.CheckConstraint("account_state IN ('active','suspended','closed')", name='account_state'),)
    @property
    def full_name(self):
        return " ".join(filter(None, [
            self.first_name,
            self.middle_name,
            self.last_name
    ]))

class Wallet(db.Model):
    __table_args__ = (
        db.UniqueConstraint('user_id', 'currency', name='uq_wallet_user_currency'),
        db.UniqueConstraint('id', 'currency', name='uq_wallet_id_currency'),
        db.CheckConstraint("typeof(balance_minor) = 'integer' AND balance_minor >= 0 AND balance_minor <= 9000000000000000", name='available_bounds'),
        db.CheckConstraint("typeof(reserved_minor) = 'integer' AND reserved_minor >= 0 AND reserved_minor <= 9000000000000000", name='reserved_bounds'),
        db.CheckConstraint("currency IN ('NGN','USD','GBP','EUR','CAD','INR')", name='wallet_currency'),
    )
    id = db.Column(db.Integer, primary_key=True)
    balance = db.Column(db.Float, default=0)
    balance_minor = db.Column(db.BigInteger, nullable=False, default=0)
    reserved_minor = db.Column(db.BigInteger, nullable=False, default=0)
    currency = db.Column(db.String(5), default="NGN", nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", name="fk_wallet_user_id"), nullable=False)

class EsimPurchase(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", name="fk_esim_purchase_user_id"), nullable=False)
    plan_id = db.Column(db.String(50))
    country = db.Column(db.String(50))
    amount = db.Column(db.Float)
    amount_minor = db.Column(db.BigInteger, nullable=True)
    currency = db.Column(db.String(5), nullable=True)
    money_review_required = db.Column(db.Boolean, nullable=False, default=False)
    status = db.Column(db.String(20))  # "pending", "active", "failed"
    esim_data = db.Column(db.JSON)  # stores QR code, activation info


class AdminAuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, db.ForeignKey("user.id", name="fk_audit_admin_id"), nullable=False)
    action = db.Column(db.String(100), nullable=False)
    target_user_id = db.Column(db.Integer, db.ForeignKey("user.id", name="fk_audit_target_user_id"))
    details = db.Column(db.Text)
    ip_address = db.Column(db.String(45))
    created_at = db.Column(db.DateTime, default=db.func.now())

class Transaction(db.Model):
    __tablename__ = "transactions"
    __table_args__ = (
        db.CheckConstraint("typeof(amount_minor) = 'integer' AND amount_minor >= 0 AND amount_minor <= 9000000000000000", name='amount_bounds'),
        db.CheckConstraint("currency IN ('NGN','USD','GBP','EUR','CAD','INR')", name='transaction_currency'),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    reference = db.Column(db.String(120), unique=True, nullable=False)
    gateway = db.Column(db.String(20))  # paystack | stripe
    stripe_session_id = db.Column(db.String(255), nullable=True, unique=True, index=True)
    type = db.Column(db.String(50))
    amount = db.Column(db.Float)
    amount_minor = db.Column(db.BigInteger, nullable=False)
    legacy_imported = db.Column(db.Boolean, nullable=False, default=False)
    initiation_key = db.Column(db.String(120), unique=True, nullable=True)
    checkout_url = db.Column(db.String(2048), nullable=True)
    last_error = db.Column(db.String(60), nullable=True)
    currency = db.Column(db.String(5), default="NGN", nullable=False)
    status = db.Column(db.String(50), default="pending")
    created_at = db.Column(db.DateTime, server_default=db.func.now())

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)

    title = db.Column(db.String(120), nullable=False)
    message = db.Column(db.String(255), nullable=False)
    type = db.Column(db.String(50), nullable=False)  # wallet, payment, kyc, esim

    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class LedgerAccount(db.Model):
    __tablename__ = 'ledger_account'
    key = db.Column(db.String(160), primary_key=True)
    currency = db.Column(db.String(5), nullable=False)
    __table_args__ = (db.UniqueConstraint('key', 'currency', name='uq_account_currency'),)


class LedgerPosting(db.Model):
    """One immutable, balanced two-leg journal; both accounts share its currency."""
    __tablename__ = 'ledger_posting'
    id = db.Column(db.Integer, primary_key=True)
    operation_key = db.Column(db.String(200), unique=True, nullable=False)
    debit_account = db.Column(db.String(160), nullable=False)
    credit_account = db.Column(db.String(160), nullable=False)
    currency = db.Column(db.String(5), nullable=False)
    amount_minor = db.Column(db.BigInteger, nullable=False)
    wallet_id = db.Column(db.Integer, nullable=True)
    action = db.Column(db.String(30), nullable=False)
    reverses_id = db.Column(db.Integer, db.ForeignKey('ledger_posting.id'), unique=True, nullable=True)
    compensates_id = db.Column(db.Integer, db.ForeignKey('ledger_posting.id'), nullable=True)
    created_at = db.Column(db.DateTime, server_default=db.func.now())
    __table_args__ = (
        db.CheckConstraint("typeof(amount_minor) = 'integer' AND amount_minor > 0 AND amount_minor <= 9000000000000000", name='posting_bounds'),
        db.CheckConstraint('debit_account != credit_account', name='distinct_accounts'),
        db.ForeignKeyConstraint(['debit_account','currency'], ['ledger_account.key','ledger_account.currency']),
        db.ForeignKeyConstraint(['credit_account','currency'], ['ledger_account.key','ledger_account.currency']),
        db.ForeignKeyConstraint(['wallet_id','currency'], ['wallet.id','wallet.currency']),
    )


class Reservation(db.Model):
    __tablename__ = 'reservation'
    reference = db.Column(db.String(120), primary_key=True)
    wallet_id = db.Column(db.Integer, nullable=False)
    currency = db.Column(db.String(5), nullable=False)
    amount_minor = db.Column(db.BigInteger, nullable=False)
    state = db.Column(db.String(20), nullable=False)
    __table_args__ = (
        db.CheckConstraint("typeof(amount_minor) = 'integer' AND amount_minor > 0 AND amount_minor <= 9000000000000000", name='reservation_bounds'),
        db.CheckConstraint("state IN ('reserved','captured','released')", name='reservation_state'),
        db.ForeignKeyConstraint(['wallet_id','currency'], ['wallet.id','wallet.currency']),
    )


class PaymentEvent(db.Model):
    __tablename__ = 'payment_event'
    id = db.Column(db.Integer, primary_key=True)
    gateway = db.Column(db.String(20), nullable=False)
    event_key = db.Column(db.String(200), nullable=False)
    payload_digest = db.Column(db.String(64), nullable=False)
    reference = db.Column(db.String(120), nullable=True)
    outcome = db.Column(db.String(40), nullable=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())
    __table_args__ = (db.UniqueConstraint('gateway','event_key', name='uq_provider_event'),)


class KycSubmission(db.Model):
    __tablename__ = 'kyc_submission'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    version = db.Column(db.Integer, nullable=False)
    state = db.Column(db.String(20), nullable=False, default='pending')
    document_path = db.Column(db.String(500), nullable=True)
    media_type = db.Column(db.String(50), nullable=True)
    key_id = db.Column(db.String(80), nullable=False, default='primary')
    document_digest = db.Column(db.String(64), nullable=True)
    identity_snapshot = db.Column(db.JSON, nullable=True)
    reason = db.Column(db.String(500), nullable=True)
    reviewer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    submitted_at = db.Column(db.BigInteger, nullable=False)
    reviewed_at = db.Column(db.BigInteger, nullable=True)
    legacy_imported = db.Column(db.Boolean, nullable=False, default=False)
    __table_args__ = (
        db.UniqueConstraint('user_id','version',name='uq_kyc_version'),
        db.CheckConstraint("state IN ('pending','approved','rejected','needs_resubmission')", name='kyc_state'),
    )


class AccountToken(db.Model):
    __tablename__ = 'account_token'
    digest = db.Column(db.String(64), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    purpose = db.Column(db.String(30), nullable=False)
    target_email = db.Column(db.String(120), nullable=False)
    session_version = db.Column(db.Integer, nullable=False)
    expires_at = db.Column(db.BigInteger, nullable=False)
    consumed_at = db.Column(db.BigInteger, nullable=True)


class AuthThrottle(db.Model):
    __tablename__ = 'auth_throttle'
    key = db.Column(db.String(64), primary_key=True)
    window_start = db.Column(db.BigInteger, nullable=False)
    attempts = db.Column(db.Integer, nullable=False)


class MailOutbox(db.Model):
    __tablename__ = 'mail_outbox'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    purpose = db.Column(db.String(30), nullable=False)
    encrypted_payload = db.Column(db.LargeBinary, nullable=False)
    key_id = db.Column(db.String(80), nullable=False, default='primary')
    state = db.Column(db.String(20), nullable=False, default='pending')
    attempts = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.BigInteger, nullable=False)
    last_error = db.Column(db.String(50), nullable=True)


class EsimOffer(db.Model):
    __tablename__='esim_offer'
    id=db.Column(db.String(80),primary_key=True)
    provider=db.Column(db.String(30),nullable=False)
    package_code=db.Column(db.String(120),nullable=False)
    title=db.Column(db.String(120),nullable=False)
    country=db.Column(db.String(2),nullable=False)
    data_mb=db.Column(db.Integer,nullable=False)
    duration_days=db.Column(db.Integer,nullable=False)
    sell_minor=db.Column(db.BigInteger,nullable=False)
    cost_units=db.Column(db.BigInteger,nullable=False)
    cost_currency=db.Column(db.String(5),nullable=False,default='USD')
    cost_exponent=db.Column(db.Integer,nullable=False,default=4)
    version=db.Column(db.Integer,nullable=False,default=1)
    active=db.Column(db.Boolean,nullable=False,default=False)
    __table_args__=(db.CheckConstraint("typeof(sell_minor)='integer' AND sell_minor>0 AND sell_minor<=9000000000000000",name='offer_price'),db.CheckConstraint("typeof(cost_units)='integer' AND cost_units>=0 AND cost_units<=9000000000000000",name='offer_cost'))


class EsimQuote(db.Model):
    __tablename__='esim_quote'
    reference=db.Column(db.String(64),primary_key=True)
    user_id=db.Column(db.Integer,db.ForeignKey('user.id'),nullable=False)
    offer_id=db.Column(db.String(80),db.ForeignKey('esim_offer.id'),nullable=False)
    snapshot=db.Column(db.JSON,nullable=False)
    amount_minor=db.Column(db.BigInteger,nullable=False)
    currency=db.Column(db.String(5),nullable=False,default='NGN')
    expires_at=db.Column(db.BigInteger,nullable=False)


class EsimOrder(db.Model):
    __tablename__='esim_order'
    reference=db.Column(db.String(64),primary_key=True)
    user_id=db.Column(db.Integer,db.ForeignKey('user.id'),nullable=False)
    wallet_id=db.Column(db.Integer,nullable=False)
    quote_reference=db.Column(db.String(64),db.ForeignKey('esim_quote.reference'),nullable=False,unique=True)
    idempotency_key=db.Column(db.String(64),nullable=False,unique=True)
    snapshot=db.Column(db.JSON,nullable=False)
    amount_minor=db.Column(db.BigInteger,nullable=False)
    currency=db.Column(db.String(5),nullable=False)
    state=db.Column(db.String(30),nullable=False)
    provider_order_id=db.Column(db.String(120),nullable=True,unique=True)
    provider_profile_id=db.Column(db.String(120),nullable=True,unique=True)
    provider_status=db.Column(db.String(40),nullable=True)
    observed_cost_units=db.Column(db.BigInteger,nullable=True)
    cancelled_cost_units=db.Column(db.BigInteger,nullable=True)
    encrypted_activation=db.Column(db.LargeBinary,nullable=True)
    key_id=db.Column(db.String(80),nullable=True)
    last_error=db.Column(db.String(60),nullable=True)
    created_at=db.Column(db.BigInteger,nullable=False)
    updated_at=db.Column(db.BigInteger,nullable=False)
    __table_args__=(db.ForeignKeyConstraint(['wallet_id','currency'],['wallet.id','wallet.currency']),db.CheckConstraint("currency='NGN' AND typeof(amount_minor)='integer' AND amount_minor>0 AND amount_minor<=9000000000000000",name='order_money'),db.CheckConstraint("state IN ('reserved','provisioning','pending','unknown','succeeded','failed','refund_pending','partially_refunded','refunded')",name='order_state'))


class OrderJob(db.Model):
    __tablename__='order_job'
    id=db.Column(db.Integer,primary_key=True)
    order_reference=db.Column(db.String(64),db.ForeignKey('esim_order.reference'),nullable=False,unique=True)
    state=db.Column(db.String(20),nullable=False,default='ready')
    lease_token=db.Column(db.String(64),nullable=True)
    lease_until=db.Column(db.BigInteger,nullable=False,default=0)
    not_before=db.Column(db.BigInteger,nullable=False,default=0)
    attempts=db.Column(db.Integer,nullable=False,default=0)
    submitted=db.Column(db.Boolean,nullable=False,default=False)


class Refund(db.Model):
    __tablename__='refund'
    reference=db.Column(db.String(64),primary_key=True)
    kind=db.Column(db.String(30),nullable=False)
    order_reference=db.Column(db.String(64),db.ForeignKey('esim_order.reference'),nullable=True)
    transaction_id=db.Column(db.Integer,db.ForeignKey('transactions.id'),nullable=True)
    user_id=db.Column(db.Integer,db.ForeignKey('user.id'),nullable=False)
    wallet_id=db.Column(db.Integer,nullable=False)
    amount_minor=db.Column(db.BigInteger,nullable=False)
    currency=db.Column(db.String(5),nullable=False)
    idempotency_key=db.Column(db.String(64),nullable=False,unique=True)
    requested_by=db.Column(db.Integer,db.ForeignKey('user.id'),nullable=False)
    reason=db.Column(db.String(500),nullable=False)
    state=db.Column(db.String(30),nullable=False,default='pending')
    provider_refund_id=db.Column(db.String(120),nullable=True,unique=True)
    last_error=db.Column(db.String(60),nullable=True)
    created_at=db.Column(db.BigInteger,nullable=False)
    completed_at=db.Column(db.BigInteger,nullable=True)
    __table_args__=(db.ForeignKeyConstraint(['wallet_id','currency'],['wallet.id','wallet.currency']),db.CheckConstraint("kind IN ('purchase_wallet','external_payment')",name='refund_kind'),db.CheckConstraint("state IN ('pending','unknown','processing','succeeded','failed')",name='refund_state'),db.CheckConstraint("currency='NGN' AND typeof(amount_minor)='integer' AND amount_minor>0 AND amount_minor<=9000000000000000",name='refund_amount'),db.CheckConstraint("(kind='purchase_wallet' AND order_reference IS NOT NULL AND transaction_id IS NULL) OR (kind='external_payment' AND transaction_id IS NOT NULL AND order_reference IS NULL)",name='refund_target'))


class RefundJob(db.Model):
    __tablename__='refund_job'
    id=db.Column(db.Integer,primary_key=True)
    refund_reference=db.Column(db.String(64),db.ForeignKey('refund.reference'),nullable=False,unique=True)
    state=db.Column(db.String(20),nullable=False,default='ready')
    lease_token=db.Column(db.String(64),nullable=True)
    lease_until=db.Column(db.BigInteger,nullable=False,default=0)
    not_before=db.Column(db.BigInteger,nullable=False,default=0)
    submitted=db.Column(db.Boolean,nullable=False,default=False)
    attempts=db.Column(db.Integer,nullable=False,default=0)


def _minor(value, currency):
    result = minor_units(value, currency)
    if result > 9_000_000_000_000_000:
        raise ValueError('Amount exceeds supported bounds')
    return result


@event.listens_for(User, 'before_insert')
def normalize_user(mapper, connection, user):
    user.email_normalized = user.email.strip().casefold()
    user.display_currency = user.display_currency or user.currency or 'NGN'


@event.listens_for(Wallet, 'before_insert')
def wallet_amount(mapper, connection, wallet):
    wallet.currency = wallet.currency or 'NGN'
    if wallet.balance_minor is None:
        wallet.balance_minor = _minor(wallet.balance or 0, wallet.currency)
    wallet.reserved_minor = wallet.reserved_minor or 0


@event.listens_for(Transaction, 'before_insert')
def transaction_amount(mapper, connection, transaction):
    transaction.currency = transaction.currency or 'NGN'
    if transaction.amount_minor is None:
        transaction.amount_minor = _minor(transaction.amount, transaction.currency)


@event.listens_for(Wallet, 'after_insert')
def opening_balance(mapper, connection, wallet):
    if not wallet.balance_minor:
        return
    accounts = LedgerAccount.__table__
    opening, available = f'opening:{wallet.currency}', f'wallet:{wallet.id}:available'
    connection.exec_driver_sql('INSERT OR IGNORE INTO ledger_account (key,currency) VALUES (?,?)', (opening,wallet.currency))
    connection.execute(accounts.insert().values(key=available,currency=wallet.currency))
    connection.execute(LedgerPosting.__table__.insert().values(operation_key=f'opening:{wallet.id}', debit_account=opening, credit_account=available, currency=wallet.currency, amount_minor=wallet.balance_minor, wallet_id=wallet.id, action='opening'))


attach_invariants(db.metadata)
from security_schema import attach
attach(db.metadata)
from provisioning_schema import attach as attach_provisioning
attach_provisioning(db.metadata)


# Additive read-path indexes; the migration freezes its own declaration list.
from read_indexes import INDEXES as READ_INDEXES
for _index_name,_table_name,_columns in READ_INDEXES:
    db.Index(_index_name,*(db.metadata.tables[_table_name].c[column] for column in _columns))
