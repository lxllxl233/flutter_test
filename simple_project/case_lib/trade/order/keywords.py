"""订单子模块关键字：创建、取消、查询订单。"""
from __future__ import annotations

from frame.core.dsl import frame_keyword
from frame.core.frame_log import get_logger

from ...common.context import get_context

logger = get_logger()


@frame_keyword(name='创建订单', params={'令牌': 'token', '备注': 'remark'})
def create_order(token, remark=''):
    order = get_context().backend.create_order(token, remark)
    logger.info(f"创建订单：{order['order_id']}，金额 {order['amount']}")
    return order


@frame_keyword(name='取消订单', params={'令牌': 'token', '订单号': 'order_id'})
def cancel_order(token, order_id):
    order = get_context().backend.cancel_order(token, order_id)
    logger.info(f"取消订单：{order_id}")
    return order


@frame_keyword(name='查询订单', params={'令牌': 'token', '订单号': 'order_id'})
def get_order(token, order_id):
    order = get_context().backend.get_order(token, order_id)
    logger.info(f"查询订单：{order_id}，状态 {order['status']}")
    return order
