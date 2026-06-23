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


class Sweeper:
    def __init__(self, gpio, period_s=0.02):
        self.path = ensure_output_gpio(int(gpio), 0)
        self.value_path = f"{self.path}/value"
        self.period_s = float(period_s)
        self.pulse_us = int(config.SERVO_STOP_US)
        self.running = True
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def set_pulse(self, pulse_us):
        with self.lock:
            self.pulse_us = int(pulse_us)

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
    parser = argparse.ArgumentParser(description="Sweep continuous-rotation servo stop pulse.")
    parser.add_argument("--start-us", type=int, default=1300)
    parser.add_argument("--end-us", type=int, default=1700)
    parser.add_argument("--step-us", type=int, default=5)
    parser.add_argument("--hold", type=float, default=1.0)
    args = parser.parse_args()

    if not config.SERVO_GPIO:
        raise SystemExit("K1_SERVO_GPIO 未配置，例如：export K1_SERVO_GPIO=49")
    if args.step_us == 0:
        raise SystemExit("--step-us 不能为 0")

    step = abs(args.step_us) if args.end_us >= args.start_us else -abs(args.step_us)
    stop = args.end_us + (1 if step > 0 else -1)

    sweeper = Sweeper(config.SERVO_GPIO, period_s=config.SERVO_PERIOD_S)
    print("连续旋转舵机停止点扫描")
    print(f"GPIO: {config.SERVO_GPIO}")
    print(f"范围: {args.start_us}us -> {args.end_us}us, step={step}us, hold={args.hold}s")
    print("观察哪个脉宽时舵机最接近停止。按 Ctrl+C 可提前退出。")

    try:
        for pulse_us in range(args.start_us, stop, step):
            sweeper.set_pulse(pulse_us)
            print(f"[Sweep] pulse={pulse_us}us")
            time.sleep(args.hold)
    except KeyboardInterrupt:
        print("\n[Sweep] interrupted")
    finally:
        sweeper.close()
        print("[Sweep] stopped")


if __name__ == "__main__":
    main()
