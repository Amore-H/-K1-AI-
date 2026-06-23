# config.py
import os

# 动态获取当前项目根目录的绝对路径
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))


def _env_float(name, default):
    value = os.environ.get(name, str(default)).strip()
    try:
        return float(value)
    except ValueError:
        print(f"[Config][WARN] {name}={value!r} 不是有效数字，使用默认值 {default}")
        return float(default)


def _env_int(name, default):
    value = os.environ.get(name, str(default)).strip()
    try:
        return int(value)
    except ValueError:
        print(f"[Config][WARN] {name}={value!r} 不是有效整数，使用默认值 {default}")
        return int(default)

# ==========================================
# 硬件与系统配置
# ==========================================
CAMERA_ID = int(os.environ.get("K1_OCR_CAMERA_ID", "22"))
CAMERA_SOURCE = os.environ.get("K1_OCR_CAMERA_SOURCE", str(CAMERA_ID))
FACE_CAMERA_ID = int(os.environ.get("K1_FACE_CAMERA_ID", "20"))
FACE_CAMERA_SOURCE = os.environ.get("K1_FACE_CAMERA_SOURCE", str(FACE_CAMERA_ID))
CAMERA_AUTO_SCAN = os.environ.get("K1_CAMERA_AUTO_SCAN", "1") == "1"
CAMERA_AUTO_REOPEN = os.environ.get("K1_CAMERA_AUTO_REOPEN", "0") == "1"
CAMERA_CANDIDATES = os.environ.get("K1_CAMERA_CANDIDATES", "20,21,22").split(",")
CAMERA_SCAN_ALL_DEVICES = os.environ.get("K1_CAMERA_SCAN_ALL_DEVICES", "0") == "1"
CAMERA_REOPEN_FAILURES = 150
CAMERA_REOPEN_DELAY = 1.0
CAMERA_LOST_LOG_INTERVAL = 3.0
CAMERA_OPEN_READ_RETRIES = 10
CAMERA_OPEN_ATTEMPTS = 5
CAMERA_OPEN_RETRY_DELAY = 0.5
PWM_SOCK_PATH = "/run/pwm_control_uds.sock"
STATE_DB_PATH = os.path.join(ROOT_DIR, "data", "smart_locker_state.json")

# 柜格初始布局：后续接入真实柜门/龙门架时，可把 door_id、坐标等字段扩展进来。
LOCKER_LAYOUT = [
    {"locker_id": "S01", "size": "small"},
    {"locker_id": "S02", "size": "small"},
    {"locker_id": "M01", "size": "medium"},
    {"locker_id": "M02", "size": "medium"},
    {"locker_id": "L01", "size": "large"},
]

# Business allocation rule for the current demo:
#   large package -> S01, S02
#   small/medium package -> M01, M02, L01
# L02 is not configured in this hardware map yet, so L01 is used as the third
# small-package slot until L02 coordinates are added.
STORE_LOCKER_POOLS = {
    "large": ["S01", "S02"],
    "medium": ["M01", "M02", "L01"],
    "small": ["M01", "M02", "L01"],
}
PACKAGE_SIZE_BY_PHONE = {
    "13682479740": "large",
    "18965432107": "large",
    "18623456789": "small",
    "13128726665": "small",
}
DEMO_RECIPIENTS = {
    "13128726665": {"name": "全泽", "face_ids": ["qz", "quanze", "全泽"]},
    "18965432107": {"name": "黄桂", "face_ids": ["hg", "黄桂"]},
    "18623456789": {"name": "周子浩", "face_ids": ["zzh", "周子浩"]},
    "13682479740": {"name": "张宇星", "face_ids": ["zyx", "张宇星"]},
}
DEMO_NAME_TO_PHONE = {
    item["name"]: phone
    for phone, item in DEMO_RECIPIENTS.items()
}
DEMO_FACE_ID_TO_PHONE = {
    face_id: phone
    for phone, item in DEMO_RECIPIENTS.items()
    for face_id in item.get("face_ids", [])
}

# 柜格到硬件动作的映射。x/y 单位为 cm，坐标为二维龙门架目标点。
# 当前柜体布局为横坐标 2 * 纵坐标 3，其中 (1, 3) 暂无柜格：
#   (1,1) -> S01: x=9,  y=21
#   (1,2) -> S02: x=9,  y=54
#   (2,1) -> M01: x=33, y=8
#   (2,2) -> M02: x=33, y=34
#   (2,3) -> L01: x=33, y=54
LOCKER_HARDWARE_MAP = {
    "S01": {"door_id": 1, "size": "small", "x": 9, "y": 21, "action": "gantry_xy", "grid": [1, 1], "unlock_gpio": ""},
    "S02": {"door_id": 2, "size": "small", "x": 9, "y": 54, "action": "gantry_xy", "grid": [1, 2], "unlock_gpio": "50"},
    "M01": {"door_id": 3, "size": "medium", "x": 33, "y": 8, "action": "gantry_xy", "grid": [2, 1], "unlock_gpio": ""},
    "M02": {"door_id": 4, "size": "medium", "x": 33, "y": 34, "action": "gantry_xy", "grid": [2, 2], "unlock_gpio": ""},
    "L01": {"door_id": 5, "size": "large", "x": 33, "y": 54, "action": "gantry_xy", "grid": [2, 3], "unlock_gpio": ""},
}
GANTRY_HOME_POSITION = {"x": 0, "y": 0}
GANTRY_RETURN_HOME = os.environ.get("K1_GANTRY_RETURN_HOME", "1") == "1"
GANTRY_MOVE_TIMEOUT_S = 70

