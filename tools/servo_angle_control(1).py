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


class ServoAngleController:
    def __init__(self, gpio, min_us=500, max_us=2500, period_s=0.02):
        self.gpio = int(gpio)
        self.path = ensure_output_gpio(self.gpio, 0)
        self.value_path = f"{self.path}/value"
        self.min_us = int(min_us)
        self.max_us = int(max_us)
        self.period_s = float(period_s)
        self.angle = 90.0
        self.running = False
        self.lock = threading.Lock()
        self.thread = None

    def angle_to_pulse_us(self, angle):
        angle = max(0.0, min(180.0, float(angle)))
        return self.min_us + (self.max_us - self.min_us) * (angle / 180.0)

    def set_angle(self, angle):
        with self.lock:
            self.angle = max(0.0, min(180.0, float(angle)))
            pulse_us = self.angle_to_pulse_us(self.angle)
        print(f"[Servo] angle={self.angle:.1f} -> pulse={pulse_us:.0f}us")

    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=1.0)
        _write(self.value_path, 0)

    def _loop(self):
        while self.running:
            with self.lock:
                pulse_s = self.angle_to_pulse_us(self.angle) / 1_000_000.0
            _write(self.value_path, 1)
            time.sleep(pulse_s)
            _write(self.value_path, 0)
            time.sleep(max(0.0, self.period_s - pulse_s))


def main():
    if not config.SERVO_GPIO:
        raise SystemExit("K1_SERVO_GPIO 未配置，例如：export K1_SERVO_GPIO=49")

    servo = ServoAngleController(
        config.SERVO_GPIO,
        min_us=config.SERVO_MIN_US,
        max_us=config.SERVO_MAX_US,
        period_s=config.SERVO_PERIOD_S,
    )
    servo.set_angle(config.SERVO_REST_ANGLE)
    servo.start()

    print("MG995 角度控制")
    print(f"GPIO: {config.SERVO_GPIO}")
    print(f"映射: 0度={config.SERVO_MIN_US}us, 180度={config.SERVO_MAX_US}us, 周期={config.SERVO_PERIOD_S}s")
    print("输入 0~180 的角度后回车；输入 q 退出。")

    try:
        while True:
            text = input("angle> ").strip().lower()
            if text in ("q", "quit", "exit"):
                break
            if not text:
                continue
            try:
                servo.set_angle(float(text))
            except ValueError:
                print("请输入数字角度，例如 45、90、120，或 q 退出。")
    finally:
        servo.stop()
        print("[Servo] stopped")


if __name__ == "__main__":
    main()
