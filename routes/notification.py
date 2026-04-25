from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime, timedelta
import json
from app import db
from models import (
    User, Booking, Notification, ScheduledTask,
    PhotographerProfile, UserProfile
)

notification_bp = Blueprint('notification', __name__)

def create_scheduled_tasks_for_booking(booking):
    """为预约创建定时提醒任务"""
    if not booking.booking_date or not booking.start_time:
        return
    
    # Combine date and time
    booking_datetime = datetime.combine(booking.booking_date, booking.start_time)
    
    # 24-hour reminder
    reminder_24h = booking_datetime - timedelta(hours=24)
    if reminder_24h > datetime.now():
        task_24h = ScheduledTask(
            task_type=ScheduledTask.TASK_TYPE_REMINDER_24H,
            booking_id=booking.id,
            user_id=booking.user_id,
            photographer_id=booking.photographer_id,
            scheduled_at=reminder_24h,
            status=ScheduledTask.STATUS_PENDING
        )
        db.session.add(task_24h)
    
    # 2-hour reminder
    reminder_2h = booking_datetime - timedelta(hours=2)
    if reminder_2h > datetime.now():
        task_2h = ScheduledTask(
            task_type=ScheduledTask.TASK_TYPE_REMINDER_2H,
            booking_id=booking.id,
            user_id=booking.user_id,
            photographer_id=booking.photographer_id,
            scheduled_at=reminder_2h,
            status=ScheduledTask.STATUS_PENDING
        )
        db.session.add(task_2h)
    
    # Auto-complete task (12 hours after booking end)
    if booking.end_time:
        end_datetime = datetime.combine(booking.booking_date, booking.end_time)
        auto_complete_time = end_datetime + timedelta(hours=12)
        if auto_complete_time > datetime.now():
            task_complete = ScheduledTask(
                task_type=ScheduledTask.TASK_TYPE_AUTO_COMPLETE,
                booking_id=booking.id,
                user_id=booking.user_id,
                photographer_id=booking.photographer_id,
                scheduled_at=auto_complete_time,
                status=ScheduledTask.STATUS_PENDING
            )
            db.session.add(task_complete)
    
    db.session.commit()

def cancel_scheduled_tasks_for_booking(booking_id):
    """取消预约的所有定时任务"""
    tasks = ScheduledTask.query.filter_by(
        booking_id=booking_id,
        status=ScheduledTask.STATUS_PENDING
    ).all()
    
    for task in tasks:
        task.status = ScheduledTask.STATUS_CANCELLED
    
    db.session.commit()

def send_template_message(user, template_type, data):
    """
    模拟发送小程序模板消息
    在实际应用中，这里会调用微信/支付宝等小程序的模板消息接口
    """
    # This is a mock implementation
    # In production, you would call the actual mini-program API
    
    template_configs = {
        'booking_reminder': {
            'title': '约拍提醒',
            'template_id': 'TEMPLATE_BOOKING_REMINDER'
        },
        'booking_confirmed': {
            'title': '预约确认',
            'template_id': 'TEMPLATE_BOOKING_CONFIRMED'
        },
        'contract_sign': {
            'title': '合同签署提醒',
            'template_id': 'TEMPLATE_CONTRACT_SIGN'
        },
        'payment_reminder': {
            'title': '付款提醒',
            'template_id': 'TEMPLATE_PAYMENT_REMINDER'
        }
    }
    
    config = template_configs.get(template_type, {
        'title': '系统通知',
        'template_id': 'TEMPLATE_DEFAULT'
    })
    
    # Log the message for debugging
    print(f"[Template Message] To: {user.id} ({user.username})")
    print(f"  Type: {template_type}")
    print(f"  Title: {config['title']}")
    print(f"  Data: {json.dumps(data, ensure_ascii=False)}")
    
    return True

