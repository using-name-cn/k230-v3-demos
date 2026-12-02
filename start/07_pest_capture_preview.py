# 07_pest_capture_preview.py —— 带画面预览的采集版
#
# 与 06 的区别：
#   06 = 无预览，可关掉 IDE 跑整夜
#   07 = 有预览（Display.VIRT），能看到摄像头画面，但必须开着 IDE
#
# ⚠️ 重要：本版本用 Display.VIRT 把画面送到 IDE 预览窗口。
#         如果 IDE 关掉或断开，show_image() 会阻塞，板子会卡住。
#         要跑整夜不需要看画面 → 用 06 那版。
#
# 屏幕上显示：白色圆环 + 红指针（每张转 27°）+ 左上角 N 计数
# IDE 预览窗口：实时画面 + 左上角计数 + 中心检测框

import time, os, gc, math
from media.sensor import *
from media.display import *
from media.media import *

# ---------------- 参数 ----------------
INTERVAL_MS = 5000        # 拍照间隔
DIFF_TH = 6               # 变化阈值
MIN_GAP_MS = 3000         # 最小保存间隔
LIMIT_MS = 0              # 0=一直跑；调试可设 20000
SAVE_DIR = "/data/pest"
RES_W, RES_H = 640, 480
ROI = (RES_W // 4, RES_H // 4, RES_W // 2, RES_H // 2)

# ---------------- 目录 ----------------
try:
    os.mkdir(SAVE_DIR)
    print("创建目录:", SAVE_DIR)
except OSError:
    print("目录已存在:", SAVE_DIR)

# ---------------- 串口屏（可选）-----------------
SEP = b"\xff\xff\xff"
scr = None

def screen_init():
    try:
        from machine import UART, FPIOA
        fpioa = FPIOA()
        fpioa.set_function(3, FPIOA.UART1_TXD)
        fpioa.set_function(4, FPIOA.UART1_RXD)
        u = UART(1, baudrate=115200, bits=8, parity=0, stop=1)
        u.write(b"dim=100" + SEP)
        return u
    except BaseException as e:
        print("串口屏不可用（继续）:", e)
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

CX, CY, R = 160, 120, 90
A0, A1 = 135, 405

def _pt(v, r):
    a = math.radians(A0 + (A1 - A0) * (v % 101) / 100.0)
    return (int(CX + r * math.cos(a)), int(CY + r * math.sin(a)))

_needle = [0]

def screen_gauge(u, value):
    if u is None:
        return
    x1, y1 = _pt(_needle[0], R - 15)
    x2, y2 = _pt(value, R - 15)
    cmds(u,
         "line %d,%d,%d,%d,0" % (CX, CY, x1, y1),
         "line %d,%d,%d,%d,63488" % (CX, CY, x2, y2),
         "circle %d,%d,4,63488" % (CX, CY))
    _needle[0] = value

def screen_init_page(u):
    if u is None:
        return
    cmds(u, "cls 0", "circle %d,%d,%d,65535" % (CX, CY, R))
    for i in range(11):
        a, b = _pt(i * 10, R - 12), _pt(i * 10, R)
        cmds(u, "line %d,%d,%d,%d,33808" % (a[0], a[1], b[0], b[1]))

# 已验证写法：10 个数字参数，xcenter/ycenter 必须为 0
def screen_text(u, x, y, w, h, font, color, text):
    if u is None:
        return
    cmds(u, 'xstr %d,%d,%d,%d,%d,%d,0,0,0,1,"%s"' % (x, y, w, h, font, color, text))

def screen_blink(u, on=True):
    if u is None:
        return
    cmds(u, "fill 8,8,40,28,%d" % (63488 if on else 0))

# ---------------- 文件序号 ----------------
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
    while True:
        seq += 1
        p = "%s/p_%04d.jpg" % (SAVE_DIR, seq)
        try:
            os.stat(p)
            continue
        except OSError:
            return p, seq

# ---------------- 主流程 ----------------
sensor = None
count = 0
seq = scan_existing()
try:
    scr = screen_init()
    screen_init_page(scr)

    sensor = Sensor(width=RES_W, height=RES_H)
    sensor.reset()
    sensor.set_framesize(width=RES_W, height=RES_H)
    sensor.set_pixformat(Sensor.RGB565)

    # 关键：启用 IDE 预览（必须开着 IDE）
    Display.init(Display.VIRT, width=RES_W, height=RES_H, fps=60)

    MediaManager.init()
    sensor.run()
    time.sleep_ms(1000)

    print("带预览的采集：%d 秒一张" % (INTERVAL_MS // 1000))
    print("存储目录:", SAVE_DIR)
    print("⚠️ 本版本需要 IDE 保持连接，否则画面输出会阻塞")

    last_shot = time.ticks_ms()
    last_save = 0
    prev = None
    t_start = time.ticks_ms()
    clock = time.clock()

    while True:
        os.exitpoint()
        if LIMIT_MS and time.ticks_diff(time.ticks_ms(), t_start) >= LIMIT_MS:
            print("达到时限，退出")
            break

        clock.tick()
        img = sensor.snapshot()

        # 中心检测区域
        img.draw_rectangle(ROI, color=(0, 255, 0), thickness=2)
        img.draw_string_advanced(8, 8, 24, "N=%d  FPS=%.0f" % (count, clock.fps()),
                                 color=(255, 0, 0))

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
                screen_gauge(scr, (count * 10) % 101)
                screen_text(scr, 8, 8, 200, 40, 4, 65535, "N%d" % count)
                screen_blink(scr, True)
                time.sleep_ms(60)
                screen_blink(scr, False)
            except BaseException as e:
                print("SAVE FAIL:", e)
            last_shot = now
            last_save = now
            gc.collect()

        prev = cur
        Display.show_image(img)

except KeyboardInterrupt:
    print("user stop, 共保存 %d 张" % count)
except BaseException as e:
    print("Exception:", e)
finally:
    if isinstance(sensor, Sensor):
        sensor.stop()
    try:
        Display.deinit()
    except Exception:
        pass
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
