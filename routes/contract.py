from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime, date, time
import json
import uuid
from app import db
from models import User, UserProfile, PhotographerProfile, Booking, Contract, Notification

contract_bp = Blueprint('contract', __name__)

def generate_contract_number():
    """生成唯一的合同编号"""
    date_str = datetime.now().strftime('%Y%m%d')
    random_str = uuid.uuid4().hex[:8].upper()
    return f"PB-{date_str}-{random_str}"

def generate_contract_terms(booking, deposit_percentage=30):
    """生成合同条款"""
    terms = {
        "service_description": "摄影约拍服务",
        "service_date": booking.booking_date.isoformat() if booking.booking_date else "",
        "service_time": f"{booking.start_time} - {booking.end_time}" if booking.start_time and booking.end_time else "",
        "service_location": booking.location or "",
        
        "total_amount": booking.total_price,
        "deposit_percentage": deposit_percentage,
        "deposit_amount": round(booking.total_price * deposit_percentage / 100, 2),
        "balance_amount": round(booking.total_price * (100 - deposit_percentage) / 100, 2),
        
        "deposit_due_date": (datetime.now().replace(hour=23, minute=59, second=59)).isoformat(),
        "balance_due_date": "拍摄前支付",
        
        "cancellation_policy": {
            "user_cancel_7d": "提前7天以上取消，全额退还订金",
            "user_cancel_3d": "提前3-7天取消，退还50%订金",
            "user_cancel_less_3d": "提前3天内取消，订金不予退还",
            "photographer_cancel": "摄影师取消，全额退还订金并支付违约金（订金的20%）"
        },
        
        "reshoot_policy": {
            "conditions": "如因摄影师技术问题导致照片质量不达标，可申请免费重拍",
            "time_limit": "收到照片后7天内提出申请"
        },
        
        "copyright": {
            "photographer": "摄影师保留作品著作权",
            "user": "客户拥有个人使用权，可用于个人社交平台展示",
            "commercial": "商业使用需另行授权"
        },
        
        "confidentiality": "双方应对拍摄内容和个人信息保密",
        "dispute_resolution": "协商不成可向拍摄地人民法院提起诉讼",
        "effective_date": datetime.now().isoformat()
    }
    
    return json.dumps(terms, ensure_ascii=False)

def create_contract_for_booking(booking):
    """为预约自动创建合同"""
    # Check if contract already exists
    existing = Contract.query.filter_by(booking_id=booking.id).first()
    if existing:
        return existing
    
    user = User.query.get(booking.user_id)
    photographer = User.query.get(booking.photographer_id)
    
    user_profile = user.user_profile if user else None
    photog_profile = photographer.photographer_profile if photographer else None
    
    # Calculate deposit (30% default)
    deposit_percentage = 30
    deposit_amount = round(booking.total_price * deposit_percentage / 100, 2)
    balance_amount = booking.total_price - deposit_amount
    
    try:
        contract = Contract(
            booking_id=booking.id,
            contract_number=generate_contract_number(),
            
            user_id=booking.user_id,
            user_name=user_profile.real_name if user_profile else user.username if user else None,
            user_phone=user_profile.phone if user_profile else None,
            
            photographer_id=booking.photographer_id,
            photographer_name=photog_profile.real_name if photog_profile else photographer.username if photographer else None,
            photographer_phone=photog_profile.phone if photog_profile else None,
            
            booking_date=booking.booking_date,
            start_time=booking.start_time,
            end_time=booking.end_time,
            location=booking.location,
            
            total_amount=booking.total_price,
            deposit_amount=deposit_amount,
            balance_amount=balance_amount,
            
            terms=generate_contract_terms(booking, deposit_percentage),
            status=Contract.STATUS_PENDING_SIGNATURE
        )
        
        db.session.add(contract)
        db.session.commit()
        
        # Create notification for both parties
        create_contract_notification(contract, 'new_contract')
        
        return contract
    
    except Exception as e:
        db.session.rollback()
        raise e

def create_contract_notification(contract, event_type):
    """创建合同相关通知"""
    try:
        if event_type == 'new_contract':
            # Notify user
            user_notif = Notification(
                user_id=contract.user_id,
                notification_type=Notification.TYPE_CONTRACT,
                title='新合同待签署',
                content=f'您有一份新的约拍合同待签署，合同编号：{contract.contract_number}',
                contract_id=contract.id,
                booking_id=contract.booking_id
            )
            db.session.add(user_notif)
            
            # Notify photographer
            photog_notif = Notification(
                user_id=contract.photographer_id,
                notification_type=Notification.TYPE_CONTRACT,
                title='新合同待签署',
                content=f'您有一份新的约拍合同待签署，合同编号：{contract.contract_number}',
                contract_id=contract.id,
                booking_id=contract.booking_id
            )
            db.session.add(photog_notif)
            
            db.session.commit()
            
        elif event_type == 'signed':
            # Notify the other party
            other_party_id = (contract.photographer_id 
                             if contract.status == Contract.STATUS_USER_SIGNED 
                             else contract.user_id)
            
            signer_name = (contract.user_name 
                          if contract.status == Contract.STATUS_USER_SIGNED 
                          else contract.photographer_name)
            
            notif = Notification(
                user_id=other_party_id,
                notification_type=Notification.TYPE_CONTRACT,
                title='合同已被签署',
                content=f'{signer_name}已签署合同，请您尽快确认签署',
                contract_id=contract.id,
                booking_id=contract.booking_id
            )
            db.session.add(notif)
            db.session.commit()
            
        elif event_type == 'fully_signed':
            # Notify both parties
            for user_id in [contract.user_id, contract.photographer_id]:
                notif = Notification(
                    user_id=user_id,
                    notification_type=Notification.TYPE_CONTRACT,
                    title='合同已生效',
                    content=f'合同{contract.contract_number}双方已签署，正式生效',
                    contract_id=contract.id,
                    booking_id=contract.booking_id
                )
                db.session.add(notif)
            db.session.commit()
            
    except Exception:
        db.session.rollback()

