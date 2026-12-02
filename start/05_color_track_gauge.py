# 05_color_track_gauge.py —— 自动学颜色 + 摄像头追踪 + 串口屏表盘
#
# 硬件：K230 V3P0 + OV5647(CSI2) + TJC3224T022_011 串口屏
#   K230 GPIO3 (UART1_TX) → 屏 RX
#   K230 GPIO4 (UART1_RX) → 屏 TX
#   5V / GND
# 波特率：115200
#
# 为什么用「自动学颜色」而不是写死红色阈值：
#   写死阈值要求物体必须是某一种标准色，光照一变就失效。
#   本程序在中央方框内采样，用直方图分位数自动算出该物体的 LAB 区间，任何颜色都能跟。
#
# 操作流程：
#   0~3 秒  ：手离开画面，让自动曝光/AWB 稳定
#   3~8 秒  ：把要跟踪的物体放进画面中央的方框，保持不动
#   8 秒后  ：开始跟踪，物体左右移动 → 表盘指针跟着摆
#
# 成功标志：
#   - 终端打印「学到的颜色阈值 (L,A,B 上下限)」六个数字
#   - 物体被红框圈住、中心有绿十字
#   - 串口屏指针跟着物体左右移动

import time, os, gc, math
from machine import UART, FPIOA
from media.sensor import *
from media.display import *
from media.media import *

# ================= 串口屏 =================
fpioa = FPIOA()
fpioa.set_function(3, FPIOA.UART1_TXD)
fpioa.set_function(4, FPIOA.UART1_RXD)
uart = UART(1, baudrate=115200, bits=8, parity=0, stop=1)
END = b"\xff\xff\xff"

def cmd(s):
    uart.write((s.encode() if isinstance(s, str) else s) + END)
    time.sleep_ms(2)

# ================= 表盘 =================
CX, CY, R = 160, 120, 90
A0, A1 = 135, 405

def pt(v, r):
    a = math.radians(A0 + (A1 - A0) * v / 100.0)
    return (int(CX + r * math.cos(a)), int(CY + r * math.sin(a)))

def init_gauge():
    cmd("cls 0")
    cmd("circle %d,%d,%d,65535" % (CX, CY, R))
    for i in range(11):
        x1, y1 = pt(i * 10, R - 12)
        x2, y2 = pt(i * 10, R)
        cmd("line %d,%d,%d,%d,33808" % (x1, y1, x2, y2))

_old = [0.0]
def set_needle(v):
    x1, y1 = pt(_old[0], R - 15)
    cmd("line %d,%d,%d,%d,0" % (CX, CY, x1, y1))
    x2, y2 = pt(v, R - 15)
    cmd("line %d,%d,%d,%d,63488" % (CX, CY, x2, y2))
    cmd("circle %d,%d,5,63488" % (CX, CY))
    _old[0] = v

# ================= 摄像头 =================
W, H = 640, 480
BOX = [W // 2 - 50, H // 2 - 50, 100, 100]   # 中央学习框 100x100

sensor = None
try:
    print("初始化表盘…")
    cmd("dim 100")
    init_gauge()

    sensor = Sensor(width=W, height=H)
    sensor.reset()
    sensor.set_framesize(width=W, height=H)
    sensor.set_pixformat(Sensor.RGB565)
    Display.init(Display.VIRT, width=W, height=H, fps=100)
    MediaManager.init()
    sensor.run()

    threshold = [50, 50, 0, 0, 0, 0]
    t0 = time.ticks_ms()
    learned = False
    clock = time.clock()
    smooth = 0.0

    print("① 前 3 秒：画面留空")
    print("② 3~8 秒：把物体放进中央方框")
    print("③ 8 秒后：开始跟踪")

    while True:
        os.exitpoint()
        clock.tick()
        img = sensor.snapshot()
        elapsed = time.ticks_diff(time.ticks_ms(), t0)

        if elapsed < 3000:
            img.draw_rectangle(BOX, color=(255, 255, 0), thickness=3)
            img.draw_string_advanced(BOX[0], BOX[1] - 30, 24, "1.Wait", color=(255, 255, 0))

        elif elapsed < 8000:
            img.draw_rectangle(BOX, color=(0, 255, 0), thickness=3)
            img.draw_string_advanced(BOX[0], BOX[1] - 30, 24, "2.Learn", color=(0, 255, 0))
            hist = img.get_histogram(roi=BOX)
            lo = hist.get_percentile(0.01)
            hi = hist.get_percentile(0.99)
            threshold[0] = (threshold[0] + lo.l_value()) // 2
            threshold[1] = (threshold[1] + hi.l_value()) // 2
            threshold[2] = (threshold[2] + lo.a_value()) // 2
            threshold[3] = (threshold[3] + hi.a_value()) // 2
            threshold[4] = (threshold[4] + lo.b_value()) // 2
            threshold[5] = (threshold[5] + hi.b_value()) // 2
            del hist

        else:
            if not learned:
                learned = True
                print("=== 学到的颜色阈值 ===")
                print(threshold)
                print("(记下来，以后可以直接写死使用)")

            blobs = img.find_blobs([threshold], pixels_threshold=300,
                                   area_threshold=300, merge=True, margin=10)
            if blobs:
                b = max(blobs, key=lambda x: x.pixels())
                img.draw_rectangle(b.rect(), color=(255, 0, 0), thickness=3)
                img.draw_cross(b.cx(), b.cy(), color=(0, 255, 0), size=12)

                target = max(0.0, min(100.0, b.cx() * 100.0 / W))
                smooth = smooth * 0.6 + target * 0.4
                set_needle(smooth)
                print("cx=%d target=%.0f needle=%.0f fps=%.0f" % (
                    b.cx(), target, smooth, clock.fps()))
            else:
                print("目标丢失 fps=%.0f" % clock.fps())

        Display.show_image(img)
        gc.collect()

except KeyboardInterrupt:
    print("user stop")
except BaseException as e:
    print("Exception:", e)
finally:
    if isinstance(sensor, Sensor):
        sensor.stop()
    Display.deinit()
    os.exitpoint(os.EXITPOINT_ENABLE_SLEEP)
    time.sleep_ms(100)
    MediaManager.deinit()
