from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime, timedelta
from collections import defaultdict, Counter
import math
from app import db
from models import User, PhotographerProfile, Style, City, BrowseHistory, UserPreference, Review, Booking

recommendation_bp = Blueprint('recommendation', __name__)

def get_user_preferences(user_id):
    """获取用户偏好"""
    pref = UserPreference.query.filter_by(user_id=user_id).first()
    return pref

def get_user_browse_history(user_id, days=30):
    """获取用户浏览历史"""
    cutoff_date = datetime.now() - timedelta(days=days)
    history = BrowseHistory.query.filter(
        BrowseHistory.user_id == user_id,
        BrowseHistory.created_at >= cutoff_date
    ).all()
    return history

def analyze_user_preferences(user_id):
    """分析用户偏好"""
    pref = get_user_preferences(user_id)
    history = get_user_browse_history(user_id, days=60)
    
    if not history:
        return {
            'preferred_cities': [],
            'preferred_styles': [],
            'budget_range': None,
            'weights': {
                'city': 1.0,
                'style': 1.5,
                'price': 1.0,
                'rating': 0.8
            }
        }
    
    # Analyze cities
    cities = [h.city for h in history if h.city]
    city_counts = Counter(cities)
    preferred_cities = [city for city, count in city_counts.most_common(5)]
    
    # Analyze styles
    styles = []
    for h in history:
        if h.style_ids:
            for sid in h.style_ids.split(','):
                if sid.strip():
                    styles.append(sid.strip())
    
    style_counts = Counter(styles)
    preferred_styles = [int(sid) for sid, count in style_counts.most_common(5)]
    
    # Get weights from preference or defaults
    weights = {
        'city': pref.city_weight if pref else 1.0,
        'style': pref.style_weight if pref else 1.5,
        'price': pref.price_weight if pref else 1.0,
        'rating': pref.rating_weight if pref else 0.8
    }
    
    # Get budget range if available
    budget_range = None
    if pref:
        if pref.min_budget or pref.max_budget:
            budget_range = {
                'min': pref.min_budget,
                'max': pref.max_budget
            }
    
    return {
        'preferred_cities': preferred_cities,
        'preferred_styles': preferred_styles,
        'budget_range': budget_range,
        'weights': weights,
        'total_views': len(history),
        'total_likes': sum(1 for h in history if h.liked)
    }

