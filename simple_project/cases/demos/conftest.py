# simple_project/cases/demos/conftest.py
# 特性夹具：只对 demos 这个特性目录下的用例生效。
# 新增特性时，在 cases/<特性目录>/ 下建同名 conftest.py，夹具只影响该特性。
import pytest

from frame.core.frame_config import ConfigManager


@pytest.fixture(scope='module')
def demo_testbed():
    """
    demos 特性的模块夹具

    yield 之前 -> 前置：读取该特性用到的测试床配置
    yield 的值 -> 用例参数 demo_testbed 拿到的特性配置
    yield 之后 -> 后置：特性用例全部结束后清理特性环境（用例失败也会执行）
    """
    print('前置：读取 demos 特性测试床配置')
    testbed = {
        'remote_ip': ConfigManager.get('remote_ip'),
    }
    yield testbed
    print('后置：清理 demos 特性环境')
