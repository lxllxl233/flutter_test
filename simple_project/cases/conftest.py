# simple_project/cases/conftest.py
# 公共前后置：cases 下所有用例都能用；auto_use=True 的夹具不用在 DSL 里绑定。
from frame.core.dsl import frame_fixure
from frame.core.frame_log import get_logger
from simple_project.case_lib.common.context import reset_context

logger = get_logger()


@frame_fixure(name='测试上下文', auto_use=True)
def test_context():
    """每条用例自动创建独立的测试上下文，reset 内存后端，避免数据互相污染。"""
    context = reset_context()
    logger.info('前置：初始化测试上下文（内存后端 + 种子数据）')
    yield context
    logger.info('后置：销毁测试上下文')
