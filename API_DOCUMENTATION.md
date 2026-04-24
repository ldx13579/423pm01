# 摄影约拍小程序 API 文档

## 基础信息

- **Base URL**: `http://localhost:5000/api`
- **Content-Type**: `application/json`
- **认证方式**: Session-based (Flask-Login)

---

## 认证模块 (Auth)

### 1. 用户注册

**POST** `/auth/register`

注册新用户，支持普通用户和摄影师两种身份。

**请求体**:
```json
{
  "username": "string",
  "email": "string",
  "password": "string",
  "role": "user" | "photographer"
}
```

**响应 (201)**:
```json
{
  "message": "User registered successfully",
  "user": {
    "id": 1,
    "username": "john_doe",
    "email": "john@example.com",
    "role": "user"
  }
}
```

---

### 2. 用户登录

**POST** `/auth/login`

用户登录，创建会话。

**请求体**:
```json
{
  "username": "string",
  "password": "string"
}
```

**响应 (200)**:
```json
{
  "message": "Login successful",
  "user": {
    "id": 1,
    "username": "john_doe",
    "email": "john@example.com",
    "role": "user"
  }
}
```

---

### 3. 用户登出

**POST** `/auth/logout`

需要登录。

**响应 (200)**:
```json
{
  "message": "Logout successful"
}
```

---

### 4. 获取当前用户信息

**GET** `/auth/me`

需要登录。

**响应 (200)**:

普通用户:
```json
{
  "id": 1,
  "username": "john_doe",
  "email": "john@example.com",
  "role": "user",
  "created_at": "2026-04-24T10:00:00",
  "real_name": "张三",
  "phone": "13800138000",
  "avatar": "url_to_avatar",
  "city": "北京",
  "introduction": "摄影爱好者"
}
```

摄影师:
```json
{
  "id": 2,
  "username": "photographer1",
  "email": "photo@example.com",
  "role": "photographer",
  "created_at": "2026-04-24T10:00:00",
  "real_name": "李四",
  "phone": "13900139000",
  "avatar": "url_to_avatar",
  "city": "上海",
  "introduction": "专业摄影师，擅长人像和风景",
  "portfolio": "[\"url1\", \"url2\"]",
  "price_per_hour": 500.0,
  "price_per_day": 3000.0,
  "styles": "1,2,3",
  "average_rating": 4.8,
  "review_count": 25,
  "is_verified": true
}
```

---

### 5. 更新当前用户信息

**PUT** `/auth/me`

需要登录。

**请求体** (可选字段):
```json
{
  "email": "newemail@example.com",
  "real_name": "新姓名",
  "phone": "13800138001",
  "avatar": "new_avatar_url",
  "city": "杭州",
  "introduction": "新的简介",
  "portfolio": "[\"new_url1\", \"new_url2\"]",
  "price_per_hour": 600.0,
  "price_per_day": 3500.0,
  "styles": "1,3,5"
}
```

**响应 (200)**:
```json
{
  "message": "Profile updated successfully"
}
```

---

## 用户模块 (Users)

### 1. 获取指定用户信息

**GET** `/users/<user_id>`

需要登录。

**响应 (200)**: 同 `/auth/me` 但不包含敏感信息（如邮箱、电话）。

---

### 2. 获取我的预约列表

**GET** `/users/me/bookings`

需要登录。

**查询参数**:
- `page` (可选): 页码，默认 1
- `per_page` (可选): 每页数量，默认 10
- `status` (可选): 筛选状态 (pending, confirmed, cancelled, completed)

**响应 (200)**:
```json
{
  "bookings": [
    {
      "id": 1,
      "user_id": 1,
      "photographer_id": 2,
      "booking_date": "2026-05-01",
      "start_time": "10:00:00",
      "end_time": "14:00:00",
      "status": "confirmed",
      "total_price": 2000.0,
      "notes": "户外人像拍摄",
      "location": "颐和园",
      "created_at": "2026-04-24T10:00:00",
      "photographer": {
        "id": 2,
        "username": "photographer1",
        "real_name": "李四",
        "avatar": "avatar_url",
        "phone": "13900139000"
      },
      "review": {
        "id": 1,
        "rating": 5,
        "comment": "非常专业！",
        "created_at": "2026-05-02T10:00:00"
      }
    }
  ],
  "total": 5,
  "pages": 1,
  "current_page": 1
}
```

