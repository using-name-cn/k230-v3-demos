# 04_gauge_sweep.py —— 串口屏表盘：指针自动来回扫（验证屏幕可控）
#
# 硬件：TJC3224T022_011 陶晶驰串口屏（320x240，Nextion 兼容协议）
# 接线：K230 GPIO3 (UART1_TX) → 屏 RX；GPIO4 (UART1_RX) → 屏 TX；5V / GND
# 波特率：115200（已用 bauds=115200 切换过；若屏被断电复位，可能回落到 9600）
#
# 作用：不接摄像头、不接任何传感器，纯粹验证「K230 能驱动这块屏」
# 预期：白色圆环 + 11 根刻度 + 红色指针来回摆动，终端不断打印 value

import time, math
from machine import UART, FPIOA

# ---------------- 串口屏 ----------------
fpioa = FPIOA()
fpioa.set_function(3, FPIOA.UART1_TXD)
fpioa.set_function(4, FPIOA.UART1_RXD)
uart = UART(1, baudrate=115200, bits=8, parity=0, stop=1)
END = b"\xff\xff\xff"

def cmd(s):
    uart.write((s.encode() if isinstance(s, str) else s) + END)
    time.sleep_ms(2)

# ---------------- 表盘几何 ----------------
CX, CY, R = 160, 120, 90      # 320x240 屏幕的中心与半径
A0, A1 = 135, 405             # 指针角度范围：135° → 405°（270° 扫掠）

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
    """局部重绘：先擦旧指针，再画新指针（避免整屏重绘闪烁）"""
    x1, y1 = pt(_old[0], R - 15)
    cmd("line %d,%d,%d,%d,0" % (CX, CY, x1, y1))
    x2, y2 = pt(v, R - 15)
    cmd("line %d,%d,%d,%d,63488" % (CX, CY, x2, y2))
    cmd("circle %d,%d,5,63488" % (CX, CY))
    _old[0] = v

# ---------------- 主循环 ----------------
try:
    print("表盘启动：UART1 / GPIO3,GPIO4 / 115200")
    cmd("dim 100")
    init_gauge()
    while True:
        for v in range(0, 101, 5):
            set_needle(v)
            print("value =", v)
            time.sleep_ms(60)
        for v in range(100, -1, -5):
            set_needle(v)
            print("value =", v)
            time.sleep_ms(60)
except KeyboardInterrupt:
    print("user stop")
except BaseException as e:
    print("Exception:", e)
