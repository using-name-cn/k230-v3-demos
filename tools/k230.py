#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
k230.py —— 不依赖 CanMV IDE 的 K230 串口工具（纯 Python + pyserial）

为什么存在：
    本机启用了 Smart App Control，未签名的 exe（CanMV IDE 安装包）被系统拦截。
    本工具只用 pyserial 走标准 MicroPython raw REPL，纯 Python 代码，不受代码完整性策略影响。

用法：
    python k230.py ports                 # 列出串口，标注哪个是 K230 (1209:abd1)
    python k230.py info                  # 打印板子信息（固件版本、内存、文件系统）
    python k230.py run  examples/hello.py
    python k230.py exec "print('hi')"
    python k230.py repl                  # 交互式 REPL（Ctrl-] 退出）
    python k230.py ls /sdcard
    python k230.py push local.py /sdcard/local.py
    python k230.py pull /sdcard/main.py ./main.py
    python k230.py reset                 # 软复位（Ctrl-D）
    python k230.py monitor               # 只读串口输出（跑板子上已有的 main.py）

全局参数：
    --port COM5      手动指定串口（默认自动找 1209:abd1）
    --baud 115200    波特率（CanMV K230 USB CDC 通常忽略此项，保留兼容）
"""

import argparse
import base64
import glob
import os
import sys
import time

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    sys.exit("缺少 pyserial：请先运行  python -m pip install pyserial")

# CanMV K230 的 USB CDC 标识（固件启动后出现，这才是 REPL）
K230_VID = 0x1209
K230_PID = 0xABD1

# 板上 UART 桥接芯片 CH342（1a86:55d2）——双串口，但不是 REPL，自动发现时要排除
CH342_IDS = (0x1A86, 0x55D2)

CTRL_A = b"\x01"
CTRL_B = b"\x02"
CTRL_C = b"\x03"
CTRL_D = b"\x04"


# --------------------------------------------------------------------------- #
# 串口发现
# --------------------------------------------------------------------------- #
def find_port(explicit=None, verbose=False):
    if explicit:
        return explicit

    ports = list(list_ports.comports())
    if verbose:
        for p in ports:
            vid = f"{p.vid:04x}" if p.vid is not None else "----"
            pid = f"{p.pid:04x}" if p.pid is not None else "----"
            print(f"  {p.device:<8} {vid}:{pid}  {p.description}")

    # 1) 精确匹配 1209:abd1（CanMV 固件启动后才出现，这才是 REPL）
    for p in ports:
        if p.vid == K230_VID and p.pid == K230_PID:
            return p.device

    # 2) 退而求其次：描述里带 USB 串口特征，但要排除板载 UART 桥
    #    CH342（1a86:55d2）只是桥接芯片，不是 REPL，误连只会一直超时
    for p in ports:
        if (p.vid, p.pid) == CH342_IDS:
            continue
        desc = (p.description or "").lower()
        if "usb serial" in desc or "usb 串行" in desc or "cdc" in desc:
            return p.device

    # 3) 只有唯一一个串口、且不是 CH342 才用它
    if len(ports) == 1 and (ports[0].vid, ports[0].pid) != CH342_IDS:
        return ports[0].device

    return None


def cmd_ports(args):
    ports = list(list_ports.comports())
    if not ports:
        print("没有发现任何串口。请检查：")
        print("  1. USB 线是数据线（不是纯充电线）")
        print("  2. 板子已上电（电源灯亮）")
        print("  3. 换一个 USB 口，直连主机而不是经过 Hub")
        return 1

    print(f"{'端口':<8} {'VID:PID':<10} 描述")
    print("-" * 60)
    for p in ports:
        vid = f"{p.vid:04x}" if p.vid is not None else "----"
        pid = f"{p.pid:04x}" if p.pid is not None else "----"
        if (p.vid, p.pid) == (K230_VID, K230_PID):
            mark = "  <== K230 REPL（用这个）"
        elif (p.vid, p.pid) == CH342_IDS:
            mark = "  (板载 UART 桥，不是 REPL)"
        else:
            mark = ""
        print(f"{p.device:<8} {vid}:{pid:<9} {p.description}{mark}")

    if not any((p.vid, p.pid) == (K230_VID, K230_PID) for p in ports):
        print()
        print("提示：没有发现 1209:abd1。若板子已上电但只有 CH342，说明固件没起来")
        print("      （常见原因：TF 卡没插 / 卡里没有固件）。")
    return 0


# --------------------------------------------------------------------------- #
# raw REPL 协议
# --------------------------------------------------------------------------- #
class K230:
    def __init__(self, port, baud=115200, timeout=0.15, debug=False, _ser=None):
        self.port_name = port
        self.debug = debug
        self._buf = bytearray()   # 内部接收缓冲，避免分片/粘包丢数据
        if _ser is not None:
            # 测试注入：任何满足 read/write/in_waiting/reset_input_buffer 的对象
            self.ser = _ser
            return
        self.ser = serial.Serial(
            port=port,
            baudrate=baud,
            timeout=timeout,
            write_timeout=5,
            # 关键：K230 的 CDC，打开时不要拉 DTR/RTS，否则部分固件会被复位
            dsrdtr=False,
            rtscts=False,
        )
        self.ser.dtr = False
        self.ser.rts = False
        time.sleep(0.2)

    # -- 低层 ------------------------------------------------------------- #
    def _pump(self):
        """把串口里已到达的字节搬进内部缓冲，返回是否有新数据"""
        try:
            n = self.ser.in_waiting
        except Exception:
            n = 0
        if n:
            chunk = self.ser.read(n)
            if self.debug:
                sys.stderr.write(f"[rx] {chunk!r}\n")
            self._buf.extend(chunk)
            return True
        time.sleep(0.002)
        return False

    def read_until(self, terminator, timeout=6.0):
        """读到 terminator 为止（含 terminator），多余字节留在缓冲里"""
        deadline = time.time() + timeout
        while True:
            idx = self._buf.find(terminator)
            if idx >= 0:
                end = idx + len(terminator)
                data = bytes(self._buf[:end])
                del self._buf[:end]
                return data
            if time.time() >= deadline:
                raise TimeoutError(
                    f"等待 {terminator!r} 超时（缓冲 {len(self._buf)} 字节）：{bytes(self._buf[-200:])!r}"
                )
            self._pump()

    def read_output(self):
        """取走当前所有已到达的数据（用于 monitor / repl）"""
        self._pump()
        if self._buf:
            data = bytes(self._buf)
            self._buf.clear()
            return data
        return b""

    def read_ready(self, timeout=6.0):
        """读到 > 提示符为止，返回积累的输出"""
        try:
            return self.read_until(b">", timeout=timeout)
        except TimeoutError:
            data = bytes(self._buf)
            self._buf.clear()
            return data

    # -- 协议 ------------------------------------------------------------- #
    def flush_input(self, settle=0.05):
        time.sleep(settle)
        self._buf.clear()
        try:
            self.ser.reset_input_buffer()
        except Exception:
            pass

    def interrupt(self):
        """打断正在运行的脚本（Ctrl-C ×2）"""
        self.ser.write(CTRL_C)
        time.sleep(0.05)
        self.ser.write(CTRL_C)
        time.sleep(0.15)
        self.flush_input()

    def enter_raw_repl(self, retries=3):
        last = None
        for _ in range(retries):
            try:
                self.interrupt()
                self.ser.write(b"\r" + CTRL_A)
                time.sleep(0.05)
                resp = self.read_until(b">", timeout=3.0)
                if b"raw REPL" in resp:
                    return True
                last = resp
            except TimeoutError as e:
                last = e
        raise RuntimeError(
            "无法进入 raw REPL。常见原因：\n"
            "  a) 板子上的 main.py 死循环占着串口 -> 先按复位键，再重试\n"
            "  b) 串口被别的软件占用（CanMV IDE / 串口助手）-> 全部关掉\n"
            f"  最后一次响应: {last!r}"
        )

    def exit_raw_repl(self):
        self.ser.write(CTRL_B)
        time.sleep(0.1)

    def exec_raw(self, code, timeout=20.0):
        """在 raw REPL 里执行一段代码，返回 (stdout, stderr)

        协议时序（MicroPython raw REPL）：
            发送 <code> + Ctrl-D
            设备回  "OK"
            设备回  <stdout> \x04 <stderr> \x04>
        注意末尾的 \x04> 必须完整消费，否则会污染下一条命令。
        """
        if isinstance(code, str):
            code = code.encode("utf-8")
        self.ser.write(code)
        time.sleep(0.02)
        self.ser.write(CTRL_D)

        # 1) OK
        head = self.read_until(b"OK", timeout=timeout)
        if not head.endswith(b"OK"):
            raise RuntimeError(f"设备未回应 OK，收到: {head[:200]!r}")

        # 2) stdout 直到 \x04
        out = self.read_until(b"\x04", timeout=timeout)[:-1]

        # 3) stderr + 结束符 \x04> 一次性读完（含结尾 '>'）
        tail = self.read_until(b"\x04>", timeout=timeout)
        err = tail[: -len(b"\x04>")]

        return out, err

    # -- 高层 ------------------------------------------------------------- #
    def exec(self, code, timeout=20.0):
        self.enter_raw_repl()
        try:
            return self.exec_raw(code, timeout=timeout)
        finally:
            self.exit_raw_repl()

    def soft_reset(self):
        self.ser.write(CTRL_D)
        time.sleep(0.05)

    def exec_file(self, path, timeout=120.0):
        with open(path, "rb") as f:
            code = f.read()
        return self.exec(code, timeout=timeout)

    def upload(self, local_path, remote_path, chunk=384, timeout=30.0):
        with open(local_path, "rb") as f:
            data = f.read()

        self.enter_raw_repl()
        try:
            # 打开文件
            out, err = self.exec_raw(
                f"f=open({remote_path!r},'wb')", timeout=timeout
            )
            if err.strip():
                raise RuntimeError(f"打开 {remote_path} 失败: {err!r}")

            total = len(data)
            sent = 0
            while sent < total:
                piece = data[sent : sent + chunk]
                b64 = base64.b64encode(piece).decode("ascii")
                code = (
                    "import ubinascii\n"
                    f"f.write(ubinascii.a2b_base64('{b64}'))\n"
                )
                out, err = self.exec_raw(code, timeout=timeout)
                if err.strip():
                    raise RuntimeError(f"写入失败 @ {sent}: {err!r}")
                sent += len(piece)
                if sys.stdout.isatty():
                    pct = sent * 100 // total
                    sys.stdout.write(f"\r  {sent}/{total} bytes ({pct}%)")
                    sys.stdout.flush()

            out, err = self.exec_raw("f.close()", timeout=timeout)
            if err.strip():
                raise RuntimeError(f"关闭文件失败: {err!r}")
            if sys.stdout.isatty():
                sys.stdout.write("\r" + " " * 40 + "\r")
        finally:
            self.exit_raw_repl()

    def download(self, remote_path, local_path, timeout=60.0):
        """分块 base64 读回文件"""
        self.enter_raw_repl()
        try:
            out, err = self.exec_raw(
                f"import ubinascii\n"
                f"f=open({remote_path!r},'rb')\n"
                f"print(len(f.read()))\n"
                f"f.seek(0)",
                timeout=timeout,
            )
            size = int(out.strip() or 0)

            buf = bytearray()
            while len(buf) < size:
                code = (
                    "import ubinascii\n"
                    "print(ubinascii.b2a_base64(f.read(384)).decode().strip())\n"
                )
                out, err = self.exec_raw(code, timeout=timeout)
                line = out.strip().split(b"\n")[-1]
                buf.extend(base64.b64decode(line))

            self.exec_raw("f.close()", timeout=timeout)
            with open(local_path, "wb") as f:
                f.write(buf)
            return len(buf)
        finally:
            self.exit_raw_repl()

    def close(self):
        try:
            self.exit_raw_repl()
        except Exception:
            pass
        try:
            self.ser.close()
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# 命令
# --------------------------------------------------------------------------- #
def connect(args, quiet=False):
    port = find_port(args.port)
    if not port:
        print("找不到 K230 串口。运行  python k230.py ports  查看可用串口。", file=sys.stderr)
        sys.exit(2)
    if not quiet:
        print(f">> 串口 {port}")
    return K230(port, baud=args.baud, debug=args.debug)


def cmd_info(args):
    dev = connect(args)
    try:
        code = """
