# XXXX公司年会签到系统 - 功能与跳转逻辑梳理

## 一、签到页功能概览

### 1. **页面结构** (`checkin.html`)
```
┌─────────────────────────────────┐
│  Logo区域（AI芯片动画）          │
│  标题："XXXX公司"                 │
├─────────────────────────────────┤
│  用户信息卡片                    │
│  - 欢迎                         │
│  - 用户名称                     │
├─────────────────────────────────┤
│  签到按钮                       │
│  - 状态：禁用/启用/已签到         │
│  - 文本：请稍候...→立即签到→已签到│
├─────────────────────────────────┤
│  状态消息提示区                  │
├─────────────────────────────────┤
│  签到信息（签到后显示）          │
│  - 座位号（如果有）              │
│  - 晚宴桌号（如果有）            │
│  - 签到时间                     │
├─────────────────────────────────┤
│  彩蛋链接 → 座位表页面           │
└─────────────────────────────────┘
```

### 2. **核心功能**

| 功能模块 | 实现方式 | 关键代码位置 |
|---------|---------|-------------|
| **飞书免登** | 飞书 JSSDK OAuth | `checkin.js:168-205` |
| **GPS定位** | 飞书 H5 API / Web Geolocation API | `checkin.js:69-166` |
| **签到验证** | 后端距离计算（Haversine公式）| `server.py:449-623` |
| **签到状态** | 轮询检查签到状态 | `checkin.js:222-241` |
| **座位/晚宴信息** | 数据库查询 SeatMapping | `server.py:45-140` |

---

## 二、跳转逻辑流程图

```
用户打开应用
    ↓
访问 "/" (首页路由)
    ↓
检查 session[USER_INFO_KEY] 是否存在
    ↓
    ├─ 不存在 ──────────────────┐
    │                           │
    │  调用 Biz.login_handler() │
    │  ↓                        │
    │  获取飞书 app_id          │
    │  ↓                        │
    │  触发飞书免登              │
    │  (h5sdk.ready)            │
    │  ↓                        │
    │  获取授权码 code          │
    │  ↓                        │
    │  调用 /callback?code=xxx   │
    │  ↓                        │
    │  获取用户信息并存入session │
    │  ↓                        │
    │  └────────────────────────┘
    │                           ↓
    └─ 存在/已获取 ──→ 渲染签到页
                       ↓
                   显示用户信息
                       ↓
                   检查签到状态
                       ↓
              ┌────────┴────────┐
              ↓                 ↓
          已签到             未签到
              ↓                 ↓
         显示签到信息        启用签到按钮
         禁用按钮            (可点击签到)
              ↓                 ↓
         【可选】           用户点击签到
     点击"哪些小伙伴到场"        ↓
     跳转到座位表页面      获取GPS位置
              ↓                 ↓
         跳转至 "/seats"      验证距离(≤200m)
              ↓                 ↓
              └────────┬────────┘
                       ↓
                   POST /checkin
                       ↓
              ┌────────┴────────┐
              ↓                 ↓
          签到成功            签到失败
              ↓                 ↓
      显示座位号/晚宴桌号      显示错误信息
      禁用按钮             恢复按钮可点
              ↓
        【可选】点击彩蛋链接
              ↓
        window.location = "/seats"
```

---

## 三、关键跳转节点

### 1. **首页 → 签到页** (`server.py:323-334`)
```python
@app.route("/", methods=["GET"])
def get_home():
    if USER_INFO_KEY not in session:
        return Biz.login_handler()  # 触发免登流程
    else:
        return render_template("checkin.html", ...)  # 显示签到页
```

### 2. **免登回调** (`server.py:350-362`)
```python
@app.route("/callback", methods=["GET"])
def callback():
    code = request.args.get("code")
    auth.authorize_user_access_token(code)
    user_info = auth.get_user_info()
    session[USER_INFO_KEY] = user_info  # 存入session
    return jsonify(user_info)  # 返回给前端
```

### 3. **签到页 → 座位表页** (两条路径)

**路径A：点击彩蛋链接** (`checkin.html:161-165`)
```html
<a href="/seats" class="easter-egg-link">
  <span>快来看看哪些小伙伴到场了吧</span>
</a>
```

**路径B：签到成功后点击可点击的消息** (`checkin.js:367-369`)
```javascript
if (clickable) {
  $statusMessage.on('click', function() {
    window.location.href = '/seats';
  });
}
```

### 4. **座位表页面** (`server.py:337-348`)
```python
@app.route("/seats", methods=["GET"])
def get_seats_page():
    if USER_INFO_KEY not in session:
        return Biz.login_handler()  # 重定向走免登
    else:
        return render_template("index.html", ...)  # 显示座位表
```

---

## 四、签到流程详细步骤

