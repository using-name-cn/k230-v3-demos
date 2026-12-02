# debug_bisect.py -- 分级定位：哪个功能导致 CanMV 预览黑屏
#
# 用法：在 CanMV IDE 里运行，观察预览窗口，记录画面在哪个 STAGE 之后变黑
#   STAGE 1  纯取帧 + 显示            （已知可用）
#   STAGE 2  + get_statistics(roi)    （怀疑点 A）
#   STAGE 3  + 在画面上绘制叠加        （怀疑点 B）
#   STAGE 4  + 每 5 秒存一张 jpg       （怀疑点 C）
#   STAGE 5  + 串口屏 UART 指令        （怀疑点 D）
#
# 每个阶段跑 6 秒，终端会打印 "STAGE n START"
# 如果 STAGE 3 之后黑屏 -> 绘制叠加有问题
# 如果 STAGE 4 之后黑屏 -> 存图有问题
# 如果 STAGE 5 之后黑屏 -> 串口屏抢占了显示

import time, os, gc, math
from media.sensor import *
from media.display import *
from media.media import *

RES_W, RES_H = 640, 480
ROI = (RES_W // 4, RES_H // 4, RES_W // 2, RES_H // 2)
SAVE_DIR = "/data/pest"
STAGE_MS = 6000

SEP = b"\xff\xff\xff"
scr = None

def screen_init():
    try:
        from machine import UART, FPIOA
        f = FPIOA()
        f.set_function(3, FPIOA.UART1_TXD)
        f.set_function(4, FPIOA.UART1_RXD)
        u = UART(1, baudrate=115200, bits=8, parity=0, stop=1)
        u.write(b"dim=100" + SEP)
        return u
    except BaseException as e:
        print("screen init failed:", e)
        return None

def cmd(u, s):
    if u is None:
        return
    try:
        u.write((s.encode() if isinstance(s, str) else s) + SEP)
        time.sleep_ms(3)
    except BaseException:
        pass

try:
    os.mkdir(SAVE_DIR)
except OSError:
    pass

sensor = None
count = 0
try:
    sensor = Sensor(width=RES_W, height=RES_H)
    sensor.reset()
    sensor.set_framesize(width=RES_W, height=RES_H)
    sensor.set_pixformat(Sensor.RGB565)

    Display.init(Display.VIRT, width=RES_W, height=RES_H, fps=60)
    MediaManager.init()
    sensor.run()
    time.sleep_ms(800)

    t0 = time.ticks_ms()
    last_stage = 0
    last_save = 0
    clock = time.clock()

    while True:
        os.exitpoint()
        el = time.ticks_diff(time.ticks_ms(), t0)
        stage = el // STAGE_MS + 1

        if stage != last_stage:
            last_stage = stage
            print("STAGE %d START (t=%.1fs)" % (stage, el / 1000.0))

        clock.tick()
        img = sensor.snapshot()

        # STAGE 2+: 统计
        if stage >= 2:
            st = img.get_statistics(roi=ROI)
            l, a, b = st.l_mean(), st.a_mean(), st.b_mean()

        # STAGE 3+: 叠加绘制
        if stage >= 3:
            img.draw_rectangle(ROI, color=(0, 255, 0), thickness=2)
            img.draw_string_advanced(8, 8, 26, "STAGE %d  N=%d" % (stage, count),
                                     color=(255, 0, 0))

        # STAGE 4+: 每 5 秒存一张
        if stage >= 4 and time.ticks_diff(time.ticks_ms(), last_save) >= 5000:
            try:
                img.save("%s/dbg_%04d.jpg" % (SAVE_DIR, count))
                count += 1
                print("  saved dbg_%04d.jpg  count=%d" % (count - 1, count))
            except BaseException as e:
                print("  SAVE FAIL:", e)
            last_save = time.ticks_ms()
            gc.collect()

        # STAGE 5+: 串口屏指令
        if stage >= 5:
            if scr is None:
                scr = screen_init()
            cmd(scr, "cls 0")
            cmd(scr, "circle 160,120,90,65535")
            cmd(scr, "fill 8,8,40,28,63488")

        Display.show_image(img)

except KeyboardInterrupt:
    print("user stop")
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
    print("DONE")
