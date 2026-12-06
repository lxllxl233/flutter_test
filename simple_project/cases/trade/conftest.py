# simple_project/cases/trade/conftest.py
# 交易模块前后置：订单和支付子模块都能用。
from frame.core.dsl import frame_fixure
from frame.core.frame_log import get_logger
from simple_project.case_lib.common.context import get_context

logger = get_logger()


@frame_fixure(name='交易用户')
def trade_user(测试上下文):
    """模块前置：登录交易用户。"""
    backend = 测试上下文.backend
    token = backend.login('alice', 'alice123')
    logger.info('前置：交易用户登录')
    yield {'token': token, 'username': 'alice'}


@frame_fixure(name='购物车商品')
def cart_products(交易用户):
    """模块前置：准备购物车里的商品组合（1 个智能音箱 + 2 个无线耳机）。"""
    products = [
        {'sku': 'SKU-1001', 'quantity': 1},
        {'sku': 'SKU-1002', 'quantity': 2},
    ]
    logger.info(f'前置：准备购物车商品 {products}')
    yield products


@frame_fixure(name='待支付订单')
def pending_order(交易用户, 购物车商品):
    """模块前置：把商品加入购物车并创建待支付订单。"""
    backend = get_context().backend
    for item in 购物车商品:
        backend.add_to_cart(交易用户['token'], item['sku'], item['quantity'])
    order = backend.create_order(交易用户['token'], remark='模块夹具预置订单')
    logger.info(f"前置：预置待支付订单 {order['order_id']}，金额 {order['amount']}")
    yield {**交易用户, 'order': order, 'products': 购物车商品}
    logger.info('后置：释放待支付订单')
