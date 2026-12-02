# code1_pest_capture.py —— 【代码1】害虫诱捕采集（拍照存档 + 可选画面预览）
#
# ============================ 用法 ============================
#   PREVIEW_MODE = "live"    → 实时视频，连续刷新（和 02 示例一样，推荐调试用）
#   PREVIEW_MODE = "frozen"  → 每拍一张，把该帧定格推到 IDE（看"存进去的是哪张"）
#   PREVIEW_MODE = "off"     → 不上传画面，可关掉 IDE 跑整夜
#   三种模式都要求：非 off 时 IDE 必须保持连接，否则 show_image 会阻塞
#
# ============================ 已验证 ============================
#   ✅ 不启用 Display 也能取帧、存 jpg（640x480 约 10KB/张）
#   ✅ 串口屏 cls/fill/line/circle 正常；xstr 需 10 参数且 xcenter/ycenter=0
#   ✅ 序号命名 p_0001.jpg 递增，不覆盖
#   ✅ 存 /data（13.5GB），避开 /sdcard 只剩 119MB 的坑
#
# ============================ 硬件 ============================
#   K230 V3P0 + OV5647（CSI2 排线）
#   TJC3224T022 串口屏（可选）：GPIO3(TX) / GPIO4(RX) / 115200
#
# ============================ 屏幕上显示 ============================
#   白色圆环 + 红指针：每存一张转 27°
#   左上角 N1/N2…：累计张数
#   红方块：每存一张闪一下

import time, os, gc, math
from media.sensor import *
from media.media import *

# ==================== 开关与参数 ====================
PREVIEW_MODE = "live"     # "live" 实时视频 / "frozen" 拍照定格 / "off" 关闭

INTERVAL_MS = 5000        # 定时拍照间隔
DIFF_TH = 6               # 画面变化阈值（越小越敏感）
MIN_GAP_MS = 3000         # 两次保存的最小间隔
LIMIT_MS = 0              # 0 = 一直跑；调试可设 20000

SAVE_DIR = "/data/pest"   # /sdcard 只剩 119MB，/data 有 13.5GB
RES_W, RES_H = 640, 480
ROI = (RES_W // 4, RES_H // 4, RES_W // 2, RES_H // 2)

# ==================== 目录 ====================
try:
    os.mkdir(SAVE_DIR)
    print("创建目录:", SAVE_DIR)
except OSError:
    print("目录已存在:", SAVE_DIR)

# ==================== 串口屏（可选，失败自动跳过）====================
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

def screen_text(u, x, y, w, h, font, color, text):
    """已验证：必须 10 个数字参数，xcenter/ycenter 必须为 0"""
    if u is None:
        return
    cmds(u, 'xstr %d,%d,%d,%d,%d,%d,0,0,0,1,"%s"' % (x, y, w, h, font, color, text))

def screen_blink(u, on=True):
    if u is None:
        return
    cmds(u, "fill 8,8,40,28,%d" % (63488 if on else 0))

# ==================== 文件名（序号 + 冲突检测）====================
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

# ==================== 主流程 ====================
sensor = None
count = 0
seq = scan_existing()
preview_ok = False
last_name = ""

try:
    scr = screen_init()
    screen_init_page(scr)

    sensor = Sensor(width=RES_W, height=RES_H)
    sensor.reset()
    sensor.set_framesize(width=RES_W, height=RES_H)
    sensor.set_pixformat(Sensor.RGB565)

    if PREVIEW_MODE != "off":
        # 只有开启预览时才初始化显示（VIRT 需要 IDE 消费画面，否则阻塞）
        from media.display import *
        Display.init(Display.VIRT, width=RES_W, height=RES_H, fps=60)
        preview_ok = True
        print("预览已开启：请在 IDE 里打开预览窗口")
    else:
        print("预览已关闭：可关掉 IDE 跑整夜")

    MediaManager.init()
    sensor.run()
    time.sleep_ms(1000)

    print("采集间隔 %d 秒，存储目录 %s" % (INTERVAL_MS // 1000, SAVE_DIR))

    last_shot = time.ticks_ms()
    last_save = 0
    prev = None
    t_start = time.ticks_ms()
    clock = time.clock()

    while True:
        os.exitpoint()
        if LIMIT_MS and time.ticks_diff(time.ticks_ms(), t_start) >= LIMIT_MS:
            print("达到时限 %d ms，退出" % LIMIT_MS)
            break

        clock.tick()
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
                # 1) 先存干净原图（不带任何叠加，供后续分析/标注用）
                img.save(path)
                count += 1
                last_name = name
                print("[%s] #%d  L=%.0f A=%.0f B=%.0f%s" % (
                    name, count, cur[0], cur[1], cur[2],
                    "  <=变化" if moved else ""))

                # 2) 定格模式下，把这一帧（带标注）推到 IDE
                if preview_ok and PREVIEW_MODE == "frozen":
                    img.draw_rectangle(ROI, color=(0, 255, 0), thickness=2)
                    img.draw_string_advanced(8, 8, 28, "#%d  %s" % (count, name),
                                             color=(255, 255, 0))
                    img.draw_string_advanced(8, 44, 22,
                                             "L=%.0f A=%.0f B=%.0f%s" % (
                                                 cur[0], cur[1], cur[2],
                                                 " MOVED" if moved else ""),
                                             color=(0, 255, 255))
                    Display.show_image(img)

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

        # 3) 实时模式：每一帧都推送（连续视频，和 02 示例一样）
        if preview_ok and PREVIEW_MODE == "live":
            img.draw_rectangle(ROI, color=(0, 255, 0), thickness=2)
            img.draw_string_advanced(8, 8, 26,
                                     "N=%d FPS=%.0f" % (count, clock.fps()),
                                     color=(255, 0, 0))
            if last_name:
                img.draw_string_advanced(8, 40, 20, "last: " + last_name,
                                         color=(255, 255, 0))
            Display.show_image(img)

except KeyboardInterrupt:
    print("user stop, 共保存 %d 张" % count)
except BaseException as e:
    print("Exception:", e)
finally:
    if isinstance(sensor, Sensor):
        sensor.stop()
    if preview_ok:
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