import sys, gc, os
print('machine :', sys.platform)
print('version :', sys.version)
print('impl    :', sys.implementation)
try:
    import uos
    for m in ('/sdcard', '/data', '/udisk'):
        try:
            st = uos.statvfs(m)
            print('fs %-8s total=%dMB free=%dMB' % (m, st[0]*st[2]//1024//1024, st[0]*st[3]//1024//1024))
        except Exception as e:
            print('fs %-8s -- %s' % (m, e))
except Exception as e:
    print('statvfs fail', e)
gc.collect()
print('mem free:', gc.mem_free())
"""
        out, err = dev.exec(code, timeout=15)
        print(out.decode("utf-8", "replace").rstrip())
        if err.strip():
            print("!! stderr:", err.decode("utf-8", "replace"))
    finally:
        dev.close()


def cmd_exec(args):
    dev = connect(args)
    try:
        out, err = dev.exec(args.code, timeout=args.timeout)
        sys.stdout.write(out.decode("utf-8", "replace"))
        if err.strip():
            sys.stderr.write(err.decode("utf-8", "replace"))
            return 1
    finally:
        dev.close()
    return 0


def cmd_run(args):
    if not os.path.isfile(args.file):
        print(f"文件不存在: {args.file}", file=sys.stderr)
        return 2
    dev = connect(args)
    try:
        out, err = dev.exec_file(args.file, timeout=args.timeout)
        sys.stdout.write(out.decode("utf-8", "replace"))
        if err.strip():
            sys.stderr.write(err.decode("utf-8", "replace"))
            return 1
    finally:
        dev.close()
    return 0


def cmd_ls(args):
    path = args.path or "/sdcard"
    dev = connect(args)
    try:
        code = f"""
import os
p = {path!r}
try:
    for n in sorted(os.listdir(p)):
        full = p + '/' + n
        try:
            st = os.stat(full)
            print('%-28s %8d' % (n, st[6]))
        except Exception:
            print('%s' % n)
except Exception as e:
    print('ERR', e)
"""
        out, err = dev.exec(code, timeout=15)
        sys.stdout.write(out.decode("utf-8", "replace"))
        if err.strip():
            sys.stderr.write(err.decode("utf-8", "replace"))
    finally:
        dev.close()


def cmd_push(args):
    dev = connect(args)
    try:
        print(f">> 上传 {args.local} -> {args.remote}")
        dev.upload(args.local, args.remote)
        out, err = dev.exec(
            f"import os\nprint(os.stat({args.remote!r})[6])", timeout=15
        )
        print(f">> 完成，板端大小 {out.decode().strip()} 字节")
    finally:
        dev.close()


def cmd_pull(args):
    dev = connect(args)
    try:
        print(f">> 下载 {args.remote} -> {args.local}")
        n = dev.download(args.remote, args.local)
        print(f">> 完成，{n} 字节")
    finally:
        dev.close()


def cmd_reset(args):
    dev = connect(args)
    try:
        dev.enter_raw_repl()
        dev.soft_reset()
        time.sleep(0.2)
        print(">> 已发送软复位 (Ctrl-D)")
    finally:
        dev.close()


def cmd_monitor(args):
    dev = connect(args)
    try:
        print(">> 监听串口输出（Ctrl-C 退出）…")
        while True:
            try:
                data = dev.read_output()
                if data:
                    sys.stdout.write(data.decode("utf-8", "replace"))
                    sys.stdout.flush()
                else:
                    time.sleep(0.02)
            except KeyboardInterrupt:
                break
    finally:
        dev.close()


def cmd_repl(args):
    """双向 REPL：串口输出打到屏幕，键盘输入转发给板子。"""
    dev = connect(args)
    print(">> 进入 REPL。Ctrl-] 退出。")

    # Windows 下用 msvcrt 做非阻塞按键读取
    try:
        import msvcrt
        has_kbd = True
    except ImportError:
        has_kbd = False
        print(">> 当前平台不支持非阻塞键盘读取，进入只读监听模式")

    try:
        dev.enter_raw_repl()
        dev.ser.write(CTRL_B)  # 从 raw 回到友好 REPL
        time.sleep(0.2)
        dev.flush_input()

        while True:
            # 1) 板子 -> 屏幕
            data = dev.read_output()
            if data:
                sys.stdout.write(data.decode("utf-8", "replace"))
                sys.stdout.flush()

            # 2) 键盘 -> 板子
            if has_kbd:
                while msvcrt.kbhit():
                    ch = msvcrt.getwch()
                    if ch == "\x1d":  # Ctrl-]
                        print("\n>> 已退出 REPL")
                        return
                    if ch in ("\r", "\n"):
                        dev.ser.write(b"\r\n")
                    elif ch == "\x08":  # 退格
                        dev.ser.write(b"\x08")
                    elif ch in ("\x00", "\xe0"):  # 功能键前缀，吞掉后续码
                        if msvcrt.kbhit():
                            msvcrt.getwch()
                    else:
                        dev.ser.write(ch.encode("utf-8", "replace"))
            else:
                time.sleep(0.02)
    except KeyboardInterrupt:
        pass
    finally:
        dev.close()


def main():
    ap = argparse.ArgumentParser(
        description="K230 串口工具（raw REPL，无需 CanMV IDE）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--port", help="串口号，如 COM5（默认自动检测 1209:abd1）")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--debug", action="store_true", help="打印原始串口收发字节")
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("ports", help="列出串口").set_defaults(func=cmd_ports)
    sub.add_parser("info", help="板子信息").set_defaults(func=cmd_info)

    p = sub.add_parser("exec", help="执行一行/一段代码")
    p.add_argument("code")
    p.add_argument("--timeout", type=float, default=20.0)
    p.set_defaults(func=cmd_exec)

    p = sub.add_parser("run", help="在板子上运行本地 .py")
    p.add_argument("file")
    p.add_argument("--timeout", type=float, default=120.0)
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("ls", help="列板端目录")
    p.add_argument("path", nargs="?")
    p.set_defaults(func=cmd_ls)

    p = sub.add_parser("push", help="上传文件")
    p.add_argument("local")
    p.add_argument("remote")
    p.set_defaults(func=cmd_push)

    p = sub.add_parser("pull", help="下载文件")
    p.add_argument("remote")
    p.add_argument("local")
    p.set_defaults(func=cmd_pull)

    sub.add_parser("reset", help="软复位").set_defaults(func=cmd_reset)
    sub.add_parser("monitor", help="监听输出").set_defaults(func=cmd_monitor)
    sub.add_parser("repl", help="交互 REPL").set_defaults(func=cmd_repl)

    args = ap.parse_args()
    if not getattr(args, "func", None):
        ap.print_help()
        return 0
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
