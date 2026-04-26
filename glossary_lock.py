import os
from contextlib import contextmanager


def _is_process_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _read_lock_pid(lock_path):
    try:
        with open(lock_path, "r", encoding="utf-8") as file_obj:
            raw_text = file_obj.read().strip()
    except OSError:
        return None
    if not raw_text:
        return None
    try:
        return int(raw_text.splitlines()[0].strip())
    except ValueError:
        return None


def _write_lock(lock_path):
    lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    with os.fdopen(lock_fd, "w", encoding="utf-8") as file_obj:
        file_obj.write(str(os.getpid()))


def acquire_single_instance_lock(lock_path):
    try:
        _write_lock(lock_path)
        return
    except FileExistsError:
        existing_pid = _read_lock_pid(lock_path)
        if _is_process_alive(existing_pid):
            raise RuntimeError(
                f"检测到同类任务仍在运行（PID={existing_pid}），请等待结束后再重试。"
            )
        try:
            os.remove(lock_path)
        except FileNotFoundError:
            pass
        except OSError as error:
            raise RuntimeError(f"无法清理过期锁文件: {lock_path}") from error
        _write_lock(lock_path)


@contextmanager
def single_instance(lock_path):
    lock_path = os.path.abspath(lock_path)
    acquire_single_instance_lock(lock_path)
    try:
        yield
    finally:
        try:
            os.remove(lock_path)
        except FileNotFoundError:
            pass
