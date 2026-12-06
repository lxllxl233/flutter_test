"""电商交易场景的内存假后端。

关键词和前后置都通过它操作数据，模拟真实环境里的用户、商品、购物车、
订单和支付；每个用例由公共前后置重置一份独立数据。
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime

from .data import PAYMENT_METHODS, PRODUCTS, USERS


class BusinessError(Exception):
    """业务异常：带错误码，便于 DSL 断言。"""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f'[{code}] {message}')


def _now() -> str:
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


class FakeBackend:
    """用内存数据模拟订单交易服务。"""

    def __init__(self) -> None:
        self.users = deepcopy(USERS)
        self.products = deepcopy(PRODUCTS)
        self.tokens: dict[str, str] = {}
        self.carts: dict[str, list[dict]] = {}
        self.orders: dict[str, dict] = {}
        self.payments: dict[str, dict] = {}
        self._seq = 1000

    # ---------------------------------------------------------------- 用户
    def login(self, username: str, password: str) -> str:
        user = self.users.get(username)
        if user is None or user['password'] != password:
            raise BusinessError('AUTH_FAILED', '用户名或密码错误')
        token = f'token-{username}'
        self.tokens[token] = username
        return token

    def try_login(self, username: str, password: str) -> dict:
        try:
            token = self.login(username, password)
        except BusinessError as exc:
            return {'success': False, 'code': exc.code, 'message': exc.message}
        return {'success': True, 'token': token}

    def get_account(self, username: str) -> dict:
        user = self.users.get(username)
        if user is None:
            raise BusinessError('USER_NOT_FOUND', f'用户不存在：{username}')
        return {
            'username': user['username'],
            'password': user['password'],
            'nickname': user['nickname'],
        }

    def _username(self, token: str) -> str:
        username = self.tokens.get(token)
        if username is None:
            raise BusinessError('INVALID_TOKEN', '登录令牌无效或已过期')
        return username

    def get_user(self, token: str) -> dict:
        username = self._username(token)
        user = deepcopy(self.users[username])
        user.pop('password', None)
        return user

    # ------------------------------------------------------- 商品 / 购物车
    def get_product(self, sku: str) -> dict:
        product = self.products.get(sku)
        if product is None:
            raise BusinessError('PRODUCT_NOT_FOUND', f'商品不存在：{sku}')
        return deepcopy(product)

    def get_stock(self, sku: str) -> int:
        return self.get_product(sku)['stock']

    def add_to_cart(self, token: str, sku: str, quantity: int = 1) -> dict:
        username = self._username(token)
        if quantity <= 0:
            raise BusinessError('INVALID_QUANTITY', '商品数量必须大于 0')
        product = self.get_product(sku)
        cart = self.carts.setdefault(username, [])
        current = next((item for item in cart if item['sku'] == sku), None)
        total_quantity = quantity + (current['quantity'] if current else 0)
        if total_quantity > product['stock']:
            raise BusinessError('STOCK_NOT_ENOUGH', f'商品库存不足：{sku}')
        if current is None:
            cart.append({'sku': sku, 'quantity': quantity})
        else:
            current['quantity'] = total_quantity
        return {'sku': sku, 'quantity': total_quantity}

    def get_cart(self, token: str) -> dict:
        username = self._username(token)
        items = []
        total = 0.0
        for entry in self.carts.get(username, []):
            product = self.products[entry['sku']]
            subtotal = round(product['price'] * entry['quantity'], 2)
            items.append({
                'sku': entry['sku'],
                'name': product['name'],
                'price': product['price'],
                'quantity': entry['quantity'],
                'subtotal': subtotal,
            })
            total = round(total + subtotal, 2)
        return {'items': items, 'total': total}

    def clear_cart(self, token: str) -> None:
        username = self._username(token)
        self.carts[username] = []

    # ------------------------------------------------------- 订单 / 支付
    def _next_id(self, prefix: str) -> str:
        self._seq += 1
        return f'{prefix}-{self._seq}'

    def _get_order(self, username: str, order_id: str) -> dict:
        order = self.orders.get(order_id)
        if order is None or order['username'] != username:
            raise BusinessError('ORDER_NOT_FOUND', f'订单不存在：{order_id}')
        return order

    def create_order(self, token: str, remark: str = '') -> dict:
        username = self._username(token)
        cart = self.get_cart(token)
        if not cart['items']:
            raise BusinessError('CART_EMPTY', '购物车为空，无法创建订单')
        order = {
            'order_id': self._next_id('ORD'),
            'username': username,
            'items': cart['items'],
            'amount': cart['total'],
            'status': 'CREATED',
            'remark': remark,
            'created_at': _now(),
        }
        self.orders[order['order_id']] = order
        self.carts[username] = []
        return deepcopy(order)

    def get_order(self, token: str, order_id: str) -> dict:
        username = self._username(token)
        return deepcopy(self._get_order(username, order_id))

    def cancel_order(self, token: str, order_id: str) -> dict:
        username = self._username(token)
        order = self._get_order(username, order_id)
        if order['status'] != 'CREATED':
            raise BusinessError(
                'ORDER_STATUS_ERROR', f"当前订单状态不可取消：{order['status']}"
            )
        order['status'] = 'CANCELLED'
        order['cancelled_at'] = _now()
        return deepcopy(order)

    def pay_order(self, token: str, order_id: str, method: str = '余额') -> dict:
        username = self._username(token)
        order = self._get_order(username, order_id)
        if order['status'] != 'CREATED':
            raise BusinessError(
                'ORDER_STATUS_ERROR', f"当前订单状态不可支付：{order['status']}"
            )
        if method not in PAYMENT_METHODS:
            raise BusinessError('PAYMENT_METHOD_ERROR', f'不支持的支付方式：{method}')
        user = self.users[username]
        if method == '余额' and user['balance'] < order['amount']:
            raise BusinessError('BALANCE_NOT_ENOUGH', '账户余额不足')
        for item in order['items']:
            if self.products[item['sku']]['stock'] < item['quantity']:
                raise BusinessError('STOCK_NOT_ENOUGH', f"商品库存不足：{item['sku']}")
        for item in order['items']:
            self.products[item['sku']]['stock'] -= item['quantity']
        if method == '余额':
            user['balance'] = round(user['balance'] - order['amount'], 2)
        payment = {
            'payment_id': self._next_id('PAY'),
            'order_id': order_id,
            'amount': order['amount'],
            'method': method,
            'status': 'SUCCESS',
            'paid_at': _now(),
        }
        self.payments[payment['payment_id']] = payment
        order['status'] = 'PAID'
        order['payment_id'] = payment['payment_id']
        return deepcopy(payment)

    def refund_order(self, token: str, order_id: str) -> dict:
        username = self._username(token)
        order = self._get_order(username, order_id)
        if order['status'] != 'PAID':
            raise BusinessError(
                'ORDER_STATUS_ERROR', f"当前订单状态不可退款：{order['status']}"
            )
        payment = self.payments.get(order.get('payment_id'))
        if payment is None:
            raise BusinessError('PAYMENT_NOT_FOUND', '订单没有支付记录')
        for item in order['items']:
            self.products[item['sku']]['stock'] += item['quantity']
        if payment['method'] == '余额':
            self.users[username]['balance'] = round(
                self.users[username]['balance'] + payment['amount'], 2
            )
        payment['status'] = 'REFUNDED'
        payment['refunded_at'] = _now()
        order['status'] = 'REFUNDED'
        return deepcopy(payment)
