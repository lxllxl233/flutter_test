"""电商交易场景的种子数据：用户、商品、支付方式。"""
from __future__ import annotations

USERS = {
    'alice': {
        'username': 'alice',
        'password': 'alice123',
        'nickname': '爱丽丝',
        'vip': True,
        'balance': 5000.0,
    },
    'bob': {
        'username': 'bob',
        'password': 'bob456',
        'nickname': '鲍勃',
        'vip': False,
        'balance': 100.0,
    },
}

PRODUCTS = {
    'SKU-1001': {
        'sku': 'SKU-1001',
        'name': '智能音箱',
        'price': 399.0,
        'stock': 10,
    },
    'SKU-1002': {
        'sku': 'SKU-1002',
        'name': '无线耳机',
        'price': 299.0,
        'stock': 50,
    },
    'SKU-1003': {
        'sku': 'SKU-1003',
        'name': '智能手表',
        'price': 1299.0,
        'stock': 5,
    },
}

PAYMENT_METHODS = ('余额', '信用卡')
