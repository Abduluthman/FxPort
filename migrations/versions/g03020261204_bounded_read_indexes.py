"""Add only read-path indexes; preserve every financial and identity row.

Revision ID: g03020261204
Revises: f02520261125
"""
from alembic import op

revision='g03020261204'
down_revision='f02520261125'
branch_labels=None
depends_on=None

# Freeze this revision's declarations; future runtime metadata cannot rewrite it.
INDEXES=(
 ('ix_transactions_owner_id','transactions',['user_id','id']),
 ('ix_transactions_status_id','transactions',['status','id']),
 ('ix_orders_owner_created_ref','esim_order',['user_id','created_at','reference']),
 ('ix_orders_created_ref','esim_order',['created_at','reference']),
 ('ix_orders_state_created_ref','esim_order',['state','created_at','reference']),
 ('ix_orders_owner_state_created_ref','esim_order',['user_id','state','created_at','reference']),
 ('ix_refunds_owner_created_ref','refund',['user_id','created_at','reference']),
 ('ix_refunds_created_ref','refund',['created_at','reference']),
 ('ix_refunds_state_created_ref','refund',['state','created_at','reference']),
 ('ix_notifications_owner_id','notification',['user_id','id']),
 ('ix_notifications_unread','notification',['user_id','is_read']),
 ('ix_throttle_expiry','auth_throttle',['window_start','key']),
 ('ix_users_state_id','user',['account_state','id']),
 ('ix_audit_target_id','admin_audit_log',['target_user_id','id']),
 ('ix_audit_action_id','admin_audit_log',['action','id']),
 ('ix_kyc_state_user_version','kyc_submission',['state','user_id','version']),
)

def upgrade():
    for name,table,columns in INDEXES:op.create_index(name,table,columns,unique=False)

def downgrade():raise RuntimeError('Forward-only financial schema; restore a reviewed backup instead')
