# -*- coding: utf-8 -*-
"""日志劫持桥接层：捕获 stderr/stdout 转发到 Qt Signal。"""

import re
import sys


class StderrRedirector:
    """劫持 sys.stderr，解析 [LEVEL] 前缀后通过回调转发。"""

    _LEVEL_PATTERN = re.compile(r"^\[(INFO|WARN|ERROR)]\s*")

    def __init__(self, callback):
        self._callback = callback
        self._original = sys.stderr

    def write(self, text):
        if self._original:
            self._original.write(text)
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            level = "INFO"
            match = self._LEVEL_PATTERN.match(line)
            if match:
                level = match.group(1)
                line = line[match.end():]
            self._callback(level, line)

    def flush(self):
        if self._original:
            self._original.flush()

    @property
    def encoding(self):
        return getattr(self._original, "encoding", "utf-8")


class StdoutCapture:
    """捕获 sys.stdout，收集输出文本并通过回调转发。"""

    def __init__(self, callback=None):
        self._callback = callback
        self._original = sys.stdout

    def write(self, text):
        if self._original:
            self._original.write(text)
        if self._callback and text.strip():
            self._callback(text)

    def flush(self):
        if self._original:
            self._original.flush()

    @property
    def encoding(self):
        return getattr(self._original, "encoding", "utf-8")


class OutputRedirector:
    """上下文管理器：线程内安装/恢复 stderr 和 stdout 重定向。"""

    def __init__(self, log_callback, stdout_callback=None):
        self._stderr_redirector = StderrRedirector(log_callback)
        self._stdout_capture = StdoutCapture(stdout_callback)
        self._old_stderr = None
        self._old_stdout = None

    def __enter__(self):
        self._old_stderr = sys.stderr
        self._old_stdout = sys.stdout
        sys.stderr = self._stderr_redirector
        sys.stdout = self._stdout_capture
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        sys.stderr = self._old_stderr
        sys.stdout = self._old_stdout
        return False
