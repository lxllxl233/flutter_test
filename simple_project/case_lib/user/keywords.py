"""用户模块关键字：登录、登录失败、查询用户信息。"""
from __future__ import annotations

from frame.core.dsl import frame_keyword
from frame.core.frame_log import get_logger

from ..common.context import get_context

logger = get_logger()


@frame_keyword(name='登录', params={'用户名': 'username', '密码': 'password'})
def login(username, password):
    token = get_context().backend.login(username, password)
    logger.info(f'用户登录成功：{username}')
    return token


@frame_keyword(name='尝试登录', params={'用户名': 'username', '密码': 'password'})
def try_login(username, password):
    result = get_context().backend.try_login(username, password)
    logger.info(f"尝试登录：{username}，结果 {'成功' if result['success'] else '失败'}")
    return result


@frame_keyword(name='查询用户信息', params={'令牌': 'token'})
def get_user(token):
    user = get_context().backend.get_user(token)
    logger.info(f"查询用户信息：{user['nickname']}")
    return user
