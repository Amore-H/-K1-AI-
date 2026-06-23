import glob
import os
import sys
import time
import argparse

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

import cv2


DEFAULT_CAMERAS = ["20", "22"]
PREFERRED_CAMERAS = DEFAULT_CAMERAS
WINDOW_NAME = "Dual Camera Test"
DEFAULT_WIDTH = 640
DEFAULT_HEIGHT = 480
DEFAULT_FPS = 60
CAPTURE_WIDTH = DEFAULT_WIDTH
CAPTURE_HEIGHT = DEFAULT_HEIGHT
CAPTURE_FPS = DEFAULT_FPS


def source_variants(source):
    source = str(source).strip()
    if source.startswith("/dev/video"):
        label = source
        return [
            (source, cv2.CAP_V4L2, f"{label}(path/V4L2)"),
            (source, 0, f"{label}(path/default)"),
        ]
    if source.isdigit():
        index = int(source)
        path = f"/dev/video{source}"
        return [
            (index, cv2.CAP_V4L2, f"video{source}(index/V4L2)"),
            (path, cv2.CAP_V4L2, f"{path}(path/V4L2)"),
            (index, 0, f"video{source}(index/default)"),
        ]
    return [
        (source, cv2.CAP_V4L2, f"{source}(V4L2)"),
        (source, 0, f"{source}(default)"),
    ]


def configure_capture(cap):
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAPTURE_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAPTURE_HEIGHT)
    cap.set(cv2.CAP_PROP_FPS, CAPTURE_FPS)


def try_open(source, read_retries=10):
    errors = []
    for cap_source, backend, label in source_variants(source):
        if backend:
            cap = cv2.VideoCapture(cap_source, backend)
        else:
            cap = cv2.VideoCapture(cap_source)

        configure_capture(cap)

        if not cap.isOpened():
            cap.release()
            errors.append(f"{label}: open failed")
            continue

        for _ in range(read_retries):
            ret, frame = cap.read()
            if ret and frame is not None:
                return cap, label, f"ok shape={frame.shape}"
            time.sleep(0.05)

        cap.release()
        errors.append(f"{label}: opened but read failed")

    return None, str(source), "; ".join(errors)


def open_camera(source, quiet=False):
    if not quiet:
        print(f"[CameraTest] 正在打开摄像头 {source} ...")
    cap, label, message = try_open(source)
    if cap is None:
        if not quiet:
            print(f"[CameraTest][错误] 无法打开摄像头 {source}: {message}")
        return None

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps_prop = cap.get(cv2.CAP_PROP_FPS)
    if not quiet:
        print(f"[CameraTest] 已打开 {label}: {width}x{height}, FPS属性={fps_prop}")
    return {
        "source": source,
        "label": label,
        "cap": cap,
        "frame_count": 0,
        "last_time": time.time(),
        "shown_fps": 0.0,
        "last_frame": None,
        "lost_count": 0,
    }


def video_sort_key(path):
    name = os.path.basename(path)
    if name.startswith("video") and name[5:].isdigit():
        return int(name[5:])
    return 9999


def build_candidates():
    candidates = []
    for item in PREFERRED_CAMERAS:
        if item not in candidates:
            candidates.append(item)
    for path in sorted(glob.glob("/dev/video*"), key=video_sort_key):
        if path.replace("/dev/video", "").isdigit() and path not in candidates:
            candidates.append(path)
    return candidates


def scan_cameras():
    candidates = build_candidates()

    print("[CameraTest] 扫描可用摄像头...")
    usable = []
    for item in candidates:
        cap, label, message = try_open(item, read_retries=3)
        if cap is not None:
            cap.release()
            usable.append(item)
            print(f"  [OK] {item}: {message}")
        else:
            print(f"  [FAIL] {item}: {message}")
    return usable


def auto_open_cameras(target_count=2):
    print("[CameraTest] 自动查找可同时打开的摄像头...")
    print("[CameraTest] 优先尝试 21、20，如果不够两路，会继续扫描 /dev/video*。")
    cameras = []
    for source in build_candidates():
        if len(cameras) >= target_count:
            break
        camera = open_camera(source, quiet=True)
        if camera is None:
            print(f"  [跳过] {source} 无法打开或无法读帧")
            continue
        cameras.append(camera)
        print(f"  [已占用测试] {camera['label']} 打开成功，继续寻找下一路...")
    return cameras


