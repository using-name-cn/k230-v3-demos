# -*- coding: utf-8 -*-
"""
test_protocol.py —— 离线验证 k230.py 的 raw REPL 协议实现

不接开发板，用一个假串口精确复现 MicroPython raw REPL 的时序：
    收到 Ctrl-A            -> "raw REPL; CTRL-B to exit\r\n>"
    收到 <code> + Ctrl-D   -> "OK" + stdout + \x04 + stderr + "\x04>"

运行：python tests\test_protocol.py
"""

import os
import sys
import traceback

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))

from k230 import K230, CTRL_A, CTRL_B, CTRL_C, CTRL_D  # noqa: E402


class FakeSerial:
    """最小化的串口替身：实现 raw REPL 状态机"""

    def __init__(self):
        self.rx = bytearray()      # 待读取（设备 -> 主机）
        self.cmd = bytearray()     # 已写入（主机 -> 设备）
        self.dtr = False
        self.rts = False
        self._pending = False

    # --- pyserial 接口 ---
    @property
    def in_waiting(self):
        return len(self.rx)

    def read(self, n=1):
        data = bytes(self.rx[:n])
        del self.rx[:n]
        return data

    def write(self, data):
        if isinstance(data, str):
            data = data.encode()
        for b in data:
            self._feed(b)
        return len(data)

    def reset_input_buffer(self):
        self.rx.clear()

    def close(self):
        pass

    # --- 状态机 ---
    def _emit(self, data):
        if isinstance(data, str):
            data = data.encode()
        self.rx.extend(data)

    def _feed(self, byte):
        b = bytes([byte])

        if b == CTRL_A:
            self.cmd.clear()
            self._emit(b"raw REPL; CTRL-B to exit\r\n>")
            return

        if b == CTRL_C:
            self.cmd.clear()
            return

        if b == CTRL_B:
            self.cmd.clear()
            self._emit(b"nice REPL\r\n>>> ")
            return

        if b == CTRL_D and self._pending:
            # 执行已累积的代码
            code = self.cmd.decode("utf-8", "replace")
            self.cmd.clear()
            self._pending = False
            self._run(code)
            return

        if b == b"\r" and not self.cmd:
            # 命令行回车，忽略
            return

        self.cmd.extend(b)
        if self.cmd.endswith(b"\x04"):
            # 代码结束于 Ctrl-D
            self.cmd = self.cmd[:-1]
            self._pending = True
            # 紧接着再喂一个 Ctrl-D 才执行（对齐真实时序：code + \x04 一次性到达）
            self._run(self.cmd.decode("utf-8", "replace"))
            self.cmd.clear()
            self._pending = False

    def _run(self, code):
        import io
        import contextlib

        buf = io.StringIO()
        err = io.StringIO()
        ns = {}
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
                try:
                    # 先按表达式求值，失败再按语句执行
                    try:
                        val = eval(compile(code, "<dev>", "eval"), ns)
                        if val is not None:
                            print(repr(val))
                    except SyntaxError:
                        exec(compile(code, "<dev>", "exec"), ns)
                except BaseException:
                    traceback.print_exc(file=err)
        except BaseException:
            traceback.print_exc(file=err)

        out = buf.getvalue().replace("\n", "\r\n").encode()
        errb = err.getvalue().replace("\n", "\r\n").encode()

        self._emit(b"OK")
        self._emit(out)
        self._emit(b"\x04")
        self._emit(errb)
        self._emit(b"\x04>")


def new_dev():
    return K230("FAKE", _ser=FakeSerial())


def check(name, cond, extra=""):
    status = "PASS" if cond else "FAIL"
    print(f"  [{status}] {name}" + (f"  {extra}" if extra and not cond else ""))
    return cond


def main():
    ok = True

    print("1) 进入 raw REPL")
    dev = new_dev()
    dev.enter_raw_repl()
    ok &= check("enter_raw_repl 不抛异常", True)

    print("2) 普通 print")
    dev = new_dev()
    out, err = dev.exec("print('hello')")
    ok &= check("stdout 正确", out == b"hello\r\n", repr(out))
    ok &= check("stderr 为空", err == b"", repr(err))

    print("3) 表达式自动打印")
    dev = new_dev()
    out, err = dev.exec("1+1")
    ok &= check("表达式结果", out == b"2\r\n", repr(out))

    print("4) 异常走到 stderr")
    dev = new_dev()
    out, err = dev.exec("raise ValueError('boom')")
    ok &= check("stderr 含 ValueError", b"ValueError" in err, repr(err))
    ok &= check("stdout 为空", out == b"", repr(out))

    print("5) 连续两次 exec（验证提示符被完整消费）")
    dev = new_dev()
    o1, e1 = dev.exec("print('a')")
    o2, e2 = dev.exec("print('b')")
    ok &= check("第一次", o1 == b"a\r\n", repr(o1))
    ok &= check("第二次不被污染", o2 == b"b\r\n", repr(o2))

    print("6) 多行代码")
    dev = new_dev()
    out, err = dev.exec("for i in range(3):\n    print(i)\n")
    ok &= check("多行输出", out == b"0\r\n1\r\n2\r\n", repr(out))

    print("7) 无输出代码")
    dev = new_dev()
    out, err = dev.exec("x = 1")
    ok &= check("空输出", out == b"" and err == b"", repr((out, err)))

    print()
    print("RESULT:", "ALL PASS" if ok else "SOME FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
