import json
import os
import select
import socket
import sys
import threading
import time
from collections import deque

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import config  # noqa: E402
from core.gpio_actuators import ensure_output_gpio, pulse_gpio, servo_pull_back, servo_push_out  # noqa: E402


# DM542 common-anode wiring:
#   PUL+ -> +5V, PUL- -> K1 PWM output
#   DIR+ -> +5V, DIR- -> K1 GPIO output
# This makes the driver inputs active-low from the K1 side.
DM542_COMMON_ANODE = os.environ.get("K1_DM542_COMMON_ANODE", "1") == "1"
PWM_POLARITY = "inversed" if DM542_COMMON_ANODE else "normal"
DIR_ACTIVE_LOW = DM542_COMMON_ANODE

# Two limit inputs are used as safety stops. The current limit modules output
# 0 when triggered, so either GPIO reading LIMIT_ACTIVE_VALUE stops all PWM.
LIMITS_ENABLED = os.environ.get("K1_LIMITS_ENABLED", "0") == "1"
LIMIT_ACTIVE_VALUE = int(os.environ.get("K1_LIMIT_ACTIVE_VALUE", "0"))
DEFAULT_LIMIT_GPIO_INPUTS = tuple(
    int(item.strip())
    for item in os.environ.get("K1_LIMIT_GPIOS", "71,73").split(",")
    if item.strip()
)
LIMIT_GPIO_BY_AXIS = {
    "x": int(os.environ.get("K1_X_LIMIT_GPIO", str(DEFAULT_LIMIT_GPIO_INPUTS[0] if len(DEFAULT_LIMIT_GPIO_INPUTS) > 0 else 71))),
    "y": int(os.environ.get("K1_Y_LIMIT_GPIO", str(DEFAULT_LIMIT_GPIO_INPUTS[1] if len(DEFAULT_LIMIT_GPIO_INPUTS) > 1 else 73))),
}
LIMIT_GPIO_INPUTS = tuple(dict.fromkeys(LIMIT_GPIO_BY_AXIS.values()))
# Limit sensor outputs can be noisy near switching points. Treat a limit as
# active when enough samples in a short window read the active level.
LIMIT_DEBOUNCE_READS = int(os.environ.get("K1_LIMIT_DEBOUNCE_READS", "10"))
LIMIT_ACTIVE_THRESHOLD = int(os.environ.get("K1_LIMIT_ACTIVE_THRESHOLD", "1"))
LIMIT_DEBOUNCE_INTERVAL = float(os.environ.get("K1_LIMIT_DEBOUNCE_INTERVAL", "0.005"))
LIMIT_POLL_INTERVAL = 0.02
SOCK_PATH = "/run/pwm_control_uds.sock"

# Direction 0 is the logical positive coordinate direction; direction 1 is
# the logical negative coordinate direction. If wiring changes and the real
# motor moves opposite to software coordinates, invert DIR output per axis.
DEFAULT_INVERT_DIR = os.environ.get("K1_INVERT_DIR", "1") == "1"
# Current wiring:
#   X pulse/PWM: PWM7  / GPIO37 / physical pin 40 -> pwmchip1/pwm0
#   Y pulse/PWM: PWM4                         -> pwmchip0/pwm0
#   Limit inputs: GPIO71 and GPIO73 by default, active when input reads 0
AXIS_CONFIGS = {
    "x": {
        "pwmchip": os.environ.get("K1_X_PWMCHIP", os.environ.get("K1_PWMCHIP", "/sys/class/pwm/pwmchip1")),
        "pwm_index": int(os.environ.get("K1_X_PWM_INDEX", os.environ.get("K1_PWM_INDEX", "0"))),
        "dir_gpio": int(os.environ.get("K1_X_DIR_GPIO", os.environ.get("K1_DIR_GPIO", "70"))),
        "limit_negative_gpio": int(os.environ.get("K1_X_LIMIT_NEG_GPIO", "71")),
        "limit_positive_gpio": int(os.environ.get("K1_X_LIMIT_POS_GPIO", "72")),
        "allowed_positions_cm": tuple(
            float(item.strip())
            for item in os.environ.get("K1_X_ALLOWED_POSITIONS_CM", "0,9,33").split(",")
            if item.strip()
        ),
        "motion_speed": float(os.environ.get("K1_X_MOTION_SPEED", os.environ.get("K1_MOTION_SPEED", "1000"))),
        "invert_dir": os.environ.get("K1_X_INVERT_DIR", "1" if DEFAULT_INVERT_DIR else "0") == "1",
    },
    "y": {
        "pwmchip": os.environ.get("K1_Y_PWMCHIP", "/sys/class/pwm/pwmchip0"),
        "pwm_index": int(os.environ.get("K1_Y_PWM_INDEX", "0")),
        "dir_gpio": int(os.environ.get("K1_Y_DIR_GPIO", "72")),
        "limit_negative_gpio": int(os.environ.get("K1_Y_LIMIT_NEG_GPIO", "73")),
        "limit_positive_gpio": int(os.environ.get("K1_Y_LIMIT_POS_GPIO", "74")),
        "allowed_positions_cm": tuple(
            float(item.strip())
            for item in os.environ.get("K1_Y_ALLOWED_POSITIONS_CM", "0,8,21,34,54").split(",")
            if item.strip()
        ),
        "motion_speed": float(os.environ.get("K1_Y_MOTION_SPEED", os.environ.get("K1_MOTION_SPEED", "1000"))),
        "invert_dir": os.environ.get("K1_Y_INVERT_DIR", "1" if DEFAULT_INVERT_DIR else "0") == "1",
    },
}

