#!/usr/bin/env python3
import argparse
import os
import sys
import threading
import time

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import config
from core.gpio_actuators import ensure_output_gpio


def _write(path, value):
    with open(path, "w", encoding="utf-8") as f:
        f.write(str(value))


class TimedServoRunner:
    def __init__(self, gpio, period_s=0.02):
        self.path = ensure_output_gpio(int(gpio), 0)
        self.value_path = f"{self.path}/value"
        self.period_s = float(period_s)
        self.pulse_us = 0
        self.running = False
        self.lock = threading.Lock()
        self.thread = None
        _write(self.value_path, 0)

    def run_for(self, pulse_us, seconds):
        seconds = max(0.0, float(seconds))
        if seconds <= 0:
            return

        with self.lock:
            self.pulse_us = int(pulse_us)
            self.running = True

        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        try:
            time.sleep(seconds)
        finally:
            self.stop()

    def stop(self):
        with self.lock:
            self.running = False
        if self.thread:
            self.thread.join(timeout=1.0)
            self.thread = None
        _write(self.value_path, 0)

    def _loop(self):
        while True:
            with self.lock:
                if not self.running:
                    break
                pulse_s = self.pulse_us / 1_000_000.0
            _write(self.value_path, 1)
            time.sleep(pulse_s)
            _write(self.value_path, 0)
            time.sleep(max(0.0, self.period_s - pulse_s))


def main():
    parser = argparse.ArgumentParser(description="Run 360 servo forward/reverse for a timed duration.")
    parser.add_argument("--center-us", type=int, default=int(os.environ.get("K1_SERVO_CENTER_US", "1215")))
    parser.add_argument("--delta-us", type=int, default=int(os.environ.get("K1_SERVO_DELTA_US", "500")))
    args = parser.parse_args()

    if not config.SERVO_GPIO:
        raise SystemExit("K1_SERVO_GPIO 未配置，例如：export K1_SERVO_GPIO=49")

    forward_us = args.center_us + args.delta_us
    reverse_us = args.center_us - args.delta_us
    runner = TimedServoRunner(config.SERVO_GPIO, period_s=config.SERVO_PERIOD_S)

    print("360 舵机定时正反转控制")
    print(f"GPIO: {config.SERVO_GPIO}")
    print(f"空闲: GPIO=0，不输出 PWM")
    print(f"正转: {forward_us}us，反转: {reverse_us}us，周期: {config.SERVO_PERIOD_S}s")
    print("输入命令：f 秒数 / r 秒数 / stop / q")
    print("例如：f 1.5  正转1.5秒；r 0.8  反转0.8秒")

    try:
        while True:
            text = input("servo> ").strip().lower()
            if text in ("q", "quit", "exit"):
                break
            if text == "stop":
                runner.stop()
                continue

            parts = text.split()
            if len(parts) != 2 or parts[0] not in ("f", "forward", "r", "reverse"):
                print("格式错误：请输入 f 秒数 或 r 秒数，例如 f 1.5")
                continue

            try:
                seconds = float(parts[1])
            except ValueError:
                print("秒数必须是数字，例如 1 或 1.5")
                continue

            pulse_us = forward_us if parts[0] in ("f", "forward") else reverse_us
            direction = "正转" if parts[0] in ("f", "forward") else "反转"
            print(f"[ServoTime] {direction} {seconds}s, pulse={pulse_us}us")
            runner.run_for(pulse_us, seconds)
            print("[ServoTime] done, GPIO=0")
    finally:
        runner.stop()
        print("[ServoTime] stopped")


if __name__ == "__main__":
    main()
