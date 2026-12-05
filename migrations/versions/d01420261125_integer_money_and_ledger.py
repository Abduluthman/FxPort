"""Integer money and immutable balanced journals; no historical rewrites.

Revision ID: d01420261125
Revises: c7f00825a001
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import text
from decimal import Decimal

revision = 'd01420261125'
down_revision = 'c7f00825a001'
branch_labels = None
depends_on = None


def convert(value):
    return int(Decimal(str(value)) * 100)


def upgrade():
    from migration_safety import money_preflight
    connection = op.get_bind()
    issues = money_preflight(connection)
    if issues:
        raise RuntimeError('Money migration requires review: ' + str(issues))
    wallets = list(connection.execute(text('SELECT * FROM wallet')).mappings())
    transactions = list(connection.execute(text('SELECT * FROM transactions')).mappings())
    op.add_column('wallet', sa.Column('balance_minor', sa.BigInteger(), nullable=True))
    op.add_column('wallet', sa.Column('reserved_minor', sa.BigInteger(), nullable=True))
    for row in wallets:
        connection.execute(text('UPDATE wallet SET balance_minor=:amount,reserved_minor=0 WHERE id=:id'), {'amount':convert(row['balance']),'id':row['id']})
    with op.batch_alter_table('wallet') as batch:
        batch.alter_column('currency',existing_type=sa.String(5),nullable=False)
        batch.alter_column('balance_minor', existing_type=sa.BigInteger(), nullable=False)
        batch.alter_column('reserved_minor', existing_type=sa.BigInteger(), nullable=False)
        batch.create_unique_constraint('uq_wallet_user_currency',['user_id','currency'])
        batch.create_unique_constraint('uq_wallet_id_currency',['id','currency'])
        batch.create_check_constraint('available_bounds',"typeof(balance_minor) = 'integer' AND balance_minor >= 0 AND balance_minor <= 9000000000000000")
        batch.create_check_constraint('reserved_bounds',"typeof(reserved_minor) = 'integer' AND reserved_minor >= 0 AND reserved_minor <= 9000000000000000")
        batch.create_check_constraint('wallet_currency',"currency IN ('NGN','USD','GBP','EUR','CAD','INR')")
    op.add_column('transactions', sa.Column('amount_minor',sa.BigInteger(),nullable=True))
    op.add_column('transactions', sa.Column('legacy_imported',sa.Boolean(),nullable=True))
    op.add_column('transactions', sa.Column('initiation_key',sa.String(120),nullable=True))
    op.add_column('transactions', sa.Column('checkout_url',sa.String(2048),nullable=True))
    op.add_column('transactions', sa.Column('last_error',sa.String(60),nullable=True))
    for row in transactions:
        connection.execute(text('UPDATE transactions SET amount_minor=:amount,legacy_imported=1 WHERE id=:id'),{'amount':convert(row['amount']),'id':row['id']})
    with op.batch_alter_table('transactions') as batch:
        batch.alter_column('currency',existing_type=sa.String(5),nullable=False)
        batch.alter_column('amount_minor',existing_type=sa.BigInteger(),nullable=False)
        batch.alter_column('legacy_imported',existing_type=sa.Boolean(),nullable=False)
        batch.create_unique_constraint('uq_transactions_initiation_key',['initiation_key'])
        batch.create_check_constraint('amount_bounds',"typeof(amount_minor) = 'integer' AND amount_minor >= 0 AND amount_minor <= 9000000000000000")
        batch.create_check_constraint('transaction_currency',"currency IN ('NGN','USD','GBP','EUR','CAD','INR')")
    op.add_column('esim_purchase',sa.Column('amount_minor',sa.BigInteger(),nullable=True))
    op.add_column('esim_purchase',sa.Column('currency',sa.String(5),nullable=True))
    op.add_column('esim_purchase',sa.Column('money_review_required',sa.Boolean(),nullable=False,server_default=sa.true()))
    # Legacy eSIM rows have no reliable currency: retain them for review.
    op.execute('\nCREATE TABLE ledger_account (\n\t"key" VARCHAR(160) NOT NULL, \n\tcurrency VARCHAR(5) NOT NULL, \n\tCONSTRAINT pk_ledger_account PRIMARY KEY ("key"), \n\tCONSTRAINT uq_account_currency UNIQUE ("key", currency)\n)\n\n')
    op.execute('\nCREATE TABLE ledger_posting (\n\tid INTEGER NOT NULL, \n\toperation_key VARCHAR(200) NOT NULL, \n\tdebit_account VARCHAR(160) NOT NULL, \n\tcredit_account VARCHAR(160) NOT NULL, \n\tcurrency VARCHAR(5) NOT NULL, \n\tamount_minor BIGINT NOT NULL, \n\twallet_id INTEGER, \n\taction VARCHAR(30) NOT NULL, \n\treverses_id INTEGER, \n\tcreated_at DATETIME DEFAULT (CURRENT_TIMESTAMP), \n\tCONSTRAINT pk_ledger_posting PRIMARY KEY (id), \n\tCONSTRAINT ck_ledger_posting_posting_bounds CHECK (typeof(amount_minor) = \'integer\' AND amount_minor > 0 AND amount_minor <= 9000000000000000), \n\tCONSTRAINT ck_ledger_posting_distinct_accounts CHECK (debit_account != credit_account), \n\tCONSTRAINT fk_ledger_posting_debit_account_ledger_account FOREIGN KEY(debit_account, currency) REFERENCES ledger_account ("key", currency), \n\tCONSTRAINT fk_ledger_posting_credit_account_ledger_account FOREIGN KEY(credit_account, currency) REFERENCES ledger_account ("key", currency), \n\tCONSTRAINT fk_ledger_posting_wallet_id_wallet FOREIGN KEY(wallet_id, currency) REFERENCES wallet (id, currency), \n\tCONSTRAINT uq_ledger_posting_operation_key UNIQUE (operation_key), \n\tCONSTRAINT uq_ledger_posting_reverses_id UNIQUE (reverses_id), \n\tCONSTRAINT fk_ledger_posting_reverses_id_ledger_posting FOREIGN KEY(reverses_id) REFERENCES ledger_posting (id)\n)\n\n')
    op.execute("\nCREATE TABLE reservation (\n\treference VARCHAR(120) NOT NULL, \n\twallet_id INTEGER NOT NULL, \n\tcurrency VARCHAR(5) NOT NULL, \n\tamount_minor BIGINT NOT NULL, \n\tstate VARCHAR(20) NOT NULL, \n\tCONSTRAINT pk_reservation PRIMARY KEY (reference), \n\tCONSTRAINT ck_reservation_reservation_bounds CHECK (typeof(amount_minor) = 'integer' AND amount_minor > 0 AND amount_minor <= 9000000000000000), \n\tCONSTRAINT ck_reservation_reservation_state CHECK (state IN ('reserved','captured','released')), \n\tCONSTRAINT fk_reservation_wallet_id_wallet FOREIGN KEY(wallet_id, currency) REFERENCES wallet (id, currency)\n)\n\n")
    op.execute('\nCREATE TABLE payment_event (\n\tid INTEGER NOT NULL, \n\tgateway VARCHAR(20) NOT NULL, \n\tevent_key VARCHAR(200) NOT NULL, \n\tpayload_digest VARCHAR(64) NOT NULL, \n\treference VARCHAR(120), \n\toutcome VARCHAR(40) NOT NULL, \n\tcreated_at DATETIME DEFAULT (CURRENT_TIMESTAMP), \n\tCONSTRAINT pk_payment_event PRIMARY KEY (id), \n\tCONSTRAINT uq_provider_event UNIQUE (gateway, event_key)\n)\n\n')
    op.execute("CREATE TRIGGER IF NOT EXISTS wallet_denomination_immutable BEFORE UPDATE OF user_id,currency ON wallet WHEN NEW.user_id != OLD.user_id OR NEW.currency != OLD.currency BEGIN SELECT RAISE(ABORT,'immutable wallet denomination'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS transaction_terms_immutable BEFORE UPDATE OF user_id,reference,type,gateway,currency,amount_minor ON transactions WHEN NEW.user_id IS NOT OLD.user_id OR NEW.reference IS NOT OLD.reference OR NEW.type IS NOT OLD.type OR NEW.gateway IS NOT OLD.gateway OR NEW.currency IS NOT OLD.currency OR NEW.amount_minor IS NOT OLD.amount_minor BEGIN SELECT RAISE(ABORT,'immutable transaction terms'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS reservation_terms_immutable BEFORE UPDATE ON reservation WHEN NEW.wallet_id IS NOT OLD.wallet_id OR NEW.reference IS NOT OLD.reference OR NEW.currency IS NOT OLD.currency OR NEW.amount_minor IS NOT OLD.amount_minor OR (OLD.state != 'reserved' AND NEW.state != OLD.state) BEGIN SELECT RAISE(ABORT,'immutable reservation terms or terminal state'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS ledger_account_update_immutable BEFORE UPDATE ON ledger_account BEGIN SELECT RAISE(ABORT,'immutable ledger'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS ledger_account_delete_immutable BEFORE DELETE ON ledger_account BEGIN SELECT RAISE(ABORT,'immutable ledger'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS ledger_posting_update_immutable BEFORE UPDATE ON ledger_posting BEGIN SELECT RAISE(ABORT,'immutable ledger'); END")
    op.execute("CREATE TRIGGER IF NOT EXISTS ledger_posting_delete_immutable BEFORE DELETE ON ledger_posting BEGIN SELECT RAISE(ABORT,'immutable ledger'); END")

    for row in wallets:
        amount = convert(row['balance'])
        if amount:
            debit, credit = 'opening:' + row['currency'], 'wallet:' + str(row['id']) + ':available'
            connection.execute(text('INSERT OR IGNORE INTO ledger_account(key,currency) VALUES (:key,:currency)'),{'key':debit,'currency':row['currency']})
            connection.execute(text('INSERT INTO ledger_account(key,currency) VALUES (:key,:currency)'),{'key':credit,'currency':row['currency']})
            connection.execute(text("INSERT INTO ledger_posting(operation_key,debit_account,credit_account,currency,amount_minor,wallet_id,action) VALUES (:operation,:debit,:credit,:currency,:amount,:wallet,'opening')"),{'operation':'opening:'+str(row['id']),'debit':debit,'credit':credit,'currency':row['currency'],'amount':amount,'wallet':row['id']})


def downgrade():
    raise RuntimeError('Financial migration is forward-only; use the reviewed private backup/restore procedure')
