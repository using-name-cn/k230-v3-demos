# 01_hello.py —— 最简单的开始：确认板子能跑代码
# 在 CanMV IDE 里新建文件，粘贴本文件内容，点"运行"

import sys
import gc

print("Hello K230!")

# 打印固件与硬件信息，确认环境和预期一致
print("platform :", sys.platform)
print("version  :", sys.version)
print("impl     :", sys.implementation)

gc.collect()
print("mem free :", gc.mem_free(), "bytes")

# 查看文件系统（/sdcard 是 TF 卡，/data 是剩余空间）
import os
for mnt in ("/sdcard", "/data"):
    try:
        st = os.statvfs(mnt)
        total = st[0] * st[2] // 1024 // 1024
        free = st[0] * st[3] // 1024 // 1024
        print("fs %-8s total=%dMB free=%dMB" % (mnt, total, free))
    except Exception as e:
        print("fs %-8s -- %s" % (mnt, e))

print("OK: 环境和板子都正常")
