# -*- coding: utf-8 -*-
"""
k230_gui.py —— K230 图形控制台（零安装：只用 Python 自带的 tkinter + 已有的 pyserial）

存在的理由：
    官方 CanMV IDE 是未签名 exe，被本机 Smart App Control 拦截，无法安装。
    本程序是纯 Python，不需要安装任何 exe，也不会被代码完整性策略拦。

功能：
    · 自动/手动选择串口并连接
    · 一键运行自检 / 摄像头例程 / 任意本地 .py
    · 实时日志
    · 停止正在运行的脚本（发 Ctrl-C）
    · 上传文件、设为开机 main.py、软复位、列目录

启动：
    python k230_gui.py
"""

import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from k230 import K230, find_port, CTRL_C, CTRL_D, list_ports  # noqa: E402

EXAMPLES = os.path.join(HERE, "examples")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("K230 控制台 —— 免安装版")
        self.geometry("920x640")
        self.minsize(760, 520)

        self.dev = None
        self.worker = None
        self.logq = queue.Queue()
        self.busy = False

        self._build_ui()
        self.refresh_ports()
        self.after(80, self._drain_log)

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        pad = dict(padx=6, pady=4)

        # --- 连接区 ---------------------------------------------------
        top = ttk.LabelFrame(self, text="连接")
        top.pack(fill="x", **pad)

        ttk.Label(top, text="串口").grid(row=0, column=0, sticky="w", padx=4, pady=6)
        self.port_var = tk.StringVar()
        self.port_cb = ttk.Combobox(top, textvariable=self.port_var, width=28, state="readonly")
        self.port_cb.grid(row=0, column=1, padx=4)

        self.btn_refresh = ttk.Button(top, text="刷新", command=self.refresh_ports)
        self.btn_refresh.grid(row=0, column=2, padx=4)
        self.btn_connect = ttk.Button(top, text="连接", command=self.toggle_connect)
        self.btn_connect.grid(row=0, column=3, padx=4)

        self.status = tk.StringVar(value="未连接")
        self.status_lbl = tk.Label(top, textvariable=self.status, fg="#b00", anchor="w")
        self.status_lbl.grid(row=0, column=4, sticky="w", padx=8)

        # --- 操作区 ---------------------------------------------------
        mid = ttk.LabelFrame(self, text="操作")
        mid.pack(fill="x", **pad)

        self.btn_hello = ttk.Button(mid, text="① 自检", command=lambda: self.run_example("00_hello.py"))
        self.btn_cam = ttk.Button(mid, text="② 摄像头 → HDMI", command=lambda: self.run_example("01_camera_hdmi.py"))
        self.btn_open = ttk.Button(mid, text="运行本地脚本…", command=self.pick_and_run)
        self.btn_stop = ttk.Button(mid, text="■ 停止", command=self.stop_script)
        self.btn_upload = ttk.Button(mid, text="上传到 /sdcard", command=self.pick_and_upload)
        self.btn_main = ttk.Button(mid, text="设为开机 main.py", command=self.set_main)
        self.btn_ls = ttk.Button(mid, text="列出 /sdcard", command=self.list_sdcard)
        self.btn_reset = ttk.Button(mid, text="软复位", command=self.soft_reset)

        for i, b in enumerate([self.btn_hello, self.btn_cam, self.btn_open, self.btn_stop,
                               self.btn_upload, self.btn_main, self.btn_ls, self.btn_reset]):
            b.grid(row=0, column=i, padx=4, pady=8, sticky="ew")
            mid.columnconfigure(i, weight=1)

        # --- 日志区 ---------------------------------------------------
        low = ttk.LabelFrame(self, text="日志")
        low.pack(fill="both", expand=True, **pad)
        self.log = ScrolledText(low, height=20, wrap="word", font=("Consolas", 10))
        self.log.pack(fill="both", expand=True, padx=4, pady=4)
        self.log.configure(state="disabled")

        # --- 底部 -----------------------------------------------------
        bar = ttk.Frame(self)
        bar.pack(fill="x", **pad)
        ttk.Button(bar, text="清空日志", command=self.clear_log).pack(side="right")
        ttk.Label(bar, foreground="#666",
                  text="提示：板子需用数据线直连主机；串口被其它软件占用时无法连接").pack(side="left")

        self._update_buttons()

    # ---------------------------------------------------------------- log
    def write_log(self, text):
        self.logq.put(text)

    def _drain_log(self):
        try:
            while True:
                chunk = self.logq.get_nowait()
                self.log.configure(state="normal")
                self.log.insert("end", chunk)
                self.log.see("end")
                self.log.configure(state="disabled")
        except queue.Empty:
            pass
        self.after(80, self._drain_log)

    def clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    # -------------------------------------------------------------- state
    def _update_buttons(self):
        connected = self.dev is not None
        state = "normal" if connected and not self.busy else "disabled"
        for b in (self.btn_hello, self.btn_cam, self.btn_open, self.btn_upload,
                  self.btn_main, self.btn_ls, self.btn_reset):
            b.configure(state=state)
        self.btn_stop.configure(state="normal" if connected and self.busy else "disabled")
        self.btn_connect.configure(text="断开" if connected else "连接")

    def _set_status(self, text, ok):
        self.status.set(text)
        self.status_lbl.configure(fg="#080" if ok else "#b00")

    # -------------------------------------------------------------- ports
    def refresh_ports(self):
        ports = list(list_ports.comports())
        items = []
        for p in ports:
            vid = f"{p.vid:04x}" if p.vid is not None else "----"
            pid = f"{p.pid:04x}" if p.pid is not None else "----"
            tag = "  ← K230" if (p.vid == 0x1209 and p.pid == 0xABD1) else ""
            items.append(f"{p.device}  [{vid}:{pid}]{tag}")
        self.port_cb["values"] = items

        auto = find_port()
        if auto:
            for it in items:
                if it.startswith(auto):
                    self.port_var.set(it)
                    break
        elif items and not self.port_var.get():
            self.port_var.set(items[0])

        if not items:
            self.write_log(">> 未发现串口。请确认：数据线 / 已上电 / 直连主机。\n")

    def _selected_port(self):
        v = self.port_var.get()
        return v.split("  ")[0] if v else None

    # ----------------------------------------------------------- connect
    def toggle_connect(self):
        if self.dev:
            self._do_disconnect()
        else:
            port = self._selected_port()
            if not port:
                messagebox.showwarning("没有串口", "未选择串口。请先连接开发板并点「刷新」。")
                return
            self.busy = True
            self._update_buttons()
            self._set_status("连接中…", False)
            threading.Thread(target=self._connect_worker, args=(port,), daemon=True).start()

    def _connect_worker(self, port):
        try:
            dev = K230(port)
            dev.enter_raw_repl()
            out, err = dev.exec_raw("import sys\nprint(sys.version)\nprint(sys.platform)\n", timeout=10)
            dev.exit_raw_repl()
            self.dev = dev
            info = out.decode("utf-8", "replace").strip()
            self.write_log(f">> 已连接 {port}\n{info}\n")
            self.after(0, lambda: self._set_status(f"已连接 {port}", True))
        except Exception as e:
            self.write_log(f"!! 连接失败：{e}\n")
            self.after(0, lambda: self._set_status("未连接", False))
        finally:
            self.busy = False
            self.after(0, self._update_buttons)

    def _do_disconnect(self):
        try:
            self.dev.close()
        except Exception:
            pass
        self.dev = None
        self._set_status("未连接", False)
        self.write_log(">> 已断开\n")
        self._update_buttons()

    # -------------------------------------------------------------- tasks
    def _run_task(self, fn, label):
        if not self.dev:
            return
        if self.busy:
            messagebox.showinfo("忙", "上一个操作还在执行，请先点「停止」。")
            return
        self.busy = True
        self._update_buttons()
        self.write_log(f"\n===== {label} =====\n")
        threading.Thread(target=self._task_worker, args=(fn,), daemon=True).start()

    def _task_worker(self, fn):
        try:
            fn(self.dev)
        except Exception as e:
            self.write_log(f"!! {e}\n")
        finally:
            self.busy = False
            self.after(0, self._update_buttons)

    def run_example(self, name):
        path = os.path.join(EXAMPLES, name)
        if not os.path.isfile(path):
            messagebox.showerror("找不到文件", path)
            return
        self._run_file(path)

    def run_local(self, path):
        self._run_file(path)

    def _run_file(self, path):
        def job(dev):
            self.write_log(f">> 运行 {os.path.basename(path)}\n")
            out, err = dev.exec_file(path, timeout=3600)
            if out:
                self.write_log(out.decode("utf-8", "replace"))
            if err.strip():
                self.write_log("!! 板端错误：\n" + err.decode("utf-8", "replace"))
            self.write_log(">> 脚本结束\n")
        self._run_task(job, "运行脚本")

    def pick_and_run(self):
        path = filedialog.askopenfilename(
            title="选择要在 K230 上运行的 .py",
            initialdir=EXAMPLES,
            filetypes=[("Python", "*.py"), ("所有文件", "*.*")],
        )
        if path:
            self.run_local(path)

    def stop_script(self):
        if not self.dev:
            return
        try:
            self.dev.ser.write(CTRL_C)
            time.sleep(0.05)
            self.dev.ser.write(CTRL_C)
            self.write_log(">> 已发送停止信号 (Ctrl-C)\n")
        except Exception as e:
            self.write_log(f"!! 停止失败：{e}\n")

    def pick_and_upload(self):
        path = filedialog.askopenfilename(title="选择要上传的文件",
                                          filetypes=[("Python", "*.py"), ("所有文件", "*.*")])
        if not path:
            return
        remote = "/sdcard/" + os.path.basename(path)

        def job(dev):
            self.write_log(f">> 上传 {os.path.basename(path)} → {remote}\n")
            dev.upload(path, remote)
            self.write_log(">> 上传完成\n")
        self._run_task(job, "上传文件")

    def set_main(self):
        path = filedialog.askopenfilename(title="选择要作为开机运行的脚本",
                                          filetypes=[("Python", "*.py")])
        if not path:
            return

        def job(dev):
            self.write_log(">> 写入 /sdcard/main.py\n")
            dev.upload(path, "/sdcard/main.py")
            self.write_log(">> 完成。软复位后自动运行。\n")
        self._run_task(job, "设为开机脚本")

    def list_sdcard(self):
        def job(dev):
            code = (
                "import os\n"
                "for n in sorted(os.listdir('/sdcard')):\n"
                "    try:\n"
                "        print('%-30s %8d' % (n, os.stat('/sdcard/'+n)[6]))\n"
                "    except Exception:\n"
                "        print(n)\n"
            )
            out, err = dev.exec(code, timeout=20)
            self.write_log(out.decode("utf-8", "replace"))
        self._run_task(job, "列出 /sdcard")

    def soft_reset(self):
        def job(dev):
            dev.enter_raw_repl()
            dev.soft_reset()
            self.write_log(">> 已软复位\n")
        self._run_task(job, "软复位")


if __name__ == "__main__":
    try:
        app = App()
        app.mainloop()
    except Exception as e:
        print(f"启动失败：{e}")
        raise
