# 03_qrcode.py —— 二维码识别（IDE 预览 + 框选 + 打印内容）
#
# 基于官方示例 examples/08-Codes/find_qrcodes.py 改写：
#   - 输出改为 IDE 虚拟显示，无需外接屏幕
#   - 增加中文提示与结果打印
#
# 运行：CanMV IDE 里点"运行"，把二维码对准摄像头

import time
import os
import gc

from media.sensor import *
from media.display import *
from media.media import *

DETECT_WIDTH = 640
DETECT_HEIGHT = 480

sensor = None

try:
    sensor = Sensor(width=DETECT_WIDTH, height=DETECT_HEIGHT)
    sensor.reset()
    sensor.set_framesize(width=DETECT_WIDTH, height=DETECT_HEIGHT)
    # 二维码识别用灰度图更快
    sensor.set_pixformat(Sensor.GRAYSCALE)

    Display.init(Display.VIRT, width=DETECT_WIDTH, height=DETECT_HEIGHT, fps=100)
    MediaManager.init()
    sensor.run()

    clock = time.clock()
    while True:
        os.exitpoint()
        clock.tick()
        img = sensor.snapshot()

        codes = img.find_qrcodes()
        for code in codes:
            rect = code.rect()
            # 画红框
            img.draw_rectangle([v for v in rect], color=(255, 0, 0), thickness=4)
            # 在框上方写内容
            img.draw_string_advanced(rect[0], max(0, rect[1] - 26), 24,
                                     code.payload(), color=(255, 0, 0))
            print("识别到二维码:", code.payload())

        if not codes:
            img.draw_string_advanced(6, 6, 24, "对准二维码…", color=(0, 255, 0))

        img.draw_string_advanced(6, DETECT_HEIGHT - 30, 20,
                                 "FPS: %.1f" % clock.fps(), color=(0, 255, 0))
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
    print("已释放资源")
