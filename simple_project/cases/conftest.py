# simple_project/cases/conftest.py
# 公共夹具：cases 目录下的所有用例都能通过同名参数直接使用；
# DSL 里的「公共前后置」也写在这里，用 @frame_fixure 声明。
import pytest

from frame.core.dsl import frame_fixure
from frame.core.frame_log import get_logger
from frame.utils.http_utils import HttpClient

logger = get_logger()


@pytest.fixture(scope='class')
def frame_request():
    """
    HTTP 客户端夹具（class 作用域，全局可用）

    对应原来的 setup_method + already_do 写法：一个测试类内只创建一个
    HttpClient，供类内所有用例共享，类内用例全部执行完后统一关闭会话。

    yield 之前 -> 前置：创建客户端
    yield 的值 -> 用例参数 frame_request 拿到的客户端
    yield 之后 -> 后置：关闭会话（用例失败也会执行）
    """
    logger.info('前置：创建 HttpClient')
    client = HttpClient(base_url='https://tags.growingio.com')
    yield client
    logger.info('后置：关闭 HttpClient 会话')
    client.session.close()


@frame_fixure(name='公共前后置示例')
def common_fixture():
    """公共前后置：cases 下所有 DSL 用例都能按名字「公共前后置示例」引用。"""
    logger.info('前置：公共前后置示例')
    yield '公共数据'
    logger.info('后置：公共前后置示例')