# 入柜推包舵机：当前演示接在 GPIO49，可用 K1_SERVO_GPIO 临时覆盖。
SERVO_GPIO = os.environ.get("K1_SERVO_GPIO", "49").strip()
SERVO_REST_ANGLE = _env_float("K1_SERVO_REST_ANGLE", 0)
SERVO_PUSH_ANGLE = _env_float("K1_SERVO_PUSH_ANGLE", 90)
SERVO_PUSH_HOLD_S = _env_float("K1_SERVO_PUSH_HOLD_S", 0.8)
SERVO_REST_HOLD_S = _env_float("K1_SERVO_REST_HOLD_S", 0.4)
SERVO_MIN_US = _env_int("K1_SERVO_MIN_US", 500)
SERVO_MAX_US = _env_int("K1_SERVO_MAX_US", 2500)
SERVO_PERIOD_S = _env_float("K1_SERVO_PERIOD_S", 0.02)  # 50Hz

# 连续旋转舵机 + 齿轮推杆。正距离推出，负距离回退。
SERVO_STOP_US = _env_int("K1_SERVO_STOP_US", 1500)
SERVO_FORWARD_US = _env_int("K1_SERVO_FORWARD_US", 2000)
SERVO_REVERSE_US = _env_int("K1_SERVO_REVERSE_US", 1000)
SERVO_CM_PER_REV = _env_float("K1_SERVO_CM_PER_REV", 13.0)
SERVO_SECONDS_PER_REV = _env_float("K1_SERVO_SECONDS_PER_REV", 1.0)

# 当前演示用连续旋转舵机定时推杆动作：推出后再回收。
# 正/反方向持续时间分开配置，用于补偿机构回程误差。
SERVO_CENTER_US = _env_int("K1_SERVO_CENTER_US", 1215)
SERVO_DELTA_US = _env_int("K1_SERVO_DELTA_US", 500)
SERVO_PUSH_OUT_S = _env_float("K1_SERVO_PUSH_OUT_S", 5.8)
SERVO_PULL_BACK_S = _env_float("K1_SERVO_PULL_BACK_S", 5.58)

# 取件门锁只负责自动解锁/开门；关门由人工手动完成。
# 单柜解锁脚优先在 LOCKER_HARDWARE_MAP[locker_id]["unlock_gpio"] 中配置。
# 当前电子门锁默认接 GPIO50。默认低电平，开锁时输出高电平短脉冲。
DEMO_LOCK_GPIO = os.environ.get("K1_DEMO_LOCK_GPIO", "").strip()
DEMO_LOCK_ACTIVE_VALUE = _env_int("K1_DEMO_LOCK_ACTIVE_VALUE", 1)
MAX_LOCK_PULSE_S = 2.0
DEMO_LOCK_PULSE_S = min(_env_float("K1_DEMO_LOCK_PULSE_S", 0.5), MAX_LOCK_PULSE_S)

# 包裹大小检测阈值，当前按摄像头画面中的外接矩形面积粗分。
PACKAGE_SMALL_TH = 5000
PACKAGE_MEDIUM_TH = 15000
PACKAGE_MIN_AREA = 1500
PACKAGE_LABEL_WHITE_MIN = _env_int("K1_PACKAGE_LABEL_WHITE_MIN", 200)
PACKAGE_LABEL_WHITE_RATIO_MAX = _env_float("K1_PACKAGE_LABEL_WHITE_RATIO_MAX", 0.55)
PACKAGE_ROI_LEFT_RATIO = _env_float("K1_PACKAGE_ROI_LEFT_RATIO", 0.08)
PACKAGE_ROI_RIGHT_RATIO = _env_float("K1_PACKAGE_ROI_RIGHT_RATIO", 0.92)
PACKAGE_ROI_TOP_RATIO = _env_float("K1_PACKAGE_ROI_TOP_RATIO", 0.12)
PACKAGE_ROI_BOTTOM_RATIO = _env_float("K1_PACKAGE_ROI_BOTTOM_RATIO", 0.95)
PACKAGE_MAX_AREA_RATIO = _env_float("K1_PACKAGE_MAX_AREA_RATIO", 0.45)
PACKAGE_BORDER_MARGIN_PX = _env_int("K1_PACKAGE_BORDER_MARGIN_PX", 8)
PACKAGE_DEMO_ALLOW_DUPLICATE_TRACKING = os.environ.get("K1_PACKAGE_DEMO_ALLOW_DUPLICATE_TRACKING", "1") == "1"

# ==========================================
# 人脸识别模型路径配置
# ==========================================
FACE_DET_MODEL = os.path.join(ROOT_DIR, "models", "yolov5n-face_320_cut.q.onnx")
FACE_REC_MODEL = os.path.join(ROOT_DIR, "models", "arcface_mobilefacenet_cut.q.onnx")
FACES_DIR = os.path.join(ROOT_DIR, "faces")
FACE_USE_CPU = os.environ.get("K1_FACE_USE_CPU", "0") == "1"

# ==========================================
# OCR 模型路径配置
# ==========================================
OCR_DET = os.path.join(ROOT_DIR, "models", "ppocr3_det_fixed.onnx")
OCR_REC = os.path.join(ROOT_DIR, "models", "ppocr_rec_fixed.onnx")
OCR_DICT = os.path.join(ROOT_DIR, "models", "rec_word_dict.txt")
