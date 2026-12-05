"""Serialized integer accounting. Provider I/O never belongs inside this boundary."""
from contextlib import contextmanager
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from extensions import db
from models import Wallet, LedgerAccount, LedgerPosting, Reservation
from payment_values import major_units

MAX_MINOR = 9_000_000_000_000_000


class MoneyError(ValueError):
    pass


def commit_transaction(session):
    session.commit()


@contextmanager
def atomic():
    if db.engine.dialect.name != 'sqlite':
        raise MoneyError('Unsupported accounting database')
    with Session(db.engine, expire_on_commit=False) as session:
        try:
            session.execute(text('BEGIN IMMEDIATE'))
            yield session
            commit_transaction(session)
        except BaseException:
            session.rollback()
            raise
    db.session.expire_all()


def integer(value, *, positive=True):
    if type(value) is not int or value < (1 if positive else 0) or value > MAX_MINOR:
        raise MoneyError('Invalid minor-unit amount')
    return value


def account(session, key, currency):
    found = session.get(LedgerAccount, key)
    if found is None:
        session.add(LedgerAccount(key=key, currency=currency))
        session.flush()
    elif found.currency != currency:
        raise MoneyError('Account denomination mismatch')
    return key


def post(session, key, debit, credit, amount, currency, *, wallet_id=None, action=None, reverses=None, compensates=None):
    integer(amount)
    previous = session.scalar(select(LedgerPosting).where(LedgerPosting.operation_key == key))
    terms = (debit, credit, amount, currency, wallet_id, action, reverses, compensates)
    if previous:
        if (previous.debit_account, previous.credit_account, previous.amount_minor, previous.currency, previous.wallet_id, previous.action, previous.reverses_id, previous.compensates_id) != terms:
            raise MoneyError('Idempotency key reused with different terms')
        return previous, False
    account(session, debit, currency)
    account(session, credit, currency)
    row = LedgerPosting(operation_key=key, debit_account=debit, credit_account=credit,
                        amount_minor=amount, currency=currency, wallet_id=wallet_id,
                        action=action, reverses_id=reverses, compensates_id=compensates)
    session.add(row)
    session.flush()
    return row, True


def wallet_for(session, wallet_id):
    wallet = session.get(Wallet, wallet_id)
    if wallet is None:
        raise MoneyError('Wallet not found')
    integer(wallet.balance_minor, positive=False)
    integer(wallet.reserved_minor, positive=False)
    return wallet


def sync_legacy(wallet):
    # Compatibility display only. Never read this Float to make a financial decision.
    wallet.balance = float(major_units(wallet.balance_minor, wallet.currency))


def credit(session, wallet_id, amount, currency, key, *, source='clearing:paystack'):
    wallet = wallet_for(session, wallet_id)
    if wallet.currency != currency:
        raise MoneyError('Wallet denomination mismatch')
    row, created = post(session, key, f'{source}:{currency}', f'wallet:{wallet.id}:available', amount, currency, wallet_id=wallet.id, action='credit')
    if created:
        integer(wallet.balance_minor + amount, positive=False)
        wallet.balance_minor += amount
        sync_legacy(wallet)
    return row


def reserve(session, wallet_id, amount, currency, reference):
    integer(amount)
    wallet = wallet_for(session, wallet_id)
    existing = session.get(Reservation, reference)
    if existing:
        if (existing.wallet_id, existing.amount_minor, existing.currency) != (wallet_id, amount, currency):
            raise MoneyError('Reservation key reused with different terms')
        return existing
    if wallet.currency != currency or wallet.balance_minor < amount:
        raise MoneyError('Insufficient balance or denomination mismatch')
    integer(wallet.reserved_minor + amount, positive=False)
    post(session, 'reserve:' + reference, f'wallet:{wallet.id}:available', f'wallet:{wallet.id}:reserved', amount, currency, wallet_id=wallet.id, action='reserve')
    wallet.balance_minor -= amount
    wallet.reserved_minor += amount
    sync_legacy(wallet)
    item = Reservation(reference=reference, wallet_id=wallet.id, currency=currency, amount_minor=amount, state='reserved')
    session.add(item)
    session.flush()
    return item


def finish_reservation(session, reference, action, *, destination=None, posting_action=None, compensates=None):
    if action not in ('capture', 'release'):
        raise MoneyError('Invalid reservation operation')
    item = session.get(Reservation, reference)
    if item is None:
        raise MoneyError('Reservation not found')
    target = 'captured' if action == 'capture' else 'released'
    if item.state == target:
        return item
    if item.state != 'reserved':
        raise MoneyError('Reservation already finalized')
    wallet = wallet_for(session, item.wallet_id)
    if wallet.currency != item.currency or wallet.reserved_minor < item.amount_minor:
        raise MoneyError('Reservation requires review')
    destination = (destination or f'revenue:esim:{item.currency}') if action == 'capture' else f'wallet:{wallet.id}:available'
    post(session, action + ':' + reference, f'wallet:{wallet.id}:reserved', destination, item.amount_minor, item.currency, wallet_id=wallet.id, action=posting_action or action, compensates=compensates)
    wallet.reserved_minor -= item.amount_minor
    if action == 'release':
        integer(wallet.balance_minor + item.amount_minor, positive=False)
        wallet.balance_minor += item.amount_minor
    sync_legacy(wallet)
    item.state = target
    return item


def reverse(session, posting_id, key):
    original = session.get(LedgerPosting, posting_id)
    if original is None or original.action not in ('credit', 'capture'):
        raise MoneyError('Only funding credits or captures can be reversed')
    from models import Refund
    from sqlalchemy import func
    if session.scalar(select(LedgerPosting.id).where(LedgerPosting.compensates_id==posting_id)):
        raise MoneyError('Posting already has linked partial/external compensation')
    if original.operation_key.startswith('payment:'):
        if session.scalar(select(Refund.reference).where(Refund.transaction_id==int(original.operation_key.split(':',1)[1]),Refund.state!='failed')):
            raise MoneyError('Payment already has a refund intent')
    if original.operation_key.startswith('capture:'):
        if session.scalar(select(Refund.reference).where(Refund.order_reference==original.operation_key.split(':',1)[1],Refund.state!='failed')):
            raise MoneyError('Purchase already has a refund intent')
    previous = session.scalar(select(LedgerPosting).where(LedgerPosting.reverses_id == posting_id))
    if previous and previous.operation_key != key:
        raise MoneyError('Posting already reversed')
    wallet = wallet_for(session, original.wallet_id)
    destination = f'wallet:{wallet.id}:available' if original.action == 'capture' else original.debit_account
    row, created = post(session, key, original.credit_account, destination,
                        original.amount_minor, original.currency, wallet_id=wallet.id,
                        action='reversal', reverses=original.id)
    if created:
        delta = -original.amount_minor if original.action == 'credit' else original.amount_minor
        integer(wallet.balance_minor + delta, positive=False)
        wallet.balance_minor += delta
        sync_legacy(wallet)
    return row
