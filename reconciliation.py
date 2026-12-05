"""Read-only financial exception reporting. Never guesses corrective postings."""
import json
import click
from sqlalchemy import select
from sqlalchemy.orm import Session
from extensions import db
from models import Wallet, LedgerPosting, Transaction, PaymentEvent, Reservation, User,EsimOrder,Refund


def report():
    issues = []
    with Session(db.engine) as session:
        # One read snapshot across all queries, consistent even while writers run.
        session.connection().exec_driver_sql('BEGIN')
        postings = session.scalars(select(LedgerPosting)).all()
        totals = {}
        for row in postings:
            totals[row.debit_account] = totals.get(row.debit_account, 0) - row.amount_minor
            totals[row.credit_account] = totals.get(row.credit_account, 0) + row.amount_minor
        for wallet in session.scalars(select(Wallet)):
            owner=session.get(User,wallet.user_id)
            if owner and owner.account_state!='active' and (wallet.balance_minor or wallet.reserved_minor):
                issues.append({'kind':'inactive_account_with_funds','wallet_id':wallet.id,'state':owner.account_state,'action':'retain funds and review obligations; do not discard or auto-refund'})
            for bucket, actual in [('available',wallet.balance_minor), ('reserved',wallet.reserved_minor)]:
                expected = totals.get(f'wallet:{wallet.id}:{bucket}', 0)
                if expected != actual:
                    issues.append({'kind':'wallet_ledger_mismatch','wallet_id':wallet.id,'bucket':bucket,'stored_minor':str(actual),'ledger_minor':str(expected),'action':'review postings and balance; do not auto-repair'})
            reserved = sum(item.amount_minor for item in session.scalars(select(Reservation).where(Reservation.wallet_id==wallet.id, Reservation.state=='reserved')))
            if reserved != wallet.reserved_minor:
                issues.append({'kind':'reservation_mismatch','wallet_id':wallet.id,'action':'review open reservations'})
        by_key = {row.operation_key: row for row in postings}
        for tx in session.scalars(select(Transaction)):
            row = by_key.get(f'payment:{tx.id}')
            if tx.type == 'fund' and tx.status != 'success':
                issues.append({'kind':'unsettled_payment','reference':tx.reference,'status':tx.status,'last_error':tx.last_error,'gateway':tx.gateway,'action':'query provider by existing reference/session before any retry'})
            if tx.type == 'fund' and not tx.legacy_imported and tx.status == 'success' and (row is None or row.amount_minor != tx.amount_minor or row.currency != tx.currency):
                issues.append({'kind':'payment_posting_mismatch','reference':tx.reference,'action':'review settlement and journal'})
        for item in session.scalars(select(PaymentEvent).where(PaymentEvent.outcome.not_in(['settled','duplicate','ignored']))):
            issues.append({'kind':'payment_event_exception','event_id':item.id,'reference':item.reference,'outcome':item.outcome,'action':'review provider evidence and local transaction'})
        for order in session.scalars(select(EsimOrder)):
            held=session.get(Reservation,order.reference)
            transaction=session.scalar(select(Transaction).where(Transaction.reference==order.reference))
            expected_status='failed' if order.state=='failed' else 'success' if order.state in ('succeeded','refund_pending','partially_refunded','refunded') else 'pending'
            if transaction is None or transaction.user_id!=order.user_id or transaction.currency!=order.currency or transaction.amount_minor!=order.amount_minor or transaction.status!=expected_status:issues.append({'kind':'order_transaction_mismatch','reference':order.reference,'action':'review order, provider evidence and linked transaction'})
            if order.state in ('reserved','provisioning','pending','unknown'):
                issues.append({'kind':'unsettled_order','reference':order.reference,'state':order.state,'provider_order_id':order.provider_order_id,'action':'query existing provider order/client reference; never create a replacement for an uncertain order'})
                if held is None or held.state!='reserved':issues.append({'kind':'order_reservation_mismatch','reference':order.reference,'action':'review reservation and order state'})
            if order.state in ('succeeded','refund_pending','partially_refunded','refunded'):
                if held is None or held.state!='captured':issues.append({'kind':'order_reservation_mismatch','reference':order.reference,'action':'review captured reservation'})
                capture=by_key.get('capture:'+order.reference)
                if capture is None or capture.amount_minor!=order.amount_minor or not order.encrypted_activation:issues.append({'kind':'order_capture_mismatch','reference':order.reference,'action':'review provider proof and captured funds'})
                if order.observed_cost_units!=order.snapshot['cost_units']:issues.append({'kind':'provider_cost_mismatch','reference':order.reference,'expected_cost_units':str(order.snapshot['cost_units']),'observed_cost_units':str(order.observed_cost_units) if order.observed_cost_units is not None else None,'action':'reconcile provider billing in its native USD/10000 units; do not relabel NGN'})
            if order.state=='failed' and (held is None or held.state!='released'):issues.append({'kind':'order_reservation_mismatch','reference':order.reference,'action':'review failed-order release'})
            if order.provider_status=='cancelled' and order.cancelled_cost_units!=order.snapshot['cost_units']:issues.append({'kind':'provider_cancel_cost_unverified','reference':order.reference,'action':'reconcile actual provider cancellation credit separately from customer wallet credit'})
        for row in session.scalars(select(Refund)):
            if row.state in ('pending','processing','unknown'):issues.append({'kind':'unsettled_refund','reference':row.reference,'state':row.state,'refund_kind':row.kind,'action':'query the same refund/cancellation identifier; do not issue a new refund'})
            if row.state=='succeeded':
                key=('purchase-refund:' if row.kind=='purchase_wallet' else 'capture:')+row.reference
                posting=by_key.get(key)
                original=by_key.get(('capture:'+row.order_reference) if row.kind=='purchase_wallet' else f'payment:{row.transaction_id}')
                if posting is None or original is None or posting.amount_minor!=row.amount_minor or posting.compensates_id!=original.id:issues.append({'kind':'refund_posting_mismatch','reference':row.reference,'action':'review refund receipt and linked compensation'})
    return {'status':'exceptions' if issues else 'balanced','issues':issues,'repair_performed':False}


def register_commands(app):
    @app.cli.command('reconcile-money')
    def reconcile_money():
        """Print financial exceptions without changing records or calling providers."""
        result = report()
        click.echo(json.dumps(result, indent=2))
        if result['issues']:
            raise click.exceptions.Exit(2)

    @app.cli.command('money-preflight')
    def preflight():
        """Check legacy money values and duplicate wallets before migration."""
        from migration_safety import money_preflight
        with db.engine.connect() as connection:
            issues = money_preflight(connection)
        click.echo(json.dumps({'issues':issues,'safe_to_convert':not issues}, indent=2))
        if issues:
            raise click.exceptions.Exit(2)
