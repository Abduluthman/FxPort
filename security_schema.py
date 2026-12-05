from sqlalchemy import event
from sqlalchemy.schema import DDL


def attach(metadata):
    statements=[
        "CREATE TRIGGER IF NOT EXISTS account_delete_forbidden BEFORE DELETE ON user BEGIN SELECT RAISE(ABORT,'use account closure'); END",
        "CREATE TRIGGER IF NOT EXISTS session_version_monotonic BEFORE UPDATE OF session_version ON user WHEN NEW.session_version < OLD.session_version BEGIN SELECT RAISE(ABORT,'session version cannot decrease'); END",
        "CREATE TRIGGER IF NOT EXISTS kyc_terms_immutable BEFORE UPDATE ON kyc_submission WHEN NEW.user_id IS NOT OLD.user_id OR NEW.version IS NOT OLD.version OR NEW.document_path IS NOT OLD.document_path OR NEW.key_id IS NOT OLD.key_id OR NEW.document_digest IS NOT OLD.document_digest OR NEW.identity_snapshot IS NOT OLD.identity_snapshot BEGIN SELECT RAISE(ABORT,'immutable submission evidence'); END",
    ]
    for table in ('admin_audit_log','kyc_submission'):
        statements.append(f"CREATE TRIGGER IF NOT EXISTS {table}_retain BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT,'retain account history'); END")
    statements.append("CREATE TRIGGER IF NOT EXISTS audit_immutable BEFORE UPDATE ON admin_audit_log BEGIN SELECT RAISE(ABORT,'immutable audit'); END")
    for statement in statements:event.listen(metadata,'after_create',DDL(statement).execute_if(dialect='sqlite'))
    return statements
