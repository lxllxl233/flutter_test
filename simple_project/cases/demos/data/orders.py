"""订单数据工厂：依赖用户数据，模拟真实环境里的组合数据。"""
from __future__ import annotations


def build_order(user: dict, order_id: int = 1001) -> dict:
    return {
        'order_id': order_id,
        'owner': user['name'],
    }