period = int(os.environ.get("K1_PWM_PERIOD_NS", "625000"))  # 1600Hz
PWM_FREQUENCY_HZ = 1_000_000_000 / period
MAX_RUN_MS = int(os.environ.get("K1_MAX_RUN_MS", "120000"))
MOTION_DISTANCE_UNIT = "cm"
MOTION_FORMULA = "time_ms = distance_cm * axis_speed / frequency * 1000"

axes = {
    name: {
        "lock": threading.Lock(),
        "enabled": False,
        "direction": 0,
        "motion_start_time": None,
        "motion_start_direction": None,
        "motion_target_distance": None,
        "motion_signed_distance": None,
        "motion_target_ms": None,
        "position_cm": 0.0,
        "history": deque(maxlen=100),
    }
    for name in AXIS_CONFIGS
}


def write(path, value):
    with open(path, "w", encoding="utf-8") as f:
        f.write(str(value))


def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read().strip()


def write_if_exists(path, value):
    if not os.path.exists(path):
        return False
    try:
        write(path, value)
        return True
    except OSError as exc:
        print(f"[PWM] cannot write {path}={value}: {exc}")
        return False


def axis_config(axis):
    if axis not in AXIS_CONFIGS:
        raise ValueError(f"unsupported axis: {axis}")
    return AXIS_CONFIGS[axis]


def axis_pwm_base(axis):
    cfg = axis_config(axis)
    return f"{cfg['pwmchip']}/pwm{cfg['pwm_index']}"


def axis_enable_path(axis):
    return f"{axis_pwm_base(axis)}/enable"


def axis_polarity_path(axis):
    return f"{axis_pwm_base(axis)}/polarity"


def gpio_path(gpio):
    return f"/sys/class/gpio/gpio{gpio}"


def axis_dir_path(axis):
    return gpio_path(axis_config(axis)["dir_gpio"])


def limit_gpio(axis, side):
    key = "limit_positive_gpio" if side == "positive" else "limit_negative_gpio"
    return axis_config(axis)[key]


def limit_path(axis, side):
    return gpio_path(limit_gpio(axis, side))


def direction_gpio_value(direction, axis=None):
    value = int(direction)
    if axis is not None and axis_config(axis).get("invert_dir"):
        value = 1 - value
    return 1 - value if DIR_ACTIVE_LOW else value


def ensure_pwm_exported(axis):
    cfg = axis_config(axis)
    base = axis_pwm_base(axis)
    if not os.path.exists(base):
        write(f"{cfg['pwmchip']}/export", cfg["pwm_index"])
        for _ in range(20):
            if os.path.exists(base):
                break
            time.sleep(0.05)
        else:
            raise RuntimeError(f"{base} not created")


def reset_pwm_export(axis):
    cfg = axis_config(axis)
    base = axis_pwm_base(axis)
    if os.path.exists(base):
        try:
            write(axis_enable_path(axis), 0)
        except OSError:
            pass
        write(f"{cfg['pwmchip']}/unexport", cfg["pwm_index"])
        for _ in range(20):
            if not os.path.exists(base):
                break
            time.sleep(0.05)
    ensure_pwm_exported(axis)


def ensure_gpio_exported(gpio):
    path = gpio_path(gpio)
    if not os.path.exists(path):
        try:
            write("/sys/class/gpio/export", gpio)
        except PermissionError as exc:
            raise RuntimeError(
                f"没有权限导出 GPIO{gpio}，请用 sudo 启动 daemon/pwm_server.py"
            ) from exc
        time.sleep(0.1)
    return path


def init_dir_gpio(axis):
    ensure_gpio_exported(axis_config(axis)["dir_gpio"])
    write(f"{axis_dir_path(axis)}/direction", "out")
    write(f"{axis_dir_path(axis)}/value", direction_gpio_value(axes[axis]["direction"], axis))


def init_limit_gpios():
    if not LIMITS_ENABLED:
        return

    for gpio in LIMIT_GPIO_INPUTS:
        path = ensure_gpio_exported(gpio)
        write(f"{path}/direction", "in")

        edge_path = f"{path}/edge"
        if os.path.exists(edge_path):
            try:
                write(edge_path, "both")
            except OSError as exc:
                print(f"[Limit] GPIO{gpio} edge interrupt unavailable, fallback to polling: {exc}")


