# 框架案例运行可视化工具
import logging
import threading

import allure

from frame.core.frame_bean import FrameBean

logger = FrameBean.get_service('logger')

_step_state = threading.local()


def _step_stack() -> list:
    """当前线程里正在执行的步骤栈，用于把日志归到最内层步骤。"""
    stack = getattr(_step_state, 'stack', None)
    if stack is None:
        stack = []
        _step_state.stack = stack
    return stack


def _log_backend():
    """获取底层标准 logging.Logger，兼容 TestLogger 和回退 logger。"""
    return getattr(logger, 'logger', logger)


class _StepLogHandler(logging.Handler):
    """只收集当前最内层 Allure 步骤产生的日志。"""

    def __init__(self, owner: 'FrameAllure'):
        super().__init__()
        self.owner = owner

    def emit(self, record: logging.LogRecord) -> None:
        stack = _step_stack()
        if not stack or stack[-1] is not self.owner:
            return
        try:
            self.owner.messages.append(self.format(record))
        except Exception:  # noqa: BLE001 - 日志不能反过来影响用例执行
            self.handleError(record)


class FrameVisualization:
    def create_visualization(self):
        pass


class FrameAllure:
    """Allure 步骤上下文：自动附带该步骤内的 logger 输出。"""

    def __init__(self, name):
        self.name = name
        self.messages: list[str] = []
        self._handler: _StepLogHandler | None = None
        self._step = None

    def __enter__(self):
        self._step = allure.step(self.name)
        self._step.__enter__()

        self._handler = _StepLogHandler(self)
        self._handler.setFormatter(
            logging.Formatter(
                '%(asctime)s [%(levelname)s] %(message)s',
                datefmt='%H:%M:%S',
            )
        )
        _log_backend().addHandler(self._handler)
        _step_stack().append(self)
        logger.info(f"Step started: {self.name}", suffer='step_start')
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            if exc_type is not None:
                logger.info(f"Step failed: {self.name}", suffer='step_end')
            else:
                logger.info(f"Step passed: {self.name}", suffer='step_end')
            if self.messages:
                try:
                    allure.attach(
                        '\n'.join(self.messages),
                        name='步骤日志',
                        attachment_type=allure.attachment_type.TEXT,
                        extension='log',
                    )
                except Exception:  # noqa: BLE001 - 报告附件失败不能影响用例
                    pass
        finally:
            stack = _step_stack()
            if stack and stack[-1] is self:
                stack.pop()
            if self._handler is not None:
                _log_backend().removeHandler(self._handler)
            if self._step is not None:
                self._step.__exit__(exc_type, exc_val, exc_tb)
        return False


frame = FrameVisualization()
frame.step = FrameAllure
