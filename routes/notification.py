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

import os
import logging
logger = logging.getLogger(__name__)

# 小程序配置 - 从环境变量读取
MINI_PROGRAM_CONFIG = {
    'wechat': {
        'app_id': os.environ.get('WECHAT_APP_ID', ''),
        'app_secret': os.environ.get('WECHAT_APP_SECRET', ''),
        'enabled': os.environ.get('WECHAT_MINI_PROGRAM_ENABLED', 'false').lower() == 'true',
    },
    'alipay': {
        'app_id': os.environ.get('ALIPAY_APP_ID', ''),
        'private_key': os.environ.get('ALIPAY_PRIVATE_KEY', ''),
        'enabled': os.environ.get('ALIPAY_MINI_PROGRAM_ENABLED', 'false').lower() == 'true',
    }
}

# 模板ID配置 - 从环境变量或配置文件读取
TEMPLATE_IDS = {
    'booking_reminder_24h': os.environ.get('TEMPLATE_BOOKING_REMINDER_24H', 'TEMPLATE_BOOKING_REMINDER_24H'),
    'booking_reminder_2h': os.environ.get('TEMPLATE_BOOKING_REMINDER_2H', 'TEMPLATE_BOOKING_REMINDER_2H'),
    'booking_confirmed': os.environ.get('TEMPLATE_BOOKING_CONFIRMED', 'TEMPLATE_BOOKING_CONFIRMED'),
    'booking_cancelled': os.environ.get('TEMPLATE_BOOKING_CANCELLED', 'TEMPLATE_BOOKING_CANCELLED'),
    'contract_sign': os.environ.get('TEMPLATE_CONTRACT_SIGN', 'TEMPLATE_CONTRACT_SIGN'),
    'payment_success': os.environ.get('TEMPLATE_PAYMENT_SUCCESS', 'TEMPLATE_PAYMENT_SUCCESS'),
    'deposit_released': os.environ.get('TEMPLATE_DEPOSIT_RELEASED', 'TEMPLATE_DEPOSIT_RELEASED'),
    'review_reminder': os.environ.get('TEMPLATE_REVIEW_REMINDER', 'TEMPLATE_REVIEW_REMINDER'),
}

# 访问令牌缓存
_access_token_cache = {
    'wechat': {'token': None, 'expires_at': 0},
    'alipay': {'token': None, 'expires_at': 0}
}

def get_wechat_access_token():
    """获取微信小程序访问令牌（带缓存）"""
    import time
    
    cache = _access_token_cache['wechat']
    now = time.time()
    
    # 检查缓存是否有效（提前5分钟过期）
    if cache['token'] and cache['expires_at'] > now + 300:
        return cache['token']
    
    config = MINI_PROGRAM_CONFIG['wechat']
    if not config['enabled'] or not config['app_id'] or not config['app_secret']:
        logger.warning("WeChat mini-program not configured")
        return None
    
    try:
        import requests
        
        url = "https://api.weixin.qq.com/cgi-bin/token"
        params = {
            'grant_type': 'client_credential',
            'appid': config['app_id'],
            'secret': config['app_secret']
        }
        
        response = requests.get(url, params=params, timeout=10)
        result = response.json()
        
        if 'access_token' in result:
            cache['token'] = result['access_token']
            cache['expires_at'] = now + result.get('expires_in', 7200)
            logger.info("Successfully obtained WeChat access token")
            return result['access_token']
        else:
            logger.error(f"Failed to get WeChat access token: {result}")
            return None
            
    except Exception as e:
        logger.error(f"Error getting WeChat access token: {str(e)}")
        return None

def send_wechat_template_message(user, template_id, data, page=None, miniprogram_state='formal'):
    """
    发送微信小程序模板消息
    
    参数:
        user: User对象（需要有wechat_openid字段）
        template_id: 模板ID
        data: 模板数据字典，格式如 {'thing1': {'value': '张三'}, 'time2': {'value': '2026-04-25 10:00'}}
        page: 点击跳转的小程序页面路径
        miniprogram_state: 小程序状态 'developer'|'trial'|'formal'
    """
    if not MINI_PROGRAM_CONFIG['wechat']['enabled']:
        logger.info("WeChat mini-program disabled, skipping template message")
        return {'success': False, 'reason': 'WeChat mini-program not enabled'}
    
    access_token = get_wechat_access_token()
    if not access_token:
        return {'success': False, 'reason': 'Failed to get access token'}
    
    # 获取用户的openid - 假设User模型有wechat_openid字段
    # 如果没有，可以从数据库查询或其他方式获取
    openid = getattr(user, 'wechat_openid', None)
    if not openid:
        logger.warning(f"User {user.id} has no WeChat openid")
        return {'success': False, 'reason': 'No openid for user'}
    
    try:
        import requests
        
        url = f"https://api.weixin.qq.com/cgi-bin/message/subscribe/send?access_token={access_token}"
        
        payload = {
            'touser': openid,
            'template_id': template_id,
            'data': data,
        }
        
        if page:
            payload['page'] = page
        
        # 订阅消息不需要miniprogram_state，统一服务消息需要
        # payload['miniprogram_state'] = miniprogram_state
        
        response = requests.post(url, json=payload, timeout=10)
        result = response.json()
        
        if result.get('errcode') == 0:
            logger.info(f"Successfully sent WeChat template message to user {user.id}")
            return {'success': True, 'message_id': result.get('msgid')}
        else:
            logger.error(f"Failed to send WeChat template message: {result}")
            return {'success': False, 'error': result}
            
    except Exception as e:
        logger.error(f"Error sending WeChat template message: {str(e)}")
        return {'success': False, 'error': str(e)}

