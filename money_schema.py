"""SQLite invariants shared by fresh schemas and the forward migration."""
from sqlalchemy import event
from sqlalchemy.schema import DDL


def attach_invariants(metadata):
    statements = [
        "CREATE TRIGGER IF NOT EXISTS wallet_denomination_immutable BEFORE UPDATE OF user_id,currency ON wallet WHEN NEW.user_id != OLD.user_id OR NEW.currency != OLD.currency BEGIN SELECT RAISE(ABORT,'immutable wallet denomination'); END",
        "CREATE TRIGGER IF NOT EXISTS transaction_terms_immutable BEFORE UPDATE OF user_id,reference,type,gateway,currency,amount_minor ON transactions WHEN NEW.user_id IS NOT OLD.user_id OR NEW.reference IS NOT OLD.reference OR NEW.type IS NOT OLD.type OR NEW.gateway IS NOT OLD.gateway OR NEW.currency IS NOT OLD.currency OR NEW.amount_minor IS NOT OLD.amount_minor BEGIN SELECT RAISE(ABORT,'immutable transaction terms'); END",
        "CREATE TRIGGER IF NOT EXISTS reservation_terms_immutable BEFORE UPDATE ON reservation WHEN NEW.wallet_id IS NOT OLD.wallet_id OR NEW.reference IS NOT OLD.reference OR NEW.currency IS NOT OLD.currency OR NEW.amount_minor IS NOT OLD.amount_minor OR (OLD.state != 'reserved' AND NEW.state != OLD.state) BEGIN SELECT RAISE(ABORT,'immutable reservation terms or terminal state'); END",
    ]
    for table in ('ledger_account', 'ledger_posting'):
        for action in ('UPDATE', 'DELETE'):
            statements.append(f"CREATE TRIGGER IF NOT EXISTS {table}_{action.lower()}_immutable BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT,'immutable ledger'); END")
    for statement in statements:
        event.listen(metadata, 'after_create', DDL(statement).execute_if(dialect='sqlite'))
    return statements
