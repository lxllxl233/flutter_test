"""商品模块关键字：查询商品、加购物车、查看购物车。"""
from __future__ import annotations

from frame.core.dsl import frame_keyword
from frame.core.frame_log import get_logger

from ..common.context import get_context

logger = get_logger()


@frame_keyword(name='查询商品', params={'商品编号': 'sku'})
def get_product(sku):
    product = get_context().backend.get_product(sku)
    logger.info(f"查询商品：{product['name']}，价格 {product['price']}")
    return product


@frame_keyword(
    name='加入购物车',
    params={'令牌': 'token', '商品编号': 'sku', '数量': 'quantity'},
)
def add_to_cart(token, sku, quantity=1):
    item = get_context().backend.add_to_cart(token, sku, quantity)
    logger.info(f"加入购物车：{sku} x {quantity}")
    return item


@frame_keyword(name='查看购物车', params={'令牌': 'token'})
def get_cart(token):
    cart = get_context().backend.get_cart(token)
    logger.info(f"查看购物车：{len(cart['items'])} 种商品，合计 {cart['total']}")
    return cart
