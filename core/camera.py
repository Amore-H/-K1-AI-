import glob
import os
import time

import cv2

import config


def normalize_camera_source(source):
    if isinstance(source, int):
        return source

    source = str(source).strip()
    # Keep explicit device paths as-is. Some board images/backend combos fail
    # when "/dev/video20" is converted to numeric index 20.
    if source.startswith("/dev/video"):
        return source
    if source.isdigit():
        return int(source)
    return source


def source_variants(source):
    source = str(source).strip()
    if source.startswith("/dev/video"):
        return [
            (source, cv2.CAP_V4L2, f"{source}(path/V4L2)"),
            (source, 0, f"{source}(path/default)"),
        ]
    if source.isdigit():
        index = int(source)
        path = f"/dev/video{source}"
        return [
            (index, cv2.CAP_V4L2, f"video{source}(index/V4L2)"),
            (path, cv2.CAP_V4L2, f"{path}(path/V4L2)"),
            (index, 0, f"video{source}(index/default)"),
        ]
    return [
        (source, cv2.CAP_V4L2, f"{source}(V4L2)"),
        (source, 0, f"{source}(default)"),
    ]


def camera_candidates(preferred_id=None):
    candidates = []

    def add(value):
        value = normalize_camera_source(value)
        if value not in candidates:
            candidates.append(value)

    if preferred_id is None:
        preferred_id = config.CAMERA_ID

    add(preferred_id)

    for item in getattr(config, "CAMERA_CANDIDATES", []):
        add(item)

    if getattr(config, "CAMERA_SCAN_ALL_DEVICES", False):
        for path in sorted(glob.glob("/dev/video*")):
            add(path)

    return candidates


def _configure_capture(cap):
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(os.environ.get("K1_CAMERA_WIDTH", "640")))
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(os.environ.get("K1_CAMERA_HEIGHT", "480")))
    cap.set(cv2.CAP_PROP_FPS, int(os.environ.get("K1_CAMERA_FPS", "60")))


def _open_capture(source):
    errors = []
    for cap_source, backend, label in source_variants(source):
        cap = cv2.VideoCapture(cap_source, backend) if backend else cv2.VideoCapture(cap_source)
        _configure_capture(cap)

        if not cap.isOpened():
            cap.release()
            errors.append(f"{label}: open failed")
            continue

        ok = False
        for _ in range(config.CAMERA_OPEN_READ_RETRIES):
            ok, _ = cap.read()
            if ok:
                print(f"[Camera] Opened {label}")
                return cap, label
            time.sleep(0.05)

        cap.release()
        errors.append(f"{label}: opened but did not return frames")

    return None, "; ".join(errors)


def open_camera(preferred_id=None, scan=True):
    last_error = None
    candidates = camera_candidates(preferred_id) if scan else [normalize_camera_source(preferred_id)]

    for camera_id in candidates:
        for attempt in range(1, config.CAMERA_OPEN_ATTEMPTS + 1):
            cap, message = _open_capture(camera_id)
            if cap is not None:
                print(f"[Camera] Using camera id {camera_id}")
                return cap, camera_id
            else:
                last_error = f"camera {camera_id} unavailable: {message}"

            if attempt < config.CAMERA_OPEN_ATTEMPTS:
                time.sleep(config.CAMERA_OPEN_RETRY_DELAY)

    raise RuntimeError(last_error or "no camera candidates available")


def reopen_camera(current_id=None, delay=0.2):
    time.sleep(delay)
    return open_camera(current_id, scan=False)