def read_limit_raw(gpio):
    if not LIMITS_ENABLED:
        return 1 - LIMIT_ACTIVE_VALUE

    try:
        return int(read(f"{gpio_path(gpio)}/value"))
    except Exception as exc:
        print(f"[Limit] GPIO{gpio} read failed, treat as active for safety: {exc}")
        return LIMIT_ACTIVE_VALUE


def get_safety_limit_states():
    if not LIMITS_ENABLED:
        return {f"GPIO{gpio}": False for gpio in LIMIT_GPIO_INPUTS}

    return {
        f"GPIO{gpio}": is_limit_gpio_active(gpio)
        for gpio in LIMIT_GPIO_INPUTS
    }


def get_safety_limit_raw_values():
    if not LIMITS_ENABLED:
        return {}

    return {
        f"GPIO{gpio}": read_limit_raw(gpio)
        for gpio in LIMIT_GPIO_INPUTS
    }


def active_safety_limits():
    return [name for name, active in get_safety_limit_states().items() if active]


def axis_limit_gpio(axis):
    if axis not in LIMIT_GPIO_BY_AXIS:
        raise ValueError(f"unsupported axis: {axis}")
    return LIMIT_GPIO_BY_AXIS[axis]


def is_limit_gpio_active(gpio):
    if not LIMITS_ENABLED:
        return False

    reads = max(1, LIMIT_DEBOUNCE_READS)
    threshold = max(1, min(LIMIT_ACTIVE_THRESHOLD, reads))
    active_reads = 0
    for index in range(reads):
        if read_limit_raw(gpio) == LIMIT_ACTIVE_VALUE:
            active_reads += 1
            if active_reads >= threshold:
                return True
        if index < reads - 1:
            time.sleep(LIMIT_DEBOUNCE_INTERVAL)
    return False


def active_axis_limits(axis):
    if not LIMITS_ENABLED:
        return []

    gpio = axis_limit_gpio(axis)
    return [f"GPIO{gpio}"] if is_limit_gpio_active(gpio) else []


def get_axis_limit_states(axis):
    gpio = axis_limit_gpio(axis)
    return {f"GPIO{gpio}": is_limit_gpio_active(gpio)}


def get_limit_states():
    return {axis: get_axis_limit_states(axis) for axis in AXIS_CONFIGS}


def active_limits_for_direction(axis, direction=None):
    if not LIMITS_ENABLED:
        return []

    return active_axis_limits(axis)


def set_axis_direction(axis, direction):
    direction = int(direction)
    if direction not in (0, 1):
        raise ValueError(f"unsupported direction: {direction}")

    state = axes[axis]
    with state["lock"]:
        state["direction"] = direction
        write(f"{axis_dir_path(axis)}/value", direction_gpio_value(direction, axis))

        if state["enabled"] and active_limits_for_direction(axis, direction):
            write(axis_enable_path(axis), 0)
            state["enabled"] = False
            return False

    return True


def record_axis_motion(axis, reason):
    state = axes[axis]
    if state["motion_start_time"] is None:
        return

    end_time = time.time()
    duration_ms = int(round((end_time - state["motion_start_time"]) * 1000))

    state["history"].append(
        {
            "axis": axis,
            "direction": state["motion_start_direction"],
            "started_at": state["motion_start_time"],
            "ended_at": end_time,
            "duration_ms": duration_ms,
            "distance": state["motion_target_distance"],
            "signed_distance": state["motion_signed_distance"],
            "position_cm": state["position_cm"],
            "target_ms": state["motion_target_ms"],
            "reason": reason,
        }
    )


def set_axis_enabled(axis, enabled, stop_reason="manual_stop"):
    state = axes[axis]
    with state["lock"]:
        hit_limits = active_limits_for_direction(axis)
        if enabled and hit_limits:
            write(axis_enable_path(axis), 0)
            state["enabled"] = False
            return False

        write(axis_enable_path(axis), int(enabled))
        enabled = bool(enabled)
        if enabled and not state["enabled"]:
            state["motion_start_time"] = time.time()
            state["motion_start_direction"] = state["direction"]
        elif not enabled and state["enabled"]:
            record_axis_motion(axis, stop_reason)
            state["motion_start_time"] = None
            state["motion_start_direction"] = None
            state["motion_target_distance"] = None
            state["motion_signed_distance"] = None
            state["motion_target_ms"] = None

        state["enabled"] = enabled
        return True


def set_axis_motion_target(axis, distance=None, signed_distance=None, target_ms=None):
    state = axes[axis]
    with state["lock"]:
        state["motion_target_distance"] = distance
        state["motion_signed_distance"] = signed_distance
        state["motion_target_ms"] = target_ms


