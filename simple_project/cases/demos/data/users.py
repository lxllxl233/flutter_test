"""用户数据工厂：模拟真实环境里的用户数据。"""
from __future__ import annotations


def build_user(name: str = 'tester') -> dict:
    return {
        'name': name,
        'token': f'token-{name}',
    }
