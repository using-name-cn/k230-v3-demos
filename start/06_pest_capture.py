# 06_pest_capture.py —— 阶段 0：害虫诱捕「能不能拍清」验证（真机验证版）
#
# 已在真机验证：
#   ✅ 不启用 Display 也能 snapshot（省掉 IDE 预览依赖，可关掉 IDE 跑整夜）
#   ✅ img.save() 存 jpg 成功（640x480 约 9KB/张）
#   ✅ 串口屏 cls / fill / line / circle 命令正常
#   ⚠️ xstr 文字命令在这块屏上渲染异常，本程序不用文字，只用图形
#
# 硬件：
#   OV5647 摄像头（CSI2）
#   TJC3224T022 串口屏：GPIO3(TX) / GPIO4(RX) / 115200 —— 可选，没接也能跑
#
# 屏幕上显示什么（只用图形）：
#   白色圆环 + 红色指针：指针位置 = 累计张数（0~100 循环），能看出"还在工作"
#   左上角红方块：每保存一张闪一下（视觉反馈）
#
# 参数：
#   INTERVAL_MS  定时拍照间隔
#   DIFF_TH      画面变化阈值（越小越敏感）
#   MIN_GAP_MS   两次保存最小间隔

import time, os, gc, math
from media.sensor import *
from media.media import *