def stop_axis(axis, reason=""):
    was_enabled = axes[axis]["enabled"]
    set_axis_enabled(axis, False, reason or "manual_stop")
    if reason and was_enabled:
        print(f"[Motor] {axis} stopped: {reason}")


def stop_all_axes(reason=""):
    for axis in AXIS_CONFIGS:
        stop_axis(axis, reason)


def run_axis_for_seconds(axis, seconds, distance=None, signed_distance=None, target_ms=None):
    set_axis_motion_target(axis, distance, signed_distance, target_ms)

    if not set_axis_enabled(axis, True):
        print(f"[Motor] {axis} run rejected: active limits={active_limits_for_direction(axis)}")
        return

    deadline = time.time() + seconds
    while time.time() < deadline:
        hit_limits = active_limits_for_direction(axis)
        if hit_limits:
            stop_axis(axis, f"limit active: {hit_limits}")
            return
        time.sleep(LIMIT_POLL_INTERVAL)

    stop_axis(axis, "timer elapsed")


def run_axis_for_seconds_after_start(axis, start_event, done_event, seconds, distance, signed_distance, target_ms):
    try:
        start_event.wait()
        run_axis_for_seconds(axis, seconds, distance, signed_distance, target_ms)
    finally:
        done_event.set()


def distance_to_ms(axis, distance):
    distance = float(distance)
    if distance <= 0:
        raise ValueError("运动距离必须大于 0")
    return distance * axis_config(axis)["motion_speed"] / PWM_FREQUENCY_HZ * 1000.0


def parse_signed_move(axis, msg):
    if "signed_move" in msg:
        signed_distance = float(msg["signed_move"])
        if signed_distance == 0:
            raise ValueError("运动距离不能为 0 cm")
        direction = 0 if signed_distance > 0 else 1
        distance = abs(signed_distance)
        return direction, distance, signed_distance

    direction = int(msg.get("dir", axes[axis]["direction"]))
    distance = float(msg["move"])
    if distance <= 0:
        raise ValueError("运动距离必须大于 0 cm")
    signed_distance = distance if direction == 0 else -distance
    return direction, distance, signed_distance


def validate_axis_target(axis, target_cm):
    target_cm = float(target_cm)
    allowed = axis_config(axis)["allowed_positions_cm"]
    if target_cm not in allowed:
        allowed_text = ", ".join(str(int(x)) if x.is_integer() else str(x) for x in allowed)
        raise ValueError(f"{axis.upper()} 目标位置只能是 {allowed_text} cm")
    return target_cm


def target_to_signed_move(axis, target_cm):
    target_cm = validate_axis_target(axis, target_cm)
    return target_cm - axes[axis]["position_cm"]


def start_axis_move(axis, signed_distance):
    if signed_distance == 0:
        return None

    direction, distance, signed_distance, run_ms = prepare_axis_move(axis, signed_distance)

    threading.Thread(
        target=run_axis_for_seconds,
        args=(axis, run_ms / 1000.0, distance, signed_distance, run_ms),
        daemon=True,
    ).start()
    axes[axis]["position_cm"] += signed_distance
    return run_ms


def prepare_axis_move(axis, signed_distance):
    direction, distance, signed_distance = parse_signed_move(axis, {"signed_move": signed_distance})
    run_ms = distance_to_ms(axis, distance)
    if run_ms <= 0:
        raise ValueError("换算后的运行时间必须大于 0 ms")
    if run_ms > MAX_RUN_MS:
        raise ValueError(f"运行时间过长，最大允许 {MAX_RUN_MS} ms")

    if not set_axis_direction(axis, direction):
        raise RuntimeError(f"{axis.upper()} axis limit active in selected direction")

    hit_limits = active_limits_for_direction(axis)
    if hit_limits:
        raise RuntimeError(f"{axis.upper()} axis limit active: {hit_limits}")

    return direction, distance, signed_distance, run_ms


def start_goto_xy(targets):
    signed_moves = {}
    for axis in ("x", "y"):
        if axis in targets:
            signed_moves[axis] = target_to_signed_move(axis, targets[axis])

    prepared = {}
    for axis, signed_distance in signed_moves.items():
        if signed_distance == 0:
            continue
        _, distance, signed_distance, run_ms = prepare_axis_move(axis, signed_distance)
        prepared[axis] = (distance, signed_distance, run_ms)

    start_event = threading.Event()
    started = {}
    done_events = {}
    for axis, (distance, signed_distance, run_ms) in prepared.items():
        done_event = threading.Event()
        threading.Thread(
            target=run_axis_for_seconds_after_start,
            args=(axis, start_event, done_event, run_ms / 1000.0, distance, signed_distance, run_ms),
            daemon=True,
        ).start()
        axes[axis]["position_cm"] += signed_distance
        started[axis] = run_ms
        done_events[axis] = done_event

    start_event.set()
    return {"started_ms": started, "done_events": done_events}