def create_booking_reminder_notification(booking, hours_before):
    """创建拍摄提醒通知"""
    # Get user info
    user = User.query.get(booking.user_id)
    photographer = User.query.get(booking.photographer_id)
    
    user_profile = user.user_profile if user else None
    photog_profile = photographer.photographer_profile if photographer else None
    
    time_label = "24小时" if hours_before >= 24 else f"{hours_before}小时"
    
    # Format time for display
    booking_date_str = booking.booking_date.strftime('%Y-%m-%d') if booking.booking_date else ""
    start_time_str = booking.start_time.strftime('%H:%M') if booking.start_time else ""
    
    # Notification for user
    if user:
        user_notif = Notification(
            user_id=user.id,
            notification_type=Notification.TYPE_REMINDER,
            title=f'约拍{time_label}提醒',
            content=f'您预约的 {photog_profile.real_name if photog_profile else "摄影师"} 的拍摄服务将在{time_label}后开始。\n时间：{booking_date_str} {start_time_str}\n地点：{booking.location or "待定"}',
            template_id='TEMPLATE_BOOKING_REMINDER',
            template_data=json.dumps({
                'photographer_name': photog_profile.real_name if photog_profile else '摄影师',
                'booking_date': booking_date_str,
                'start_time': start_time_str,
                'location': booking.location or '待定',
                'hours_before': time_label
            }),
            booking_id=booking.id,
            scheduled_at=datetime.now()
        )
        db.session.add(user_notif)
        
        # Send template message (mock)
        send_template_message(user, 'booking_reminder', {
            'photographer': photog_profile.real_name if photog_profile else '摄影师',
            'date': booking_date_str,
            'time': start_time_str,
            'location': booking.location or '待定'
        })
    
    # Notification for photographer
    if photographer:
        photog_notif = Notification(
            user_id=photographer.id,
            notification_type=Notification.TYPE_REMINDER,
            title=f'约拍{time_label}提醒',
            content=f'您与 {user_profile.real_name if user_profile else "客户"} 的拍摄服务将在{time_label}后开始。\n时间：{booking_date_str} {start_time_str}\n地点：{booking.location or "待定"}',
            template_id='TEMPLATE_BOOKING_REMINDER',
            template_data=json.dumps({
                'client_name': user_profile.real_name if user_profile else '客户',
                'booking_date': booking_date_str,
                'start_time': start_time_str,
                'location': booking.location or '待定',
                'hours_before': time_label
            }),
            booking_id=booking.id,
            scheduled_at=datetime.now()
        )
        db.session.add(photog_notif)
        
        # Send template message (mock)
        send_template_message(photographer, 'booking_reminder', {
            'client': user_profile.real_name if user_profile else '客户',
            'date': booking_date_str,
            'time': start_time_str,
            'location': booking.location or '待定'
        })
    
    db.session.commit()

def execute_scheduled_task(task):
    """执行定时任务"""
    if task.status != ScheduledTask.STATUS_PENDING:
        return False
    
    task.status = ScheduledTask.STATUS_PROCESSING
    db.session.commit()
    
    try:
        booking = Booking.query.get(task.booking_id)
        if not booking:
            task.status = ScheduledTask.STATUS_FAILED
            task.error_message = "Booking not found"
            db.session.commit()
            return False
        
        # Check if booking is still active
        if booking.status in [Booking.STATUS_CANCELLED]:
            task.status = ScheduledTask.STATUS_CANCELLED
            task.error_message = "Booking has been cancelled"
            db.session.commit()
            return True
        
        if task.task_type == ScheduledTask.TASK_TYPE_REMINDER_24H:
            create_booking_reminder_notification(booking, hours_before=24)
            task.status = ScheduledTask.STATUS_COMPLETED
            
        elif task.task_type == ScheduledTask.TASK_TYPE_REMINDER_2H:
            create_booking_reminder_notification(booking, hours_before=2)
            task.status = ScheduledTask.STATUS_COMPLETED
            
        elif task.task_type == ScheduledTask.TASK_TYPE_AUTO_COMPLETE:
            # Only auto-complete if still confirmed
            if booking.status == Booking.STATUS_CONFIRMED:
                booking.status = Booking.STATUS_COMPLETED
                task.status = ScheduledTask.STATUS_COMPLETED
            else:
                task.status = ScheduledTask.STATUS_CANCELLED
                task.error_message = f"Booking status is {booking.status}, not completing"
        
        task.executed_at = datetime.now()
        db.session.commit()
        return True
        
    except Exception as e:
        task.status = ScheduledTask.STATUS_FAILED
        task.error_message = str(e)
        task.retry_count = (task.retry_count or 0) + 1
        db.session.commit()
        return False

