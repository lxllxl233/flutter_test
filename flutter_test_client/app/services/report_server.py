"""为 Allure 报告提供本地 HTTP 服务。

Allure 报告通过 fetch 读取 widgets/data 下的 JSON，直接用 file:// 打开时
Chromium 会拦截这些请求，页面停留在空白或加载中。这里用仅监听 127.0.0.1
的轻量服务把报告目录挂载到 localhost。
"""
from __future__ import annotations

import atexit
import logging
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

logger = logging.getLogger('flutter_test_client.report_server')


class _ReportHandler(SimpleHTTPRequestHandler):
    """报告静态文件处理器，不向控制台输出每个请求。"""

    def log_message(self, format: str, *args: object) -> None:
        logger.info('http %s %s', self.command, self.path)


class _ReportHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class ReportServer:
    """把一个 Allure 报告目录挂载到随机 localhost 端口。"""

    def __init__(self, report_dir: Path) -> None:
        self.report_dir = report_dir.resolve()
        logger.info('server: starting report_dir=%s', self.report_dir)
        self.server = _ReportHTTPServer(
            ('127.0.0.1', 0),
            partial(_ReportHandler, directory=str(self.report_dir)),
        )
        self.url = f'http://127.0.0.1:{self.server.server_port}/index.html'
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            name='allure-report-server',
            daemon=True,
        )
        self.thread.start()
        logger.info('server: listening url=%s', self.url)

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


_servers: dict[Path, ReportServer] = {}
_lock = threading.Lock()


def report_url(report_dir: Path) -> str:
    """返回报告目录的 localhost 地址；同一个目录复用服务。"""
    report_dir = report_dir.resolve()
    if not (report_dir / 'index.html').is_file():
        raise FileNotFoundError(f'Allure 报告不存在：{report_dir / "index.html"}')
    with _lock:
        server = _servers.get(report_dir)
        if server is None:
            server = ReportServer(report_dir)
            _servers[report_dir] = server
        return server.url


def close_report_servers() -> None:
    """关闭所有本地报告服务。"""
    with _lock:
        servers = list(_servers.values())
        _servers.clear()
    for server in servers:
        try:
            server.close()
        except OSError:
            pass


atexit.register(close_report_servers)