def push_parcel_hardware():
    gpio = getattr(config, "SERVO_GPIO", "")
    if not gpio:
        return {"ok": True, "skipped": True, "reason": "SERVO_GPIO not configured"}

    print(
        f"[Hardware] push rod out on GPIO{gpio}: "
        f"{config.SERVO_PUSH_OUT_S}s, center={config.SERVO_CENTER_US}, delta={config.SERVO_DELTA_US}"
    )
    servo_push_out(
        gpio,
        center_us=config.SERVO_CENTER_US,
        delta_us=config.SERVO_DELTA_US,
        seconds=config.SERVO_PUSH_OUT_S,
        period_s=config.SERVO_PERIOD_S,
    )
    time.sleep(0.2)
    print(f"[Hardware] pull rod back on GPIO{gpio}: {config.SERVO_PULL_BACK_S}s")
    servo_pull_back(
        gpio,
        center_us=config.SERVO_CENTER_US,
        delta_us=config.SERVO_DELTA_US,
        seconds=config.SERVO_PULL_BACK_S,
        period_s=config.SERVO_PERIOD_S,
    )
    return {
        "ok": True,
        "servo_gpio": int(gpio),
        "push_out_s": config.SERVO_PUSH_OUT_S,
        "pull_back_s": config.SERVO_PULL_BACK_S,
    }


def unlock_gpio_for_locker(locker_id=None):
    if locker_id:
        locker_id = normalize_locker_id(locker_id)
        hardware = config.LOCKER_HARDWARE_MAP[locker_id]
        gpio = hardware.get("unlock_gpio", hardware.get("lock_gpio", ""))
        if gpio:
            return str(gpio).strip(), locker_id
        return "", locker_id

    return str(getattr(config, "DEMO_LOCK_GPIO", "")).strip(), locker_id


def unlock_demo_door_hardware(locker_id=None):
    gpio, normalized_locker_id = unlock_gpio_for_locker(locker_id)
    if not gpio:
        if normalized_locker_id:
            print(f"[Hardware] {normalized_locker_id} has no real lock GPIO; simulate door opened.")
            return {
                "ok": True,
                "locker_id": normalized_locker_id,
                "simulated": True,
                "message": f"{normalized_locker_id} door opened",
            }
        print("[Hardware] unlock_gpio/DEMO_LOCK_GPIO 未配置，跳过真实解锁动作。")
        return {"ok": True, "skipped": True, "reason": "unlock GPIO not configured"}

    duration = min(float(getattr(config, "DEMO_LOCK_PULSE_S", 0.5)), config.MAX_LOCK_PULSE_S)
    active = int(getattr(config, "DEMO_LOCK_ACTIVE_VALUE", 1))
    print(f"[Hardware] unlock pulse for {normalized_locker_id or '-'}: GPIO{gpio}={active}, {duration}s")
    pulse_gpio(gpio, active_value=active, duration_s=duration)
    return {"ok": True, "locker_id": normalized_locker_id, "door_gpio": int(gpio), "pulse_s": duration}


def hardware_gpio_summary():
    items = []

    for axis, cfg in AXIS_CONFIGS.items():
        items.append({"gpio": cfg["dir_gpio"], "role": f"{axis.upper()} axis direction output"})
        items.append({"gpio": cfg["limit_negative_gpio"], "role": f"{axis.upper()} axis negative limit input"})
        items.append({"gpio": cfg["limit_positive_gpio"], "role": f"{axis.upper()} axis positive limit input"})

    if getattr(config, "SERVO_GPIO", ""):
        items.append({"gpio": int(config.SERVO_GPIO), "role": "parcel pusher servo output"})

    if getattr(config, "DEMO_LOCK_GPIO", ""):
        items.append({"gpio": int(config.DEMO_LOCK_GPIO), "role": "fallback/demo unlock pulse output"})

    for locker_id, hardware in sorted(config.LOCKER_HARDWARE_MAP.items()):
        gpio = str(hardware.get("unlock_gpio", hardware.get("lock_gpio", ""))).strip()
        if gpio:
            items.append({"gpio": int(gpio), "role": f"{locker_id} unlock pulse output"})

    usage = {}
    for item in items:
        usage.setdefault(item["gpio"], []).append(item["role"])

    return [
        {
            "gpio": gpio,
            "roles": roles,
            "conflict": len(roles) > 1,
        }
        for gpio, roles in sorted(usage.items())
    ]


def configured_unlock_gpios():
    gpios = set()

    demo_gpio = str(getattr(config, "DEMO_LOCK_GPIO", "")).strip()
    if demo_gpio:
        gpios.add(int(demo_gpio))

    for hardware in config.LOCKER_HARDWARE_MAP.values():
        gpio = str(hardware.get("unlock_gpio", hardware.get("lock_gpio", ""))).strip()
        if gpio:
            gpios.add(int(gpio))

    return sorted(gpios)


