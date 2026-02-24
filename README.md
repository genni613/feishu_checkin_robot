# 年会签到系统

基于飞书开放平台的年会签到管理系统，支持免登录认证、GPS位置验证、座位管理等功能。

## 核心功能

### 1. 飞书免登认证
- 用户在飞书客户端内无需输入账号密码即可完成登录
- 自动获取用户姓名、头像、open_id 等信息
- 支持桌面端和移动端

### 2. GPS定位与签到验证
#### 位置获取方案
系统采用**双重定位方案**，确保在不同场景下都能获取位置信息：

**优先级1：飞书H5地理位置API**
- 使用 `tt.getLocation()` 获取高精度位置
- 坐标系：GCJ02（国测局坐标）
- 最高精度定位，10秒超时
- 需要完成 JSSDK config 鉴权

**优先级2：Web Geolocation API（降级方案）**
- 使用标准 `navigator.geolocation` API
- 当飞书API不可用时自动降级
- 同样支持高精度定位

#### 位置验证流程
```javascript
// 1. 初始化JSSDK鉴权
initJsApiConfig()
  .then(() => {
    // 2. 调用飞书H5 API获取位置
    return tt.getLocation({
      type: 'gcj02',
      accuracy: 'best',
      timeout: 10
    });
  })
  .catch(() => {
    // 3. 降级到Web API
    return navigator.geolocation.getCurrentPosition();
  });
```

#### 距离计算与验证
- **算法**：Haversine 公式计算球面距离
- **验证规则**：用户需在会场200米范围内才能签到
- **智能提示**：根据距离显示不同的引导信息

```python
def calculate_distance(lat1, lon1, lat2, lon2):
    """使用 Haversine 公式计算两点间的球面距离（米）"""
    earth_radius = 6371000
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + \
        math.cos(math.radians(lat1)) * \
        math.cos(math.radians(lat2)) * \
        math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return earth_radius * c
```

#### 位置错误处理
| 错误码 | 说明 | 提示信息 |
|--------|------|----------|
| 10003 | 用户拒绝位置权限 | 请在飞书设置中允许应用访问位置信息 |
| 105 | 登录态失效 | 请刷新页面重新登录 |
| 1 | 权限被拒绝（Web API） | 需要位置权限才能签到 |
| 2 | 无法获取位置 | 请检查设备定位功能是否开启 |
| 3 | 获取位置超时 | 获取位置超时，请重试 |

### 3. 座位管理
- **可视化座位表**：10排20列共200个座位
- **实时状态更新**：已签到座位高亮显示
- **点击签到**：管理员可通过座位表直接签到
- **座位导出**：支持导出签到数据

### 4. 座位映射导入
- **CSV批量导入**：支持预分配用户座位
- **格式要求**：
  ```csv
  user_id,seat_num,banquet_num,user_name
  ou_xxxxx,1-1,5,张三
  ou_yyyyy,2-3,8,李四
  ```
- **智能更新**：重复导入时自动更新已有记录

### 5. 签到记录
- 记录签到时间、经纬度、距离会场距离
- 防止重复签到
- 支持按用户查询签到状态

## 项目结构

```
checkin_feishu_robot/python/
├── server.py              # 主 Flask 应用，包含所有路由和业务逻辑
├── auth.py                # 飞书认证模块（免登流程）
├── init_db.py             # 数据库初始化脚本
├── requirements.txt       # Python 依赖
├── .env                   # 环境变量（敏感，不提交）
├── .env.example           # 环境变量示例
├── .gitignore             # Git 忽略规则
├── struct.md              # 系统架构文档
├── templates/             # HTML 模板
│   ├── checkin.html       # 签到页面
│   ├── index.html         # 座位表页面
│   └── err_info.html      # 错误页面
├── public/                # 静态资源
│   ├── checkin.js         # 签到页面逻辑（含位置获取）
│   ├── index.js           # 座位表页面逻辑
│   ├── checkin.css        # 签到页面样式
│   └── index.css          # 座位表页面样式
├── instance/              # Flask 实例文件夹（数据库）
└── doc_images/            # 文档图片
```

