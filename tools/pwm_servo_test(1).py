#!/usr/bin/env python3
import argparse
import os
import time


DEFAULT_PWMCHIP_BY_ALIAS = {
    "x": "/sys/class/pwm/pwmchip1",  # PWM7 / GPIO37 / physical pin 40
    "y": "/sys/class/pwm/pwmchip0",  # PWM4 / GPIO34 / physical pin 32
}


def write(path, value):
    with open(path, "w", encoding="utf-8") as f:
        f.write(str(value))


def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read().strip()


def ensure_exported(pwmchip, pwm_index):
    pwm_path = os.path.join(pwmchip, f"pwm{pwm_index}")
    if not os.path.exists(pwm_path):
        try:
            write(os.path.join(pwmchip, "export"), pwm_index)
        except PermissionError as exc:
            raise RuntimeError("没有权限导出 PWM，请用 sudo 运行") from exc
        for _ in range(20):
            if os.path.exists(pwm_path):
                break
            time.sleep(0.05)
        else:
            raise RuntimeError(f"{pwm_path} 未创建")
    return pwm_path


def angle_to_duty_ns(angle, min_us=500, max_us=2500):
    angle = max(0.0, min(180.0, float(angle)))
    pulse_us = min_us + (max_us - min_us) * (angle / 180.0)
    return int(pulse_us * 1000)


def set_servo_pwm(pwm_path, angle, period_ns, min_us, max_us):
    duty_ns = angle_to_duty_ns(angle, min_us, max_us)
    write(os.path.join(pwm_path, "enable"), 0)
    write(os.path.join(pwm_path, "duty_cycle"), 0)
    polarity_path = os.path.join(pwm_path, "polarity")
    if os.path.exists(polarity_path):
        try:
            write(polarity_path, "normal")
        except OSError as exc:
            print(f"[WARN] 设置 polarity 失败，继续测试: {exc}")
    try:
        write(os.path.join(pwm_path, "period"), period_ns)
    except OSError as exc:
        raise RuntimeError(
            f"PWM 驱动拒绝 period={period_ns}ns。"
            "MG995 标准需要 20000000ns(50Hz)，"
            "如果这里失败，说明该硬件 PWM 口可能不支持舵机所需低频周期。"
        ) from exc
    write(os.path.join(pwm_path, "duty_cycle"), duty_ns)
    write(os.path.join(pwm_path, "enable"), 1)
    return duty_ns


def probe_periods(pwm_path):
    candidates = (
        20_000_000, 10_000_000, 5_000_000, 2_500_000,
        1_250_000, 1_000_000, 500_000, 250_000, 100_000,
    )
    write(os.path.join(pwm_path, "enable"), 0)
    write(os.path.join(pwm_path, "duty_cycle"), 0)
    print(f"[PWM Probe] {pwm_path}")
    for period_ns in candidates:
        try:
            write(os.path.join(pwm_path, "period"), period_ns)
            print(f"  OK   period={period_ns}ns freq={1_000_000_000 / period_ns:.1f}Hz")
        except OSError as exc:
            print(f"  FAIL period={period_ns}ns ({exc})")


def main():
    parser = argparse.ArgumentParser(description="Drive MG995/SG995 servo with hardware PWM.")
    parser.add_argument("--axis", choices=("x", "y"), default="x", help="x=PWM7/pin40, y=PWM4/pin32")
    parser.add_argument("--pwmchip", help="Override pwmchip path, e.g. /sys/class/pwm/pwmchip1")
    parser.add_argument("--index", type=int, default=0)
    parser.add_argument("--angle", type=float, default=90)
    parser.add_argument("--hold", type=float, default=3.0)
    parser.add_argument("--period-ns", type=int, default=20_000_000)  # 50Hz
    parser.add_argument("--min-us", type=int, default=500)
    parser.add_argument("--max-us", type=int, default=2500)
    parser.add_argument("--keep-enabled", action="store_true")
    parser.add_argument("--probe", action="store_true", help="Probe supported PWM periods and exit")
    args = parser.parse_args()

    pwmchip = args.pwmchip or DEFAULT_PWMCHIP_BY_ALIAS[args.axis]
    pwm_path = ensure_exported(pwmchip, args.index)
    if args.probe:
        probe_periods(pwm_path)
        return

    duty_ns = set_servo_pwm(pwm_path, args.angle, args.period_ns, args.min_us, args.max_us)

    print(f"[PWM Servo] pwm={pwm_path}")
    print(f"[PWM Servo] angle={args.angle}, period={args.period_ns}ns, duty={duty_ns}ns")
    print(f"[PWM Servo] holding for {args.hold}s")
    time.sleep(args.hold)

    if not args.keep_enabled:
        write(os.path.join(pwm_path, "enable"), 0)
        print("[PWM Servo] disabled")
    else:
        print("[PWM Servo] left enabled")

    print(f"[PWM Servo] final enable={read(os.path.join(pwm_path, 'enable'))}")


if __name__ == "__main__":
    main()