def draw_status(frame, state):
    cv2.putText(
        frame,
        f"{state['label']} FPS:{state['shown_fps']:.1f}",
        (10, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (0, 255, 255),
        2,
    )
    return frame


def resize_to_height(frame, height):
    src_height, src_width = frame.shape[:2]
    if src_height == height:
        return frame
    width = max(1, int(src_width * height / src_height))
    return cv2.resize(frame, (width, height))


def make_placeholder(state, width=640, height=480):
    frame = 255 * cv2.UMat(height, width, cv2.CV_8UC3).get()
    cv2.putText(
        frame,
        f"{state['label']} no frame",
        (30, height // 2),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.9,
        (0, 0, 255),
        2,
    )
    return frame


def run_opened_cameras(cameras):
    if not cameras:
        print("[CameraTest][错误] 没有任何摄像头打开成功。")
        print("可尝试:")
        print("  python tools/test_video21.py --scan")
        print("  python tools/test_video21.py --auto")
        print("  python tools/test_video21.py --single 20")
        print("  python tools/test_video21.py --single 21")
        return

    if len(cameras) == 1:
        print("[CameraTest][提示] 只打开了一路摄像头，仍会继续显示。")
        print("[CameraTest][提示] 如果 20/21 谁先打开谁能用，通常说明它们可能属于同一个物理摄像头。")
        print("[CameraTest][提示] 请运行 v4l2-ctl --list-devices 查看两台摄像头真实节点。")
    else:
        labels = ", ".join(camera["label"] for camera in cameras)
        print(f"[CameraTest] 已同时打开 {len(cameras)} 路摄像头: {labels}")
    print("[CameraTest] 按 q 退出，按 s 保存当前画面。")

    while True:
        frames = []
        now = time.time()
        for camera in cameras:
            ret, frame = camera["cap"].read()
            if ret and frame is not None:
                camera["last_frame"] = frame
                camera["lost_count"] = 0
                camera["frame_count"] += 1
            else:
                camera["lost_count"] += 1
                if camera["lost_count"] == 1 or camera["lost_count"] % 100 == 0:
                    print(f"[CameraTest][警告] {camera['label']} 读帧失败 {camera['lost_count']} 次，继续等待...")
                frame = camera["last_frame"] if camera["last_frame"] is not None else make_placeholder(camera)

            elapsed = now - camera["last_time"]
            if elapsed >= 1.0:
                camera["shown_fps"] = camera["frame_count"] / elapsed
                camera["frame_count"] = 0
                camera["last_time"] = now
                print(f"[CameraTest] {camera['label']} 实时FPS: {camera['shown_fps']:.2f}")

            frames.append(draw_status(frame.copy(), camera))

        target_height = min(frame.shape[0] for frame in frames)
        display_frames = [resize_to_height(frame, target_height) for frame in frames]
        display = cv2.hconcat(display_frames)
        cv2.imshow(WINDOW_NAME, display)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("s"):
            filename = f"dual_camera_snapshot_{int(time.time())}.jpg"
            cv2.imwrite(filename, display)
            print(f"[CameraTest] 已保存截图: {filename}")

    for camera in cameras:
        camera["cap"].release()
    cv2.destroyAllWindows()
    print("[CameraTest] 已退出。")


def run_multi_camera(sources):
    cameras = []
    for source in sources:
        camera = open_camera(source)
        if camera is not None:
            cameras.append(camera)
    run_opened_cameras(cameras)


def run_auto_camera():
    cameras = auto_open_cameras(target_count=2)
    run_opened_cameras(cameras)


def print_usage():
    print("用法:")
    print("  python tools/test_video21.py                    # 直接打开 20 和 22")
    print("  python tools/test_video21.py --auto             # 自动寻找两路能同时打开的摄像头")
    print("  python tools/test_video21.py --dual 20 22       # 同时打开指定两路")
    print("  python tools/test_video21.py --single 20        # 只打开一路")
    print("  python tools/test_video21.py --scan             # 扫描摄像头")
    print("  python tools/test_video21.py --dual 20 22 --fps 30 --size 640x480")
    print("提示:")
    print("  如果双摄只能开一路，先分别测试 --single 20 和 --single 21。")
    print("  如果 20/21 谁先打开谁能用，请运行 v4l2-ctl --list-devices 查看真实节点。")


def parse_size(value):
    text = str(value).lower().replace("*", "x")
    if "x" not in text:
        raise argparse.ArgumentTypeError("分辨率格式应为 宽x高，例如 640x480")
    width_text, height_text = text.split("x", 1)
    try:
        width = int(width_text)
        height = int(height_text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("分辨率必须是数字，例如 640x480") from exc
    if width <= 0 or height <= 0:
        raise argparse.ArgumentTypeError("分辨率必须大于 0")
    return width, height


def parse_args(argv):
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("command", nargs="?")
    parser.add_argument("sources", nargs="*")
    parser.add_argument("--fps", type=int, default=DEFAULT_FPS)
    parser.add_argument("--size", type=parse_size, default=(DEFAULT_WIDTH, DEFAULT_HEIGHT))
    parser.add_argument("-h", "--help", action="store_true")
    return parser.parse_args(argv)


def main():
    global CAPTURE_WIDTH, CAPTURE_HEIGHT, CAPTURE_FPS

    args = parse_args(sys.argv[1:])
    CAPTURE_FPS = max(1, args.fps)
    CAPTURE_WIDTH, CAPTURE_HEIGHT = args.size

    if args.help:
        print_usage()
        return
    print(f"[CameraTest] 目标采集参数: {CAPTURE_WIDTH}x{CAPTURE_HEIGHT}, {CAPTURE_FPS}fps, MJPG")

    if args.command == "--scan":
        scan_cameras()
        return
    if args.command == "--auto":
        run_auto_camera()
        return
    if args.command is None:
        run_multi_camera(DEFAULT_CAMERAS)
        return
    if args.command == "--single":
        source = args.sources[0] if args.sources else "21"
        run_multi_camera([source])
        return
    if args.command == "--dual":
        sources = args.sources if args.sources else PREFERRED_CAMERAS
        run_multi_camera(sources[:2])
        return

    run_multi_camera([args.command] + args.sources)


if __name__ == "__main__":
    main()
