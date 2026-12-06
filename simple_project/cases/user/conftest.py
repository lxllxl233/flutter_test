# simple_project/cases/user/conftest.py
# 用户模块前后置：只对 user 目录下的用例生效。
from frame.core.dsl import frame_fixure
from frame.core.frame_log import get_logger
from simple_project.case_lib.common.context import get_context

logger = get_logger()


@frame_fixure(name='用户凭据')
def user_credentials(测试上下文):
    """模块前置：从种子数据里取测试账号 alice 的登录凭据。"""
    account = 测试上下文.backend.get_account('alice')
    logger.info(f"前置：准备用户凭据 {account['username']}")
    yield account
    logger.info('后置：清理用户凭据')


@frame_fixure(name='已登录用户')
def logged_in_user(用户凭据):
    """模块前置：用模块凭据登录，返回令牌和用户信息。"""
    backend = get_context().backend
    token = backend.login(用户凭据['username'], 用户凭据['password'])
    logger.info('前置：登录测试用户')
    yield {
        'token': token,
        'username': 用户凭据['username'],
        'user': backend.get_user(token),
    }
    logger.info('后置：退出测试用户')