def init_unlock_gpios():
    active = int(getattr(config, "DEMO_LOCK_ACTIVE_VALUE", 1))
    idle = 0 if active else 1
    for gpio in configured_unlock_gpios():
        ensure_output_gpio(gpio, idle)
        print(f"[Hardware] unlock GPIO{gpio} initialized to idle={idle}")


def normalize_locker_id(locker_id):
    locker_id = (locker_id or "").strip().upper()
    if not locker_id:
        raise ValueError("locker_id is required")
    if locker_id not in config.LOCKER_HARDWARE_MAP:
        raise KeyError(f"unknown locker_id: {locker_id}")
    return locker_id


def wait_move_done(move):
    done_events = move.get("done_events", {}) if isinstance(move, dict) else {}
    if not done_events:
        return

    deadline = time.time() + config.GANTRY_MOVE_TIMEOUT_S
    for axis, done_event in done_events.items():
        remaining = deadline - time.time()
        if remaining <= 0 or not done_event.wait(remaining):
            raise TimeoutError(f"等待 {axis.upper()} 轴运动结束超时")

    deadline = time.time() + 1.0
    while time.time() < deadline:
        if not any(axes[axis]["enabled"] for axis in AXIS_CONFIGS):
            return
        time.sleep(0.02)
    raise TimeoutError("等待龙门架停止状态确认超时")


def store_to_locker_hardware(locker_id):
    locker_id = normalize_locker_id(locker_id)
    hardware = config.LOCKER_HARDWARE_MAP[locker_id]
    action = hardware.get("action")

    print(
        f"[Hardware] store parcel to {locker_id}: "
        f"x={hardware.get('x')}, y={hardware.get('y')}, action={action}"
    )

    if action == "motor_pulse":
        run_axis_for_seconds("x", 1)
        return {"ok": True, "locker_id": locker_id, "action": action}

    if action not in ("gantry_x", "gantry_xy"):
        raise ValueError(f"unsupported locker action: {action}")

    target_x = hardware.get("x")
    if target_x is None:
        raise ValueError(f"{locker_id} hardware missing x target")
    target_y = hardware.get("y", 0)

    move = start_goto_xy({"x": target_x, "y": target_y})
    wait_move_done(move)
    push_resp = push_parcel_hardware()

    if config.GANTRY_RETURN_HOME:
        home = getattr(config, "GANTRY_HOME_POSITION", {"x": 0, "y": 0})
        home_move = start_goto_xy({"x": home.get("x", 0), "y": home.get("y", 0)})
        wait_move_done(home_move)

    return {
        "ok": True,
        "locker_id": locker_id,
        "action": action,
        "target": {"x": target_x, "y": target_y},
        "started_ms": move.get("started_ms", {}),
        "pusher": push_resp,
    }


def limit_watchdog():
    if not LIMITS_ENABLED:
        print("[Limit] 限位 watchdog 未启动")
        return

    print(
        "[Limit] watchdog started: "
        f"active={LIMIT_ACTIVE_VALUE}, inputs={LIMIT_GPIO_BY_AXIS}, "
        f"samples={LIMIT_DEBOUNCE_READS}, threshold={LIMIT_ACTIVE_THRESHOLD}"
    )

    files = []
    poller = select.poll()

    try:
        for gpio in LIMIT_GPIO_INPUTS:
            value_file = open(f"{gpio_path(gpio)}/value", "r", encoding="utf-8")
            value_file.read()
            files.append(value_file)
            poller.register(value_file, select.POLLPRI | select.POLLERR)

        while True:
            events = poller.poll(int(LIMIT_POLL_INTERVAL * 1000))
            if events:
                for value_file in files:
                    value_file.seek(0)
                    value_file.read()

            for axis in AXIS_CONFIGS:
                hit_limits = active_axis_limits(axis)
                if hit_limits:
                    stop_axis(axis, f"limit active: {hit_limits}")
    except Exception as exc:
        print(f"[Limit] Interrupt watch failed, fallback to polling: {exc}")
        while True:
            for axis in AXIS_CONFIGS:
                hit_limits = active_axis_limits(axis)
                if hit_limits:
                    stop_axis(axis, f"limit active: {hit_limits}")
            time.sleep(LIMIT_POLL_INTERVAL)
    finally:
        for value_file in files:
            try:
                value_file.close()
            except Exception:
                pass


