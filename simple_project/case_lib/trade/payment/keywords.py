"""支付子模块关键字：支付订单、申请退款。"""
from __future__ import annotations

from frame.core.dsl import frame_keyword
from frame.core.frame_log import get_logger

from ...common.context import get_context

logger = get_logger()


@frame_keyword(
    name='支付订单',
    params={'令牌': 'token', '订单号': 'order_id', '支付方式': 'method'},
)
def pay_order(token, order_id, method='余额'):
    payment = get_context().backend.pay_order(token, order_id, method)
    logger.info(f"支付订单：{order_id}，金额 {payment['amount']}，方式 {method}")
    return payment


@frame_keyword(name='申请退款', params={'令牌': 'token', '订单号': 'order_id'})
def refund_order(token, order_id):
    payment = get_context().backend.refund_order(token, order_id)
    logger.info(f"申请退款：{order_id}，金额 {payment['amount']}")
    return payment
