#!/usr/bin/env python
# -*- coding: UTF-8 -*-
"""
数据库初始化脚本
用于创建或重建数据库表结构
"""
import os
from datetime import datetime
from dotenv import load_dotenv, find_dotenv
from flask import Flask
from flask_sqlalchemy import SQLAlchemy

# 加载环境变量
load_dotenv(find_dotenv())

# 创建 Flask 应用
app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///checkin.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# 定义数据模型
class Checkin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(64), unique=True, nullable=False)
    user_name = db.Column(db.String(64), nullable=False)
    checkin_time = db.Column(db.DateTime, default=datetime.now)

    def to_dict(self):
        return {
            'user_id': self.user_id,
            'user_name': self.user_name,
            'checkin_time': self.checkin_time.strftime('%Y-%m-%d %H:%M:%S')
        }

class Seat(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    seat_num = db.Column(db.String(20), unique=True, nullable=False)
    row = db.Column(db.Integer, nullable=False)
    col = db.Column(db.Integer, nullable=False)
    status = db.Column(db.Integer, default=0)
    user_id = db.Column(db.String(64), nullable=True)
    user_name = db.Column(db.String(64), nullable=True)
    checkin_time = db.Column(db.DateTime, nullable=True)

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

class SeatMapping(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(64), unique=True, nullable=False)
    seat_num = db.Column(db.String(20), nullable=False)
    banquet_num = db.Column(db.Integer, nullable=True)
    user_name = db.Column(db.String(64), nullable=True)

    def to_dict(self):
        return {
            'user_id': self.user_id,
            'seat_num': self.seat_num,
            'banquet_num': self.banquet_num,
            'user_name': self.user_name or ''
        }

def init_database():
    """初始化数据库"""
    print("=" * 50)
    print("开始初始化数据库...")
    print("=" * 50)

    # 备份旧数据库（如果存在）
    if os.path.exists('checkin.db'):
        backup_name = f'checkin.db.backup.{datetime.now().strftime("%Y%m%d%H%M%S")}'
        print(f"\n📦 备份旧数据库到: {backup_name}")
        os.rename('checkin.db', backup_name)

    # 创建所有表
    print("\n🔨 创建数据库表...")
    with app.app_context():
        db.create_all()
        print("✅ 数据库表创建成功！")

        # 初始化座位数据（200个座位：10排20列）
        init_seats()

    # 显示表结构
    from sqlalchemy import inspect
    inspector = inspect(db.engine)

    print("\n" + "=" * 50)
    print("数据库表结构:")
    print("=" * 50)

    for table_name in inspector.get_table_names():
        print(f"\n📋 表名: {table_name}")
        print("-" * 40)
        for column in inspector.get_columns(table_name):
            nullable = "可空" if column['nullable'] else "非空"
            primary = " [主键]" if column['primary_key'] else ""
            print(f"  • {column['name']:<15} {str(column['type']):<20} {nullable}{primary}")

    print("\n" + "=" * 50)
    print("✅ 数据库初始化完成！")
    print("=" * 50)


def init_seats():
    """初始化座位数据 - 10排20列共200个座位"""
    print("\n🪑 初始化座位数据（10排20列）...")

    with app.app_context():
        # 检查是否已有座位数据
        existing_count = Seat.query.count()
        if existing_count > 0:
            print(f"⚠️  已存在 {existing_count} 条座位数据，跳过初始化")
            return

        # 创建 200 个座位：10排，每排20列
        seats_to_add = []
        for row in range(1, 11):  # 行号 1-10
            for col in range(1, 21):  # 列号 1-20
                seat_num = f"{row}-{col}"  # 格式：1-1, 1-2, ..., 10-20
                seats_to_add.append({
                    'seat_num': seat_num,
                    'row': row,
                    'col': col,
                    'status': 0  # 0=未签到
                })

        # 批量插入
        for seat_data in seats_to_add:
            seat = Seat(**seat_data)
            db.session.add(seat)

        try:
            db.session.commit()
            print(f"✅ 成功初始化 {len(seats_to_add)} 个座位数据")
            print(f"   - 行号: 1-10")
            print(f"   - 每行: 20 个座位")
            print(f"   - 座位格式: 1-1 ~ 10-20")
            print(f"   - 状态: 全部为空（可签到）")
        except Exception as e:
            db.session.rollback()
            print(f"❌ 初始化座位数据失败: {str(e)}")
            raise

if __name__ == "__main__":
    init_database()