---

## 摄影师模块 (Photographers)

### 1. 获取摄影师列表（支持筛选）

**GET** `/photographers/`

**查询参数**:
- `page` (可选): 页码，默认 1
- `per_page` (可选): 每页数量，默认 10
- `city` (可选): 城市筛选
- `style` (可选): 风格ID筛选
- `min_price` (可选): 最低价格（每小时）
- `max_price` (可选): 最高价格（每小时）
- `sort_by` (可选): 排序方式 (rating, price, reviews)

**响应 (200)**:
```json
{
  "photographers": [
    {
      "id": 2,
      "username": "photographer1",
      "real_name": "李四",
      "avatar": "avatar_url",
      "city": "上海",
      "introduction": "专业摄影师",
      "price_per_hour": 500.0,
      "price_per_day": 3000.0,
      "styles": [
        {"id": 1, "name": "人像"},
        {"id": 2, "name": "风景"}
      ],
      "average_rating": 4.8,
      "review_count": 25,
      "is_verified": true
    }
  ],
  "total": 10,
  "pages": 2,
  "current_page": 1
}
```

---

### 2. 获取摄影师详情

**GET** `/photographers/<photographer_id>`

**响应 (200)**:
```json
{
  "id": 2,
  "username": "photographer1",
  "real_name": "李四",
  "avatar": "avatar_url",
  "city": "上海",
  "introduction": "专业摄影师，擅长人像和风景",
  "portfolio": "[\"url1\", \"url2\"]",
  "price_per_hour": 500.0,
  "price_per_day": 3000.0,
  "styles": [
    {"id": 1, "name": "人像"},
    {"id": 2, "name": "风景"}
  ],
  "average_rating": 4.8,
  "review_count": 25,
  "is_verified": true
}
```

---

### 3. 获取摄影师可约档期

**GET** `/photographers/<photographer_id>/availability`

**查询参数**:
- `start_date` (可选): 开始日期 (YYYY-MM-DD)
- `end_date` (可选): 结束日期 (YYYY-MM-DD)

**响应 (200)**:
```json
[
  {
    "date": "2026-05-01",
    "slots": [
      {
        "id": 1,
        "start_time": "09:00:00",
        "end_time": "12:00:00",
        "is_available": true
      },
      {
        "id": 2,
        "start_time": "14:00:00",
        "end_time": "18:00:00",
        "is_available": true
      }
    ]
  },
  {
    "date": "2026-05-02",
    "slots": [
      {
        "id": 3,
        "start_time": "10:00:00",
        "end_time": "16:00:00",
        "is_available": true
      }
    ]
  }
]
```

---

### 4. 摄影师添加可约档期

**POST** `/photographers/me/availability`

需要登录，且身份为摄影师。

**请求体**:
```json
{
  "date": "2026-05-01",
  "start_time": "09:00",
  "end_time": "12:00",
  "is_available": true
}
```

**响应 (201)**:
```json
{
  "message": "Availability added successfully",
  "availability": {
    "id": 1,
    "date": "2026-05-01",
    "start_time": "09:00:00",
    "end_time": "12:00:00",
    "is_available": true
  }
}
```

---

### 5. 摄影师更新档期

**PUT** `/photographers/me/availability/<availability_id>`

需要登录，且身份为摄影师。

**请求体** (可选字段):
```json
{
  "date": "2026-05-02",
  "start_time": "10:00",
  "end_time": "13:00",
  "is_available": false
}
```

**响应 (200)**:
```json
{
  "message": "Availability updated successfully",
  "availability": {
    "id": 1,
    "date": "2026-05-02",
    "start_time": "10:00:00",
    "end_time": "13:00:00",
    "is_available": false
  }
}
```

---

### 6. 摄影师删除档期

**DELETE** `/photographers/me/availability/<availability_id>`