```javascript
// 1. 页面初始化
$(document).ready(function() {
  if (login_info == "alreadyLogin") {
    showUser(user_info);  // 显示用户名
  } else {
    apiAuth();  // 触发飞书免登
  }
});

// 2. 显示用户信息
function showUser(res) {
  $('#userName').text(res.name);
  checkCheckinStatus();  // 检查是否已签到
}

// 3. 检查签到状态
async function checkCheckinStatus() {
  const response = await $.ajax({ url: '/checkin/status' });
  if (response.checked_in) {
    showCheckinInfo(response);  // 显示签到信息
    $('#checkinBtn').prop('disabled', true);
    $('#btnText').text('已签到');
  } else {
    enableCheckinButton();  // 启用签到按钮
  }
}

// 4. 用户点击签到
async function handleCheckin() {
  // 4.1 获取GPS位置
  const position = await getCurrentPosition();  // 飞书H5 API或Web API

  // 4.2 提交签到
  const response = await $.ajax({
    url: '/checkin',
    method: 'POST',
    data: JSON.stringify({
      latitude: position.coords.latitude,
      longitude: position.coords.longitude
    })
  });

  // 4.3 处理结果
  if (response.success) {
    showCheckinInfo(response);  // 显示座位号、晚宴桌号、时间
    $('#btnText').text('已签到');
  }
}
```

---

## 五、GPS定位与距离验证

| 项目 | 值 |
|-----|-----|
| **会场坐标** | 需根据实际会场位置配置 |
| **最大签到半径** | 200米 |
| **定位方式优先级** | 1. 飞书H5 API → 2. Web Geolocation API |
| **坐标系** | GCJ02 (国测局坐标) |
| **距离计算** | Haversine公式 (`server.py:241-282`) |

**错误提示：**
- `errno 10003`: 需要位置权限
- `errno 105`: 登录态失效
- 超出200米: "您不在会场范围内，无法签到"

---

## 六、数据库表关系

```
SeatMapping (用户座位映射表)
    ├── user_id (飞书 open_id)
    ├── seat_num (座位号，如 "A01")
    └── banquet_num (晚宴桌号)

      ↓ (查询时关联)

Checkin (签到记录表)
    ├── user_id
    ├── name (用户名)
    ├── timestamp (签到时间)
    ├── latitude (签到纬度)
    └── longitude (签到经度)

      ↓ (签到后更新)

Seat (座位状态表)
    ├── seat_num (座位号)
    └── status (0=空闲, 1=已签到)
```

---

## 七、项目文件结构

```
checkin_feishu_robot/python/
├── server.py          # 主 Flask 应用，包含所有路由
├── auth.py            # 飞书认证逻辑
├── init_db.py         # 数据库初始化脚本
├── requirements.txt   # Python 依赖
├── .env               # 环境变量（敏感，不提交）
├── .env.example       # 环境变量示例
├── .gitignore         # Git 忽略规则
├── struct.md          # 本文档 - 功能与跳转逻辑梳理
├── templates/         # HTML 模板
│   ├── checkin.html   # 主签到页
│   ├── index.html     # 座位/签到状态页
│   └── err_info.html  # 错误页
├── public/            # 静态资源
│   ├── checkin.js     # 签到页 JavaScript
│   ├── index.js       # 座位页 JavaScript
│   ├── checkin.css    # 签到页样式
│   └── index.css      # 座位页样式
├── instance/          # Flask 实例文件夹（数据库存放处）
└── doc_images/        # 文档图片
```

---

## 八、主要路由列表

| 路由 | 方法 | 功能 |
|------|------|------|
| `/` | GET | 首页/签到页，检查登录状态 |
| `/callback` | GET | 飞书OAuth回调，获取用户信息 |
| `/get_appid` | GET | 获取飞书应用ID |
| `/get_jsapi_config` | GET | 获取JSSDK配置 |
| `/checkin` | POST | 提交签到（含GPS坐标） |
| `/checkin/status` | GET | 检查用户签到状态 |
| `/checkin/stats` | GET | 获取签到统计信息 |
| `/seats` | GET | 座位表页面 |
| `/api/seats` | GET | 获取所有座位状态 |
| `/api/seat-checkin` | POST | 点击座位签到 |
| `/api/import-seats` | POST | 导入座位映射CSV |
| `/api/seat-mapping` | GET | 获取座位映射 |
| `/api/clear-seats` | POST | 清空座位状态 |

---

## 九、技术栈

- **后端框架**: Flask (Python)
- **数据库**: SQLite
- **前端**: 原生 HTML/CSS/JavaScript
- **依赖库**: jQuery
- **第三方集成**: 飞书 JSSDK (Lark H5 SDK)
- **定位**: 飞书 H5 API + HTML5 Geolocation API
- **调试工具**: VConsole
