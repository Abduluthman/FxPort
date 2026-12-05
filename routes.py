"""HTML, receipts and compatibility API routes; domain services own mutations."""
from functools import wraps
from io import BytesIO
from datetime import datetime
import os
import uuid
from sqlalchemy.exc import SQLAlchemyError
from payment_values import major_units, EXPONENTS
import payments
import accounts
from money import atomic, reserve, finish_reservation, MoneyError
from sqlalchemy import select
from flask import current_app, render_template, request, jsonify, send_file
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from extensions import db
from models import User, Wallet, Transaction, EsimPurchase, AdminAuditLog, Notification


def integration_required(flag, name):
    def decorate(function):
        @wraps(function)
        def guarded(*args, **kwargs):
            if not current_app.config[flag]:
                return jsonify({"error": f"{name} is unavailable", "code": "INTEGRATION_DISABLED"}), 503
            return function(*args, **kwargs)
        return guarded
    return decorate


def register_routes(app):
    # PAGE ROUTES
    @app.route("/")
    def index():
        return render_template("index.html", current_year=datetime.now().year)

    @app.route("/login")
    def login():
        return render_template("login.html")

    @app.route("/register")
    def register():
        return render_template("register.html")

    @app.route("/dashboard")
    def dashboard():
        return render_template("dashboard.html")

    @app.route("/wallet")
    def wallet():
        return render_template("wallet.html")

    @app.route("/fund-wallet", endpoint="fund-wallet")
    def fund_wallet():
        return render_template("fund_wallet.html")

    @app.route("/esim")
    def esim():
        return render_template("esim.html")

    @app.route("/transactions")
    def transactions():
        return render_template("transactions.html")

    @app.route("/profile")
    def profile():
        return render_template("profile.html")

    @app.route("/payment-success")
    def payment_success():
        return render_template("payment_success.html")

    @app.route("/admin")
    def admin():
        return render_template("admin.html")

    def admin_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user_id = get_jwt_identity()

            if not user_id:
                return jsonify({"error": "Unauthorized"}), 401

            user = db.session.get(User, user_id)

            if not user or user.role != "admin":
                return jsonify({"error": "Admin access required"}), 403

            return fn(*args, **kwargs)
        return wrapper

    def kyc_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user_id = get_jwt_identity()
            user = db.session.get(User, user_id)

            if not user:
                return jsonify({"error": "Unauthorized"}), 401

            if not accounts.approved(db.session, user):
                return jsonify({
                    "error": "KYC verification required",
                    "code": "KYC_REQUIRED"
                }), 403

            return fn(*args, **kwargs)
        return wrapper


    @app.route("/api/auth/register", methods=["POST"])
    def api_register():
        return accounts.register()

    @app.route("/api/auth/login", methods=["POST"])
    def api_login():
        return accounts.login()

    @app.route("/api/auth/profile", methods=["GET"])
    @jwt_required()
    def api_profile():
        profile = accounts.profile_data(accounts.actor(db.session))
        return {**profile, 'session_subject': str(get_jwt()['sub']),
                'session_expires_at': get_jwt()['exp'], 'server_time': accounts.security.now()}

    @app.route("/api/auth/profile/update", methods=["POST"])
    @jwt_required()
    def api_profile_update():
        return accounts.update_profile()

    # WALLET API
    @app.route("/api/wallet", methods=["GET"])
    @jwt_required()
    def api_wallet():
        try:
            user_id = int(get_jwt_identity())
        except (TypeError, ValueError):
            return {"error": "Unauthorized"}, 401
        if not db.session.get(User, user_id):
            return {"error": "Unauthorized"}, 401
        wallets = Wallet.query.filter_by(user_id=user_id).limit(2).all()
        if not wallets:
            return {"error": "Wallet not found", "code": "WALLET_NOT_FOUND"}, 404
        if len(wallets) != 1:
            return {"error": "Wallet requires review", "code": "WALLET_REVIEW_REQUIRED"}, 409
        wallet = wallets[0]
        try:
            amount = wallet.balance_minor
            reserved = wallet.reserved_minor
            if type(reserved) is not int or not 0<=reserved<=9_000_000_000_000_000 or type(amount) is not int or amount < 0 or amount > 9_000_000_000_000_000 or wallet.currency not in EXPONENTS:
                raise ValueError("Wallet requires review")
        except ValueError:
            return {"error": "Wallet requires review", "code": "WALLET_REVIEW_REQUIRED"}, 409
        return {"balance": format(major_units(amount, wallet.currency), ".2f"),
                "session_subject": str(get_jwt()['sub']), "balance_minor": str(amount), "reserved_minor": str(reserved), "reserved": format(major_units(reserved,wallet.currency), ".2f"), "checked_at": accounts.security.now(), "currency": wallet.currency,
                "balance_unit": "major", "minor_unit_exponent": EXPONENTS[wallet.currency]}

    @app.route("/api/payments/initiate", methods=["POST"])
    @jwt_required()
    @kyc_required
    def initiate_payment():
        user = db.session.get(User, get_jwt_identity())

        if not user:
            return {"error": "User not found"}, 400

        if user.currency == "NGN":
            return paystack_initiate()
        else:
            return stripe_initiate()

    @app.route("/api/payments/paystack/initiate", methods=["POST"])
    @integration_required("PAYSTACK_ENABLED", "paystack")
    @jwt_required()
    @kyc_required
    def paystack_initiate():
        return payments.initiate("paystack")

    @app.route("/api/payments/paystack/webhook", methods=["POST"])
    @integration_required("PAYSTACK_ENABLED", "paystack")
    def paystack_webhook():
        return payments.paystack_webhook()

    @app.route("/api/payments/paystack/verify")
    @integration_required("PAYSTACK_ENABLED", "paystack")
    @jwt_required()
    def paystack_verify():
        return payments.verify()

    @app.route("/api/payments/stripe/initiate", methods=["POST"])
    @integration_required("STRIPE_ENABLED", "stripe")
    @jwt_required()
    @kyc_required
    def stripe_initiate():
        return payments.initiate("stripe")

    @app.route("/api/payments/stripe/webhook", methods=["POST"])
    @integration_required("STRIPE_ENABLED", "stripe")
    def stripe_webhook():
        return payments.stripe_webhook()

    # Transaction API
    @app.route("/api/transactions", methods=["GET"])
    @jwt_required()
    def api_transactions():
        user_id = get_jwt_identity()
        txs = Transaction.query.filter_by(user_id=user_id).order_by(Transaction.id.desc()).limit(100).all()

        return jsonify([
            {
                "reference": tx.reference,
                "type": tx.type,
                "amount": format(major_units(tx.amount_minor, tx.currency), ".2f"),
                "amount_minor": str(tx.amount_minor),
                "currency": tx.currency or "NGN",
                "status": tx.status
            } for tx in txs
        ])

    @app.route("/api/transactions/<reference>/receipt", methods=["GET"])
    @jwt_required()
    def download_receipt(reference):
        try:
            user_id = int(get_jwt_identity())
            user = db.session.get(User, user_id)

            tx = Transaction.query.filter_by(reference=reference).first()
            if not tx:
                return jsonify({"error": "Transaction not found"}), 404

            # Only allow owner or admin
            if tx.user_id != user_id and user.role != "admin":
                return jsonify({"error": "Forbidden"}), 403

            # ---- PDF generation using Platypus ----
            buffer = BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=40, leftMargin=40, topMargin=60, bottomMargin=40)
            elements = []
            styles = getSampleStyleSheet()

            # ---- Logo and Header ----
            logo_path = os.path.join("static", "img", "logo.png")  # Replace with your logo path
            if os.path.exists(logo_path):
                im = Image(logo_path, width=50, height=50)
                elements.append(im)

            elements.append(Paragraph("<b>FXPORT</b>", styles['Title']))
            elements.append(Paragraph("Transaction Receipt", styles['Heading2']))
            elements.append(Spacer(1, 20))

            # ---- User info ----
            user_full_name = getattr(user, 'full_name', 'N/A')
            user_email = getattr(user, 'email', 'N/A')
            user_info_data = [
                ["User Name:", user_full_name],
                ["Email:", user_email]
            ]
            t_user = Table(user_info_data, colWidths=[120, 300])
            t_user.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
                ('TEXTCOLOR',(0,0),(-1,0),colors.black),
                ('ALIGN',(0,0),(-1,-1),'LEFT'),
                ('FONTNAME', (0,0), (-1,-1), 'Helvetica'),
                ('FONTSIZE', (0,0), (-1,-1), 11),
                ('BOTTOMPADDING', (0,0), (-1,-1), 6),
            ]))
            elements.append(t_user)
            elements.append(Spacer(1, 20))

            # ---- Transaction table ----
            tx_type = tx.type or "N/A"
            tx_gateway = (tx.gateway or "N/A").upper()
            tx_currency = tx.currency or "NGN"
            tx_amount = major_units(tx.amount_minor, tx.currency)
            tx_status = tx.status.upper() if tx.status else "N/A"
            tx_date = tx.created_at.strftime("%Y-%m-%d %H:%M") if tx.created_at else "N/A"

            tx_data = [
                ["Field", "Value"],
                ["Reference", tx.reference],
                ["Type", tx_type],
                ["Gateway", tx_gateway],
                ["Amount", f"{tx_currency} {tx_amount:,.2f}"],
                ["Status", tx_status],
                ["Date", tx_date]
            ]

            table = Table(tx_data, colWidths=[120, 300])
            table.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#0d6efd")),  # Header blue
                ('TEXTCOLOR', (0,0), (-1,0), colors.white),
                ('ALIGN',(0,0),(-1,-1),'LEFT'),
                ('FONTNAME', (0,0), (-1,-1), 'Helvetica'),
                ('FONTSIZE', (0,0), (-1,-1), 11),
                ('BOX', (0,0), (-1,-1), 1, colors.black),
                ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
                ('BOTTOMPADDING', (0,0), (-1,-1), 6),
            ]))
            elements.append(table)
            elements.append(Spacer(1, 40))

            # ---- Footer ----
            elements.append(Paragraph("This receipt was generated electronically by FXPORT.", styles['Italic']))

            # Build PDF
            doc.build(elements)
            buffer.seek(0)
            filename = f"receipt_{tx.reference}.pdf"

            return send_file(
                buffer,
                as_attachment=True,
                download_name=filename,
                mimetype="application/pdf"
            )

        except Exception as e:
            import traceback
            print("Receipt generation error:\n", traceback.format_exc())
            return jsonify({"error": "Internal server error"}), 500

    @app.route("/api/notifications", methods=["GET"])
    @jwt_required()
    def get_notifications():
        user_id = int(get_jwt_identity())

        notifs = (
            Notification.query
            .filter_by(user_id=user_id)
            .order_by(Notification.id.desc())
            .limit(100)
            .all()
        )

        return jsonify([
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "type": n.type,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat()
            }
            for n in notifs
        ])

    @app.route("/api/notifications/<int:notif_id>/read", methods=["POST"])
    @jwt_required()
    def mark_notification_read(notif_id):
        user_id = int(get_jwt_identity())

        notif = Notification.query.filter_by(
            id=notif_id,
            user_id=user_id
        ).first_or_404()

        notif.is_read = True
        db.session.commit()

        return jsonify({"success": True})

    # ESim (Airalo) API
    # Dummy Data
    ESIM_PLANS = {
        "US": [
            {"id": "plan_us_1", "data": 1, "price": 500},
            {"id": "plan_us_2", "data": 3, "price": 1200},
            {"id": "plan_us_3", "data": 5, "price": 1800}
        ]
    }

    @app.route("/api/esim/packages")
    @jwt_required()
    def get_esim_packages():
        country = request.args.get("country")
        if not country or country not in ESIM_PLANS:
            return {"error": "Invalid country"}, 400
        return jsonify(ESIM_PLANS[country])

    @app.route("/api/esim/buy", methods=["POST"])
    @integration_required("ESIM_SIMULATION_ENABLED", "esim_simulation")
    @jwt_required()
    @kyc_required
    def buy_esim():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return {"error": "A JSON object is required"}, 400
        plan_id = data.get("plan_id")

        if not plan_id:
            return {"error": "plan_id is required"}, 400

        user_id = int(get_jwt_identity())
        user = db.session.get(User, user_id)

        # --- Lookup plan ---
        plan = next(
            (p for c in ESIM_PLANS.values() for p in c if p["id"] == plan_id),
            None
        )

        if not plan:
            return {"error": "Invalid plan ID"}, 400

        # Test-only simulated reservation/capture. Real provisioning remains FXP-021+.
        reference = request.headers.get("Idempotency-Key") or str(uuid.uuid4())
        if not isinstance(reference, str) or not reference.strip() or len(reference) > 100:
            return {"error": "Invalid idempotency key"}, 400
        operation = "sim:" + str(user.id) + ":" + reference
        db.session.rollback()
        try:
            with atomic() as session:
                if not accounts.approved(session, accounts.actor(session)):
                    return {"error": "Verified email and current KYC approval required"}, 403
                wallets = session.scalars(select(Wallet).where(Wallet.user_id == user_id)).all()
                if len(wallets) != 1:
                    raise MoneyError("Wallet requires review")
                wallet = wallets[0]
                existing = session.scalar(select(Transaction).where(Transaction.reference == operation))
                if existing:
                    if existing.amount_minor != plan["price"] * 100 or existing.type != "purchase":
                        raise MoneyError("Idempotency key reused")
                    return {"success": True, "reference": operation, "simulated": True}
                reserve(session, wallet.id, plan["price"] * 100, wallet.currency, operation)
                finish_reservation(session, operation, "capture")
                session.add(Transaction(reference=operation, type="purchase", amount=plan["price"], amount_minor=plan["price"]*100,
                                        currency=wallet.currency, status="success", user_id=user_id))
                session.add(EsimPurchase(user_id=user_id, plan_id=plan["id"], country="US", amount=plan["price"],
                                         amount_minor=plan["price"]*100, currency=wallet.currency, status="simulated",
                                         esim_data={"data":plan["data"],"plan_id":plan["id"],"simulated":True}))
            return {"success": True, "reference": operation, "simulated": True}
        except MoneyError:
            return {"error": "Insufficient balance or wallet requires review"}, 400
        except SQLAlchemyError:
            return {"error": "Purchase could not be recorded"}, 503

    @app.route("/api/admin/users", methods=["GET"])
    @jwt_required()
    @admin_required
    def admin_users():
        users = User.query.order_by(User.id.desc()).limit(100).all()
        return jsonify([
            {
                "id": u.id,
                "email": u.email,
                "first_name": u.first_name,
                "middle_name": u.middle_name,
                "last_name": u.last_name,
                "country": u.country,
                "currency": u.currency,
                "kyc_completed": u.kyc_completed,
                "email_verified": u.email_verified,
                "account_state": u.account_state,
                "kyc": accounts.profile_data(u)["kyc"],
                "kyc_document_type": u.kyc_document_type,
                "has_kyc_document": bool(u.kyc_document_file)
            }
            for u in users
        ]), 200

    # -------------------------
    # Create user (admin)
    # -------------------------
    @app.route("/api/admin/users", methods=["POST"])
    @jwt_required()
    @admin_required
    def admin_create_user():
        return accounts.create_user()

    # -------------------------
    # Get all transactions
    # -------------------------
    @app.route("/api/admin/transactions", methods=["GET"])
    @jwt_required()
    @admin_required
    def admin_transactions():
        transactions = (
            Transaction.query
            .order_by(Transaction.id.desc())
            .limit(100)
            .all()
        )

        return jsonify([
            {
                "id": t.id,
                "user_id": t.user_id,
                "email": db.session.get(User, t.user_id).email,
                "reference": t.reference,
                "type": t.type,
                "amount": format(major_units(t.amount_minor, t.currency), ".2f"),
                "currency": t.currency,
                "amount_minor": str(t.amount_minor),
                "status": t.status
            }
            for t in transactions
        ]), 200

    # -------------------------
    # View KYC document
    # -------------------------
    @app.route("/api/admin/kyc/<int:user_id>/document", methods=["GET"])
    @jwt_required()
    @admin_required
    def admin_view_kyc_document(user_id):
        return accounts.document(user_id)

    # -------------------------
    # Admin audit logs
    # -------------------------
    @app.route("/api/admin/audit-logs", methods=["GET"])
    @jwt_required()
    @admin_required
    def admin_audit_logs():
        logs = (
            AdminAuditLog.query
            .order_by(AdminAuditLog.id.desc())
            .limit(100)
            .all()
        )

        return jsonify([
            {
                "id": l.id,
                "admin_email": db.session.get(User, l.admin_id).email,
                "action": l.action,
                "target_user_id": l.target_user_id,
                "details": l.details,
                "ip": l.ip_address,
                "created_at": l.created_at.isoformat()
            }
            for l in logs
        ]), 200

    # -------------------------
    # Update user details
    # -------------------------
    @app.route("/api/admin/users/<int:user_id>", methods=["PATCH"])
    @jwt_required()
    @admin_required
    def admin_update_user(user_id):
        return accounts.update_profile(user_id)

    # -------------------------
    # Update user KYC status
    # -------------------------
    @app.route("/api/admin/users/<int:user_id>/kyc", methods=["POST"])
    @jwt_required()
    @admin_required
    def admin_update_kyc(user_id):
        return accounts.review_kyc(user_id)

    # -------------------------
    # Close user account (legacy DELETE endpoint; records are retained)
    # -------------------------
    @app.route("/api/admin/users/<int:user_id>", methods=["DELETE"])
    @jwt_required()
    @admin_required
    def admin_delete_user(user_id):
        return accounts.lifecycle(user_id, "close")
