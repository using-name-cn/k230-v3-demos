# -*- coding: utf-8 -*-
"""scan_examples.py —— 扫描客户资料里的示例，提取功能说明与依赖，生成功能清单 Markdown"""

import os
import re
import json

BASE = r"C:\Users\Admin1（无密码）\Documents\deepseek-harness\default-workspace\K230_V3\客户资料\3.应用案例"
OUT_MD = r"C:\Users\Admin1（无密码）\Documents\deepseek-harness\default-workspace\K230_V3\功能清单.md"
OUT_JSON = r"C:\Users\Admin1（无密码）\Documents\deepseek-harness\default-workspace\K230_V3\功能清单.json"

CATEGORY_DESC = {
    "00-Micropython-Basics": "MicroPython 基础（文件、JSON、线程、时间、内存）",
    "01-Media": "音视频（编码、播放、MP4 封装、音频编解码）",
    "02-Machine": "硬件外设（GPIO/PWM/UART/I2C/SPI 等）",
    "03-Cipher": "加解密（AES / SHA256）",
    "04-AI-Demo": "AI 应用（人脸、手势、姿态、OCR、YOLO、语音）",
    "05-nncase-Runtime": "KPU 底层推理（nncase runtime / AI2D）",
    "07-April-Tags": "AprilTag 识别与位姿",
    "08-Codes": "一二维条码（二维码/条形码/DataMatrix）",
    "09-Color-Tracking": "颜色追踪与循线",
    "10-Drawing": "图像绘制（线、框、圆、文字、填充）",
    "11-Feature-Detection": "特征检测（边缘、斑点、直线、矩形、HOG）",
    "12-Image-Filters": "图像滤波与增强（模糊、阈值、直方图、矫正）",
    "13-Snapshot": "拍照/快照",
    "14-Socket": "网络通信（TCP/UDP/HTTP/有线无线）",
    "15-LVGL": "图形界面（LVGL）",
    "16-AI-Cube": "AI Cube 完整应用（分类/检测/分割/OCR/自学习）",
    "99-HelloWorld": "入门",
}

# 关键词 -> 依赖/能力标签
TAGS = [
    (r"from media\.sensor|import sensor", "摄像头"),
    (r"from media\.display|Display\.init|Display\.show_image", "显示输出"),
    (r"Display\.LT9611", "HDMI"),
    (r"Display\.ST7701|ST7701", "MIPI屏"),
    (r"lvgl", "LVGL界面"),
    (r"network|socket|socket\.|http", "网络"),
    (r"machine\.UART|UART\(", "串口"),
    (r"machine\.PWM|PWM\(", "PWM"),
    (r"machine\.Pin|GPIO", "GPIO"),
    (r"I2C", "I2C"),
    (r"SPI", "SPI"),
    (r"nncase_runtime|kmodel", "AI推理"),
    (r"aidemo", "AI后处理库"),
    (r"AI2D|ai2d", "AI预处理"),
    (r"find_qrcodes|find_barcodes|datamatrix", "条码识别"),
    (r"find_apriltags", "AprilTag"),
    (r"find_blobs|color_tracking|color_code|colors\b", "颜色识别"),
    (r"image\.", "图像处理"),
    (r"media\.vencoder|media\.vdecoder|mp4", "音视频编解码"),
    (r"thread|_thread", "多线程"),
    (r"audio|AUDIO", "音频"),
    (r"touch|TOUCH", "触摸"),
    (r"usb\.|USB", "USB"),
    (r"watchdog|WDT", "看门狗"),
    (r"adc|ADC", "ADC"),
    (r"rtc|RTC", "RTC"),
]


