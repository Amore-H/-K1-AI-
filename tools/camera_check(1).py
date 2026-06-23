import argparse
import glob
import time

import cv2


def normalize_source(value):
    value = str(value).strip()
    if value.startswith("/dev/video"):
        # Keep explicit device paths as-is; converting to numeric index may
        # fail on some backends/board images.
        return value
    return int(value) if value.isdigit() else value


def collect_sources(extra_sources):
    sources = []

    def add(source):
        source = normalize_source(source)
        if source not in sources:
            sources.append(source)

    for item in extra_sources:
        add(item)

    for path in sorted(glob.glob("/dev/video*")):
        add(path)

    return sources


def test_source(source, reads, delay):
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        cap.release()
        return False, "open failed"

    shape = None
    ok_count = 0
    for _ in range(reads):
        ok, frame = cap.read()
        if ok and frame is not None:
            ok_count += 1
            shape = frame.shape
        time.sleep(delay)

    cap.release()
    if ok_count:
        return True, f"{ok_count}/{reads} frames, shape={shape}"
    return False, "opened but read failed"


def main():
    parser = argparse.ArgumentParser(description="Check OpenCV camera sources.")
    parser.add_argument("sources", nargs="*", default=["20", "0", "1", "2", "3"])
    parser.add_argument("--reads", type=int, default=10)
    parser.add_argument("--delay", type=float, default=0.05)
    args = parser.parse_args()

    print("Detected /dev/video*:", ", ".join(sorted(glob.glob("/dev/video*"))) or "none")
    for source in collect_sources(args.sources):
        ok, message = test_source(source, args.reads, args.delay)
        status = "OK" if ok else "FAIL"
        print(f"[{status}] {source}: {message}")


if __name__ == "__main__":
    main()
