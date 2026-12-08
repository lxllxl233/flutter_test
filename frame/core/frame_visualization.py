# 框架案例运行可视化工具：把 logger 输出归到对应的执行步骤上
"""把 logger 输出按「步骤」归档进 Allure 报告。

一个「日志窗口」（:class:`LogCapture`）进入时在框架 logger 上挂一个 handler，
把这期间产生的日志收集起来；退出时写成 Allure 文本附件。Allure 的附件会挂到
「当前正在执行的项」上：

* DSL 步骤里进入窗口 -> 附件挂在该步骤下，展开步骤就能看到；
* 前后置（Set up / Tear down）里进入窗口 -> 附件挂在对应的前后置步骤下；
* 没有 Allure 上下文时（手工 ``run_case``）只是收集，不会报错。

同一个线程里窗口可以嵌套，日志只记到最内层窗口，因此嵌套步骤不会串日志。
"""
from __future__ import annotations

import inspect
import logging
import sys
import threading
from functools import wraps
from typing import Any, Callable

import allure

from frame.core.frame_bean import FrameBean

# 步骤日志的展示格式：时间 + 级别 + 内容，够看又不啰嗦
_STEP_LOG_FORMAT = '%(asctime)s [%(levelname)s] %(message)s'
_STEP_LOG_DATE_FORMAT = '%H:%M:%S'
_ATTACHMENT_NAME = '步骤日志'

_scope_state = threading.local()


def _framework_logger():
    """框架日志服务；还没初始化时退化为标准 logging，避免导入即报错。"""
    try:
        return FrameBean.get_service('logger')
    except KeyError:
        from frame.core.frame_log import get_logger
        return get_logger()


def _backend_logger() -> logging.Logger:
    """拿到真正承载 handler 的标准 ``logging.Logger``。

    ``TestLogger`` 只是一层包装，handler 要挂在它的 ``logger`` 上；
    配置阶段还没就绪时 ``get_logger()`` 会退化为标准 logger，也兼容。
    """
    framework = _framework_logger()
    return getattr(framework, 'logger', framework)


def _log(message: str, suffer: str | None = None) -> None:
    """写框架日志；``suffer`` 只有 ``TestLogger`` 认，用于客户端可视化。"""
    framework = _framework_logger()
    if suffer is not None and getattr(framework, 'logger', None) is not None:
        framework.info(message, suffer=suffer)
    else:
        framework.info(message)


def _scope_stack() -> list:
    """当前线程里正在收集日志的窗口栈。"""
    stack = getattr(_scope_state, 'stack', None)
    if stack is None:
        stack = []
        _scope_state.stack = stack
    return stack


class _ScopeLogHandler(logging.Handler):
    """只把日志记到当前线程最内层窗口上。"""

    def __init__(self, owner: 'LogCapture'):
        super().__init__()
        self.owner = owner

    def emit(self, record: logging.LogRecord) -> None:
        stack = _scope_stack()
        if not stack or stack[-1] is not self.owner:
            return
        try:
            self.owner.messages.append(self.format(record))
        except Exception:  # noqa: BLE001 - 日志不能反过来影响用例执行
            self.handleError(record)


class LogCapture:
    """一段执行过程的日志窗口，结束时把日志写成 Allure 附件。"""

    def __init__(self, name: str, attachment: str = _ATTACHMENT_NAME):
        self.name = name
        self.attachment = attachment
        self.messages: list[str] = []
        self._handler: _ScopeLogHandler | None = None
        self._sink: logging.Logger | None = None
        self._started = False
        self._finished = False

    def __enter__(self) -> 'LogCapture':
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        self.finish()
        return False

    def start(self) -> 'LogCapture':
        if self._started:
            return self
        self._started = True
        self._sink = _backend_logger()
        self._handler = _ScopeLogHandler(self)
        self._handler.setFormatter(
            logging.Formatter(_STEP_LOG_FORMAT, datefmt=_STEP_LOG_DATE_FORMAT)
        )
        self._sink.addHandler(self._handler)
        _scope_stack().append(self)
        return self

    def finish(self) -> None:
        """结束收集并把日志写成附件；重复调用是安全的。"""
        if self._finished or not self._started:
            return
        self._finished = True
        try:
            self._attach()
        finally:
            stack = _scope_stack()
            if stack and stack[-1] is self:
                stack.pop()
            elif self in stack:
                stack.remove(self)
            if self._handler is not None and self._sink is not None:
                self._sink.removeHandler(self._handler)
                self._handler.close()
            self._handler = None

    def _attach(self) -> None:
        if not self.messages:
            return
        try:
            allure.attach(
                '\n'.join(self.messages),
                name=self.attachment,
                attachment_type=allure.attachment_type.TEXT,
                extension='log',
            )
        except Exception:  # noqa: BLE001 - 报告附件失败不能影响用例
            pass


class FrameVisualization:
    def create_visualization(self):
        pass


class FrameAllure:
    """Allure 步骤上下文：自动附带该步骤内的 logger 输出。"""

    def __init__(self, name: str):
        self.name = name
        self._capture = LogCapture(name)
        self._step = None

    @property
    def messages(self) -> list[str]:
        """该步骤收集到的日志（只读，便于调试）。"""
        return self._capture.messages

    def __enter__(self):
        self._step = allure.step(self.name)
        self._step.__enter__()
        try:
            self._capture.start()
        except BaseException:
            self._step.__exit__(*sys.exc_info())
            raise
        _log(f'Step started: {self.name}', 'step_start')
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            state = 'failed' if exc_type is not None else 'passed'
            _log(f'Step {state}: {self.name}', 'step_end')
            # 附件要在步骤还开着的时候写，这样才会挂到这一步上
            self._capture.finish()
        finally:
            if self._step is not None:
                self._step.__exit__(exc_type, exc_val, exc_tb)
        return False


def step_logged_fixture(func: Callable[..., Any], name: str | None = None):
    """给 pytest 夹具套一层日志窗口。

    yield 之前（前置）和 yield 之后（后置）各收集一次，分别挂到 Allure 的
    Set up / Tear down 步骤上；普通函数夹具只在执行期间收集一次。
    """
    label = name or getattr(func, '__name__', '前后置')

    if inspect.isgeneratorfunction(func):

        @wraps(func)
        def wrapper(*args, **kwargs):
            generator = func(*args, **kwargs)
            with LogCapture(label):
                try:
                    value = next(generator)
                except StopIteration as exc:
                    raise RuntimeError(
                        f'前后置「{label}」是生成器但没有 yield 任何值'
                    ) from exc
            try:
                yield value
            finally:
                with LogCapture(label):
                    try:
                        next(generator)
                    except StopIteration:
                        pass

        return wrapper

    @wraps(func)
    def wrapper(*args, **kwargs):
        with LogCapture(label):
            return func(*args, **kwargs)

    return wrapper


frame = FrameVisualization()
frame.step = FrameAllure
