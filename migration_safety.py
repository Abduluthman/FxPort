"""Protect populated legacy transactions without editing applied revision files."""
from sqlalchemy import inspect, text
from payment_values import minor_units


def money_preflight(connection):
    issues = []
    seen = set()
    tables = inspect(connection).get_table_names()
    for table in ('wallet', 'transactions', 'transaction'):
        if table not in tables:
            continue
        for row in connection.execute(text(f'SELECT * FROM "{table}"')).mappings():
            field = 'balance' if table == 'wallet' else 'amount'
            try:
                if 'currency' not in row:
                    raise ValueError('Missing denomination')
                if field+'_minor' in row:
                    from payment_values import EXPONENTS
                    value=row[field+'_minor']
                    if row['currency'] not in EXPONENTS or type(value) is not int or not 0<=value<=9_000_000_000_000_000:
                        raise ValueError('Invalid minor units')
                else:
                    minor_units(row[field], row['currency'])
            except (ValueError, TypeError):
                issues.append({'table':table, 'id':row['id'], 'reason':'invalid_or_inexact_money'})
            if table == 'wallet':
                key = (row['user_id'], row['currency'])
                if key in seen:
                    issues.append({'table':table, 'id':row['id'], 'reason':'duplicate_wallet'})
                seen.add(key)
            if row['user_id'] is None or connection.execute(text('SELECT id FROM user WHERE id=:id'), {'id':row['user_id']}).first() is None:
                issues.append({'table':table, 'id':row['id'], 'reason':'missing_owner'})
    return issues


def preserve_legacy(connection):
    tables = inspect(connection).get_table_names()
    if 'transaction' not in tables:
        return
    count = connection.execute(text('SELECT count(*) FROM "transaction"')).scalar_one()
    if not count:
        return
    columns = {column['name'] for column in inspect(connection).get_columns('transaction')}
    if not {'currency','created_at'} <= columns:
        raise RuntimeError('Legacy transactions lack explicit currency/timestamp columns; review before upgrade')
    for row in connection.execute(text('SELECT * FROM "transaction"')).mappings():
        try:
            minor_units(row['amount'], row['currency'])
        except (ValueError, TypeError):
            raise RuntimeError(f"Legacy transaction {row['id']} requires money review") from None
        if row['user_id'] is None:
            raise RuntimeError(f"Legacy transaction {row['id']} has no owner")
    if 'fxp_legacy_transaction' in tables:
        raise RuntimeError('Existing legacy safety table requires review before upgrade')
    connection.exec_driver_sql('CREATE TABLE fxp_legacy_transaction AS SELECT * FROM "transaction"')


def restore_legacy(ctx, step, heads, run_args):
    if not step.is_upgrade or step.up_revision_id != 'fe61849b54c3':
        return
    connection = ctx.connection
    if 'fxp_legacy_transaction' not in inspect(connection).get_table_names():
        return
    connection.exec_driver_sql('INSERT INTO transactions(id,user_id,reference,type,amount,currency,status,created_at) SELECT id,user_id,reference,type,amount,currency,status,created_at FROM fxp_legacy_transaction')
    count = connection.exec_driver_sql('SELECT count(*) FROM fxp_legacy_transaction').scalar_one()
    assert count == connection.exec_driver_sql('SELECT count(*) FROM transactions').scalar_one()
    connection.exec_driver_sql('DROP TABLE fxp_legacy_transaction')