def init_axis(axis):
    ensure_pwm_exported(axis)
    init_dir_gpio(axis)

    try:
        if read(axis_enable_path(axis)) != "0":
            write(axis_enable_path(axis), 0)

        write(f"{axis_pwm_base(axis)}/period", period)
        write(f"{axis_pwm_base(axis)}/duty_cycle", period // 2)
    except OSError as exc:
        print(f"[PWM] reset {axis} export after init failure: {exc}")
        reset_pwm_export(axis)
        write(f"{axis_pwm_base(axis)}/period", period)
        write(f"{axis_pwm_base(axis)}/duty_cycle", period // 2)

    write_if_exists(axis_polarity_path(axis), PWM_POLARITY)
    write(axis_enable_path(axis), 0)


def init_pwm():
    init_limit_gpios()
    init_unlock_gpios()
    for axis in AXIS_CONFIGS:
        init_axis(axis)


def axis_public_status(axis):
    cfg = axis_config(axis)
    state = axes[axis]
    return {
        "pwmchip": cfg["pwmchip"],
        "pwm_index": cfg["pwm_index"],
        "dir_gpio": cfg["dir_gpio"],
        "direction": state["direction"],
        "dir_gpio_value": direction_gpio_value(state["direction"], axis),
        "invert_dir": cfg.get("invert_dir"),
        "motor_enabled": state["enabled"],
        "motion_speed": cfg["motion_speed"],
        "allowed_positions_cm": cfg["allowed_positions_cm"],
        "position_cm": state["position_cm"],
        "limits": get_axis_limit_states(axis),
        "active_direction_limits": active_limits_for_direction(axis),
    }


def build_status(ok=True, error=None, include_history=False):
    axis_status = {axis: axis_public_status(axis) for axis in AXIS_CONFIGS}
    resp = {
        "ok": ok,
        "direction": axes["x"]["direction"],
        "dir_gpio_value": direction_gpio_value(axes["x"]["direction"], "x"),
        "dm542_common_anode": DM542_COMMON_ANODE,
        "pwm_polarity": PWM_POLARITY,
        "limits_enabled": LIMITS_ENABLED,
        "limit_active_value": LIMIT_ACTIVE_VALUE,
        "limit_gpio_inputs": LIMIT_GPIO_INPUTS,
        "limit_gpio_by_axis": LIMIT_GPIO_BY_AXIS,
        "limit_debounce_reads": LIMIT_DEBOUNCE_READS,
        "limit_active_threshold": LIMIT_ACTIVE_THRESHOLD,
        "limit_raw_values": get_safety_limit_raw_values(),
        "limit_inputs": get_safety_limit_states(),
        "limits": get_limit_states(),
        "active_direction_limits": {
            axis: active_limits_for_direction(axis)
            for axis in AXIS_CONFIGS
        },
        "motor_enabled": any(axes[axis]["enabled"] for axis in AXIS_CONFIGS),
        "pwm_frequency_hz": PWM_FREQUENCY_HZ,
        "motion_speed": axes["x"].get("motion_speed", axis_config("x")["motion_speed"]),
        "motion_distance_unit": MOTION_DISTANCE_UNIT,
        "motion_formula": MOTION_FORMULA,
        "hardware_gpios": hardware_gpio_summary(),
        "allowed_x_positions_cm": axis_config("x")["allowed_positions_cm"],
        "allowed_y_positions_cm": axis_config("y")["allowed_positions_cm"],
        "position_cm": axes["x"]["position_cm"],
        "position_xy": {
            "x": axes["x"]["position_cm"],
            "y": axes["y"]["position_cm"],
        },
        "axes": axis_status,
    }
    if include_history:
        resp["motion_history"] = {
            axis: list(axes[axis]["history"])[-10:]
            for axis in AXIS_CONFIGS
        }
    if error:
        resp["error"] = error
    return resp


def handle_message(msg):
    axis = msg.get("axis", "x")
    if axis not in AXIS_CONFIGS:
        return build_status(False, f"unsupported axis: {axis}")

    if msg.get("push_parcel"):
        try:
            resp = push_parcel_hardware()
            status = build_status(resp.get("ok", True), resp.get("error"))
            status.update(resp)
            return status
        except Exception as exc:
            return build_status(False, f"推包动作失败: {exc}")

    if msg.get("unlock_demo_door"):
        try:
            resp = unlock_demo_door_hardware(msg.get("locker_id"))
            status = build_status(resp.get("ok", True), resp.get("error"))
            status.update(resp)
            return status
        except Exception as exc:
            return build_status(False, f"开锁动作失败: {exc}")

    if "store_to_locker" in msg:
        try:
            resp = store_to_locker_hardware(msg.get("store_to_locker"))
            status = build_status(resp.get("ok", True), resp.get("error"))
            status.update(resp)
            return status
        except Exception as exc:
            return build_status(False, f"入柜动作失败: {exc}")

    if "dir" in msg:
        if not set_axis_direction(axis, msg["dir"]):
            return build_status(False, f"{axis.upper()} axis limit active in selected direction")

    if "enable" in msg:
        enabled = bool(int(msg["enable"]))
        ok = set_axis_enabled(axis, enabled) if axis else False
        if not ok:
            return build_status(False, f"{axis.upper()} axis limit active in current direction")

    if "run1s" in msg:
        hit_limits = active_limits_for_direction(axis)
        if hit_limits:
            return build_status(False, f"{axis.upper()} axis limit active: {hit_limits}")
        threading.Thread(target=run_axis_for_seconds, args=(axis, 1), daemon=True).start()

    if "run_ms" in msg:
        run_ms = int(msg["run_ms"])
        if run_ms <= 0:
            return build_status(False, "运行时间必须大于 0 ms")
        if run_ms > MAX_RUN_MS:
            return build_status(False, f"运行时间过长，最大允许 {MAX_RUN_MS} ms")

        hit_limits = active_limits_for_direction(axis)
        if hit_limits:
            return build_status(False, f"{axis.upper()} axis limit active: {hit_limits}")
        threading.Thread(target=run_axis_for_seconds, args=(axis, run_ms / 1000.0), daemon=True).start()

    if "move" in msg or "signed_move" in msg:
        try:
            direction, distance, signed_distance = parse_signed_move(axis, msg)
            run_ms = distance_to_ms(axis, distance)
            if run_ms > MAX_RUN_MS:
                return build_status(False, f"运行时间过长，最大允许 {MAX_RUN_MS} ms")
            if not set_axis_direction(axis, direction):
                return build_status(False, f"{axis.upper()} axis limit active in selected direction")
            hit_limits = active_limits_for_direction(axis)
            if hit_limits:
                return build_status(False, f"{axis.upper()} axis limit active: {hit_limits}")
        except ValueError as exc:
            return build_status(False, str(exc))

        threading.Thread(
            target=run_axis_for_seconds,
            args=(axis, run_ms / 1000.0, distance, signed_distance, run_ms),
            daemon=True,
        ).start()
        axes[axis]["position_cm"] += signed_distance

    if "goto" in msg:
        try:
            signed_distance = target_to_signed_move(axis, msg["goto"])
            start_axis_move(axis, signed_distance)
        except (RuntimeError, ValueError) as exc:
            return build_status(False, str(exc))

    if "goto_xy" in msg:
        try:
            target = msg["goto_xy"]
            if isinstance(target, dict):
                targets = {
                    "x": target.get("x", axes["x"]["position_cm"]),
                    "y": target.get("y", axes["y"]["position_cm"]),
                }
            else:
                targets = {"x": target[0], "y": target[1]}
            start_goto_xy(targets)
        except (RuntimeError, ValueError, TypeError, IndexError) as exc:
            return build_status(False, str(exc))

    if "history" in msg:
        return build_status(include_history=True)

    if "reset_position" in msg:
        value = msg["reset_position"]
        if isinstance(value, dict):
            for item_axis in ("x", "y"):
                if item_axis in value:
                    axes[item_axis]["position_cm"] = float(value[item_axis])
        else:
            axes["x"]["position_cm"] = 0.0
            axes["y"]["position_cm"] = 0.0
        return build_status()

    if "stop_all" in msg:
        stop_all_axes("manual_stop_all")
        return build_status()

    return build_status()


def handle_client(conn):
    print("client connected")
    reader = conn.makefile("r", encoding="utf-8")
    try:
        for line in reader:
            if not line.strip():
                continue

            try:
                msg = json.loads(line)
                resp = handle_message(msg)
            except Exception as exc:
                resp = {"ok": False, "error": str(exc)}

            conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))
    finally:
        try:
            reader.close()
        except Exception:
            pass
        conn.close()
        print("client disconnected")


