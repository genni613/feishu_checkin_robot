#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import math
import os
import logging
import csv
import io
import time
import hashlib
import hmac
import requests
import string
import random
from datetime import datetime, timedelta

from auth import Auth
from dotenv import load_dotenv, find_dotenv
from flask import Flask, render_template, session, jsonify, request
from flask_sqlalchemy import SQLAlchemy

# 日志格式设置
LOG_FORMAT = "%(asctime)s - %(message)s"
DATE_FORMAT = "%m/%d/%Y %H:%M:%S"
logging.basicConfig(level=logging.DEBUG, format=LOG_FORMAT, datefmt=DATE_FORMAT)

# const
# 在session中存储用户信息 user info 所需要的对应 session key
USER_INFO_KEY = "UserInfo"

# 从 .env 文件加载环境变量参数
load_dotenv(find_dotenv())

# secret_key 是使用 flask session 所必须有的，从环境变量读取
# 生产环境请使用随机生成的密钥，例如：python -c "import secrets; print(secrets.token_hex(32))"
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-please-change-in-production")

# 初始化 flask 网页应用
app = Flask(__name__, static_url_path="/public", static_folder="./public")
app.secret_key = SECRET_KEY
app.debug = True

# 数据库配置 (SQLite)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///checkin.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# 签到记录模型
class Checkin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(64), unique=True, nullable=False)  # 飞书 user_id
    user_name = db.Column(db.String(64), nullable=False)  # 用户姓名
    checkin_time = db.Column(db.DateTime, default=datetime.now)  # 签到时间
    latitude = db.Column(db.Float, nullable=True)  # 签到时纬度
    longitude = db.Column(db.Float, nullable=True)  # 签到时经度
    distance = db.Column(db.Float, nullable=True)  # 距离会场的距离（米）

    def to_dict(self):
        return {
            'user_id': self.user_id,
            'user_name': self.user_name,
            'checkin_time': self.checkin_time.strftime('%Y-%m-%d %H:%M:%S'),
            'latitude': self.latitude,
            'longitude': self.longitude,
            'distance': self.distance
        }