需要登录，且身份为摄影师。

**响应 (200)**:
```json
{
  "message": "Availability deleted successfully"
}
```

---

### 7. 获取所有摄影风格

**GET** `/photographers/styles`

**响应 (200)**:
```json
[
  {
    "id": 1,
    "name": "人像",
    "description": "专注于人物肖像拍摄",
    "icon": "portrait"
  },
  {
    "id": 2,
    "name": "风景",
    "description": "自然风景和城市景观",
    "icon": "landscape"
  }
]
```

---

### 8. 获取所有城市

**GET** `/photographers/cities`

**响应 (200)**:
```json
[
  {
    "id": 1,
    "name": "北京",
    "province": "北京市"
  },
  {
    "id": 2,
    "name": "上海",
    "province": "上海市"
  }
]
```

---

## 预约模块 (Bookings)

### 1. 创建预约

**POST** `/bookings/`

需要登录，且身份为普通用户。

**请求体**:
```json
{
  "photographer_id": 2,
  "booking_date": "2026-05-01",
  "start_time": "10:00",
  "end_time": "14:00",
  "notes": "户外人像拍摄，需要准备道具",
  "location": "颐和园"
}
```

**响应 (201)**:
```json
{
  "message": "Booking created successfully",
  "booking": {
    "id": 1,
    "photographer_id": 2,
    "booking_date": "2026-05-01",
    "start_time": "10:00:00",
    "end_time": "14:00:00",
    "status": "pending",
    "total_price": 2000.0,
    "notes": "户外人像拍摄，需要准备道具",
    "location": "颐和园",
    "created_at": "2026-04-24T10:00:00"
  }
}
```

---

### 2. 获取预约详情

**GET** `/bookings/<booking_id>`

需要登录，且必须是预约相关方。

**响应 (200)**:
```json
{
  "id": 1,
  "user_id": 1,
  "photographer_id": 2,
  "availability_id": 1,
  "booking_date": "2026-05-01",
  "start_time": "10:00:00",
  "end_time": "14:00:00",
  "status": "confirmed",
  "total_price": 2000.0,
  "notes": "户外人像拍摄",
  "location": "颐和园",
  "created_at": "2026-04-24T10:00:00",
  "updated_at": "2026-04-24T11:00:00",
  "client": {
    "id": 1,
    "username": "john_doe",
    "real_name": "张三",
    "avatar": "avatar_url",
    "phone": "13800138000"
  },
  "photographer": {
    "id": 2,
    "username": "photographer1",
    "real_name": "李四",
    "avatar": "avatar_url",
    "phone": "13900139000"
  },
  "review": {
    "id": 1,
    "rating": 5,
    "comment": "非常专业！",
    "created_at": "2026-05-02T10:00:00"
  }
}
```

---

### 3. 摄影师确认预约

**POST** `/bookings/<booking_id>/confirm`

需要登录，且身份为摄影师，且是预约中的摄影师。

**响应 (200)**:
```json
{
  "message": "Booking confirmed successfully",
  "booking": {
    "id": 1,
    "status": "confirmed",
    "updated_at": "2026-04-24T11:00:00"
  }
}
```

---

### 4. 取消预约

**POST** `/bookings/<booking_id>/cancel`

需要登录，且必须是预约相关方。

**响应 (200)**:
```json
{
  "message": "Booking cancelled successfully",
  "booking": {
    "id": 1,
    "status": "cancelled",
    "updated_at": "2026-04-24T11:00:00"
  }
}
```

---

### 5. 完成预约

**POST** `/bookings/<booking_id>/complete`

需要登录，且必须是预约相关方。

**响应 (200)**:
```json
{
  "message": "Booking completed successfully",
  "booking": {
    "id": 1,
    "status": "completed",
    "updated_at": "2026-05-02T10:00:00"
  }
}
```

---

## 评价模块 (Reviews)

### 1. 创建评价

**POST** `/reviews/`

需要登录。只能对已完成的预约进行评价。

**请求体**:
```json
{
  "booking_id": 1,
  "rating": 5,
  "comment": "非常专业的摄影师，拍摄效果很棒！",
  "is_public": true
}
```

