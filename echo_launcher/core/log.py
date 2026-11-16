"""日志：同时输出到文件与 UI 控制台（线程安全队列）。"""
from __future__ import annotations

import logging
import os
import queue
import threading
from typing import Callable, List, Optional

_LEVEL_STYLE = {
    "ERROR": "error",
    "WARNING": "warn",
    "INFO": "info",
    "DEBUG": "debug",
}


class QueueHandler(logging.Handler):
    """把日志推到队列，UI 线程定时取走显示（避免子线程直接操作 UI）。"""

    def __init__(self, q: "queue.Queue"):
        super().__init__()
        self.q = q
        self.dropped = 0        # 队列满时丢弃的条数（给 UI 提示用）

    def emit(self, record: logging.LogRecord) -> None:
        """**绝不阻塞**。

        ⚠ 原来这里是 `self.q.put(...)`（无 timeout）：队列 maxsize=5000 写满后
        emit **永久阻塞**。GUI 有 QTimer 抽干所以平时看不出来，但一旦 UI 卡住/
        main_cli 那种没有事件循环的场景，日志一满写日志的线程就死在那儿 ——
        实测 3 秒 join 不返回，整个进程卡死。

        日志已经同时写进 launcher.log（FileHandler），UI 队列只是"顺带显示"，
        丢几条完全不影响可追溯性，所以满了就丢新的、记个计数。
        """
        try:
            self.q.put_nowait((record.getMessage(),
                               _LEVEL_STYLE.get(record.levelname, "info")))
        except queue.Full:
            self.dropped += 1
        except Exception:
            pass


class LogBus:
    def __init__(self, log_dir: str):
        os.makedirs(log_dir, exist_ok=True)
        self.queue: "queue.Queue" = queue.Queue(maxsize=5000)
        self.logger = logging.getLogger("echo_launcher")
        self.logger.setLevel(logging.DEBUG)
        self.logger.handlers.clear()
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%H:%M:%S")
        fh = logging.FileHandler(os.path.join(log_dir, "launcher.log"), encoding="utf-8")
        fh.setFormatter(fmt)
        self.logger.addHandler(fh)
        self.logger.addHandler(QueueHandler(self.queue))
        self._subs: List[Callable[[str, str], None]] = []
        self._lock = threading.Lock()

    def subscribe(self, fn: Callable[[str, str], None]) -> None:
        with self._lock:
            self._subs.append(fn)

    def push(self, text: str, level: str = "info") -> None:
        """外部（比如子线程）直接推一条 UI 消息。"""
        with self._lock:
            subs = list(self._subs)
        for fn in subs:
            try:
                fn(text, level)
            except Exception:
                pass

    def drain(self, max_items: int = 200) -> list:
        """UI 线程调用，取走积压消息。"""
        out = []
        for _ in range(max_items):
            try:
                out.append(self.queue.get_nowait())
            except queue.Empty:
                break
        return out

    # 便捷方法
    def info(self, msg: str) -> None:
        self.logger.info(msg)

    def warn(self, msg: str) -> None:
        self.logger.warning(msg)

    def error(self, msg: str) -> None:
        self.logger.error(msg)

    def debug(self, msg: str) -> None:
        self.logger.debug(msg)


_BUS: Optional[LogBus] = None


def get_log(base_dir: Optional[str] = None) -> LogBus:
    global _BUS
    if _BUS is None:
        if base_dir is None:
            from .. import BASE_DIR
            base_dir = BASE_DIR
        _BUS = LogBus(os.path.join(base_dir, "logs"))
    return _BUS