@contract_bp.route('/generate/<int:booking_id>', methods=['POST'])
@login_required
def generate_contract(booking_id):
    """为预约生成合同"""
    booking = Booking.query.get_or_404(booking_id)
    
    # Check authorization
    if current_user.id not in [booking.user_id, booking.photographer_id]:
        return jsonify({'error': 'Not authorized'}), 403
    
    # Check if booking is confirmed
    if booking.status not in [Booking.STATUS_CONFIRMED, Booking.STATUS_PENDING]:
        return jsonify({'error': 'Can only generate contract for pending or confirmed bookings'}), 400
    
    try:
        contract = create_contract_for_booking(booking)
        
        return jsonify({
            'message': 'Contract generated successfully',
            'contract': {
                'id': contract.id,
                'contract_number': contract.contract_number,
                'status': contract.status,
                'created_at': contract.created_at.isoformat() if contract.created_at else None
            }
        }), 201
        
    except Exception as e:
        return jsonify({'error': f'Failed to generate contract: {str(e)}'}), 500

@contract_bp.route('/<int:contract_id>', methods=['GET'])
@login_required
def get_contract(contract_id):
    """获取合同详情"""
    contract = Contract.query.get_or_404(contract_id)
    
    # Check authorization
    if current_user.id not in [contract.user_id, contract.photographer_id]:
        return jsonify({'error': 'Not authorized'}), 403
    
    # Parse terms
    terms = {}
    if contract.terms:
        try:
            terms = json.loads(contract.terms)
        except:
            pass
    
    contract_data = {
        'id': contract.id,
        'booking_id': contract.booking_id,
        'contract_number': contract.contract_number,
        
        'user': {
            'id': contract.user_id,
            'name': contract.user_name,
            'phone': contract.user_phone,
            'signed_at': contract.user_signed_at.isoformat() if contract.user_signed_at else None,
            'has_signed': contract.user_signature is not None
        },
        
        'photographer': {
            'id': contract.photographer_id,
            'name': contract.photographer_name,
            'phone': contract.photographer_phone,
            'signed_at': contract.photographer_signed_at.isoformat() if contract.photographer_signed_at else None,
            'has_signed': contract.photographer_signature is not None
        },
        
        'booking_details': {
            'date': contract.booking_date.isoformat() if contract.booking_date else None,
            'start_time': contract.start_time.isoformat() if contract.start_time else None,
            'end_time': contract.end_time.isoformat() if contract.end_time else None,
            'location': contract.location
        },
        
        'financial': {
            'total_amount': contract.total_amount,
            'deposit_amount': contract.deposit_amount,
            'balance_amount': contract.balance_amount
        },
        
        'terms': terms,
        'status': contract.status,
        'created_at': contract.created_at.isoformat() if contract.created_at else None,
        'updated_at': contract.updated_at.isoformat() if contract.updated_at else None
    }
    
    return jsonify(contract_data), 200

