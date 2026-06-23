#!/usr/bin/env python3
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


class PulseController:
    def __init__(self, gpio, period_s=0.02, pulse_us=1500):
        self.path = ensure_output_gpio(gpio, 0)
        self.value_path = f"{self.path}/value"
        self.period_s = float(period_s)
        self.pulse_us = int(pulse_us)
        self.running = True
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def set_pulse(self, pulse_us):
        with self.lock:
            self.pulse_us = int(pulse_us)
        print(f"[ServoPulse] pulse={int(pulse_us)}us")

    def close(self):
        self.running = False
        self.thread.join(timeout=1.0)
        _write(self.value_path, 0)

    def _loop(self):
        while self.running:
            with self.lock:
                pulse_s = self.pulse_us / 1_000_000.0
            _write(self.value_path, 1)
            time.sleep(pulse_s)
            _write(self.value_path, 0)
            time.sleep(max(0.0, self.period_s - pulse_s))


def main():
    if not config.SERVO_GPIO:
        raise SystemExit("K1_SERVO_GPIO 未配置，例如：export K1_SERVO_GPIO=49")

    controller = PulseController(
        int(config.SERVO_GPIO),
        period_s=config.SERVO_PERIOD_S,
        pulse_us=config.SERVO_STOP_US,
    )
    print("连续旋转舵机脉宽校准")
    print("输入脉宽 us，例如 1450、1480、1500、1520、1550。找到完全不转的值后设为 K1_SERVO_STOP_US。")
    print("输入 q 退出。")
    try:
        while True:
            text = input("pulse_us> ").strip().lower()
            if text in ("q", "quit", "exit"):
                break
            if not text:
                continue
            try:
                controller.set_pulse(int(text))
            except ValueError:
                print("请输入整数脉宽，例如 1500，或 q 退出。")
    finally:
        controller.close()
        print("[ServoPulse] stopped")


if __name__ == "__main__":
    main()