## 运行前置条件

在开始部署前，请确保您的开发环境满足以下条件：

- ✅ 已安装 [Python 3.7+](https://www.python.org/) 开发环境
- ✅ 已安装 git 工具（用于克隆代码）
- ✅ 已有飞书企业账号（用于创建飞书应用）

检查 Python 版本：
```bash
python3 --version
# 或
python --version
```

## 快速开始

### 步骤1：准备飞书应用

#### 1.1 创建企业自建应用

1. 访问 [飞书开放平台](https://open.feishu.cn/app/)
2. 点击**创建企业自建应用**
3. 填写应用名称（如：XXXX公司年会签到）
4. 创建成功后，进入应用详情页

![创建应用](python/doc_images/image0.png)

#### 1.2 获取应用凭证

1. 在应用详情页，点击左侧**凭证与基础信息**
2. 复制保存以下信息：
   - **App ID**（应用凭证）
   - **App Secret**（应用凭证）

这些信息将在后续配置环境变量时使用。

#### 1.3 申请应用权限

在应用详情页，进入**权限管理**，确保申请以下权限：

- **获取与更改用户信息** - 获取用户基本信息、姓名、头像
- **获取用户统一ID** - 获取用户 open_id
- **获取与更改地理位置信息** - GPS定位签到（重要！）

> 💡 **提示**：部分权限需要企业管理员审批，请提前申请。

### 步骤2：获取代码

如果您已有代码，跳过此步骤。

```bash
# 克隆代码仓库（请替换为实际地址）
git clone https://github.com/your-org/checkin_feishu_robot.git

# 进入项目目录
cd checkin_feishu_robot/python
```

### 步骤3：配置环境变量

#### 3.1 创建配置文件

复制示例配置文件：
```bash
cp .env.example .env
```

#### 3.2 修改配置文件

编辑 `.env` 文件，填入真实的应用凭证和会场信息：

```bash
# ========== 飞书应用配置 ==========
# 在"凭证与基础信息"页面获取
APP_ID=cli_a9045d3ac939dbb6
APP_SECRET=7et5yDkZQhMy04fXzBtoDfNTPU4oyD5z

# 飞书 API 地址（默认即可，私有化部署时修改）
FEISHU_HOST=https://open.feishu.cn

# ========== Flask Session 配置 ==========
# 生产环境请使用随机生成的密钥
# 生成命令：python -c "import secrets; print(secrets.token_hex(32))"
SECRET_KEY=dev-secret-key-please-change-in-production

# ========== 会场位置配置（重要！）==========
# 请根据实际会场位置填写经纬度

# 方法1：使用高德地图获取（推荐）
# 在高德地图上右键点击会场位置，复制坐标

# 方法2：手机实地获取
# 在会场位置用手机访问：https://api.map.baidu.com/lbsapi/getpoint/index.html

VENUE_LATITUDE=39.9042          # 会场纬度
VENUE_LONGITUDE=116.4074         # 会场经度
VENUE_NAME=XXXX年会              # 会场名称
ALLOWED_CHECKIN_RADIUS=200       # 允许签到半径（米）
```

> ⚠️ **重要提示**：
> - 私有化部署时，需要将 `FEISHU_HOST` 修改为私有化部署的域名
> - 会场坐标必须准确，否则签到验证会失败
> - 建议在高德地图上获取会场坐标（GCJ02坐标系，与飞书一致）

#### 3.3 如何获取会场经纬度？

**方法1：使用高德地图（推荐）**
1. 访问 [高德地图](https://ditu.amap.com/)
2. 搜索并定位到会场位置
3. 右键点击会场位置，选择"在此处添加标注"
4. 记录显示的经纬度坐标

**方法2：使用百度地图**
1. 访问 [百度地图拾取坐标系统](https://api.map.baidu.com/lbsapi/getpoint/index.html)
2. 搜索会场地址
3. 记录经纬度（需要转换为GCJ02坐标系）

**方法3：手机实地获取**
1. 到达会场位置
2. 在手机浏览器控制台执行：
```javascript
navigator.geolocation.getCurrentPosition(pos => {
  console.log('纬度:', pos.coords.latitude);
  console.log('经度:', pos.coords.longitude);
});
```

### 步骤4：创建并激活虚拟环境

**macOS / Linux:**
```bash
# 创建虚拟环境
python3 -m venv venv

# 激活虚拟环境
source venv/bin/activate
```

激活成功后，终端命令行前会显示 `(venv)` 标识：
```
(venv) username@computer python %
```

**Windows:**
```bash
# 创建虚拟环境
python -m venv venv

# 激活虚拟环境
venv\Scripts\activate
```

### 步骤5：安装依赖

```bash
# 确保虚拟环境已激活（命令行前有 (venv) 标识）

# 安装项目依赖
pip install -r requirements.txt
```

等待安装完成，您应该看到类似输出：
```
Successfully installed Flask-2.3.0 SQLAlchemy-2.0.0 ...
```

### 步骤6：初始化数据库

```bash
# 运行数据库初始化脚本
python init_db.py
```

初始化成功后，您会看到：
```
==================================================
开始初始化数据库...
==================================================

🔨 创建数据库表...
✅ 数据库表创建成功！

🪑 初始化座位数据（10排20列）...
✅ 成功初始化 200 个座位数据

==================================================
✅ 数据库初始化完成！
==================================================
```

这将创建以下数据表：
- **checkin** - 签到记录表
- **seat** - 座位状态表（200个座位）
- **seat_mapping** - 用户座位映射表

### 步骤7：启动本地服务

```bash
# 启动 Flask 开发服务器
python server.py
```

启动成功后，您会看到：
```
* Running on http://0.0.0.0:30005
* Running on http://127.0.0.1:30005
* Running on http://192.168.1.100:30005  # 局域网IP
```

**测试访问：**
- 在浏览器中打开：`http://127.0.0.1:30005`
- 或使用局域网IP访问（如手机在同一WiFi）：`http://192.168.1.100:30005`

> 📌 **注意**：此时服务只能在内网访问，外网无法访问。如需外网访问，需要配置服务器或使用内网穿透工具。

## 配置飞书应用

服务启动后，需要在飞书开放平台完成以下配置：

### 8.1 配置网页地址

1. 在飞书开放平台，进入应用详情页
2. 点击左侧**网页**
3. 打开**启用网页**开关
4. 配置网页地址：
   - **桌面端主页**：`http://192.168.1.100:30005/` （替换为实际IP）
   - **移动端主页**：`http://192.168.1.100:30005/`

![配置网页地址](python/doc_images/image2.png)

### 8.2 配置重定向URL和H5可信域名

1. 点击左侧**安全设置**
2. 在**重定向 URL**中添加：`http://192.168.1.100:30005/callback`
3. 在**H5可信域名**中添加：`http://192.168.1.100:30005`

![配置安全设置]python/doc_images/image3.png)

> ⚠️ **重要**：
> - 重定向URL末尾必须包含 `/callback`
> - URL必须以 `http://` 或 `https://` 开头
> - 域名必须与网页主页地址一致

### 8.3 发布应用

1. 点击左侧**版本管理与发布**
2. 点击**创建版本**
3. 填写版本信息：
   - 版本号：1.0.0
   - 版本描述：首次发布年会签到系统
4. 点击**保存**
5. 点击**申请发布**
6. 应用即刻上线生效


> 💡 **提示**：
> - 创建版本时，可选择**可用性范围**（全部成员/部分部门/特定成员）
> - 建议先在测试范围内发布，验证功能正常后再全员开放

## 飞书客户端内体验

### 移动端体验

1. 打开飞书客户端
2. 点击**工作台**
3. 搜索应用名称（如：XXXX公司年会签到）
4. 点击打开应用
5. 如果配置正确，会看到签到页面并自动获取用户信息

![移动端效果](python/doc_images/demo.png)

**调试技巧：**
- 确保手机和电脑在同一局域网
- 使用 VConsole 查看日志（已内置）
- 检查手机是否允许飞书访问位置信息

### 桌面端体验

1. 打开飞书桌面客户端
2. 点击**工作台**
3. 搜索并打开应用
4. 应该能看到签到页面

> 📌 **注意**：桌面端可能无法获取GPS位置，签到功能可能受限

## 核心代码说明

### 位置信息获取（checkin.js）

#### 1. JSSDK Config 初始化
```javascript
function initJsApiConfig() {
  // 获取服务端生成的签名配置
  fetch(`/get_jsapi_config?url=${encodeURIComponent(url)}`)
    .then(res => res.json())
    .then(config => {
      // 完成鉴权
      window.h5sdk.config({
        appId: config.appId,
        timestamp: config.timestamp,
        nonceStr: config.nonceStr,
        signature: config.signature,
        jsApiList: config.jsApiList
      });
    });
}
```

#### 2. 获取位置（双重方案）
```javascript
function getCurrentPosition() {
  return new Promise((resolve, reject) => {
    if (!window.h5sdk) {
      // 降级：使用 Web API
      return getCurrentPositionWeb().then(resolve).catch(reject);
    }

    // 优先：使用飞书 H5 API
    initJsApiConfig()
      .then(() => {
        tt.getLocation({
          type: 'gcj02',           // 国测局坐标系
          accuracy: 'best',        // 最高精度
          timeout: 10,             // 10秒超时
          cacheTimeout: 0,         // 不使用缓存
          success(res) {
            resolve({
              coords: {
                latitude: res.latitude,
                longitude: res.longitude,
                accuracy: res.accuracy
              }
            });
          },
          fail(err) {
            // 飞书API失败，降级到 Web API
            getCurrentPositionWeb().then(resolve).catch(reject);
          }
        });
      });
  });
}
```

### 服务端位置验证（server.py）

#### 1. 配置会场位置
```python
# 从环境变量读取会场坐标
VENUE_LOCATION = {
    "latitude": float(os.getenv("VENUE_LATITUDE", "39.9042")),
    "longitude": float(os.getenv("VENUE_LONGITUDE", "116.4074")),
    "name": os.getenv("VENUE_NAME", "XXXX年会")
}

# 允许签到半径（米）
ALLOWED_CHECKIN_RADIUS = int(os.getenv("ALLOWED_CHECKIN_RADIUS", "200"))
```

#### 2. 签到验证逻辑
```python
@app.route("/checkin", methods=["POST"])
def checkin():
    # 获取用户提交的位置
    data = request.get_json()
    latitude = data.get("latitude")
    longitude = data.get("longitude")

    # 验证位置
    in_range, distance = is_within_allowed_range(latitude, longitude)

    if not in_range:
        # 根据距离给出友好提示
        if distance > 1000:
            message = f"您距离会场太远（约 {distance/1000:.1f} 公里）"
        elif distance > 500:
            message = f"您距离会场 {distance:.0f} 米"
        else:
            message = f"您距离会场 {distance:.0f} 米，请再靠近一些"

        return jsonify({
            "success": False,
            "message": message,
            "distance": distance,
            "out_of_range": True
        })

    # 位置验证通过，创建签到记录
    new_checkin = Checkin(
        user_id=user_id,
        user_name=user_name,
        latitude=latitude,
        longitude=longitude,
        distance=distance
    )
    db.session.add(new_checkin)
    db.session.commit()

    return jsonify({"success": True, "message": "签到成功！"})
```

## API接口列表

### 认证相关
| 接口 | 方法 | 说明 |
|------|------|------|
| `/get_appid` | GET | 获取飞书应用ID |
| `/callback` | GET | 飞书OAuth回调 |
| `/get_jsapi_config` | GET | 获取JSSDK鉴权配置 |

### 签到相关
| 接口 | 方法 | 说明 |
|------|------|------|
| `/checkin/status` | GET | 检查用户签到状态 |
| `/seat-info` | GET | 获取用户座位信息（签到前） |
| `/checkin` | POST | 提交签到（含经纬度） |

### 座位管理
| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/seats` | GET | 获取所有座位状态 |
| `/api/seat-checkin` | POST | 点击座位签到 |
| `/api/import-seats` | POST | 导入座位映射CSV |
| `/api/seat-mapping` | GET | 获取座位映射列表 |
| `/api/clear-seats` | POST | 清空所有座位状态 |

## 使用流程

### 用户签到流程
1. 用户在飞书工作台打开应用
2. 系统自动完成免登录认证
3. 页面显示用户姓名和预设座位（如有）
4. 用户点击"立即签到"按钮
5. 系统获取用户GPS位置（优先飞书API，失败则降级到Web API）
6. 后端验证用户是否在会场200米范围内
7. 签到成功，显示座位号和签到时间
8. 可点击链接查看座位表，看看谁已到场

### 管理员操作
1. **导入座位映射**：通过CSV文件批量导入用户座位分配
2. **查看座位表**：实时查看签到情况
3. **导出数据**：导出签到记录用于统计

## 生产环境部署

### 使用 Gunicorn + Nginx 部署

#### 安装 Gunicorn
```bash
pip install gunicorn
```

#### 启动服务
```bash
# 使用 4 个 worker 进程
gunicorn -w 4 -b 0.0.0.0:30005 server:app
```

#### Nginx 配置示例
```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:30005;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # 静态文件缓存
    location /public/ {
        alias /path/to/checkin_feishu_robot/python/public/;
        expires 30d;
        add_header Cache-Control "public, immutable";
    }
}
```

#### 使用 systemd 管理服务
创建 `/etc/systemd/system/checkin.service`：
```ini
[Unit]
Description=Feishu Checkin System
After=network.target

[Service]
User=www-data
Group=www-data
WorkingDirectory=/path/to/checkin_feishu_robot/python
Environment="PATH=/path/to/venv/bin"
ExecStart=/path/to/venv/bin/gunicorn -w 4 -b 127.0.0.1:30005 server:app
Restart=always

[Install]
WantedBy=multi-user.target
```

启动服务：
```bash
sudo systemctl start checkin
sudo systemctl enable checkin
```

## 常见问题

### Q1: 为什么获取位置失败？
**可能原因：**
- 用户拒绝了位置权限
- 设备定位功能未开启
- 不在飞书客户端中运行

**解决方案：**
- 引导用户在飞书设置中允许位置权限
- 提示用户开启设备GPS
- 建议使用飞书客户端打开

### Q2: 定位不准确怎么办？
**优化建议：**
- 确保使用 `accuracy: 'best'` 最高精度
- 设置 `cacheTimeout: 0` 不使用缓存
- 引导用户到空旷位置或窗边
- 考虑增加签到半径到300米

### Q3: 如何处理地下室/室内定位？
**建议方案：**
- 增加签到半径（如500米）
- 添加WiFi签到作为备选方案
- 提供管理员手动签到功能

### Q4: 飞书H5 API降级到Web API是否影响精度？
**影响较小：**
- 两者都使用设备GPS定位
- Web API同样支持高精度模式
- 主要区别是坐标系可能不同
- 建议统一转换为GCJ02坐标系

### Q5: 应用发布后在飞书工作台找不到？
**可能原因：**
- 应用未发布或未上线
- 可用性范围设置过小
- 用户不在可用性范围内

**解决方案：**
- 检查应用版本是否已发布
- 扩大可用性范围
- 让用户刷新工作台（下拉刷新）

### Q6: 免登时提示"重定向URL不匹配"？
**解决方案：**
1. 检查**安全设置**中的重定向URL配置
2. 确保URL格式正确（包含协议、端口、路径）
3. 确保URL与实际访问地址完全一致
4. 保存配置后重新发布应用

## 技术栈

- **后端**: Flask + SQLAlchemy + SQLite
- **前端**: HTML + CSS + JavaScript (jQuery)
- **第三方SDK**: 飞书 JSSDK 1.5.26
- **定位**: 飞书H5 API + Web Geolocation API
- **调试**: VConsole
- **部署**: Gunicorn + Nginx

## 参考文档

- [飞书开放平台 - 应用免登](https://open.feishu.cn/document/uYjL24iN/ukTO4UjL5kDO14SO5gTN)
- [飞书H5SDK - 地理位置](https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/reference/h5-sdk/permission/getLocation)
- [Web Geolocation API - MDN](https://developer.mozilla.org/en-US/docs/Web/API/Geolocation_API)
- [Flask 官方文档](https://flask.palletsprojects.com/)



## 附录

### A. CSV座位映射文件格式

创建 `seat_mapping.csv` 文件：
```csv
user_id,seat_num,banquet_num,user_name
ou_7a5c8d9e1f2g3h4i,1-1,5,张三
ou_2b3c4d5e6f7g8h9i,1-2,5,李四
ou_9z8y7x6w5v4u3t2s,2-1,8,王五
```

字段说明：
- `user_id`: 飞书用户的 open_id（必填）
- `seat_num`: 座位号，格式如"1-1"（排号-列号）（必填）
- `banquet_num`: 晚宴桌号（可选）
- `user_name`: 用户姓名（可选，用于显示）

### B. 环境变量完整列表

| 变量名 | 说明 | 示例值 | 必填 |
|--------|------|--------|------|
| APP_ID | 飞书应用ID | cli_a9045d3ac939dbb6 | ✅ |
| APP_SECRET | 飞书应用密钥 | 7et5yDkZQhMy04fXzBtoDfNTPU4oyD5z | ✅ |
| FEISHU_HOST | 飞书API地址 | https://open.feishu.cn | ❌ |
| SECRET_KEY | Flask Session密钥 | dev-secret-key-please-change-in-production | ✅ |
| VENUE_LATITUDE | 会场纬度 | 39.9042 | ✅ |
| VENUE_LONGITUDE | 会场经度 | 116.4074 | ✅ |
| VENUE_NAME | 会场名称 | XXXX年会 | ❌ |
| ALLOWED_CHECKIN_RADIUS | 签到半径（米） | 200 | ❌ |

### C. 数据库表结构

**checkin 表（签到记录）**
```sql
CREATE TABLE checkin (
    id INTEGER PRIMARY KEY,
    user_id VARCHAR(64),        -- 飞书 user_id
    user_name VARCHAR(64),      -- 用户姓名
    checkin_time DATETIME,      -- 签到时间
    latitude FLOAT,             -- 签到纬度
    longitude FLOAT,            -- 签到经度
    distance FLOAT              -- 距离会场（米）
);
```

**seat 表（座位状态）**
```sql
CREATE TABLE seat (
    id INTEGER PRIMARY KEY,
    seat_num VARCHAR(20),      -- 座位号（1-1 ~ 10-20）
    row INTEGER,                -- 行号（1-10）
    col INTEGER,                -- 列号（1-20）
    status INTEGER,             -- 状态：0=未签到，1=已签到
    user_id VARCHAR(64),        -- 签到用户ID
    user_name VARCHAR(64),      -- 签到用户姓名
    checkin_time DATETIME       -- 签到时间
);
```

**seat_mapping 表（座位映射）**
```sql
CREATE TABLE seat_mapping (
    id INTEGER PRIMARY KEY,
    user_id VARCHAR(64),        -- 飞书 open_id
    seat_num VARCHAR(20),       -- 分配的座位号
    banquet_num INTEGER,        -- 晚宴桌号
    user_name VARCHAR(64)       -- 用户姓名
);
```