# 座位模型
class Seat(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    seat_num = db.Column(db.String(20), unique=True, nullable=False)  # 座位号，如 "1-1"
    row = db.Column(db.Integer, nullable=False)  # 行号（0-9）
    col = db.Column(db.Integer, nullable=False)  # 列号（0-19）
    status = db.Column(db.Integer, default=0)  # 状态：0=未签到，1=已签到
    user_id = db.Column(db.String(64), nullable=True)  # 签到用户 ID
    user_name = db.Column(db.String(64), nullable=True)  # 签到用户姓名
    checkin_time = db.Column(db.DateTime, nullable=True)  # 签到时间

    def to_dict(self):
        return {
            'seat_num': self.seat_num,
            'row': self.row,
            'col': self.col,
            'status': self.status,
            'user_id': self.user_id or '',
            'user_name': self.user_name or '',
            'checkin_time': self.checkin_time.strftime('%Y-%m-%d %H:%M:%S') if self.checkin_time else ''
        }

# 座位映射模型（user_id -> seat_num, banquet_num）
class SeatMapping(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(64), unique=True, nullable=False)  # 飞书 open_id
    seat_num = db.Column(db.String(20), nullable=False)  # 分配的座位号
    banquet_num = db.Column(db.Integer, nullable=True)  # 晚宴号（桌号）
    user_name = db.Column(db.String(64), nullable=True)  # 用户姓名（可选）

    def to_dict(self):
        return {
            'user_id': self.user_id,
            'seat_num': self.seat_num,
            'banquet_num': self.banquet_num,
            'user_name': self.user_name or ''
        }

    @staticmethod
    def import_from_csv(file_content):
        """从CSV内容导入座位映射
        CSV格式：user_id,seat_num,banquet_num,user_name
        """
        reader = csv.DictReader(io.StringIO(file_content))
        imported_count = 0
        for row in reader:
            user_id = row.get('user_id', '').strip()
            seat_num = row.get('seat_num', '').strip()
            banquet_num_str = row.get('banquet_num', '').strip()
            user_name = row.get('user_name', '').strip()

            if not user_id or not seat_num:
                continue

            # 转换晚宴号为整数
            banquet_num = int(banquet_num_str) if banquet_num_str else None

            # 检查是否已存在
            existing = SeatMapping.query.filter_by(user_id=user_id).first()
            if existing:
                existing.seat_num = seat_num
                existing.banquet_num = banquet_num
                existing.user_name = user_name
            else:
                mapping = SeatMapping(
                    user_id=user_id,
                    seat_num=seat_num,
                    banquet_num=banquet_num,
                    user_name=user_name
                )
                db.session.add(mapping)
            imported_count += 1

        db.session.commit()
        return imported_count

# 获取环境变量值
APP_ID = os.getenv("APP_ID")
APP_SECRET = os.getenv("APP_SECRET")
FEISHU_HOST = os.getenv("FEISHU_HOST")

# ========== JSAPI Ticket 缓存管理 ==========
# 全局变量存储 ticket 和过期时间
_tenant_access_token = None
_tenant_token_expire_time = None
_jsapi_ticket = None
_jsapi_ticket_expire_time = None

def get_tenant_access_token():
    """获取 tenant_access_token"""
    global _tenant_access_token, _tenant_token_expire_time

    # 如果 token 还有 30 分钟以上有效期，直接返回
    if _tenant_access_token and _tenant_token_expire_time:
        if datetime.now() + timedelta(minutes=30) < _tenant_token_expire_time:
            logging.info("使用缓存的 tenant_access_token")
            return _tenant_access_token

    # 重新获取 token
    logging.info("重新获取 tenant_access_token")
    url = f"{FEISHU_HOST}/open-apis/auth/v3/tenant_access_token/internal"
    headers = {"Content-Type": "application/json; charset=utf-8"}
    data = {
        "app_id": APP_ID,
        "app_secret": APP_SECRET
    }

    try:
        response = requests.post(url, headers=headers, json=data)
        result = response.json()

        if result.get("code") == 0:
            _tenant_access_token = result.get("tenant_access_token")
            expire_in = result.get("expire", 7200)
            _tenant_token_expire_time = datetime.now() + timedelta(seconds=expire_in)
            logging.info(f"成功获取 tenant_access_token，过期时间: {_tenant_token_expire_time}")
            return _tenant_access_token
        else:
            logging.error(f"获取 tenant_access_token 失败: {result}")
            return None
    except Exception as e:
        logging.error(f"获取 tenant_access_token 异常: {str(e)}")
        return None

def get_jsapi_ticket():
    """获取 jsapi_ticket"""
    global _jsapi_ticket, _jsapi_ticket_expire_time

    # 如果 ticket 还有 30 分钟以上有效期，直接返回
    if _jsapi_ticket and _jsapi_ticket_expire_time:
        if datetime.now() + timedelta(minutes=30) < _jsapi_ticket_expire_time:
            logging.info("使用缓存的 jsapi_ticket")
            return _jsapi_ticket

    # 获取 tenant_access_token
    tenant_token = get_tenant_access_token()
    if not tenant_token:
        logging.error("无法获取 tenant_access_token")
        return None

    # 重新获取 ticket
    logging.info("重新获取 jsapi_ticket")
    url = f"{FEISHU_HOST}/open-apis/jssdk/ticket/get"
    headers = {
        "Authorization": f"Bearer {tenant_token}",
        "Content-Type": "application/json; charset=utf-8"
    }

    try:
        response = requests.post(url, headers=headers)
        result = response.json()

        if result.get("code") == 0:
            _jsapi_ticket = result.get("data", {}).get("ticket")
            expire_in = result.get("data", {}).get("expire_in", 7200)
            _jsapi_ticket_expire_time = datetime.now() + timedelta(seconds=expire_in)
            logging.info(f"成功获取 jsapi_ticket，过期时间: {_jsapi_ticket_expire_time}")
            return _jsapi_ticket
        else:
            logging.error(f"获取 jsapi_ticket 失败: {result}")
            return None
    except Exception as e:
        logging.error(f"获取 jsapi_ticket 异常: {str(e)}")
        return None

# ========== 会场位置配置 ==========
# 会场位置（经纬度）- 从环境变量读取
VENUE_LOCATION = {
    "latitude": float(os.getenv("VENUE_LATITUDE", "39.9042")),  # 会场纬度（默认北京坐标）
    "longitude": float(os.getenv("VENUE_LONGITUDE", "116.4074")),  # 会场经度
    "name": os.getenv("VENUE_NAME", "XXXX年会")
}

# 允许签到半径（米）- 从环境变量读取
ALLOWED_CHECKIN_RADIUS = int(os.getenv("ALLOWED_CHECKIN_RADIUS", "200"))  

def calculate_distance(lat1, lon1, lat2, lon2):
    """
    使用 Haversine 公式计算两点间的球面距离（米）
    参数:
        lat1, lon1: 第一个点的纬度和经度
        lat2, lon2: 第二个点的纬度和经度
    返回:
        两点间的距离（米）
    """
    # 将纬度和经度从度数转换为弧度
    lat1_rad = math.radians(lat1)
    lon1_rad = math.radians(lon1)
    lat2_rad = math.radians(lat2)
    lon2_rad = math.radians(lon2)

    # 地球半径（米）
    earth_radius = 6371000

    # Haversine 公式
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    distance = earth_radius * c

    return distance

def is_within_allowed_range(latitude, longitude):
    """
    检查位置是否在允许的签到范围内
    参数:
        latitude: 用户纬度
        longitude: 用户经度
    返回:
        (是否在范围内, 距离会场的距离)
    """
    distance = calculate_distance(
        latitude, longitude,
        VENUE_LOCATION["latitude"], VENUE_LOCATION["longitude"]
    )
    return distance <= ALLOWED_CHECKIN_RADIUS, distance

# 用获取的环境变量初始化免登流程类Auth
auth = Auth(FEISHU_HOST, APP_ID, APP_SECRET)

# 业务逻辑类
class Biz(object):
    @staticmethod
    def home_handler():
        # 主页加载流程
        return Biz._show_user_info()

    @staticmethod
    def login_handler():
        # 需要走免登流程，显示签到页面
        return render_template("checkin.html", user_info={"name": "unknown"}, login_info="needLogin")

    @staticmethod
    def login_failed_handler(err_info):
        # 出错后的页面加载流程
        return Biz._show_err_info(err_info)

    # Session in Flask has a concept very similar to that of a cookie, 
    # i.e. data containing identifier to recognize the computer on the network, 
    # except the fact that session data is stored in a server.
    @staticmethod
    def _show_user_info():
        # 直接展示session中存储的用户信息
        return render_template("index.html", user_info=session[USER_INFO_KEY], login_info="alreadyLogin")

    @staticmethod
    def _show_err_info(err_info):
        # 将错误信息展示在页面上
        return render_template("err_info.html", err_info=err_info)

# 出错时走错误页面加载流程Biz.login_failed_handler(err_info)
@app.errorhandler(Exception)
def auth_error_handler(ex):
    return Biz.login_failed_handler(ex)


# 默认的主页路径 - 签到页面
@app.route("/", methods=["GET"])
def get_home():
    # 打开本网页应用会执行的第一个函数

    # 如果session当中没有存储user info，则走免登业务流程Biz.login_handler()
    if USER_INFO_KEY not in session:
        logging.info("need to get user information")
        return Biz.login_handler()
    else:
        # 如果session中已经有user info，则显示签到页面
        logging.info("already have user information, showing checkin page")
        return render_template("checkin.html", user_info=session[USER_INFO_KEY], login_info="alreadyLogin")

# 座位表页面
@app.route("/seats", methods=["GET"])
def get_seats_page():
    # 座位表页面

    # 如果session当中没有存储user info，则重定向到首页走免登流程
    if USER_INFO_KEY not in session:
        logging.info("need to get user information, redirecting to home")
        return Biz.login_handler()
    else:
        # 如果session中已经有user info，则显示座位表页面
        logging.info("already have user information, showing seats page")
        return render_template("index.html", user_info=session[USER_INFO_KEY], login_info="alreadyLogin")

@app.route("/callback", methods=["GET"])
def callback():
    # 获取 user info

    # 拿到前端传来的临时授权码 Code
    code = request.args.get("code")
    # 先获取 user_access_token
    auth.authorize_user_access_token(code)
    # 再获取 user info
    user_info = auth.get_user_info()
    # 将 user info 存入 session
    session[USER_INFO_KEY] = user_info
    return jsonify(user_info)

@app.route("/get_appid", methods=["GET"])
def get_appid():
    # 获取 appid
    # 为了安全，app_id不应对外泄露，尤其不应在前端明文书写，因此此处从服务端传递过去
    return jsonify(
        {
            "appid": APP_ID
        }
    )

@app.route("/get_jsapi_config", methods=["GET"])
def get_jsapi_config():
    """获取 JSSDK config 鉴权所需的配置信息"""
    # 获取前端传来的 URL
    url = request.args.get("url")
    if not url:
        return jsonify({"error": "缺少 url 参数"}), 400

    logging.info(f"收到 JSSDK config 请求，URL: {url}")

    # 获取 jsapi_ticket
    ticket = get_jsapi_ticket()
    if not ticket:
        return jsonify({"error": "无法获取 jsapi_ticket"}), 500

    # 生成时间戳（毫秒级，数字类型）
    timestamp = int(time.time() * 1000)

    # 生成随机字符串（16位，字母+数字）
    nonce_str = ''.join(random.choices(string.ascii_letters + string.digits, k=16))

    # 构造签名字符串（严格按照飞书文档格式）
    # 重要：签名中的 timestamp 必须与 config 的 timestamp 完全一致
    # 这里使用毫秒级时间戳转成字符串
    sign_str = f"jsapi_ticket={ticket}&noncestr={nonce_str}&timestamp={timestamp}&url={url}"

    # 使用 SHA1 算法生成签名
    signature = hashlib.sha1(sign_str.encode('utf-8')).hexdigest()

    logging.info(f"生成 JSSDK config:")
    logging.info(f"  timestamp = {timestamp} (毫秒级，数字类型)")
    logging.info(f"  nonceStr = {nonce_str}")
    logging.info(f"  url = {url}")
    logging.info(f"  ticket = {ticket}")
    logging.info(f"签名字符串: {sign_str}")
    logging.info(f"签名结果: {signature}")

    return jsonify({
        "appId": APP_ID,
        "timestamp": timestamp,  # 返回数字类型（毫秒级）
        "nonceStr": nonce_str,
        "signature": signature,
        "jsApiList": ["getLocation", "authorize"]
    })

# ========== 签到相关路由 ==========

@app.route("/seat-info", methods=["GET"])
def get_seat_info():
    """获取当前用户的座位映射信息（签到前）"""
    if USER_INFO_KEY not in session:
        return jsonify({"error": "未登录"}), 401

    user_id = session[USER_INFO_KEY].get("open_id")  # 使用 open_id

    # 查询座位映射
    seat_mapping = SeatMapping.query.filter_by(user_id=user_id).first()

    if seat_mapping:
        response_data = {
            "success": True,
            "has_seat": True,
            "seat_num": seat_mapping.seat_num,
            "user_name": seat_mapping.user_name
        }
        if seat_mapping.banquet_num:
            response_data["banquet_num"] = seat_mapping.banquet_num

        return jsonify(response_data)
    else:
        return jsonify({
            "success": True,
            "has_seat": False,
            "message": "未查询到您的座位信息，请联系工作人员"
        })

@app.route("/checkin/status", methods=["GET"])
def checkin_status():
    """获取当前用户的签到状态"""
    if USER_INFO_KEY not in session:
        return jsonify({"error": "未登录"}), 401

    user_id = session[USER_INFO_KEY].get("open_id")  # 使用 open_id
    checkin = Checkin.query.filter_by(user_id=user_id).first()

    if checkin:
        # 查询座位映射（从 SeatMapping 表）- 预设座位和晚宴号
        seat_mapping = SeatMapping.query.filter_by(user_id=user_id).first()

        response_data = {
            "checked_in": True,
            "checkin_time": checkin.checkin_time.strftime('%Y-%m-%d %H:%M:%S')
        }

        # 总是返回 SeatMapping 表中的座位号（用于展示）
        if seat_mapping:
            response_data["seat_num"] = seat_mapping.seat_num
            if seat_mapping.banquet_num:
                response_data["banquet_num"] = seat_mapping.banquet_num

        return jsonify(response_data)
    else:
        return jsonify({"checked_in": False})

@app.route("/checkin", methods=["POST"])
def checkin():
    """执行签到"""
    logging.info("=== 收到签到请求 ===")

    if USER_INFO_KEY not in session:
        logging.warning("用户未登录")
        return jsonify({"error": "未登录"}), 401

    user_info = session[USER_INFO_KEY]
    user_id = user_info.get("open_id")  # 使用 open_id
    user_name = user_info.get("name")

    # 获取位置信息
    data = request.get_json()
    latitude = data.get("latitude") if data else None
    longitude = data.get("longitude") if data else None

    logging.info(f"用户信息: user_id={user_id}, user_name={user_name}")
    logging.info(f"位置信息: latitude={latitude}, longitude={longitude}")

    # 验证位置信息
    if latitude is None or longitude is None:
        logging.warning("未提供位置信息")
        return jsonify({
            "success": False,
            "message": "需要获取您的位置信息才能签到",
            "need_location": True
        })  # 返回 HTTP 200（业务错误，非HTTP协议错误）

    # 检查是否在允许范围内
    in_range, distance = is_within_allowed_range(latitude, longitude)
    logging.info(f"距离会场: {distance:.2f}米，允许范围: {ALLOWED_CHECKIN_RADIUS}米")

    if not in_range:
        logging.warning(f"用户不在签到范围内，距离: {distance:.2f}米")

        # 根据距离给出不同的提示
        if distance > 1000:
            distance_km = distance / 1000
            message = f"您距离会场太远（约 {distance_km:.1f} 公里），请到会场附近 200 米内再签到"
        elif distance > 500:
            message = f"您距离会场 {distance:.0f} 米，请靠近会场 200 米内再签到"
        else:
            message = f"您距离会场 {distance:.0f} 米，请再靠近一些（需在 200 米内）"

        return jsonify({
            "success": False,
            "message": message,
            "distance": distance,
            "out_of_range": True
        })  # 返回 HTTP 200（业务错误，非HTTP协议错误）

    # 检查是否已签到
    existing = Checkin.query.filter_by(user_id=user_id).first()
    if existing:
        logging.info(f"用户 {user_name} 已经签到过了")
        # 如果已签到，检查是否有座位
        seat = Seat.query.filter_by(user_id=user_id).first()
        if seat:
            return jsonify({
                "success": False,
                "message": f"您已经签到过了，座位：{seat.seat_num}",
                "checkin_time": existing.checkin_time.strftime('%Y-%m-%d %H:%M:%S'),
                "seat_num": seat.seat_num
            })
        else:
            return jsonify({
                "success": False,
                "message": "您已经签到过了",
                "checkin_time": existing.checkin_time.strftime('%Y-%m-%d %H:%M:%S')
            })

    # 执行签到
    try:
        logging.info(f"开始为用户 {user_name} 创建签到记录")
        new_checkin = Checkin(
            user_id=user_id,
            user_name=user_name,
            latitude=latitude,
            longitude=longitude,
            distance=distance
        )
        db.session.add(new_checkin)
        logging.info(f"签到记录已添加到 session: {new_checkin}")

        # 检查是否有预设座位映射
        seat_mapping = SeatMapping.query.filter_by(user_id=user_id).first()
        assigned_seat = None
        seat_occupied = False  # 标记座位是否被占用

        logging.info(f"查询 seat_mapping，user_id={user_id} (长度: {len(user_id)})")
        logging.info(f"查询结果: {seat_mapping}")

        if seat_mapping:
            logging.info(f"找到座位映射: seat_num={seat_mapping.seat_num}, banquet_num={seat_mapping.banquet_num}")
            # 有预设座位，自动分配
            assigned_seat = Seat.query.filter_by(seat_num=seat_mapping.seat_num).first()
            if assigned_seat and assigned_seat.status == 0:
                # 座位可用，分配座位
                assigned_seat.status = 1
                assigned_seat.user_id = user_id
                assigned_seat.user_name = user_name
                assigned_seat.checkin_time = datetime.now()
                logging.info(f"用户 {user_name} 签到成功，自动分配座位：{assigned_seat.seat_num}，晚宴号：{seat_mapping.banquet_num}")
            elif assigned_seat and assigned_seat.status == 1:
                # 座位已被占用
                logging.warning(f"座位 {assigned_seat.seat_num} 已被占用")
                seat_occupied = True
                # 查询是谁占用了这个座位
                occupant = assigned_seat.user_name if assigned_seat.user_name else f"用户 {assigned_seat.user_id}"
                error_msg = f"抱歉，您的座位 {assigned_seat.seat_num} 已被 {occupant} 占用，请联系工作人员"
                # 回滚签到记录
                db.session.rollback()
                return jsonify({
                    "success": False,
                    "message": error_msg,
                    "seat_num": assigned_seat.seat_num,
                    "occupied": True
                })
            else:
                logging.warning(f"座位 {seat_mapping.seat_num} 不存在")
                error_msg = f"抱歉，您的预设座位 {seat_mapping.seat_num} 不存在，请联系工作人员"
                db.session.rollback()
                return jsonify({
                    "success": False,
                    "message": error_msg,
                    "seat_num": seat_mapping.seat_num,
                    "not_exist": True
                })
        else:
            # 没有预设座位，不自动分配
            logging.info(f"用户 {user_name} 签到成功，但无预设座位")

        logging.info("正在提交数据库事务...")
        db.session.commit()
        logging.info("数据库事务提交成功！")
    except Exception as e:
        logging.error(f"签到过程中发生错误: {str(e)}", exc_info=True)
        db.session.rollback()
        return jsonify({"error": f"签到失败: {str(e)}"}), 500

    response_data = {
        "success": True,
        "message": f"签到成功！您距离会场 {distance:.0f} 米",
        "checkin_time": new_checkin.checkin_time.strftime('%Y-%m-%d %H:%M:%S'),
        "distance": distance
    }

    # 查询用户的座位信息（从 Seat 表）- 实际分配的座位
    seat = Seat.query.filter_by(user_id=user_id).first()

    # 查询用户的座位映射（从 SeatMapping 表）- 预设座位和晚宴号
    seat_mapping = SeatMapping.query.filter_by(user_id=user_id).first()
    if seat_mapping:
        # 总是返回 SeatMapping 表中的座位号和晚宴号（用于展示）
        response_data["seat_num"] = seat_mapping.seat_num
        logging.info(f"用户预设座位: {seat_mapping.seat_num}")

        if seat_mapping.banquet_num:
            response_data["banquet_num"] = seat_mapping.banquet_num
            logging.info(f"用户晚宴号: {seat_mapping.banquet_num}")

    # 根据是否有座位信息，调整返回消息
    if seat_mapping:
        if seat_mapping.banquet_num:
            response_data["message"] = f"签到成功！您的座位是：{seat_mapping.seat_num}，晚宴号：{seat_mapping.banquet_num}，距离会场 {distance:.0f} 米"
        else:
            response_data["message"] = f"签到成功！您的座位是：{seat_mapping.seat_num}，距离会场 {distance:.0f} 米"
    elif seat:
        response_data["seat_num"] = seat.seat_num
        response_data["message"] = f"签到成功！您的座位是：{seat.seat_num}，距离会场 {distance:.0f} 米"

    logging.info(f"准备返回响应: {response_data}")
    return jsonify(response_data)


# ========== 座位相关路由 ==========

@app.route("/api/seats", methods=["GET"])
def get_seats():
    """获取所有座位"""
    seats = Seat.query.order_by(Seat.row, Seat.col).all()
    return jsonify({
        "success": True,
        "data": [s.to_dict() for s in seats]
    })

@app.route("/api/seat-checkin", methods=["POST"])
def seat_checkin():
    """座位签到 - 点击座位签到"""
    if USER_INFO_KEY not in session:
        return jsonify({"success": False, "message": "未登录"}), 401

    user_info = session[USER_INFO_KEY]
    user_id = user_info.get("open_id")  # 使用 open_id
    user_name = user_info.get("name")

    # 获取请求参数
    data = request.get_json()
    seat_num = data.get("seat_num")

    if not seat_num:
        return jsonify({"success": False, "message": "座位号不能为空"})

    # 检查座位是否存在
    seat = Seat.query.filter_by(seat_num=seat_num).first()
    if not seat:
        return jsonify({"success": False, "message": "座位不存在"})

    # 检查座位是否已被签到
    if seat.status == 1:
        return jsonify({
            "success": False,
            "message": "该座位已被签到",
            "seat": seat.to_dict()
        })

    # 检查用户是否已在其他座位签到
    existing_seat = Seat.query.filter_by(user_id=user_id).first()
    if existing_seat:
        return jsonify({
            "success": False,
            "message": f"您已在座位 {existing_seat.seat_num} 签到",
            "seat": existing_seat.to_dict()
        })

    # 执行签到
    seat.status = 1
    seat.user_id = user_id
    seat.user_name = user_name
    seat.checkin_time = datetime.now()
    db.session.commit()

    # 同时记录到 Checkin 表
    new_checkin = Checkin(user_id=user_id, user_name=user_name)
    db.session.add(new_checkin)
    db.session.commit()

    return jsonify({
        "success": True,
        "message": "签到成功",
        "seat": seat.to_dict()
    })

# ========== 文件上传路由 ==========

@app.route("/api/import-seats", methods=["POST"])
def import_seats():
    """导入座位映射CSV文件"""
    if 'file' not in request.files:
        return jsonify({"success": False, "message": "未上传文件"})

    file = request.files['file']
    if file.filename == '':
        return jsonify({"success": False, "message": "文件名为空"})

    if not file.filename.endswith('.csv'):
        return jsonify({"success": False, "message": "只支持CSV文件"})

    try:
        # 读取文件内容
        file_content = file.read().decode('utf-8')
        imported_count = SeatMapping.import_from_csv(file_content)
        return jsonify({
            "success": True,
            "message": f"成功导入 {imported_count} 条座位映射"
        })
    except Exception as e:
        return jsonify({"success": False, "message": f"导入失败：{str(e)}"})

@app.route("/api/seat-mapping", methods=["GET"])
def get_seat_mapping():
    """获取所有座位映射"""
    mappings = SeatMapping.query.all()
    return jsonify({
        "success": True,
        "data": [m.to_dict() for m in mappings]
    })

@app.route("/api/clear-seats", methods=["POST"])
def clear_seats():
    """清空所有座位状态"""
    Seat.query.update({"status": 0, "user_id": None, "user_name": None, "checkin_time": None})
    # 清空 Checkin 表
    Checkin.query.delete()
    db.session.commit()
    return jsonify({
        "success": True,
        "message": "已清空所有座位状态"
    })


if __name__ == "__main__":
    # 以debug模式运行本网页应用
    # debug模式能检测服务端模块的代码变化，如果有修改会自动重启服务
    # 在启动前创建数据库表
    with app.app_context():
        db.create_all()
        # 初始化座位（如果需要）
        # Seat.init_seats()  # 暂时注释，使用手动导入的座位映射
    app.run(host="0.0.0.0", port=30005, debug=True)
    
