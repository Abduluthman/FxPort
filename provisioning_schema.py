from sqlalchemy import event
from sqlalchemy.schema import DDL


def attach(metadata):
    statements=[
        "CREATE TRIGGER IF NOT EXISTS compensation_bounds BEFORE INSERT ON ledger_posting WHEN NEW.compensates_id IS NOT NULL AND (NOT EXISTS(SELECT 1 FROM ledger_posting original WHERE original.id=NEW.compensates_id AND original.currency=NEW.currency AND original.wallet_id IS NEW.wallet_id) OR NEW.amount_minor + COALESCE((SELECT sum(amount_minor) FROM ledger_posting WHERE compensates_id=NEW.compensates_id),0) > (SELECT amount_minor FROM ledger_posting WHERE id=NEW.compensates_id) OR EXISTS(SELECT 1 FROM ledger_posting WHERE reverses_id=NEW.compensates_id)) BEGIN SELECT RAISE(ABORT,'compensation exceeds original posting'); END",
        "CREATE TRIGGER IF NOT EXISTS reversal_after_compensation BEFORE INSERT ON ledger_posting WHEN NEW.reverses_id IS NOT NULL AND EXISTS(SELECT 1 FROM ledger_posting WHERE compensates_id=NEW.reverses_id) BEGIN SELECT RAISE(ABORT,'posting already compensated'); END",
        "CREATE TRIGGER IF NOT EXISTS quote_immutable BEFORE UPDATE ON esim_quote BEGIN SELECT RAISE(ABORT,'immutable quote'); END",
        "CREATE TRIGGER IF NOT EXISTS order_terms_immutable BEFORE UPDATE ON esim_order WHEN NEW.user_id IS NOT OLD.user_id OR NEW.wallet_id IS NOT OLD.wallet_id OR NEW.quote_reference IS NOT OLD.quote_reference OR NEW.reference IS NOT OLD.reference OR NEW.idempotency_key IS NOT OLD.idempotency_key OR NEW.amount_minor IS NOT OLD.amount_minor OR NEW.currency IS NOT OLD.currency OR NEW.snapshot IS NOT OLD.snapshot OR (OLD.provider_order_id IS NOT NULL AND NEW.provider_order_id IS NOT OLD.provider_order_id) OR (OLD.provider_profile_id IS NOT NULL AND NEW.provider_profile_id IS NOT OLD.provider_profile_id) BEGIN SELECT RAISE(ABORT,'immutable order terms'); END",
        "CREATE TRIGGER IF NOT EXISTS refund_terms_immutable BEFORE UPDATE ON refund WHEN NEW.kind IS NOT OLD.kind OR NEW.user_id IS NOT OLD.user_id OR NEW.wallet_id IS NOT OLD.wallet_id OR NEW.transaction_id IS NOT OLD.transaction_id OR NEW.order_reference IS NOT OLD.order_reference OR NEW.amount_minor IS NOT OLD.amount_minor OR NEW.currency IS NOT OLD.currency OR NEW.reference IS NOT OLD.reference OR NEW.idempotency_key IS NOT OLD.idempotency_key OR (OLD.provider_refund_id IS NOT NULL AND NEW.provider_refund_id IS NOT OLD.provider_refund_id) OR (OLD.state IN ('succeeded','failed') AND NEW.state!=OLD.state) BEGIN SELECT RAISE(ABORT,'immutable refund terms'); END",
    ]
    for table in ('esim_order','esim_quote','refund'):
        statements.append(f"CREATE TRIGGER IF NOT EXISTS {table}_retain BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT,'retain order and refund evidence'); END")
    for statement in statements:event.listen(metadata,'after_create',DDL(statement).execute_if(dialect='sqlite'))
    return statements
