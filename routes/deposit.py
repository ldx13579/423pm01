from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime, timedelta
import uuid
from app import db
from models import User, Booking, Contract, Deposit, Notification

deposit_bp = Blueprint('deposit', __name__)

def generate_transaction_id():
    """生成交易ID"""
    return f"TXN-{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"

def create_deposit_notification(deposit, event_type, amount=None, reason=None):
    """创建订金相关通知"""
    try:
        if event_type == 'created':
            # Notify user to pay
            notif = Notification(
                user_id=deposit.user_id,
                notification_type=Notification.TYPE_PAYMENT,
                title='订金待支付',
                content=f'请支付订金 ¥{deposit.amount} 以确认预约，订金将由平台托管',
                deposit_id=deposit.id,
                booking_id=deposit.booking_id
            )
            db.session.add(notif)
            
        elif event_type == 'paid':
            # Notify both parties
            user_notif = Notification(
                user_id=deposit.user_id,
                notification_type=Notification.TYPE_PAYMENT,
                title='订金支付成功',
                content=f'您已成功支付订金 ¥{deposit.amount}，平台已托管',
                deposit_id=deposit.id,
                booking_id=deposit.booking_id
            )
            db.session.add(user_notif)
            
            photog_notif = Notification(
                user_id=deposit.photographer_id,
                notification_type=Notification.TYPE_PAYMENT,
                title='客户已支付订金',
                content=f'客户已支付订金 ¥{deposit.amount}，由平台托管，拍摄完成后结算',
                deposit_id=deposit.id,
                booking_id=deposit.booking_id
            )
            db.session.add(photog_notif)
            
        elif event_type == 'released':
            # Notify both parties
            user_notif = Notification(
                user_id=deposit.user_id,
                notification_type=Notification.TYPE_PAYMENT,
                title='订金已结算',
                content=f'订金 ¥{deposit.amount} 已结算给摄影师',
                deposit_id=deposit.id,
                booking_id=deposit.booking_id
            )
            db.session.add(user_notif)
            
            photog_notif = Notification(
                user_id=deposit.photographer_id,
                notification_type=Notification.TYPE_PAYMENT,
                title='订金已到账',
                content=f'订金 ¥{deposit.amount} 已结算到您的账户',
                deposit_id=deposit.id,
                booking_id=deposit.booking_id
            )
            db.session.add(photog_notif)
            
        elif event_type == 'refunded':
            # Notify both parties
            user_notif = Notification(
                user_id=deposit.user_id,
                notification_type=Notification.TYPE_PAYMENT,
                title='订金已退款',
                content=f'订金 ¥{deposit.amount} 已退款，原因：{reason or "无"}',
                deposit_id=deposit.id,
                booking_id=deposit.booking_id
            )
            db.session.add(user_notif)
            
            photog_notif = Notification(
                user_id=deposit.photographer_id,
                notification_type=Notification.TYPE_PAYMENT,
                title='订金已退款给客户',
                content=f'订金 ¥{deposit.amount} 已退款给客户，原因：{reason or "无"}',
                deposit_id=deposit.id,
                booking_id=deposit.booking_id
            )
            db.session.add(photog_notif)
            
        db.session.commit()
        
    except Exception:
        db.session.rollback()

def calculate_refund_amount(deposit, booking, cancelled_by):
    """根据取消方和取消时间计算退款金额
    
    参数:
        cancelled_by: 'user' 或 'photographer'
    
    返回:
        (refund_amount, refund_note, penalty_amount)
        - refund_amount: 退还给用户的金额
        - refund_note: 说明文字
        - penalty_amount: 违约金金额（摄影师取消时才会有）
    """
    if not booking.booking_date:
        return 0, "无法确定拍摄日期", 0
    
    today = datetime.now().date()
    days_until_booking = (booking.booking_date - today).days
    
    if cancelled_by == 'photographer':
        # 摄影师取消：全额退还订金 + 支付违约金（订金的20%）
        penalty_amount = round(deposit.amount * 0.2, 2)
        refund_amount = deposit.amount
        refund_note = f"摄影师取消，全额退还订金 ¥{refund_amount}，并支付违约金 ¥{penalty_amount}"
        return refund_amount, refund_note, penalty_amount
    
    else:
        # 用户取消：按时间计算退款比例
        if days_until_booking >= 7:
            refund_amount = deposit.amount
            refund_note = "提前7天以上取消，全额退还订金"
        elif days_until_booking >= 3:
            refund_amount = round(deposit.amount * 0.5, 2)
            refund_note = "提前3-7天取消，退还50%订金"
        else:
            refund_amount = 0
            refund_note = "提前3天内取消，订金不予退还"
        
        return refund_amount, refund_note, 0