def summarize(path, src):
    """从文件头注释/docstring 提取一句说明"""
    head = src[:1500]
    lines = head.splitlines()

    # 1) 连续 # 注释块
    comments = []
    for ln in lines[:40]:
        s = ln.strip()
        if s.startswith("#"):
            t = s.lstrip("#").strip()
            if t and not set(t) <= set("-=*#"):
                comments.append(t)
        elif s.startswith(('"""', "'''")):
            # docstring 内部
            q = s[:3]
            body = s[3:]
            if body.endswith(q):
                comments.append(body[:-3].strip())
            else:
                comments.append(body.strip())
        elif comments and s:
            break
    text = " / ".join([c for c in comments if c])[:160]
    # 文件名推断更准确（源码里的注释常是英文零散说明或类名），优先使用
    name_desc = guess_by_name(os.path.basename(path))
    if name_desc != "（见源码）":
        return name_desc
    return text or "（见源码）"


# 文件名 -> 功能（无注释时兜底）
NAME_RULES = [
    (r"^demo_crc16", "CRC16 校验计算"),
    (r"^demo_files", "文件读写（打开/写入/读取）"),
    (r"^demo_fs_info", "文件系统信息（容量/剩余空间）"),
    (r"^demo_globals", "全局变量与持久化"),
    (r"^demo_json", "JSON 编解码"),
    (r"^demo_logging", "日志模块使用"),
    (r"^demo_sha256", "SHA256 哈希计算"),
    (r"^demo_sys_info", "系统信息（版本/平台/内存）"),
    (r"^demo_thread", "多线程"),
    (r"^demo_time", "时间与延时"),
    (r"^demo_view_mem", "查看内存占用"),
    (r"^demo_yield", "协程/生成器调度"),
    (r"^face_detection\b", "人脸检测（画框+计数）"),
    (r"^face_detection_lcd", "人脸检测（LCD 屏显示）"),
    (r"^face_landmark", "人脸关键点（五官定位）"),
    (r"^face_mesh", "人脸网格（3D 形变）"),
    (r"^face_parse", "人脸区域解析（头发/皮肤/嘴）"),
    (r"^face_pose", "头部姿态估计（俯仰/偏航）"),
    (r"^face_recognition", "人脸识别（比对身份）"),
    (r"^face_registration", "人脸注册（录入底库）"),
    (r"^hand_detection", "手掌检测"),
    (r"^hand_keypoint", "手部关键点（21 点）"),
    (r"^hand_recognition", "手势分类识别"),
    (r"^dynamic_gesture", "动态手势（挥手/滑动）"),
    (r"^person_detection", "人体检测"),
    (r"^person_keypoint", "人体关键点（骨架）"),
    (r"^falldown_detect", "跌倒检测"),
    (r"^eye_gaze", "视线方向估计"),
    (r"^keyword_spotting", "语音关键词唤醒"),
    (r"^licence_det", "车牌检测"),
    (r"^licence_det_rec", "车牌检测+识别"),
    (r"^ocr_det", "OCR 文字检测"),
    (r"^ocr_rec", "OCR 文字识别"),
    (r"^object_detect_yolov8n", "YOLOv8n 通用目标检测"),
    (r"^segment_yolov8n", "YOLOv8n 图像分割"),
    (r"^nanotracker", "单目标跟踪"),
    (r"^finger_guessing", "猜拳游戏（手势）"),
    (r"^puzzle_game", "拼图游戏"),
    (r"^self_learning", "自学习分类"),
    (r"^space_resize", "空间变换与缩放"),
    (r"^tts_zh", "中文语音合成"),
    (r"^ai2d\+kpu", "AI2D 预处理 + KPU 推理"),
    (r"^kpu", "KPU 推理基础流程"),
    (r"find_apriltags_3d_pose", "AprilTag 3D 位姿解算"),
    (r"find_apriltags", "AprilTag 标签识别"),
    (r"find_qrcodes", "二维码识别"),
    (r"find_barcodes", "条形码识别"),
    (r"find_datamatrices", "DataMatrix 码识别"),
    (r"automatic_grayscale_color_tracking", "灰度自动颜色追踪"),
    (r"automatic_rgb565", "RGB565 自动颜色追踪"),
    (r"black_grayscale_line_following", "黑线循迹（灰度）"),
    (r"image_histogram", "图像直方图统计"),
    (r"image_statistics", "图像统计信息"),
    (r"multi_color_code_tracking", "多颜色块追踪"),
    (r"single_color_code_tracking", "单颜色块追踪"),
    (r"arrow_drawing", "绘制箭头"),
    (r"circle_drawing", "绘制圆"),
    (r"cross_drawing", "绘制十字"),
    (r"ellipse_drawing", "绘制椭圆"),
    (r"flood_fill", "漫水填充"),
    (r"image_drawing_alpha", "图像绘制（透明度混合）"),
    (r"image_drawing_advanced", "图像绘制（高级）"),
    (r"image_drawing", "图像绘制基础"),
    (r"keypoints_drawing", "绘制关键点"),
    (r"line_drawing", "绘制直线"),
    (r"rectangle_drawing", "绘制矩形"),
    (r"text_drawing", "绘制文字"),
    (r"^edges", "边缘检测"),
    (r"find_blobs", "色块检测"),
    (r"find_lines", "直线检测"),
    (r"find_rects", "矩形检测"),
    (r"^hog", "HOG 特征"),
    (r"^lbp", "LBP 特征"),
    (r"linear_regression", "线性回归拟合"),
    (r"adaptive_histogram", "自适应直方图均衡"),
    (r"blur_filter", "模糊滤波"),
    (r"color_binary_filter", "彩色二值化"),
    (r"color_light_removal", "去除光照影响（彩色）"),
    (r"edge_filter", "边缘滤波"),
    (r"erode_and_dilate", "腐蚀与膨胀"),
    (r"gamma_correction", "伽马校正"),
    (r"grayscale_bilateral", "灰度双边滤波"),
    (r"grayscale_binary_filter", "灰度二值化"),
    (r"grayscale_light_removal", "去除光照影响（灰度）"),
    (r"histogram_equalization", "直方图均衡"),
    (r"kernel_filters", "卷积核滤波"),
    (r"lens_correction", "镜头畸变校正"),
    (r"linear_polar", "线性极坐标变换"),
    (r"log_polar", "对数极坐标变换"),
    (r"mean_adaptive_threshold", "均值自适应阈值"),
    (r"mean_filter", "均值滤波"),
    (r"median_adaptive_threshold", "中值自适应阈值"),
    (r"median_filter", "中值滤波"),
    (r"midpoint_adaptive_threshold", "中点自适应阈值"),
    (r"midpoint_filter", "中点滤波"),
    (r"mode_adaptive_threshold", "众数自适应阈值"),
    (r"mode_filter", "众数滤波"),
    (r"negative", "图像反色"),
    (r"perspective_and_rotation", "透视+旋转校正"),
    (r"perspective_correction", "透视校正"),
    (r"rotation_correction", "旋转校正"),
    (r"sharpen_filter", "锐化滤波"),
    (r"unsharp_filter", "USM 锐化"),
    (r"vflip_hmirror", "翻转/镜像/转置"),
    (r"http_client", "HTTP 客户端（请求网页）"),
    (r"http_server", "HTTP 服务器（提供网页）"),
    (r"iperf3", "网络测速（iperf3）"),
    (r"network_lan", "有线网络配置"),
    (r"network_wlan", "WiFi 连接"),
    (r"tcp_client", "TCP 客户端"),
    (r"tcp_server", "TCP 服务器"),
    (r"udp_clinet|udp_client", "UDP 客户端"),
    (r"udp_server", "UDP 服务器"),
    (r"lvgl_touch", "LVGL 界面（带触摸）"),
    (r"lvgl_demo", "LVGL 界面基础"),
    (r"ClassificationApp", "AI Cube 图像分类应用"),
    (r"DetectionApp", "AI Cube 目标检测应用"),
    (r"MultiLabelApp", "AI Cube 多标签分类"),
    (r"OCR_Det", "AI Cube OCR 应用"),
    (r"SegmentationApp", "AI Cube 图像分割应用"),
    (r"SelfLearningApp", "AI Cube 自学习应用"),
    (r"helloworld", "Hello World 入门"),
]


