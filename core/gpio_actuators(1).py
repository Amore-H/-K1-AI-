import time


def _gpio_path(gpio):
    return f"/sys/class/gpio/gpio{int(gpio)}"


def _write(path, value):
    with open(path, "w", encoding="utf-8") as f:
        f.write(str(value))


def ensure_output_gpio(gpio, initial=0):
    gpio = int(gpio)
    path = _gpio_path(gpio)
    try:
        with open(f"{path}/direction", "r", encoding="utf-8"):
            pass
    except FileNotFoundError:
        try:
            _write("/sys/class/gpio/export", gpio)
        except PermissionError as exc:
            raise RuntimeError(f"没有权限导出 GPIO{gpio}，请用 sudo 运行程序") from exc
        time.sleep(0.1)

    try:
        _write(f"{path}/direction", "out")
        _write(f"{path}/value", int(initial))
    except PermissionError as exc:
        raise RuntimeError(
            f"没有权限设置 GPIO{gpio} 输出，请用 sudo -E 运行程序，"
            f"或调整 /sys/class/gpio/gpio{gpio} 的权限"
        ) from exc
    return path


def pulse_gpio(gpio, active_value=1, duration_s=0.5):
    duration_s = min(float(duration_s), 2.0)
    active_value = int(active_value)
    idle_value = 0 if active_value else 1
    path = ensure_output_gpio(gpio, idle_value)
    try:
        _write(f"{path}/value", active_value)
        time.sleep(duration_s)
    finally:
        _write(f"{path}/value", idle_value)


def _servo_duty_s(angle, min_us=500, max_us=2500):
    angle = max(0.0, min(180.0, float(angle)))
    pulse_us = min_us + (max_us - min_us) * (angle / 180.0)
    return pulse_us / 1_000_000.0


def hold_servo_angle(gpio, angle, hold_s, min_us=500, max_us=2500, period_s=0.02):
    path = ensure_output_gpio(gpio, 0)
    duty_s = _servo_duty_s(angle, min_us, max_us)
    period_s = float(period_s)
    end_at = time.time() + float(hold_s)

    while time.time() < end_at:
        _write(f"{path}/value", 1)
        time.sleep(duty_s)
        _write(f"{path}/value", 0)
        time.sleep(max(0.0, period_s - duty_s))


def blink_gpio(gpio, cycles=5, interval_s=0.5, verbose=False):
    path = ensure_output_gpio(gpio, 0)
    value_path = f"{path}/value"
    direction_path = f"{path}/direction"
    for index in range(int(cycles)):
        _write(f"{path}/value", 1)
        if verbose:
            with open(value_path, "r", encoding="utf-8") as f:
                value = f.read().strip()
            with open(direction_path, "r", encoding="utf-8") as f:
                direction = f.read().strip()
            print(f"[GPIO] cycle={index + 1} set=1 read={value} direction={direction}")
        time.sleep(float(interval_s))
        _write(f"{path}/value", 0)
        if verbose:
            with open(value_path, "r", encoding="utf-8") as f:
                value = f.read().strip()
            print(f"[GPIO] cycle={index + 1} set=0 read={value}")
        time.sleep(float(interval_s))


def push_with_servo(
    gpio,
    rest_angle=0,
    push_angle=90,
    push_hold_s=0.8,
    rest_hold_s=0.4,
    min_us=500,
    max_us=2500,
    period_s=0.02,
):
    hold_servo_angle(gpio, push_angle, push_hold_s, min_us, max_us, period_s)
    hold_servo_angle(gpio, rest_angle, rest_hold_s, min_us, max_us, period_s)
    ensure_output_gpio(gpio, 0)


def _run_continuous_servo(gpio, pulse_us, seconds, period_s=0.02):
    path = ensure_output_gpio(gpio, 0)
    value_path = f"{path}/value"
    pulse_s = int(pulse_us) / 1_000_000.0
    end_at = time.time() + float(seconds)

    try:
        while time.time() < end_at:
            _write(value_path, 1)
            time.sleep(pulse_s)
            _write(value_path, 0)
            time.sleep(max(0.0, float(period_s) - pulse_s))
    finally:
        _write(value_path, 0)


def servo_push_out(gpio, center_us=1215, delta_us=500, seconds=5.0, period_s=0.02):
    _run_continuous_servo(
        gpio,
        pulse_us=int(center_us) + int(delta_us),
        seconds=seconds,
        period_s=period_s,
    )


def servo_pull_back(gpio, center_us=1215, delta_us=500, seconds=5.0, period_s=0.02):
    _run_continuous_servo(
        gpio,
        pulse_us=int(center_us) - int(delta_us),
        seconds=seconds,
        period_s=period_s,
    )
