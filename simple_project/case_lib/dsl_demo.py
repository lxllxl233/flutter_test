"""DSL 示例：关键字库。

关键字放在 case_lib 下，代码仍然是普通 Python 函数；用 @frame_keyword
把名称和参数映射给 DSL，默认会套用框架的重试装饰器。
"""
from frame.core.dsl import frame_keyword
from frame.core.frame_log import get_logger

logger = get_logger()


@frame_keyword(name='关键字1', params={'参数1': 'param1', '参数2': 'param2'})
def keyword_1(param1=None, param2=None):
    logger.info(f'执行关键字1：参数1={param1}, 参数2={param2}')
    return param1


_attempts = {'count': 0}


@frame_keyword(name='关键字2', params={'参数1': 'param1', '参数2': 'param2'})
def keyword_2(param1=None, param2=None):
    """带等待参数示例：前两次失败，重试后成功。"""
    _attempts['count'] += 1
    logger.info(f'执行关键字2（第 {_attempts["count"]} 次）：参数1={param1}, 参数2={param2}')
    if _attempts['count'] < 2:
        raise RuntimeError('模拟失败，等待重试')
    _attempts['count'] = 0
    return param1


@frame_keyword(name='必填关键字', params={'必填值': 'required_value'})
def keyword_required(required_value):
    """演示缺省规则：required_value 没有默认值，DSL 不传就会直接报错。"""
    return required_value