def calculate_similarity_score(photographer, user_prefs, user_profile=None):
    """计算摄影师与用户偏好的相似度分数"""
    score = 0.0
    breakdown = {}
    
    # Get photographer profile
    photog_profile = photographer.photographer_profile
    if not photog_profile:
        return 0.0, {}
    
    # 1. City match (高权重)
    city_score = 0.0
    if user_profile and user_profile.city:
        if photog_profile.city == user_profile.city:
            city_score = 1.0
            breakdown['city'] = {'score': city_score, 'reason': '同城摄影师'}
        elif user_prefs['preferred_cities'] and photog_profile.city in user_prefs['preferred_cities']:
            city_score = 0.8
            breakdown['city'] = {'score': city_score, 'reason': '偏好城市'}
        else:
            city_score = 0.2
            breakdown['city'] = {'score': city_score, 'reason': '非偏好城市'}
    elif user_prefs['preferred_cities']:
        if photog_profile.city in user_prefs['preferred_cities']:
            city_score = 1.0
            breakdown['city'] = {'score': city_score, 'reason': '偏好城市'}
        else:
            city_score = 0.3
            breakdown['city'] = {'score': city_score, 'reason': '非偏好城市'}
    else:
        city_score = 0.5
        breakdown['city'] = {'score': city_score, 'reason': '无城市偏好'}
    
    score += city_score * user_prefs['weights']['city']
    
    # 2. Style match (最高权重)
    style_score = 0.0
    if photog_profile.styles and user_prefs['preferred_styles']:
        photog_styles = set()
        for sid in photog_profile.styles.split(','):
            if sid.strip():
                try:
                    photog_styles.add(int(sid.strip()))
                except:
                    pass
        
        user_styles = set(user_prefs['preferred_styles'])
        common_styles = photog_styles & user_styles
        
        if common_styles:
            # More matches = higher score
            match_ratio = len(common_styles) / max(len(user_styles), 1)
            style_score = 0.5 + (match_ratio * 0.5)
            breakdown['style'] = {'score': style_score, 'reason': f'匹配 {len(common_styles)} 种风格'}
        else:
            style_score = 0.2
            breakdown['style'] = {'score': style_score, 'reason': '风格不匹配'}
    elif photog_profile.styles:
        style_score = 0.5
        breakdown['style'] = {'score': style_score, 'reason': '无风格偏好'}
    else:
        style_score = 0.3
        breakdown['style'] = {'score': style_score, 'reason': '摄影师无风格设置'}
    
    score += style_score * user_prefs['weights']['style']
    
    # 3. Rating/Quality score
    rating_score = 0.0
    if photog_profile.average_rating:
        # Normalize 0-5 to 0-1
        rating_score = photog_profile.average_rating / 5.0
        breakdown['rating'] = {'score': rating_score, 'reason': f'评分 {photog_profile.average_rating}/5.0'}
    elif photog_profile.review_count > 0:
        rating_score = 0.5
        breakdown['rating'] = {'score': rating_score, 'reason': '有评价但无评分'}
    else:
        rating_score = 0.4
        breakdown['rating'] = {'score': rating_score, 'reason': '暂无评价'}
    
    score += rating_score * user_prefs['weights']['rating']
    
    # 4. Price match
    price_score = 0.0
    budget_range = user_prefs['budget_range']
    
    if budget_range and photog_profile.price_per_hour:
        price = photog_profile.price_per_hour
        min_budget = budget_range.get('min') or 0
        max_budget = budget_range.get('max')
        
        if max_budget:
            if min_budget <= price <= max_budget:
                price_score = 1.0
                breakdown['price'] = {'score': price_score, 'reason': '价格在预算范围内'}
            elif price < min_budget:
                price_score = 0.8
                breakdown['price'] = {'score': price_score, 'reason': '价格低于预算'}
            else:
                # Exponential decay for prices over budget
                over_ratio = (price - max_budget) / max_budget
                price_score = max(0.1, 0.6 * math.exp(-over_ratio))
                breakdown['price'] = {'score': round(price_score, 3), 'reason': '价格超出预算'}
        else:
            # Only min budget specified
            if price >= min_budget:
                price_score = 0.9
                breakdown['price'] = {'score': price_score, 'reason': '价格符合最低预算'}
            else:
                price_score = 0.7
                breakdown['price'] = {'score': price_score, 'reason': '价格低于预期'}
    else:
        # No budget preference
        if photog_profile.price_per_hour:
            price_score = 0.6
            breakdown['price'] = {'score': price_score, 'reason': '无预算偏好'}
        else:
            price_score = 0.4
            breakdown['price'] = {'score': price_score, 'reason': '摄影师未设置价格'}
    
    score += price_score * user_prefs['weights']['price']
    
    # 5. Bonus for verified photographers
    if photog_profile.is_verified:
        bonus = 0.3
        score += bonus
        breakdown['verified_bonus'] = {'score': bonus, 'reason': '认证摄影师'}
    
    # 6. Bonus for review count (social proof)
    if photog_profile.review_count >= 10:
        review_bonus = min(0.3, photog_profile.review_count * 0.01)
        score += review_bonus
        breakdown['review_count_bonus'] = {'score': round(review_bonus, 3), 'reason': f'{photog_profile.review_count} 条评价'}
    
    # Normalize final score to 0-10
    max_possible = (
        user_prefs['weights']['city'] +
        user_prefs['weights']['style'] +
        user_prefs['weights']['rating'] +
        user_prefs['weights']['price'] +
        0.6  # Max bonuses
    )
    
    normalized_score = round(min(10.0, (score / max_possible) * 10), 2)
    
    return normalized_score, breakdown

