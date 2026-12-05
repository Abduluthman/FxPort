"""Account sessions, identity review history and retained lifecycle.

Revision ID: e02020261125
Revises: d01420261125
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import text
import time

revision='e02020261125'
down_revision='d01420261125'
branch_labels=None
depends_on=None


def upgrade():
    from identity_validation import email
    connection=op.get_bind()
    users=list(connection.execute(text('SELECT * FROM user')).mappings())
    seen=set()
    for user in users:
        try:normalized=email(user['email'])
        except ValueError:raise RuntimeError('Account email requires review: user ID '+str(user['id'])) from None
        if normalized in seen:raise RuntimeError('Duplicate normalized email requires review: user ID '+str(user['id']))
        seen.add(normalized)
    op.add_column('user',sa.Column('email_normalized',sa.String(120),nullable=False,server_default=''))
    op.add_column('user',sa.Column('email_verified',sa.Boolean(),nullable=False,server_default=sa.false()))
    op.add_column('user',sa.Column('session_version',sa.Integer(),nullable=False,server_default='1'))
    op.add_column('user',sa.Column('account_state',sa.String(20),nullable=False,server_default='active'))
    op.add_column('user',sa.Column('display_currency',sa.String(5),nullable=True))
    op.add_column('user',sa.Column('closed_at',sa.BigInteger(),nullable=True))
    op.add_column('user',sa.Column('closure_reason',sa.String(500),nullable=True))
    op.add_column('user',sa.Column('document_retention',sa.String(40),nullable=False,server_default='retain_for_review'))
    op.add_column('user',sa.Column('legacy_kyc_completed',sa.Boolean(),nullable=True))
    # Avoid rebuilding the referenced user table. Populate the temporary default
    # and then require nonempty normalized keys for every new/updated row.
    for user in users:
        connection.execute(text('UPDATE user SET email_normalized=:email,display_currency=currency,legacy_kyc_completed=kyc_completed,kyc_completed=0 WHERE id=:id'),{'email':email(user['email']),'id':user['id']})
    op.create_index('uq_user_email_normalized','user',['email_normalized'],unique=True)
    op.execute("\nCREATE TABLE kyc_submission (\n\tid INTEGER NOT NULL, \n\tuser_id INTEGER NOT NULL, \n\tversion INTEGER NOT NULL, \n\tstate VARCHAR(20) NOT NULL, \n\tdocument_path VARCHAR(500), \n\tmedia_type VARCHAR(50), \n\tkey_id VARCHAR(80) NOT NULL, \n\tdocument_digest VARCHAR(64), \n\tidentity_snapshot JSON, \n\treason VARCHAR(500), \n\treviewer_id INTEGER, \n\tsubmitted_at BIGINT NOT NULL, \n\treviewed_at BIGINT, \n\tlegacy_imported BOOLEAN NOT NULL, \n\tCONSTRAINT pk_kyc_submission PRIMARY KEY (id), \n\tCONSTRAINT uq_kyc_version UNIQUE (user_id, version), \n\tCONSTRAINT ck_kyc_submission_kyc_state CHECK (state IN ('pending','approved','rejected','needs_resubmission')), \n\tCONSTRAINT fk_kyc_submission_user_id_user FOREIGN KEY(user_id) REFERENCES user (id), \n\tCONSTRAINT fk_kyc_submission_reviewer_id_user FOREIGN KEY(reviewer_id) REFERENCES user (id)\n)\n\n")
    op.execute('\nCREATE TABLE account_token (\n\tdigest VARCHAR(64) NOT NULL, \n\tuser_id INTEGER NOT NULL, \n\tpurpose VARCHAR(30) NOT NULL, \n\ttarget_email VARCHAR(120) NOT NULL, \n\tsession_version INTEGER NOT NULL, \n\texpires_at BIGINT NOT NULL, \n\tconsumed_at BIGINT, \n\tCONSTRAINT pk_account_token PRIMARY KEY (digest), \n\tCONSTRAINT fk_account_token_user_id_user FOREIGN KEY(user_id) REFERENCES user (id)\n)\n\n')
    op.execute('\nCREATE TABLE auth_throttle (\n\t"key" VARCHAR(64) NOT NULL, \n\twindow_start BIGINT NOT NULL, \n\tattempts INTEGER NOT NULL, \n\tCONSTRAINT pk_auth_throttle PRIMARY KEY ("key")\n)\n\n')
    op.execute('\nCREATE TABLE mail_outbox (\n\tid INTEGER NOT NULL, \n\tuser_id INTEGER NOT NULL, \n\tpurpose VARCHAR(30) NOT NULL, \n\tencrypted_payload BLOB NOT NULL, \n\tkey_id VARCHAR(80) NOT NULL, \n\tstate VARCHAR(20) NOT NULL, \n\tattempts INTEGER NOT NULL, \n\tcreated_at BIGINT NOT NULL, \n\tlast_error VARCHAR(50), \n\tCONSTRAINT pk_mail_outbox PRIMARY KEY (id), \n\tCONSTRAINT fk_mail_outbox_user_id_user FOREIGN KEY(user_id) REFERENCES user (id)\n)\n\n')
    op.execute("CREATE TRIGGER IF NOT EXISTS account_delete_forbidden BEFORE DELETE ON user BEGIN SELECT RAISE(ABORT,'use account closure'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS session_version_monotonic BEFORE UPDATE OF session_version ON user WHEN NEW.session_version < OLD.session_version BEGIN SELECT RAISE(ABORT,'session version cannot decrease'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS kyc_terms_immutable BEFORE UPDATE ON kyc_submission WHEN NEW.user_id IS NOT OLD.user_id OR NEW.version IS NOT OLD.version OR NEW.document_path IS NOT OLD.document_path OR NEW.key_id IS NOT OLD.key_id OR NEW.document_digest IS NOT OLD.document_digest OR NEW.identity_snapshot IS NOT OLD.identity_snapshot BEGIN SELECT RAISE(ABORT,'immutable submission evidence'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS admin_audit_log_retain BEFORE DELETE ON admin_audit_log BEGIN SELECT RAISE(ABORT,'retain account history'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS kyc_submission_retain BEFORE DELETE ON kyc_submission BEGIN SELECT RAISE(ABORT,'retain account history'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS audit_immutable BEFORE UPDATE ON admin_audit_log BEGIN SELECT RAISE(ABORT,'immutable audit'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS normalized_email_required_insert BEFORE INSERT ON user WHEN NEW.email_normalized IS NULL OR NEW.email_normalized = '' BEGIN SELECT RAISE(ABORT,'normalized email required'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS normalized_email_required_update BEFORE UPDATE OF email_normalized ON user WHEN NEW.email_normalized IS NULL OR NEW.email_normalized = '' BEGIN SELECT RAISE(ABORT,'normalized email required'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS account_state_valid BEFORE UPDATE OF account_state ON user WHEN NEW.account_state NOT IN ('active','suspended','closed') OR (OLD.account_state='closed' AND NEW.account_state!='closed') BEGIN SELECT RAISE(ABORT,'invalid account state'); END")

    for user in users:
        connection.execute(text("INSERT INTO kyc_submission(user_id,version,state,document_path,key_id,reason,submitted_at,legacy_imported) VALUES (:id,1,'needs_resubmission',:path,'legacy','Legacy submission requires current attributable review',:now,1)"),{'id':user['id'],'path':user['kyc_document_file'],'now':int(time.time())})


def downgrade():
    raise RuntimeError('Account history is retained; use the reviewed backup/restore procedure')
