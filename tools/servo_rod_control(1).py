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


class ContinuousServo:
    def __init__(self, gpio, period_s=0.02):
        self.gpio = int(gpio)
        self.path = ensure_output_gpio(self.gpio, 0)
        self.value_path = f"{self.path}/value"
        self.period_s = float(period_s)
        self.pulse_us = int(config.SERVO_STOP_US)
        self.running = False
        self.lock = threading.Lock()
        self.thread = None

    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def set_pulse_us(self, pulse_us):
        with self.lock:
            self.pulse_us = int(pulse_us)
        print(f"[ServoRod] pulse={int(pulse_us)}us")

    def stop_motion(self):
        self.set_pulse_us(config.SERVO_STOP_US)

    def move_cm(self, distance_cm):
        distance_cm = float(distance_cm)
        if distance_cm == 0:
            self.stop_motion()
            return

        pulse_us = config.SERVO_FORWARD_US if distance_cm > 0 else config.SERVO_REVERSE_US
        seconds = abs(distance_cm) / config.SERVO_CM_PER_REV * config.SERVO_SECONDS_PER_REV
        direction = "forward" if distance_cm > 0 else "reverse"
        print(f"[ServoRod] move {distance_cm}cm {direction}, run {seconds:.3f}s")

        self.set_pulse_us(pulse_us)
        time.sleep(seconds)
        self.stop_motion()

    def close(self):
        self.running = False
        if self.thread:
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

    servo = ContinuousServo(config.SERVO_GPIO, period_s=config.SERVO_PERIOD_S)
    servo.start()
    servo.stop_motion()
    time.sleep(0.2)

    print("推杆距离控制")
    print(f"GPIO: {config.SERVO_GPIO}")
    print(f"标定: 1圈={config.SERVO_CM_PER_REV}cm, 1圈用时={config.SERVO_SECONDS_PER_REV}s")
    print(f"脉宽: stop={config.SERVO_STOP_US}us, forward={config.SERVO_FORWARD_US}us, reverse={config.SERVO_REVERSE_US}us")
    print("输入距离 cm 后回车；正数推出，负数回退；输入 stop 停止；输入 q 退出。")

    try:
        while True:
            text = input("cm> ").strip().lower()
            if text in ("q", "quit", "exit"):
                break
            if text == "stop":
                servo.stop_motion()
                continue
            if not text:
                continue
            try:
                servo.move_cm(float(text))
            except ValueError:
                print("请输入数字距离，例如 3、-3、13，或 stop/q。")
    finally:
        servo.close()
        print("[ServoRod] stopped")


if __name__ == "__main__":
    main()