def build_template_data(template_type, **kwargs):
    """
    根据模板类型构建标准格式的模板数据
    
    不同的小程序模板有不同的关键字段配置，
    这里提供标准的数据构建函数
    """
    # 约拍提醒模板（24小时前）
    if template_type == 'booking_reminder_24h':
        return {
            'thing1': {'value': kwargs.get('photographer_name', '摄影师')[:20]},
            'time2': {'value': kwargs.get('booking_datetime', '待定')},
            'thing3': {'value': kwargs.get('location', '待定')[:20]},
            'thing4': {'value': kwargs.get('notes', '请准时到达')[:20]},
        }
    
    # 约拍提醒模板（2小时前）
    elif template_type == 'booking_reminder_2h':
        return {
            'thing1': {'value': kwargs.get('photographer_name', '摄影师')[:20]},
            'time2': {'value': kwargs.get('booking_datetime', '待定')},
            'thing3': {'value': kwargs.get('location', '待定')[:20]},
            'thing4': {'value': kwargs.get('contact_phone', '请联系对方确认')[:20]},
        }
    
    # 预约确认模板
    elif template_type == 'booking_confirmed':
        return {
            'thing1': {'value': kwargs.get('photographer_name', '摄影师')[:20]},
            'time2': {'value': kwargs.get('booking_datetime', '待定')},
            'amount3': {'value': f"¥{kwargs.get('total_amount', 0)}"},
            'thing4': {'value': kwargs.get('location', '待定')[:20]},
        }
    
    # 预约取消模板
    elif template_type == 'booking_cancelled':
        return {
            'thing1': {'value': kwargs.get('photographer_name', '摄影师')[:20]},
            'time2': {'value': kwargs.get('booking_datetime', '待定')},
            'thing3': {'value': kwargs.get('cancel_reason', '用户取消')[:20]},
            'thing4': {'value': kwargs.get('refund_info', '请查看退款详情')[:20]},
        }
    
    # 订金到账模板
    elif template_type == 'deposit_released':
        return {
            'amount1': {'value': f"¥{kwargs.get('amount', 0)}"},
            'time2': {'value': kwargs.get('release_time', '待定')},
            'thing3': {'value': kwargs.get('client_name', '客户')[:20]},
            'thing4': {'value': kwargs.get('notes', '预约已完成')[:20]},
        }
    
    # 合同签署提醒
    elif template_type == 'contract_sign':
        return {
            'thing1': {'value': kwargs.get('contract_title', '约拍合同')[:20]},
            'time2': {'value': kwargs.get('expire_time', '请尽快签署')},
            'thing3': {'value': kwargs.get('amount', f"¥{kwargs.get('total_amount', 0)}")[:20]},
            'thing4': {'value': kwargs.get('action', '请点击查看详情')[:20]},
        }
    
    # 默认返回
    else:
        result = {}
        for key, value in kwargs.items():
            if key not in ['template_id', 'page', 'miniprogram_state']:
                result[key] = {'value': str(value)[:20] if isinstance(value, str) else value}
        return result

def send_template_message(user, template_type, **kwargs):
    """
    统一的模板消息发送接口
    
    支持发送站内通知 + 小程序模板消息
    
    参数:
        user: User对象
        template_type: 模板类型，如 'booking_reminder_24h', 'booking_confirmed' 等
        **kwargs: 模板需要的动态数据
    
    示例:
        send_template_message(
            user,
            'booking_reminder_24h',
            photographer_name='张三摄影师',
            booking_datetime='2026-04-26 10:00',
            location='颐和园',
            page='/pages/booking/detail?id=123'
        )
    """
    # 1. 构建模板数据
    template_data = build_template_data(template_type, **kwargs)
    
    # 2. 获取模板ID
    template_id = TEMPLATE_IDS.get(template_type)
    if not template_id:
        logger.warning(f"No template ID configured for type: {template_type}")
    
    # 3. 发送微信小程序模板消息（如果启用）
    wechat_result = None
    if MINI_PROGRAM_CONFIG['wechat']['enabled'] and template_id:
        page = kwargs.get('page')
        wechat_result = send_wechat_template_message(
            user=user,
            template_id=template_id,
            data=template_data,
            page=page
        )
        if wechat_result and wechat_result.get('success'):
            logger.info(f"Template message sent via WeChat to user {user.id}")
        else:
            logger.warning(f"Failed to send WeChat template message to user {user.id}: {wechat_result}")
    
    # 4. 记录发送日志（用于调试和审计）
    logger.info(f"[Template Message] Type: {template_type}")
    logger.info(f"  Target User: {user.id} ({user.username})")
    logger.info(f"  Template Data: {json.dumps(template_data, ensure_ascii=False)}")
    if wechat_result:
        logger.info(f"  WeChat Result: {wechat_result}")
    
    return {
        'success': True,
        'template_type': template_type,
        'wechat_sent': wechat_result.get('success', False) if wechat_result else False,
        'template_data': template_data
    }