**响应 (201)**:
```json
{
  "message": "Review created successfully",
  "review": {
    "id": 1,
    "booking_id": 1,
    "reviewer_id": 1,
    "reviewee_id": 2,
    "rating": 5,
    "comment": "非常专业的摄影师，拍摄效果很棒！",
    "is_public": true,
    "created_at": "2026-05-02T10:00:00"
  }
}
```

---

### 2. 获取评价详情

**GET** `/reviews/<review_id>`

需要登录。私密评价只有相关方可见。

**响应 (200)**:
```json
{
  "id": 1,
  "booking_id": 1,
  "reviewer_id": 1,
  "reviewee_id": 2,
  "rating": 5,
  "comment": "非常专业的摄影师，拍摄效果很棒！",
  "is_public": true,
  "created_at": "2026-05-02T10:00:00",
  "reviewer": {
    "id": 1,
    "username": "john_doe",
    "real_name": "张三",
    "avatar": "avatar_url"
  }
}
```

---

### 3. 获取摄影师的公开评价

**GET** `/reviews/photographer/<photographer_id>`

**查询参数**:
- `page` (可选): 页码，默认 1
- `per_page` (可选): 每页数量，默认 10

**响应 (200)**:
```json
{
  "reviews": [
    {
      "id": 1,
      "booking_id": 1,
      "reviewer_id": 1,
      "rating": 5,
      "comment": "非常专业！",
      "created_at": "2026-05-02T10:00:00",
      "reviewer": {
        "id": 1,
        "username": "john_doe",
        "real_name": "张三",
        "avatar": "avatar_url"
      }
    }
  ],
  "total": 25,
  "pages": 3,
  "current_page": 1
}
```

---

### 4. 获取我收到的评价

**GET** `/reviews/me/received`

需要登录。

**查询参数**:
- `page` (可选): 页码，默认 1
- `per_page` (可选): 每页数量，默认 10

**响应 (200)**: 同获取摄影师评价。

---

### 5. 获取我写出的评价

**GET** `/reviews/me/written`

需要登录。

**查询参数**:
- `page` (可选): 页码，默认 1
- `per_page` (可选): 每页数量，默认 10

**响应 (200)**: 同获取摄影师评价。

---

### 6. 更新评价

**PUT** `/reviews/<review_id>`

需要登录，且只能更新自己写的评价。

**请求体** (可选字段):
```json
{
  "rating": 4,
  "comment": "更新后的评价内容",
  "is_public": false
}
```

**响应 (200)**:
```json
{
  "message": "Review updated successfully",
  "review": {
    "id": 1,
    "rating": 4,
    "comment": "更新后的评价内容",
    "is_public": false,
    "updated_at": "2026-05-03T10:00:00"
  }
}
```

---

## 预约状态说明

| 状态 | 值 | 说明 |
|------|-----|------|
| 待确认 | `pending` | 用户已提交预约，等待摄影师确认 |
| 已确认 | `confirmed` | 摄影师已确认，档期已锁定 |
| 已取消 | `cancelled` | 预约已被取消 |
| 已完成 | `completed` | 约拍已完成，可以评价 |

---

## 默认摄影风格

1. 人像 - 专注于人物肖像拍摄
2. 风景 - 自然风景和城市景观
3. 婚礼 - 婚礼活动拍摄
4. 商业 - 商业产品和服务拍摄
5. 街拍 - 街头纪实摄影
6. 美食 - 美食和餐厅拍摄
7. 时尚 - 时尚和服装拍摄
8. 活动 - 各类活动拍摄

---

## 默认城市列表

北京、上海、广州、深圳、杭州、成都、武汉、南京、西安、重庆

---

## 价格计算规则

1. **小时制**: 预订时长 < 8小时，按每小时价格计算（向上取整）
2. **全天制**: 预订时长 >= 8小时，且设置了每日价格，按每日价格计算（向上取整天数）
3. 价格计算示例:
   - 4小时，每小时500元: 4 × 500 = 2000元
   - 9小时，每日3000元: 2 × 3000 = 6000元（按2天计算）