def guess_by_name(name):
    for pat, desc in NAME_RULES:
        if re.search(pat, name, re.IGNORECASE):
            return desc
    return "（见源码）"


def main():
    rows = []
    for cat in sorted(os.listdir(BASE)):
        cdir = os.path.join(BASE, cat)
        if not os.path.isdir(cdir):
            continue
        files = sorted(f for f in os.listdir(cdir) if f.endswith(".py"))
        for f in files:
            p = os.path.join(cdir, f)
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as fh:
                    src = fh.read()
            except Exception:
                src = ""
            tags = [label for pat, label in TAGS if re.search(pat, src)]
            rows.append({
                "category": cat,
                "category_desc": CATEGORY_DESC.get(cat, ""),
                "file": f,
                "summary": summarize(p, src),
                "tags": tags,
                "lines": src.count("\n") + 1,
                "size": len(src),
            })

    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=2)

    # 生成 Markdown
    out = []
    out.append("# K230 V3.0 功能清单（由客户资料包 129 个示例整理）\n")
    out.append(f"> 来源：`客户资料\\3.应用案例\\`　共 **{len(rows)}** 个示例、{len(set(r['category'] for r in rows))} 个分类")
    out.append("> 生成时间：2026-12-01　板型：CanMV-K230-LP4 V3.0\n")
    out.append("---\n")

    # 汇总表
    out.append("## 一、能力总览\n")
    out.append("| 序号 | 功能域 | 示例数 | 说明 |")
    out.append("|---|---|---|---|")
    cats = []
    for r in rows:
        if r["category"] not in [c[0] for c in cats]:
            cats.append((r["category"], r["category_desc"]))
    for i, (c, d) in enumerate(cats, 1):
        n = sum(1 for r in rows if r["category"] == c)
        out.append(f"| {i} | {c} | {n} | {d} |")
    out.append("")

    # 明细
    out.append("\n---\n")
    out.append("## 二、逐项明细\n")
    for c, d in cats:
        out.append(f"\n### {c} — {d}\n")
        out.append("| 文件 | 功能 | 依赖/能力 | 行数 |")
        out.append("|---|---|---|---|")
        for r in rows:
            if r["category"] != c:
                continue
            tags = "、".join(r["tags"]) if r["tags"] else "—"
            summary = r["summary"].replace("|", "\\|")
            out.append(f"| `{r['file']}` | {summary} | {tags} | {r['lines']} |")

    # 硬件依赖汇总
    out.append("\n---\n")
    out.append("## 三、硬件依赖汇总\n")
    from collections import Counter
    cnt = Counter()
    for r in rows:
        for t in r["tags"]:
            cnt[t] += 1
    out.append("| 能力/外设 | 涉及示例数 |")
    out.append("|---|---|")
    for t, n in cnt.most_common():
        out.append(f"| {t} | {n} |")

    # 推荐上手顺序
    out.append("\n---\n")
    out.append("## 四、推荐上手顺序（从易到难）\n")
    out.append("| 阶段 | 目标 | 用哪个示例 | 需要硬件 |")
    out.append("|---|---|---|---|")
    out.append("| ① 验证链路 | 确认板子能跑、能出图 | `99-HelloWorld\\helloworld.py` | 无 |")
    out.append("| ② 摄像头预览 | 看到实时画面 | `10-Drawing\\image_drawing.py` | 摄像头 + HDMI |")
    out.append("| ③ 识别类 | 二维码 / 人脸 | `08-Codes\\find_qrcodes.py`、`04-AI-Demo\\face_detection.py` | 摄像头 |")
    out.append("| ④ 追踪类 | 颜色追踪 / 循线 | `09-Color-Tracking\\single_color_code_tracking.py` | 摄像头 |")
    out.append("| ⑤ 联动控制 | 识别结果驱动舵机 | 需自写（结合 ③④ + UART 舵机协议） | 总线舵机 |")
    out.append("| ⑥ 联网 | 上报数据 / 网页看图 | `14-Socket\\tcp_client.py`、`http_server.py` | 网线或 WiFi |")
    out.append("")

    with open(OUT_MD, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))

    print(f"示例数: {len(rows)}")
    print(f"输出: {OUT_MD}")
    print(f"输出: {OUT_JSON}")


if __name__ == "__main__":
    main()