def serve():
    if os.path.exists(SOCK_PATH):
        os.unlink(SOCK_PATH)

    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(SOCK_PATH)
    os.chmod(SOCK_PATH, 0o666)
    srv.listen(8)

    print("PWM service started")
    print("DM542 wiring: PUL+/DIR+ -> +5V, PUL-/DIR- -> K1 outputs" if DM542_COMMON_ANODE else "PWM wiring: active-high")
    print(f"PWM frequency: {PWM_FREQUENCY_HZ:.2f} Hz")
    print(f"Limit switches enabled={LIMITS_ENABLED}, active={LIMIT_ACTIVE_VALUE}, inputs={LIMIT_GPIO_INPUTS}")
    for axis, cfg in AXIS_CONFIGS.items():
        print(
            f"{axis.upper()} axis: pwm={cfg['pwmchip']}/pwm{cfg['pwm_index']}, "
            f"dir=GPIO{cfg['dir_gpio']}, invert_dir={cfg.get('invert_dir')}, "
            f"allowed={cfg['allowed_positions_cm']}, speed={cfg['motion_speed']}"
        )

    while True:
        conn, _ = srv.accept()
        threading.Thread(target=handle_client, args=(conn,), daemon=True).start()


if __name__ == "__main__":
    init_pwm()
    threading.Thread(target=limit_watchdog, daemon=True).start()
    serve()