def get_collaborative_recommendations(user_id, limit=10):
    """基于协同过滤的推荐（简单实现）"""
    # Find users with similar browsing patterns
    user_history = get_user_browse_history(user_id, days=60)
    if not user_history:
        return []
    
    user_photographers = set(h.photographer_id for h in user_history)
    
    # Find other users who viewed the same photographers
    similar_users = set()
    for pid in user_photographers:
        other_histories = BrowseHistory.query.filter(
            BrowseHistory.photographer_id == pid,
            BrowseHistory.user_id != user_id
        ).limit(50).all()
        
        for h in other_histories:
            similar_users.add(h.user_id)
    
    # Find photographers that similar users liked but current user hasn't seen
    recommended = defaultdict(float)
    
    for sim_user_id in similar_users:
        sim_history = BrowseHistory.query.filter(
            BrowseHistory.user_id == sim_user_id,
            BrowseHistory.created_at >= datetime.now() - timedelta(days=60)
        ).all()
        
        for h in sim_history:
            if h.photographer_id not in user_photographers:
                # Higher score for liked items
                weight = 2.0 if h.liked else 1.0
                recommended[h.photographer_id] += weight
    
    # Sort by score and return top N
    sorted_recommendations = sorted(recommended.items(), key=lambda x: x[1], reverse=True)
    return [pid for pid, score in sorted_recommendations[:limit]]

