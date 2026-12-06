"""通用关键字：库存查询、备注生成。"""
from __future__ import annotations

from datetime import datetime

from frame.core.dsl import frame_keyword
from frame.core.frame_log import get_logger

from .context import get_context

logger = get_logger()


@frame_keyword(name='查询库存', params={'商品编号': 'sku'})
def get_stock(sku):
    stock = get_context().backend.get_stock(sku)
    logger.info(f'查询库存：{sku}，剩余 {stock}')
    return stock


@frame_keyword(name='生成备注', params={'前缀': 'prefix'})
def make_remark(prefix='自动化'):
    remark = f"{prefix}-{datetime.now().strftime('%H%M%S')}"
    logger.info(f'生成备注：{remark}')
    return remark
