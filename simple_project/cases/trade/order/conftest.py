# simple_project/cases/trade/order/conftest.py
# 订单子模块前后置：只对 order 目录生效。
from frame.core.dsl import frame_fixure
from frame.core.frame_log import get_logger
from simple_project.case_lib.common.context import get_context

logger = get_logger()


@frame_fixure(name='订单核对数据')
def order_expectation(待支付订单):
    """子模块前置：把待支付订单的明细和应收金额准备好，供断言使用。"""
    backend = get_context().backend
    detail = backend.get_order(
        待支付订单['token'], 待支付订单['order']['order_id']
    )
    expected_amount = round(sum(item['subtotal'] for item in detail['items']), 2)
    logger.info(f'前置：准备订单核对数据，应收 {expected_amount}')
    yield {
        **待支付订单,
        'detail': detail,
        'expected_amount': expected_amount,
    }
    logger.info('后置：清理订单核对数据')