@recommendation_bp.route('/photographers', methods=['GET'])
@login_required
def get_recommended_photographers():
    """获取推荐摄影师列表"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    city = request.args.get('city')
    include_breakdown = request.args.get('breakdown', 'false').lower() == 'true'
    
    # Get user profile
    user_profile = current_user.user_profile if current_user.role == 'user' else None
    
    # Analyze user preferences
    user_prefs = analyze_user_preferences(current_user.id)
    
    # Get collaborative recommendations
    collaborative_pids = get_collaborative_recommendations(current_user.id, limit=20)
    
    # Get base query
    query = PhotographerProfile.query
    
    # Apply city filter if specified
    if city:
        query = query.filter_by(city=city)
    elif user_profile and user_profile.city:
        # Default to user's city if available
        query = query.filter_by(city=user_profile.city)
    
    # Get all potential photographers
    photographers = query.all()
    
    # Calculate scores
    scored_photographers = []
    for photog_profile in photographers:
        user = photog_profile.user
        if not user:
            continue
        
        score, breakdown = calculate_similarity_score(user, user_prefs, user_profile)
        
        # Boost score for collaborative recommendations
        collaborative_boost = 0.0
        if user.id in collaborative_pids:
            collaborative_boost = 1.5
            score += collaborative_boost
        
        scored_photographers.append({
            'photographer': user,
            'profile': photog_profile,
            'score': score,
            'breakdown': breakdown,
            'collaborative_boost': collaborative_boost
        })
    
    # Sort by score descending
    scored_photographers.sort(key=lambda x: x['score'], reverse=True)
    
    # Pagination
    total = len(scored_photographers)
    start_idx = (page - 1) * per_page
    end_idx = start_idx + per_page
    paginated = scored_photographers[start_idx:end_idx]
    
    # Format results
    results = []
    for item in paginated:
        user = item['photographer']
        profile = item['profile']
        
        # Parse styles
        styles_list = []
        if profile.styles:
            for sid in profile.styles.split(','):
                if sid.strip():
                    style = Style.query.get(int(sid.strip()))
                    if style:
                        styles_list.append({'id': style.id, 'name': style.name})
        
        result = {
            'id': user.id,
            'username': user.username,
            'real_name': profile.real_name,
            'avatar': profile.avatar,
            'city': profile.city,
            'introduction': profile.introduction,
            'price_per_hour': profile.price_per_hour,
            'price_per_day': profile.price_per_day,
            'styles': styles_list,
            'average_rating': profile.average_rating,
            'review_count': profile.review_count,
            'is_verified': profile.is_verified,
            'recommendation_score': item['score']
        }
        
        if include_breakdown:
            result['recommendation_breakdown'] = item['breakdown']
            if item['collaborative_boost'] > 0:
                result['collaborative_recommendation'] = True
        
        results.append(result)
    
    return jsonify({
        'photographers': results,
        'total': total,
        'pages': (total + per_page - 1) // per_page,
        'current_page': page,
        'user_preferences': {
            'preferred_cities': user_prefs['preferred_cities'],
            'preferred_styles': user_prefs['preferred_styles'],
            'budget_range': user_prefs['budget_range'],
            'total_views': user_prefs['total_views'],
            'total_likes': user_prefs['total_likes']
        }
    }), 200

@recommendation_bp.route('/preferences', methods=['GET'])
@login_required
def get_my_preferences():
    """获取我的偏好分析"""
    user_prefs = analyze_user_preferences(current_user.id)
    
    # Get explicit preferences from database
    explicit_pref = get_user_preferences(current_user.id)
    
    return jsonify({
        'analyzed_preferences': user_prefs,
        'explicit_preferences': {
            'preferred_cities': explicit_pref.preferred_cities.split(',') if explicit_pref and explicit_pref.preferred_cities else [],
            'preferred_styles': explicit_pref.preferred_styles.split(',') if explicit_pref and explicit_pref.preferred_styles else [],
            'min_budget': explicit_pref.min_budget if explicit_pref else None,
            'max_budget': explicit_pref.max_budget if explicit_pref else None,
            'weights': {
                'city': explicit_pref.city_weight if explicit_pref else 1.0,
                'style': explicit_pref.style_weight if explicit_pref else 1.5,
                'price': explicit_pref.price_weight if explicit_pref else 1.0,
                'rating': explicit_pref.rating_weight if explicit_pref else 0.8
            }
        } if explicit_pref else None
    }), 200

@recommendation_bp.route('/preferences', methods=['PUT'])
@login_required
def update_preferences():
    """更新显式偏好设置"""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    pref = UserPreference.query.filter_by(user_id=current_user.id).first()
    if not pref:
        pref = UserPreference(user_id=current_user.id)
        db.session.add(pref)
    
    try:
        # Update preferences
        if 'preferred_cities' in data:
            cities = data['preferred_cities']
            if isinstance(cities, list):
                pref.preferred_cities = ','.join(cities)
        
        if 'preferred_styles' in data:
            styles = data['preferred_styles']
            if isinstance(styles, list):
                pref.preferred_styles = ','.join(str(s) for s in styles)
        
        if 'min_budget' in data:
            pref.min_budget = data['min_budget']
        
        if 'max_budget' in data:
            pref.max_budget = data['max_budget']
        
        # Update weights
        if 'weights' in data:
            weights = data['weights']
            if 'city' in weights:
                pref.city_weight = weights['city']
            if 'style' in weights:
                pref.style_weight = weights['style']
            if 'price' in weights:
                pref.price_weight = weights['price']
            if 'rating' in weights:
                pref.rating_weight = weights['rating']
        
        db.session.commit()
        
        return jsonify({
            'message': 'Preferences updated successfully'
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to update preferences: {str(e)}'}), 500

@recommendation_bp.route('/trending', methods=['GET'])
def get_trending_photographers():
    """获取热门摄影师（无需登录）"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    city = request.args.get('city')
    
    query = PhotographerProfile.query
    
    if city:
        query = query.filter_by(city=city)
    
    # Sort by combination of rating, review count, and recency
    # Simple trending score: rating * log(review_count + 1)
    from sqlalchemy import func
    
    pagination = query.order_by(
        PhotographerProfile.average_rating.desc(),
        PhotographerProfile.review_count.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)
    
    results = []
    for profile in pagination.items:
        user = profile.user
        if not user:
            continue
        
        # Parse styles
        styles_list = []
        if profile.styles:
            for sid in profile.styles.split(','):
                if sid.strip():
                    style = Style.query.get(int(sid.strip()))
                    if style:
                        styles_list.append({'id': style.id, 'name': style.name})
        
        results.append({
            'id': user.id,
            'username': user.username,
            'real_name': profile.real_name,
            'avatar': profile.avatar,
            'city': profile.city,
            'introduction': profile.introduction,
            'price_per_hour': profile.price_per_hour,
            'styles': styles_list,
            'average_rating': profile.average_rating,
            'review_count': profile.review_count,
            'is_verified': profile.is_verified
        })
    
    return jsonify({
        'photographers': results,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@recommendation_bp.route('/for-you', methods=['GET'])
@login_required
def get_for_you_recommendations():
    """
    智能推荐：为你推荐
    
    这个接口会根据用户情况选择最佳推荐策略：
    1. 如果用户有足够的浏览历史：使用个性化推荐
    2. 如果用户有偏好设置：使用偏好推荐
    3. 否则：使用热门/同城/认证摄影师推荐
    """
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    city = request.args.get('city')
    include_breakdown = request.args.get('breakdown', 'false').lower() == 'true'
    
    # 获取用户信息
    user_profile = current_user.user_profile if current_user.role == 'user' else None
    
    # 分析用户偏好
    user_prefs = analyze_user_preferences(current_user.id)
    
    # 检查是否有足够的浏览历史
    has_enough_history = user_prefs.get('total_views', 0) >= 3
    has_preferences = len(user_prefs.get('preferred_styles', [])) > 0 or len(user_prefs.get('preferred_cities', [])) > 0
    
    # 决定推荐策略
    strategy = 'default'
    if has_enough_history or has_preferences:
        strategy = 'personalized'
    
    # 基础查询
    query = PhotographerProfile.query
    
    # 应用城市筛选
    if city:
        query = query.filter_by(city=city)
    elif user_profile and user_profile.city:
        query = query.filter_by(city=user_profile.city)
    
    if strategy == 'personalized':
        # 使用个性化推荐
        collaborative_pids = get_collaborative_recommendations(current_user.id, limit=20)
        photographers = query.all()
        
        scored_photographers = []
        for photog_profile in photographers:
            user = photog_profile.user
            if not user:
                continue
            
            score, breakdown = calculate_similarity_score(user, user_prefs, user_profile)
            
            # 协同过滤加分
            collaborative_boost = 0.0
            if user.id in collaborative_pids:
                collaborative_boost = 1.5
                score += collaborative_boost
            
            scored_photographers.append({
                'photographer': user,
                'profile': photog_profile,
                'score': score,
                'breakdown': breakdown,
                'collaborative_boost': collaborative_boost
            })
        
        # 按分数排序
        scored_photographers.sort(key=lambda x: x['score'], reverse=True)
        
        # 分页
        total = len(scored_photographers)
        start_idx = (page - 1) * per_page
        end_idx = start_idx + per_page
        paginated = scored_photographers[start_idx:end_idx]
        
        # 格式化结果
        results = []
        for item in paginated:
            result = _format_photographer_result(
                item['photographer'], 
                item['profile'], 
                include_breakdown,
                item['breakdown'],
                item['score'],
                item['collaborative_boost']
            )
            results.append(result)
        
        return jsonify({
            'photographers': results,
            'total': total,
            'pages': (total + per_page - 1) // per_page,
            'current_page': page,
            'strategy': strategy,
            'user_preferences': {
                'preferred_cities': user_prefs['preferred_cities'],
                'preferred_styles': user_prefs['preferred_styles'],
                'total_views': user_prefs['total_views'],
                'total_likes': user_prefs['total_likes']
            }
        }), 200
    
    else:
        # 默认推荐策略：认证摄影师 + 高评分 + 多评价
        # 排序：认证优先 > 评分高 > 评价多
        
        # 先获取认证摄影师
        from sqlalchemy import case
        
        # 按权重排序
        # 认证摄影师权重最高，然后是评分，然后是评价数量
        pagination = query.order_by(
            PhotographerProfile.is_verified.desc(),
            PhotographerProfile.average_rating.desc().nullslast(),
            PhotographerProfile.review_count.desc()
        ).paginate(page=page, per_page=per_page, error_out=False)
        
        results = []
        for profile in pagination.items:
            user = profile.user
            if not user:
                continue
            
            # 计算默认分数
            base_score = 5.0  # 基础分
            if profile.is_verified:
                base_score += 2.0  # 认证加分
            if profile.average_rating:
                base_score += (profile.average_rating - 3.0) * 0.5  # 评分加分（3分以上加分）
            if profile.review_count > 0:
                base_score += min(1.0, profile.review_count * 0.05)  # 评价数量加分
            
            breakdown = {
                'default_strategy': {'score': base_score, 'reason': '默认推荐策略'}
            }
            if profile.is_verified:
                breakdown['verified'] = {'score': 2.0, 'reason': '认证摄影师'}
            
            result = _format_photographer_result(
                user, 
                profile, 
                include_breakdown,
                breakdown,
                round(base_score, 2),
                0.0
            )
            results.append(result)
        
        return jsonify({
            'photographers': results,
            'total': pagination.total,
            'pages': pagination.pages,
            'current_page': page,
            'strategy': 'default',
            'note': 'Showing recommended photographers based on popularity. Browse more photographers to get personalized recommendations.',
            'tip': 'You can set your preferences at PUT /api/recommendation/preferences'
        }), 200

def _format_photographer_result(user, profile, include_breakdown, breakdown, score, collaborative_boost):
    """格式化摄影师结果"""
    styles_list = []
    if profile.styles:
        for sid in profile.styles.split(','):
            if sid.strip():
                style = Style.query.get(int(sid.strip()))
                if style:
                    styles_list.append({'id': style.id, 'name': style.name})
    
    result = {
        'id': user.id,
        'username': user.username,
        'real_name': profile.real_name,
        'avatar': profile.avatar,
        'city': profile.city,
        'introduction': profile.introduction,
        'price_per_hour': profile.price_per_hour,
        'price_per_day': profile.price_per_day,
        'styles': styles_list,
        'average_rating': profile.average_rating,
        'review_count': profile.review_count,
        'is_verified': profile.is_verified,
        'recommendation_score': score
    }
    
    if include_breakdown:
        result['recommendation_breakdown'] = breakdown
        if collaborative_boost > 0:
            result['collaborative_recommendation'] = True
    
    return result

@recommendation_bp.route('/browse', methods=['POST'])
@login_required
def record_browse_history():
    """
    记录用户对摄影师的浏览
    
    调用此接口会更新用户的浏览历史，用于个性化推荐。
    当用户查看摄影师详情时应该调用此接口。
    """
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    photographer_id = data.get('photographer_id')
    if not photographer_id:
        return jsonify({'error': 'photographer_id is required'}), 400
    
    # 验证摄影师存在
    photog_profile = PhotographerProfile.query.filter_by(user_id=photographer_id).first()
    if not photog_profile:
        return jsonify({'error': 'Photographer not found'}), 404
    
    try:
        # 记录浏览历史
        from models import BrowseHistory
        
        history = BrowseHistory(
            user_id=current_user.id,
            photographer_id=photographer_id,
            view_type=data.get('view_type', 'profile'),
            view_duration=data.get('view_duration'),
            city=data.get('city') or photog_profile.city,
            style_ids=data.get('style_ids') or photog_profile.styles,
            keywords=data.get('keywords'),
            liked=data.get('liked', False)
        )
        db.session.add(history)
        db.session.commit()
        
        # 返回更新后的偏好分析
        user_prefs = analyze_user_preferences(current_user.id)
        
        return jsonify({
            'message': 'Browse history recorded',
            'history_id': history.id,
            'updated_preferences': {
                'preferred_cities': user_prefs['preferred_cities'],
                'preferred_styles': user_prefs['preferred_styles'],
                'total_views': user_prefs['total_views'],
                'total_likes': user_prefs['total_likes']
            }
        }), 201
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to record browse history: {str(e)}'}), 500

@recommendation_bp.route('/browse-history', methods=['GET'])
@login_required
def get_my_browse_history():
    """获取用户的浏览历史"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    days = request.args.get('days', 30, type=int)
    
    cutoff_date = datetime.now() - timedelta(days=days)
    
    from models import BrowseHistory
    
    pagination = BrowseHistory.query.filter(
        BrowseHistory.user_id == current_user.id,
        BrowseHistory.created_at >= cutoff_date
    ).order_by(
        BrowseHistory.created_at.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)
    
    history_list = []
    for h in pagination.items:
        # 获取摄影师信息
        photog_profile = PhotographerProfile.query.filter_by(user_id=h.photographer_id).first()
        
        history_list.append({
            'id': h.id,
            'photographer_id': h.photographer_id,
            'photographer_name': photog_profile.real_name if photog_profile else None,
            'photographer_avatar': photog_profile.avatar if photog_profile else None,
            'view_type': h.view_type,
            'view_duration': h.view_duration,
            'city': h.city,
            'liked': h.liked,
            'created_at': h.created_at.isoformat()
        })
    
    # 计算偏好摘要
    user_prefs = analyze_user_preferences(current_user.id)
    
    return jsonify({
        'history': history_list,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page,
        'preferences_summary': {
            'preferred_cities': user_prefs['preferred_cities'],
            'preferred_styles': user_prefs['preferred_styles'],
            'total_views': user_prefs['total_views'],
            'total_likes': user_prefs['total_likes']
        }
    }), 200

@recommendation_bp.route('/debug/recommendation', methods=['GET'])
@login_required
def debug_recommendation():
    """
    调试接口：查看推荐逻辑详情
    
    仅供开发调试使用，返回推荐系统的详细分析。
    """
    # 获取用户信息
    user_profile = current_user.user_profile if current_user.role == 'user' else None
    
    # 分析用户偏好
    user_prefs = analyze_user_preferences(current_user.id)
    
    # 获取浏览历史
    history = get_user_browse_history(current_user.id, days=60)
    
    # 获取协同过滤推荐
    collaborative_pids = get_collaborative_recommendations(current_user.id, limit=20)
    
    # 计算前5名摄影师的详细分数
    query = PhotographerProfile.query
    
    # 默认按用户城市筛选
    if user_profile and user_profile.city:
        query = query.filter_by(city=user_profile.city)
    
    photographers = query.limit(10).all()
    
    debug_scores = []
    for photog_profile in photographers:
        user = photog_profile.user
        if not user:
            continue
        
        score, breakdown = calculate_similarity_score(user, user_prefs, user_profile)
        
        is_collaborative = user.id in collaborative_pids
        if is_collaborative:
            score += 1.5
        
        debug_scores.append({
            'photographer_id': user.id,
            'photographer_name': photog_profile.real_name,
            'city': photog_profile.city,
            'styles': photog_profile.styles,
            'price_per_hour': photog_profile.price_per_hour,
            'average_rating': photog_profile.average_rating,
            'is_verified': photog_profile.is_verified,
            'final_score': round(score, 2),
            'score_breakdown': breakdown,
            'collaborative_recommendation': is_collaborative
        })
    
    # 按分数排序
    debug_scores.sort(key=lambda x: x['final_score'], reverse=True)
    
    return jsonify({
        'debug_info': {
            'user_id': current_user.id,
            'user_role': current_user.role,
            'user_city': user_profile.city if user_profile else None,
        },
        'analyzed_preferences': user_prefs,
        'browse_history_stats': {
            'total_history': len(history),
            'days_analyzed': 60,
            'cities_visited': list(set(h.city for h in history if h.city)),
            'styles_viewed': list(set(s.strip() for h in history if h.style_ids for s in h.style_ids.split(',')))
        },
        'collaborative_recommendations': collaborative_pids,
        'sample_scores': debug_scores[:10],
        'recommendation_api': {
            'personalized': 'GET /api/recommendation/for-you',
            'preferences': 'GET /api/recommendation/preferences',
            'trending': 'GET /api/recommendation/trending',
            'record_browse': 'POST /api/recommendation/browse'
        }
    }), 200
