"""客户端统一日志入口。

报告打开问题经常发生在 GUI 线程里，终端不一定能看到异常；这里同时写
``flutter_test_client/client.log`` 并输出到 stderr，方便直接复现定位。
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

LOG_PATH = Path(__file__).resolve().parents[1] / 'client.log'
_configured = False


def configure_logging() -> Path:
    """初始化客户端日志，重复调用不会重复挂 handler。"""
    global _configured
    if _configured:
        return LOG_PATH
    _configured = True

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    formatter = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        datefmt='%H:%M:%S',
    )

    try:
        file_handler = logging.FileHandler(LOG_PATH, encoding='utf-8')
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except OSError:
        pass

    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setFormatter(formatter)
    root.addHandler(console_handler)

    print(f'[Flutter Test Studio] 日志文件：{LOG_PATH}', flush=True)
    return LOG_PATH
