# simple_project/cases/trade/payment/conftest.py
# 支付子模块前后置：只对 payment 目录生效。
from frame.core.dsl import frame_fixure
from frame.core.frame_log import get_logger
from simple_project.case_lib.common.context import get_context

logger = get_logger()


@frame_fixure(name='已支付订单')
def paid_order(待支付订单):
    """子模块前置：在交易模块的待支付订单上完成余额支付。"""
    backend = get_context().backend
    payment = backend.pay_order(
        待支付订单['token'], 待支付订单['order']['order_id'], '余额'
    )
    logger.info(
        f"前置：预置已支付订单 {待支付订单['order']['order_id']}，"
        f"支付单 {payment['payment_id']}"
    )
    yield {**待支付订单, 'payment': payment}
    logger.info('后置：释放已支付订单')
