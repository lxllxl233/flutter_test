# simple_project/cases/demos/conftest.py
# 特性夹具：只对 demos 这个特性目录下的用例生效。
# 新增特性时，在 cases/<特性目录>/ 下建同名 conftest.py，夹具只影响该特性。
import pytest

from frame.core.dsl import frame_fixure
from frame.core.frame_config import ConfigManager
from frame.core.frame_log import get_logger
from simple_project.cases.demos.data.orders import build_order
from simple_project.cases.demos.data.users import build_user

logger = get_logger()


@pytest.fixture(scope='module')
def demo_testbed():
    """
    demos 特性的模块夹具

    yield 之前 -> 前置：读取该特性用到的测试床配置
    yield 的值 -> 用例参数 demo_testbed 拿到的特性配置
    yield 之后 -> 后置：特性用例全部结束后清理特性环境（用例失败也会执行）
    """
    logger.info('前置：读取 demos 特性测试床配置')
    testbed = {
        'remote_ip': ConfigManager.get('remote_ip'),
    }
    yield testbed
    logger.info('后置：清理 demos 特性环境')


@frame_fixure(name='前后置示例1')
def feature_fixture_1():
    """特性前后置：只有 demos 目录下的 DSL 用例能引用。"""
    logger.info('前置：前后置示例1')
    yield '示例1的返回值'
    logger.info('后置：前后置示例1')


@frame_fixure(name='前后置示例2')
def feature_fixture_2():
    """特性前后置：通过嵌套的 data 模块造数据，模拟真实环境。"""
    logger.info('前置：前后置示例2')
    user = build_user('tester')
    order = build_order(user)
    yield {'user': user, 'order': order}
    logger.info('后置：前后置示例2')