@deposit_bp.route('/create/<int:booking_id>', methods=['POST'])
@login_required
def create_deposit(booking_id):
    """为预约创建订金订单"""
    booking = Booking.query.get_or_404(booking_id)
    
    # Check authorization - only user can create deposit
    if current_user.id != booking.user_id:
        return jsonify({'error': 'Only the booking user can create deposit'}), 403
    
    # Check if deposit already exists
    existing = Deposit.query.filter_by(booking_id=booking.id).first()
    if existing:
        return jsonify({
            'message': 'Deposit already exists',
            'deposit_id': existing.id
        }), 200
    
    # Check booking status
    if booking.status not in [Booking.STATUS_CONFIRMED, Booking.STATUS_PENDING]:
        return jsonify({'error': 'Can only create deposit for pending or confirmed bookings'}), 400
    
    # Calculate deposit (30% of total)
    deposit_amount = round(booking.total_price * 0.3, 2)
    
    # Minimum deposit check
    if deposit_amount < 1:
        deposit_amount = booking.total_price
    
    try:
        deposit = Deposit(
            booking_id=booking.id,
            user_id=booking.user_id,
            photographer_id=booking.photographer_id,
            amount=deposit_amount,
            total_amount=booking.total_price,
            status=Deposit.STATUS_PENDING
        )
        
        db.session.add(deposit)
        db.session.commit()
        
        # Create notification
        create_deposit_notification(deposit, 'created')
        
        return jsonify({
            'message': 'Deposit order created successfully',
            'deposit': {
                'id': deposit.id,
                'booking_id': deposit.booking_id,
                'amount': deposit.amount,
                'total_amount': deposit.total_amount,
                'status': deposit.status,
                'created_at': deposit.created_at.isoformat() if deposit.created_at else None
            }
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to create deposit: {str(e)}'}), 500

@deposit_bp.route('/pay/<int:deposit_id>', methods=['POST'])
@login_required
def pay_deposit(deposit_id):
    """支付订金（模拟支付）"""
    deposit = Deposit.query.get_or_404(deposit_id)
    
    # Check authorization
    if current_user.id != deposit.user_id:
        return jsonify({'error': 'Not authorized to pay this deposit'}), 403
    
    # Check status
    if deposit.status != Deposit.STATUS_PENDING:
        return jsonify({'error': f'Cannot pay deposit with status: {deposit.status}'}), 400
    
    data = request.get_json() or {}
    payment_method = data.get('payment_method', 'wechat')
    
    try:
        # In a real application, this would integrate with a payment gateway
        # For simulation, we'll just mark it as paid
        
        transaction_id = data.get('transaction_id') or generate_transaction_id()
        
        deposit.payment_method = payment_method
        deposit.transaction_id = transaction_id
        deposit.paid_at = datetime.now()
        deposit.status = Deposit.STATUS_HELD  # Held by platform
        
        db.session.commit()
        
        # Create notifications
        create_deposit_notification(deposit, 'paid')
        
        return jsonify({
            'message': 'Deposit paid successfully',
            'deposit': {
                'id': deposit.id,
                'amount': deposit.amount,
                'transaction_id': deposit.transaction_id,
                'paid_at': deposit.paid_at.isoformat() if deposit.paid_at else None,
                'status': deposit.status
            }
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to pay deposit: {str(e)}'}), 500

@deposit_bp.route('/release/<int:deposit_id>', methods=['POST'])
@login_required
def release_deposit(deposit_id):
    """释放订金给摄影师"""
    deposit = Deposit.query.get_or_404(deposit_id)
    
    # Check authorization - user or photographer can release, or platform admin
    if current_user.id not in [deposit.user_id, deposit.photographer_id]:
        return jsonify({'error': 'Not authorized'}), 403
    
    # Check status
    if deposit.status != Deposit.STATUS_HELD:
        return jsonify({'error': f'Cannot release deposit with status: {deposit.status}'}), 400
    
    # Check if booking is completed
    booking = Booking.query.get(deposit.booking_id)
    if booking and booking.status != Booking.STATUS_COMPLETED:
        # Only allow user to release if booking is not completed
        if current_user.id != deposit.user_id:
            return jsonify({'error': 'Cannot release deposit before booking is completed'}), 400
    
    try:
        deposit.status = Deposit.STATUS_RELEASED
        deposit.released_at = datetime.now()
        deposit.released_by = current_user.id
        
        db.session.commit()
        
        # Create notifications
        create_deposit_notification(deposit, 'released')
        
        return jsonify({
            'message': 'Deposit released successfully',
            'deposit': {
                'id': deposit.id,
                'amount': deposit.amount,
                'released_at': deposit.released_at.isoformat() if deposit.released_at else None,
                'status': deposit.status
            }
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to release deposit: {str(e)}'}), 500

@deposit_bp.route('/refund/<int:deposit_id>', methods=['POST'])
@login_required
def request_refund(deposit_id):
    """申请退款（用户或摄影师取消预约时）"""
    deposit = Deposit.query.get_or_404(deposit_id)
    
    # Check authorization - user or photographer can cancel
    if current_user.id not in [deposit.user_id, deposit.photographer_id]:
        return jsonify({'error': 'Not authorized'}), 403
    
    # Determine who is cancelling
    cancelled_by = 'user' if current_user.id == deposit.user_id else 'photographer'
    
    # Check status
    if deposit.status not in [Deposit.STATUS_PAID, Deposit.STATUS_HELD]:
        return jsonify({'error': f'Cannot request refund with status: {deposit.status}'}), 400
    
    booking = Booking.query.get(deposit.booking_id)
    if not booking:
        return jsonify({'error': 'Booking not found'}), 404
    
    data = request.get_json() or {}
    reason = data.get('reason', 'User requested refund')
    
    # Calculate refund amount based on cancellation policy and who is cancelling
    refund_amount, refund_note, penalty_amount = calculate_refund_amount(deposit, booking, cancelled_by)
    
    try:
        # User cancelled but no refund available
        if cancelled_by == 'user' and refund_amount <= 0:
            return jsonify({
                'error': 'No refund available',
                'reason': refund_note,
                'cancelled_by': cancelled_by
            }), 400
        
        # Update deposit status
        deposit.status = Deposit.STATUS_REFUNDED
        deposit.refunded_at = datetime.now()
        deposit.refund_reason = f"{reason} ({refund_note})"
        
        db.session.commit()
        
        # Create notifications
        create_deposit_notification(deposit, 'refunded', reason=refund_note)
        
        response_data = {
            'message': 'Refund processed successfully',
            'cancelled_by': cancelled_by,
            'deposit': {
                'id': deposit.id,
                'amount': deposit.amount,
                'refund_amount': refund_amount,
                'penalty_amount': penalty_amount,
                'refund_reason': deposit.refund_reason,
                'refunded_at': deposit.refunded_at.isoformat() if deposit.refunded_at else None,
                'status': deposit.status
            }
        }
        
        return jsonify(response_data), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to process refund: {str(e)}'}), 500

@deposit_bp.route('/me', methods=['GET'])
@login_required
def get_my_deposits():
    """获取我的订金列表"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    role = request.args.get('role')  # 'as_user' or 'as_photographer'
    
    query = Deposit.query
    
    if role == 'as_user':
        query = query.filter_by(user_id=current_user.id)
    elif role == 'as_photographer':
        query = query.filter_by(photographer_id=current_user.id)
    else:
        query = query.filter(
            (Deposit.user_id == current_user.id) | 
            (Deposit.photographer_id == current_user.id)
        )
    
    if status:
        query = query.filter_by(status=status)
    
    pagination = query.order_by(Deposit.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    deposits = []
    for deposit in pagination.items:
        booking = Booking.query.get(deposit.booking_id)
        
        # Determine the other party
        other_party_id = (deposit.photographer_id 
                         if current_user.id == deposit.user_id 
                         else deposit.user_id)
        
        deposits.append({
            'id': deposit.id,
            'booking_id': deposit.booking_id,
            'amount': deposit.amount,
            'total_amount': deposit.total_amount,
            'other_party_id': other_party_id,
            'booking_date': booking.booking_date.isoformat() if booking and booking.booking_date else None,
            'booking_location': booking.location if booking else None,
            'payment_method': deposit.payment_method,
            'transaction_id': deposit.transaction_id,
            'status': deposit.status,
            'paid_at': deposit.paid_at.isoformat() if deposit.paid_at else None,
            'released_at': deposit.released_at.isoformat() if deposit.released_at else None,
            'refunded_at': deposit.refunded_at.isoformat() if deposit.refunded_at else None,
            'created_at': deposit.created_at.isoformat() if deposit.created_at else None
        })
    
    return jsonify({
        'deposits': deposits,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@deposit_bp.route('/<int:deposit_id>', methods=['GET'])
@login_required
def get_deposit_detail(deposit_id):
    """获取订金详情"""
    deposit = Deposit.query.get_or_404(deposit_id)
    
    # Check authorization
    if current_user.id not in [deposit.user_id, deposit.photographer_id]:
        return jsonify({'error': 'Not authorized'}), 403
    
    booking = Booking.query.get(deposit.booking_id)
    
    deposit_data = {
        'id': deposit.id,
        'booking_id': deposit.booking_id,
        'amount': deposit.amount,
        'total_amount': deposit.total_amount,
        
        'user': {
            'id': deposit.user_id,
            'role': 'payer'
        },
        'photographer': {
            'id': deposit.photographer_id,
            'role': 'recipient'
        },
        
        'payment_method': deposit.payment_method,
        'transaction_id': deposit.transaction_id,
        'paid_at': deposit.paid_at.isoformat() if deposit.paid_at else None,
        'released_at': deposit.released_at.isoformat() if deposit.released_at else None,
        'released_by': deposit.released_by,
        'refunded_at': deposit.refunded_at.isoformat() if deposit.refunded_at else None,
        'refund_reason': deposit.refund_reason,
        'notes': deposit.notes,
        'status': deposit.status,
        'created_at': deposit.created_at.isoformat() if deposit.created_at else None,
        'updated_at': deposit.updated_at.isoformat() if deposit.updated_at else None
    }
    
    if booking:
        deposit_data['booking'] = {
            'date': booking.booking_date.isoformat() if booking.booking_date else None,
            'start_time': booking.start_time.isoformat() if booking.start_time else None,
            'end_time': booking.end_time.isoformat() if booking.end_time else None,
            'location': booking.location,
            'status': booking.status
        }
    
    return jsonify(deposit_data), 200

@deposit_bp.route('/policy', methods=['GET'])
def get_deposit_policy():
    """获取订金政策"""
    policy = {
        'deposit_percentage': 30,
        'description': '订金为总金额的30%，由平台托管',
        
        'cancellation_policy': {
            'more_than_7_days': {
                'days': '提前7天以上',
                'refund_percentage': 100,
                'description': '全额退还订金'
            },
            '3_to_7_days': {
                'days': '提前3-7天',
                'refund_percentage': 50,
                'description': '退还50%订金'
            },
            'less_than_3_days': {
                'days': '提前3天内',
                'refund_percentage': 0,
                'description': '订金不予退还'
            }
        },
        
        'release_conditions': {
            'automatic': '拍摄完成并确认后，订金自动结算给摄影师',
            'manual': '用户可提前手动确认释放订金',
            'dispute': '如有争议，平台将介入调解'
        }
    }
    
    return jsonify(policy), 200