# ---------------- 参数 ----------------
INTERVAL_MS = 5000
DIFF_TH = 6
MIN_GAP_MS = 3000
LIMIT_MS = 0              # 0 = 一直跑；调试时可设 15000 跑 15 秒自动结束
SAVE_DIR = "/data/pest"    # /sdcard 只剩 119MB，/data 有 13.5GB
RES_W, RES_H = 640, 480
ROI = (RES_W // 4, RES_H // 4, RES_W // 2, RES_H // 2)

# ---------------- 目录 ----------------
try:
    os.mkdir(SAVE_DIR)
    print("创建目录:", SAVE_DIR)
except OSError:
    print("目录已存在:", SAVE_DIR)

# ---------------- 串口屏（可选，失败自动跳过）-----------------
SEP = b"\xff\xff\xff"
scr = None

def screen_init():
    """初始化串口屏；失败返回 None，不影响拍照"""
    try:
        from machine import UART, FPIOA
        fpioa = FPIOA()
        fpioa.set_function(3, FPIOA.UART1_TXD)
        fpioa.set_function(4, FPIOA.UART1_RXD)
        u = UART(1, baudrate=115200, bits=8, parity=0, stop=1)
        u.write(b"dim=100" + SEP)
        return u
    except BaseException as e:
        print("串口屏不可用（继续拍照）:", e)
        return None

def cmds(u, *items):
    if u is None:
        return
    try:
        for s in items:
            u.write((s.encode() if isinstance(s, str) else s) + SEP)
            time.sleep_ms(4)
    except BaseException:
        pass

# 表盘几何（320x240）
CX, CY, R = 160, 120, 90
A0, A1 = 135, 405

def _pt(v, r):
    a = math.radians(A0 + (A1 - A0) * (v % 101) / 100.0)
    return (int(CX + r * math.cos(a)), int(CY + r * math.sin(a)))

_needle = [0]

def screen_gauge(u, value):
    """指针位置表示累计张数；只做局部重绘"""
    if u is None:
        return
    x1, y1 = _pt(_needle[0], R - 15)
    x2, y2 = _pt(value, R - 15)
    cmds(u,
         "line %d,%d,%d,%d,0" % (CX, CY, x1, y1),       # 擦旧指针
         "line %d,%d,%d,%d,63488" % (CX, CY, x2, y2),   # 新指针
         "circle %d,%d,4,63488" % (CX, CY))
    _needle[0] = value

def screen_init_page(u):
    if u is None:
        return
    cmds(u, "cls 0", "circle %d,%d,%d,65535" % (CX, CY, R))
    for i in range(11):
        a, b = _pt(i * 10, R - 12), _pt(i * 10, R)
        cmds(u, "line %d,%d,%d,%d,33808" % (a[0], a[1], b[0], b[1]))

def screen_blink(u, on=True):
    if u is None:
        return
    color = 63488 if on else 0
    cmds(u, "fill 8,8,40,28,%d" % color)

# 已验证：xstr 必须 10 个数字参数，且 xcenter/ycenter 必须为 0，否则文字乱码
def screen_text(u, x, y, w, h, font, color, text):
    if u is None:
        return
    cmds(u, 'xstr %d,%d,%d,%d,%d,%d,0,0,0,1,"%s"' % (x, y, w, h, font, color, text))

# ---------------- 文件名：序号 + 冲突检测 ----------------
# 板子 RTC 未设置（重启后回到 2025-01-01），用时间戳会重名覆盖，所以用递增序号。
def scan_existing():
    n = 0
    try:
        for f in os.listdir(SAVE_DIR):
            if f.startswith("p_") and f.endswith(".jpg"):
                try:
                    n = max(n, int(f[2:6]))
                except ValueError:
                    pass
    except OSError:
        pass
    return n

def next_path(seq):
    """找一个未被占用的文件名"""
    while True:
        seq += 1
        p = "%s/p_%04d.jpg" % (SAVE_DIR, seq)
        try:
            os.stat(p)
            continue          # 已存在，下一个
        except OSError:
            return p, seq

# ---------------- 主流程 ----------------
sensor = None
count = 0
seq = scan_existing()          # 接着已有文件继续编号，避免重名覆盖
try:
    scr = screen_init()
    screen_init_page(scr)

    sensor = Sensor(width=RES_W, height=RES_H)
    sensor.reset()
    sensor.set_framesize(width=RES_W, height=RES_H)
    sensor.set_pixformat(Sensor.RGB565)
    MediaManager.init()
    sensor.run()
    time.sleep_ms(1000)

    print("开始监测：%d 秒一张，画面变化会额外存" % (INTERVAL_MS // 1000))
    print("存储目录:", SAVE_DIR)

    last_shot = time.ticks_ms()
    last_save = 0
    prev = None
    t_start = time.ticks_ms()

    while True:
        os.exitpoint()
        if LIMIT_MS and time.ticks_diff(time.ticks_ms(), t_start) >= LIMIT_MS:
            print("达到时限 %d ms，退出" % LIMIT_MS)
            break
        img = sensor.snapshot()

        st = img.get_statistics(roi=ROI)
        cur = (st.l_mean(), st.a_mean(), st.b_mean())

        now = time.ticks_ms()
        due = time.ticks_diff(now, last_shot) >= INTERVAL_MS
        moved = False
        if prev is not None:
            d = abs(cur[0] - prev[0]) + abs(cur[1] - prev[1]) + abs(cur[2] - prev[2])
            moved = d >= DIFF_TH
            if moved and time.ticks_diff(now, last_save) >= MIN_GAP_MS:
                due = True

        if due:
            path, seq = next_path(seq)
            name = path.split("/")[-1]
            try:
                img.save(path)
                count += 1
                print("[%s] #%d  L=%.0f A=%.0f B=%.0f%s" % (
                    name, count, cur[0], cur[1], cur[2],
                    "  <=变化" if moved else ""))
                screen_gauge(scr, (count * 10) % 101)   # 每张转 27°，肉眼可见
                screen_text(scr, 8, 8, 200, 40, 4, 65535, "N%d" % count)
                screen_blink(scr, True)
                time.sleep_ms(80)
                screen_blink(scr, False)
            except BaseException as e:
                print("SAVE FAIL:", e)
            last_shot = now
            last_save = now
            gc.collect()

        prev = cur
        time.sleep_ms(20)

except KeyboardInterrupt:
    print("user stop, 共保存 %d 张" % count)
except BaseException as e:
    print("Exception:", e)
finally:
    if isinstance(sensor, Sensor):
        sensor.stop()
    try:
        if scr is not None:
            scr.deinit()
    except Exception:
        pass
    try:
        MediaManager.deinit()
    except Exception:
        pass
    print("结束，累计 %d 张 → %s" % (count, SAVE_DIR))