def send_booking_reminder(user, booking, hours_before):
    """
    发送约拍提醒消息（站内通知 + 小程序模板消息）
    
    参数:
        user: 接收通知的用户（客户或摄影师）
        booking: Booking对象
        hours_before: 提前多少小时（24或2）
    """
    from models import PhotographerProfile, UserProfile
    
    booking_date_str = booking.booking_date.strftime('%Y-%m-%d') if booking.booking_date else ""
    start_time_str = booking.start_time.strftime('%H:%M') if booking.start_time else ""
    booking_datetime = f"{booking_date_str} {start_time_str}"
    
    # 判断是客户还是摄影师接收消息
    is_client = user.id == booking.user_id
    
    if is_client:
        # 客户接收 - 显示摄影师信息
        photographer = PhotographerProfile.query.filter_by(user_id=booking.photographer_id).first()
        other_party_name = photographer.real_name if photographer else "摄影师"
        template_type = 'booking_reminder_24h' if hours_before >= 24 else 'booking_reminder_2h'
        page = f"/pages/booking/detail?id={booking.id}"
        
        content = (f'您预约的 {other_party_name} 的拍摄服务将在{hours_before}小时后开始。\n'
                   f'时间：{booking_datetime}\n'
                   f'地点：{booking.location or "待定"}')
    else:
        # 摄影师接收 - 显示客户信息
        client = UserProfile.query.filter_by(user_id=booking.user_id).first()
        other_party_name = client.real_name if client else "客户"
        template_type = 'booking_reminder_24h' if hours_before >= 24 else 'booking_reminder_2h'
        page = f"/pages/booking/photographer-detail?id={booking.id}"
        
        content = (f'您与 {other_party_name} 的拍摄服务将在{hours_before}小时后开始。\n'
                   f'时间：{booking_datetime}\n'
                   f'地点：{booking.location or "待定"}')
    
    # 1. 创建站内通知
    try:
        notification = Notification(
            user_id=user.id,
            notification_type=Notification.TYPE_REMINDER,
            title=f'约拍{hours_before}小时提醒',
            content=content,
            template_id=TEMPLATE_IDS.get(template_type),
            template_data=json.dumps({
                'other_party_name': other_party_name,
                'booking_datetime': booking_datetime,
                'location': booking.location or '待定',
                'hours_before': hours_before
            }, ensure_ascii=False),
            booking_id=booking.id,
            scheduled_at=datetime.now(),
            status=Notification.STATUS_SENT,
            sent_at=datetime.now()
        )
        db.session.add(notification)
        db.session.commit()
    except Exception as e:
        logger.error(f"Failed to create notification: {str(e)}")
        db.session.rollback()
    
    # 2. 发送小程序模板消息
    try:
        send_template_message(
            user=user,
            template_type=template_type,
            photographer_name=other_party_name if is_client else other_party_name,
            client_name=other_party_name if not is_client else None,
            booking_datetime=booking_datetime,
            location=booking.location or '待定',
            page=page
        )
    except Exception as e:
        logger.error(f"Failed to send template message: {str(e)}")
    
    return True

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
            # Send reminder to both user and photographer
            user = User.query.get(booking.user_id)
            photographer = User.query.get(booking.photographer_id)
            
            if user:
                send_booking_reminder(user, booking, hours_before=24)
            if photographer:
                send_booking_reminder(photographer, booking, hours_before=24)
            
            task.status = ScheduledTask.STATUS_COMPLETED
            
        elif task.task_type == ScheduledTask.TASK_TYPE_REMINDER_2H:
            # Send reminder to both user and photographer
            user = User.query.get(booking.user_id)
            photographer = User.query.get(booking.photographer_id)
            
            if user:
                send_booking_reminder(user, booking, hours_before=2)
            if photographer:
                send_booking_reminder(photographer, booking, hours_before=2)
            
            task.status = ScheduledTask.STATUS_COMPLETED
            
        elif task.task_type == ScheduledTask.TASK_TYPE_AUTO_COMPLETE:
            # Only auto-complete if still confirmed
            if booking.status == Booking.STATUS_CONFIRMED:
                booking.status = Booking.STATUS_COMPLETED
                task.status = ScheduledTask.STATUS_COMPLETED
                
                # Auto-release deposit after booking is completed
                try:
                    from models import Deposit
                    
                    deposit = Deposit.query.filter_by(booking_id=booking.id).first()
                    if deposit and deposit.status in [Deposit.STATUS_PAID, Deposit.STATUS_HELD]:
                        deposit.status = Deposit.STATUS_RELEASED
                        deposit.released_at = datetime.now()
                        
                        logger.info(f"Auto-released deposit {deposit.id} for booking {booking.id}")
                except Exception as e:
                    logger.error(f"Failed to auto-release deposit: {str(e)}")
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
