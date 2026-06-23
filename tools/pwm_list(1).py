import glob
import os


def read(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception as exc:
        return f"读取失败: {exc}"


for chip in sorted(glob.glob("/sys/class/pwm/pwmchip*")):
    real = os.path.realpath(chip)
    npwm = read(os.path.join(chip, "npwm"))
    print(f"{chip} -> {real}, npwm={npwm}")