@notification_bp.route('/me', methods=['GET'])
@login_required
def get_my_notifications():
    """获取我的通知列表"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    unread_only = request.args.get('unread_only', 'false').lower() == 'true'
    notification_type = request.args.get('type')
    
    query = Notification.query.filter_by(user_id=current_user.id)
    
    if unread_only:
        query = query.filter(Notification.status != Notification.STATUS_READ)
    
    if notification_type:
        query = query.filter_by(notification_type=notification_type)
    
    pagination = query.order_by(Notification.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    notifications = []
    for notif in pagination.items:
        notifications.append({
            'id': notif.id,
            'type': notif.notification_type,
            'title': notif.title,
            'content': notif.content,
            'status': notif.status,
            'sent_at': notif.sent_at.isoformat() if notif.sent_at else None,
            'read_at': notif.read_at.isoformat() if notif.read_at else None,
            'created_at': notif.created_at.isoformat() if notif.created_at else None
        })
    
    # Count unread
    unread_count = Notification.query.filter_by(
        user_id=current_user.id
    ).filter(
        Notification.status != Notification.STATUS_READ
    ).count()
    
    return jsonify({
        'notifications': notifications,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page,
        'unread_count': unread_count
    }), 200

@notification_bp.route('/<int:notification_id>/read', methods=['POST'])
@login_required
def mark_as_read(notification_id):
    """标记通知为已读"""
    notif = Notification.query.get_or_404(notification_id)
    
    if notif.user_id != current_user.id:
        return jsonify({'error': 'Not authorized'}), 403
    
    notif.status = Notification.STATUS_READ
    notif.read_at = datetime.now()
    db.session.commit()
    
    return jsonify({
        'message': 'Notification marked as read',
        'notification': {
            'id': notif.id,
            'status': notif.status,
            'read_at': notif.read_at.isoformat() if notif.read_at else None
        }
    }), 200

@notification_bp.route('/read-all', methods=['POST'])
@login_required
def mark_all_as_read():
    """标记所有通知为已读"""
    notifications = Notification.query.filter_by(
        user_id=current_user.id
    ).filter(
        Notification.status != Notification.STATUS_READ
    ).all()
    
    count = 0
    for notif in notifications:
        notif.status = Notification.STATUS_READ
        notif.read_at = datetime.now()
        count += 1
    
    db.session.commit()
    
    return jsonify({
        'message': f'Marked {count} notifications as read',
        'marked_count': count
    }), 200

@notification_bp.route('/tasks/pending', methods=['GET'])
@login_required
def get_pending_tasks():
    """获取待执行的定时任务（管理用）"""
    # This is for admin/debug purposes
    # In production, you'd want proper authorization
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 50, type=int)
    
    pagination = ScheduledTask.query.filter_by(
        status=ScheduledTask.STATUS_PENDING
    ).order_by(ScheduledTask.scheduled_at).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    tasks = []
    for task in pagination.items:
        tasks.append({
            'id': task.id,
            'task_type': task.task_type,
            'booking_id': task.booking_id,
            'user_id': task.user_id,
            'photographer_id': task.photographer_id,
            'scheduled_at': task.scheduled_at.isoformat() if task.scheduled_at else None,
            'status': task.status,
            'retry_count': task.retry_count,
            'created_at': task.created_at.isoformat() if task.created_at else None
        })
    
    return jsonify({
        'tasks': tasks,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@notification_bp.route('/tasks/execute-due', methods=['POST'])
def execute_due_tasks():
    """执行到期的定时任务（供定时任务调度器调用）"""
    now = datetime.now()
    
    # Find all pending tasks that are due
    due_tasks = ScheduledTask.query.filter(
        ScheduledTask.status == ScheduledTask.STATUS_PENDING,
        ScheduledTask.scheduled_at <= now
    ).order_by(ScheduledTask.scheduled_at).all()
    
    results = {
        'total': len(due_tasks),
        'success': 0,
        'failed': 0,
        'details': []
    }
    
    for task in due_tasks:
        success = execute_scheduled_task(task)
        if success:
            results['success'] += 1
        else:
            results['failed'] += 1
        
        results['details'].append({
            'task_id': task.id,
            'task_type': task.task_type,
            'booking_id': task.booking_id,
            'status': task.status,
            'error': task.error_message
        })
    
    return jsonify(results), 200

@notification_bp.route('/settings', methods=['GET'])
@login_required
def get_notification_settings():
    """获取通知设置"""
    # In a real app, you'd store these in database
    # For now, return default settings
    
    settings = {
        'booking_reminder_24h': True,
        'booking_reminder_2h': True,
        'booking_confirmed': True,
        'contract_sign': True,
        'payment_reminder': True,
        'review_reminder': True,
        'promotional': False
    }
    
    return jsonify(settings), 200

@notification_bp.route('/settings', methods=['PUT'])
@login_required
def update_notification_settings():
    """更新通知设置"""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    # In a real app, you'd save these to database
    # For now, just echo back
    
    return jsonify({
        'message': 'Notification settings updated',
        'settings': data
    }), 200

@notification_bp.route('/test/reminder/<int:booking_id>', methods=['POST'])
@login_required
def test_send_reminder(booking_id):
    """测试发送提醒（调试用）"""
    booking = Booking.query.get_or_404(booking_id)
    
    # Check authorization
    if current_user.id not in [booking.user_id, booking.photographer_id]:
        return jsonify({'error': 'Not authorized'}), 403
    
    create_booking_reminder_notification(booking, hours_before=24)
    
    return jsonify({
        'message': 'Test reminder sent',
        'booking_id': booking_id
    }), 200
