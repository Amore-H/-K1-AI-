#!/usr/bin/env python3
import argparse
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import config
from core.gpio_actuators import (
    blink_gpio,
    hold_servo_angle,
    pulse_gpio,
    push_with_servo,
    servo_pull_back,
    servo_push_out,
)


def require_gpio(value, name):
    if not value:
        raise SystemExit(f"{name} 未配置，请先 export {name}=GPIO编号")
    return int(value)


def main():
    parser = argparse.ArgumentParser(description="Test SG995 servo and demo lock GPIO.")
    parser.add_argument("action", choices=("servo", "rod", "angle", "sweep", "blink", "lock"))
    parser.add_argument("--angle", type=float, default=90)
    parser.add_argument("--hold", type=float, default=3.0)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    if args.action in ("servo", "rod", "angle", "sweep", "blink"):
        gpio = require_gpio(config.SERVO_GPIO, "K1_SERVO_GPIO")
    if args.action == "servo":
        print(f"[Test] SG995 servo on GPIO{gpio}")
        push_with_servo(
            gpio,
            rest_angle=config.SERVO_REST_ANGLE,
            push_angle=config.SERVO_PUSH_ANGLE,
            push_hold_s=config.SERVO_PUSH_HOLD_S,
            rest_hold_s=config.SERVO_REST_HOLD_S,
            min_us=config.SERVO_MIN_US,
            max_us=config.SERVO_MAX_US,
            period_s=config.SERVO_PERIOD_S,
        )
        print("[Test] servo done")
    elif args.action == "rod":
        print(f"[Test] rod push out {config.SERVO_PUSH_OUT_S}s, pull back {config.SERVO_PULL_BACK_S}s on GPIO{gpio}")
        servo_push_out(
            gpio,
            center_us=config.SERVO_CENTER_US,
            delta_us=config.SERVO_DELTA_US,
            seconds=config.SERVO_PUSH_OUT_S,
            period_s=config.SERVO_PERIOD_S,
        )
        servo_pull_back(
            gpio,
            center_us=config.SERVO_CENTER_US,
            delta_us=config.SERVO_DELTA_US,
            seconds=config.SERVO_PULL_BACK_S,
            period_s=config.SERVO_PERIOD_S,
        )
        print("[Test] rod done")
    elif args.action == "angle":
        print(f"[Test] hold SG995 GPIO{gpio} at {args.angle} deg for {args.hold}s")
        hold_servo_angle(
            gpio,
            args.angle,
            args.hold,
            min_us=config.SERVO_MIN_US,
            max_us=config.SERVO_MAX_US,
            period_s=config.SERVO_PERIOD_S,
        )
        print("[Test] angle done")
    elif args.action == "sweep":
        print(
            f"[Test] calibrated push: rest={config.SERVO_REST_ANGLE}, "
            f"push={config.SERVO_PUSH_ANGLE}, gpio={gpio}"
        )
        hold_servo_angle(
            gpio,
            config.SERVO_REST_ANGLE,
            args.hold,
            min_us=config.SERVO_MIN_US,
            max_us=config.SERVO_MAX_US,
            period_s=config.SERVO_PERIOD_S,
        )
        hold_servo_angle(
            gpio,
            config.SERVO_PUSH_ANGLE,
            args.hold,
            min_us=config.SERVO_MIN_US,
            max_us=config.SERVO_MAX_US,
            period_s=config.SERVO_PERIOD_S,
        )
        hold_servo_angle(
            gpio,
            config.SERVO_REST_ANGLE,
            args.hold,
            min_us=config.SERVO_MIN_US,
            max_us=config.SERVO_MAX_US,
            period_s=config.SERVO_PERIOD_S,
        )
        print("[Test] sweep done")
    elif args.action == "blink":
        print(f"[Test] blink GPIO{gpio}; measure signal pin voltage")
        blink_gpio(gpio, cycles=8, interval_s=0.5, verbose=args.verbose)
        print("[Test] blink done")
    else:
        gpio = require_gpio(config.DEMO_LOCK_GPIO, "K1_DEMO_LOCK_GPIO")
        print(f"[Test] demo lock on GPIO{gpio}, pulse={config.DEMO_LOCK_PULSE_S}s")
        pulse_gpio(
            gpio,
            active_value=config.DEMO_LOCK_ACTIVE_VALUE,
            duration_s=config.DEMO_LOCK_PULSE_S,
        )
        print("[Test] lock pulse done")


if __name__ == "__main__":
    main()
