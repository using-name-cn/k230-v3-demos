# 06_pest_capture.py —— 阶段 0：害虫诱捕「能不能拍清」验证
#
# 目的：不加任何 AI，先验证「摄像头 + 光照 + 结构」能不能拍到清晰的虫子。
#       这一关过不了，后面训模型全是白费。
#
# 做法：
#   1. 定时拍照（默认每 5 秒一次），存到 /sdcard/pest/
#   2. 帧差检测：画面有明显变化（有虫子飞过）才强制保存，省卡
#   3. 终端打印每次结果；串口屏（若接了）显示累计张数
#
# 跑法：接好摄像头，运行后把板子放一晚上（或放窗边/灯光下）
# 第二天：把 /sdcard/pest/ 里的照片拷出来看，回答一个问题——
#         「这些照片里的虫子，AI 认得出吗？如果连我都看不清，AI 更不可能。」
#
# 参数可调：
#   INTERVAL_MS   间隔（毫秒）
#   DIFF_TH       变化阈值（越小越敏感，越容易触发保存）
#   MIN_GAP_MS    两次保存的最小间隔（防止刷屏存满卡）

import time, os, gc
from media.sensor import *
from media.media import *

# ---------------- 参数 ----------------
INTERVAL_MS = 5000        # 定时拍照间隔
DIFF_TH = 6               # 画面变化阈值（L/A/B 均值变化之和）
MIN_GAP_MS = 3000         # 触发保存的最小间隔
SAVE_DIR = "/sdcard/pest"
RES_W, RES_H = 640, 480

# 只比较画面中心区域（虫子大概率在中间；也避开边缘光照变化）
ROI = (RES_W // 4, RES_H // 4, RES_W // 2, RES_H // 2)

# ---------------- 准备目录 ----------------
try:
    os.mkdir(SAVE_DIR)
    print("创建目录:", SAVE_DIR)
except OSError:
    print("目录已存在:", SAVE_DIR)

# ---------------- 串口屏（可选，失败不影响拍照）-----------------
screen_ok = False
try:
    from machine import UART, FPIOA
    fpioa = FPIOA()
    fpioa.set_function(3, FPIOA.UART1_TXD)
    fpioa.set_function(4, FPIOA.UART1_RXD)
    scr = UART(1, baudrate=115200, bits=8, parity=0, stop=1)
    END = b"\xff\xff\xff"

    def scr_cmd(s):
        scr.write((s.encode() if isinstance(s, str) else s) + END)
        time.sleep_ms(3)

    scr_cmd("cls 0")
    scr_cmd("dim 100")
    screen_ok = True
    print("串口屏已连接")
except BaseException as e:
    print("串口屏不可用（继续拍照）:", e)

def show_count(n):
    if not screen_ok:
        return
    try:
        scr_cmd("cls 0")
        scr_cmd('xstr 10,30,300,60,4,65535,0,1,1,1,"PEST CAM"')
        scr_cmd('xstr 10,110,300,80,7,2016,0,1,1,1,"%d"' % n)
        scr_cmd('xstr 10,200,300,30,2,33808,0,1,1,1,"photos"')
    except BaseException:
        pass

# ---------------- 主流程 ----------------
sensor = None
count = 0
try:
    sensor = Sensor(width=RES_W, height=RES_H)
    sensor.reset()
    sensor.set_framesize(width=RES_W, height=RES_H)
    sensor.set_pixformat(Sensor.RGB565)
    MediaManager.init()
    sensor.run()
    time.sleep_ms(1000)          # 等自动曝光稳定

    print("开始监测：每 %d 秒拍一张，画面有变化会额外保存" % (INTERVAL_MS // 1000))
    show_count(0)

    last_shot = time.ticks_ms()
    last_save = 0
    prev = None

    while True:
        os.exitpoint()
        img = sensor.snapshot()

        # 中心区域统计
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
            t = time.localtime()
            name = "%04d%02d%02d_%02d%02d%02d" % (t[0], t[1], t[2], t[3], t[4], t[5])
            path = "%s/%s.jpg" % (SAVE_DIR, name)
            saved = False
            try:
                img.save(path)
                saved = True
            except BaseException as e1:
                # 有些固件不支持 jpg，退回 png
                try:
                    path = "%s/%s.png" % (SAVE_DIR, name)
                    img.save(path)
                    saved = True
                except BaseException as e2:
                    print("SAVE FAIL:", e1, "/", e2)
            if saved:
                count += 1
                print("[%s] 已保存 #%d %s  L=%.0f A=%.0f B=%.0f%s" % (
                    name, count, path, cur[0], cur[1], cur[2],
                    "  <=画面变化" if moved else ""))
                show_count(count)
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
    MediaManager.deinit()
    print("结束，累计 %d 张，目录 %s" % (count, SAVE_DIR))