@contract_bp.route('/<int:contract_id>/sign', methods=['POST'])
@login_required
def sign_contract(contract_id):
    """签署合同"""
    contract = Contract.query.get_or_404(contract_id)
    
    # Check authorization
    if current_user.id not in [contract.user_id, contract.photographer_id]:
        return jsonify({'error': 'Not authorized'}), 403
    
    # Check contract status
    if contract.status == Contract.STATUS_CANCELLED:
        return jsonify({'error': 'Contract has been cancelled'}), 400
    
    if contract.status == Contract.STATUS_FULLY_SIGNED:
        return jsonify({'error': 'Contract has already been fully signed'}), 400
    
    data = request.get_json() or {}
    signature = data.get('signature') or f"signed_{current_user.id}_{datetime.now().timestamp()}"
    
    try:
        now = datetime.now()
        
        if current_user.id == contract.user_id:
            # User signing
            if contract.user_signature:
                return jsonify({'error': 'You have already signed this contract'}), 400
            
            contract.user_signature = signature
            contract.user_signed_at = now
            
            # Update status
            if contract.photographer_signature:
                contract.status = Contract.STATUS_FULLY_SIGNED
                create_contract_notification(contract, 'fully_signed')
            else:
                contract.status = Contract.STATUS_USER_SIGNED
                create_contract_notification(contract, 'signed')
                
        else:
            # Photographer signing
            if contract.photographer_signature:
                return jsonify({'error': 'You have already signed this contract'}), 400
            
            contract.photographer_signature = signature
            contract.photographer_signed_at = now
            
            # Update status
            if contract.user_signature:
                contract.status = Contract.STATUS_FULLY_SIGNED
                create_contract_notification(contract, 'fully_signed')
            else:
                contract.status = Contract.STATUS_PHOTOGRAPHER_SIGNED
                create_contract_notification(contract, 'signed')
        
        db.session.commit()
        
        return jsonify({
            'message': 'Contract signed successfully',
            'contract': {
                'id': contract.id,
                'status': contract.status,
                'user_signed_at': contract.user_signed_at.isoformat() if contract.user_signed_at else None,
                'photographer_signed_at': contract.photographer_signed_at.isoformat() if contract.photographer_signed_at else None
            }
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to sign contract: {str(e)}'}), 500

@contract_bp.route('/<int:contract_id>/cancel', methods=['POST'])
@login_required
def cancel_contract(contract_id):
    """取消合同"""
    contract = Contract.query.get_or_404(contract_id)
    
    # Check authorization
    if current_user.id not in [contract.user_id, contract.photographer_id]:
        return jsonify({'error': 'Not authorized'}), 403
    
    # Check if already cancelled or fully signed
    if contract.status == Contract.STATUS_CANCELLED:
        return jsonify({'error': 'Contract has already been cancelled'}), 400
    
    data = request.get_json() or {}
    reason = data.get('reason', 'User requested cancellation')
    
    try:
        contract.status = Contract.STATUS_CANCELLED
        
        # Create notification
        other_party_id = (contract.photographer_id 
                         if current_user.id == contract.user_id 
                         else contract.user_id)
        
        canceller_name = (contract.user_name 
                         if current_user.id == contract.user_id 
                         else contract.photographer_name)
        
        notif = Notification(
            user_id=other_party_id,
            notification_type=Notification.TYPE_CONTRACT,
            title='合同已被取消',
            content=f'{canceller_name}已取消合同{contract.contract_number}，原因：{reason}',
            contract_id=contract.id
        )
        db.session.add(notif)
        
        db.session.commit()
        
        return jsonify({
            'message': 'Contract cancelled successfully',
            'contract': {
                'id': contract.id,
                'status': contract.status
            }
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to cancel contract: {str(e)}'}), 500

@contract_bp.route('/me', methods=['GET'])
@login_required
def get_my_contracts():
    """获取我的合同列表"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    
    query = Contract.query.filter(
        (Contract.user_id == current_user.id) | 
        (Contract.photographer_id == current_user.id)
    )
    
    if status:
        query = query.filter_by(status=status)
    
    pagination = query.order_by(Contract.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    contracts = []
    for contract in pagination.items:
        # Determine the other party
        other_party_name = (contract.photographer_name 
                           if contract.user_id == current_user.id 
                           else contract.user_name)
        
        contracts.append({
            'id': contract.id,
            'contract_number': contract.contract_number,
            'other_party': other_party_name,
            'booking_date': contract.booking_date.isoformat() if contract.booking_date else None,
            'total_amount': contract.total_amount,
            'status': contract.status,
            'user_signed': contract.user_signature is not None,
            'photographer_signed': contract.photographer_signature is not None,
            'created_at': contract.created_at.isoformat() if contract.created_at else None
        })
    
    return jsonify({
        'contracts': contracts,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@contract_bp.route('/template', methods=['GET'])
@login_required
def get_contract_template():
    """获取合同模板预览"""
    # Create a sample terms for preview
    sample_terms = {
        "service_description": "摄影约拍服务",
        "sample_dates": "预约日期和时间将根据实际预约填写",
        
        "total_amount": "根据实际预约金额填写",
        "deposit_percentage": "30%",
        "deposit_amount": "总金额的30%",
        "balance_amount": "总金额的70%",
        
        "cancellation_policy": {
            "user_cancel_7d": "提前7天以上取消，全额退还订金",
            "user_cancel_3d": "提前3-7天取消，退还50%订金",
            "user_cancel_less_3d": "提前3天内取消，订金不予退还",
            "photographer_cancel": "摄影师取消，全额退还订金并支付违约金（订金的20%）"
        },
        
        "reshoot_policy": {
            "conditions": "如因摄影师技术问题导致照片质量不达标，可申请免费重拍",
            "time_limit": "收到照片后7天内提出申请"
        },
        
        "copyright": {
            "photographer": "摄影师保留作品著作权",
            "user": "客户拥有个人使用权，可用于个人社交平台展示",
            "commercial": "商业使用需另行授权"
        }
    }
    
    return jsonify({
        'template': sample_terms,
        'description': '这是合同模板预览，实际合同将根据预约信息自动生成'
    }), 200
