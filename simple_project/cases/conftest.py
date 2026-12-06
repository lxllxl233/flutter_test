# simple_project/cases/conftest.py
# 全局夹具：cases 目录下的所有用例都能通过同名参数直接使用
import pytest

from frame.utils.http_utils import HttpClient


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
    print('前置：创建 HttpClient')
    client = HttpClient(base_url='https://tags.growingio.com')
    yield client
    print('后置：关闭 HttpClient 会话')
    client.session.close()
