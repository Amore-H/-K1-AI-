import math

import cv2
import numpy as np

import config


SIZE_LABELS = {
    "small": "small",
    "medium": "medium",
    "large": "large",
}

SIZE_COLORS = {
    "small": (255, 0, 0),
    "medium": (0, 255, 255),
    "large": (0, 0, 255),
}


def detect_package(frame):
    """Detect the largest package body while ignoring bright waybill labels."""
    roi_frame, offset = _crop_package_roi(frame)
    roi_mask = _package_body_mask(roi_frame)
    contours, _ = cv2.findContours(roi_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best = None

    for contour in contours:
        contour_area = cv2.contourArea(contour)
        if contour_area < config.PACKAGE_MIN_AREA:
            continue

        perimeter = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.04 * perimeter, True)
        shape = _classify_shape(contour, approx)
        if shape is None:
            continue

        x, y, w, h = cv2.boundingRect(contour)
        if not _is_valid_package_box(roi_frame, x, y, w, h):
            continue
        if _is_probably_waybill_label(roi_frame, x, y, w, h):
            continue

        object_area = w * h
        size = _classify_size(object_area)
        full_x = x + offset[0]
        full_y = y + offset[1]

        candidate = {
            "shape": shape,
            "size": size,
            "area": object_area,
            "contour_area": float(contour_area),
            "box": [int(full_x), int(full_y), int(w), int(h)],
            "white_ratio": _white_ratio(roi_frame[y:y + h, x:x + w]),
        }

        if best is None or candidate["area"] > best["area"]:
            best = candidate

    return best


def _crop_package_roi(frame):
    height, width = frame.shape[:2]
    left = int(width * config.PACKAGE_ROI_LEFT_RATIO)
    right = int(width * config.PACKAGE_ROI_RIGHT_RATIO)
    top = int(height * config.PACKAGE_ROI_TOP_RATIO)
    bottom = int(height * config.PACKAGE_ROI_BOTTOM_RATIO)

    left = max(0, min(left, width - 1))
    right = max(left + 1, min(right, width))
    top = max(0, min(top, height - 1))
    bottom = max(top + 1, min(bottom, height))
    return frame[top:bottom, left:right], (left, top)


def _package_body_mask(frame):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    # Brown cardboard / yellow-brown package body. This avoids the white waybill
    # label, which otherwise tends to become the cleanest rectangle in the image.
    lower = np.array([5, 25, 35], dtype=np.uint8)
    upper = np.array([35, 255, 230], dtype=np.uint8)
    cardboard = cv2.inRange(hsv, lower, upper)

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
    mask = cv2.morphologyEx(cardboard, cv2.MORPH_CLOSE, kernel, iterations=2)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)

    if cv2.countNonZero(mask) >= config.PACKAGE_MIN_AREA:
        return mask

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (7, 7), 0)
    edges = cv2.Canny(blur, 50, 150)
    return cv2.dilate(edges, kernel, iterations=1)


def _is_probably_waybill_label(frame, x, y, w, h):
    if w <= 0 or h <= 0:
        return True
    roi = frame[y:y + h, x:x + w]
    return _white_ratio(roi) > config.PACKAGE_LABEL_WHITE_RATIO_MAX


def _is_valid_package_box(frame, x, y, w, h):
    height, width = frame.shape[:2]
    if w <= 0 or h <= 0:
        return False

    margin = config.PACKAGE_BORDER_MARGIN_PX
    touches_border = (
        x <= margin
        or y <= margin
        or x + w >= width - margin
        or y + h >= height - margin
    )
    if touches_border:
        return False

    area = w * h
    if area > width * height * config.PACKAGE_MAX_AREA_RATIO:
        return False

    aspect = w / float(h)
    if aspect < 0.25 or aspect > 4.0:
        return False

    return True


def _white_ratio(roi):
    if roi.size == 0:
        return 1.0
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    white = gray >= config.PACKAGE_LABEL_WHITE_MIN
    return float(np.count_nonzero(white)) / float(gray.size)


def draw_package_detection(frame, detection):
    if not detection:
        cv2.putText(
            frame,
            "Package: none",
            (10, 60),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (160, 160, 160),
            2,
        )
        return

    x, y, w, h = detection["box"]
    size = detection["size"]
    color = SIZE_COLORS.get(size, (0, 255, 0))
    label = f"Package: {detection['shape']} {SIZE_LABELS.get(size, size)}"

    cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
    cv2.putText(frame, label, (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
    cv2.putText(frame, f"Area: {detection['area']}", (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)


def _classify_shape(contour, approx):
    if len(approx) == 4:
        x, y, w, h = cv2.boundingRect(approx)
        ratio = w / float(h) if h else 0
        return "Square" if 0.8 < ratio < 1.2 else "Rectangle"

    (_, _), radius = cv2.minEnclosingCircle(contour)
    circle_area = math.pi * radius * radius
    circularity = cv2.contourArea(contour) / circle_area if circle_area > 0 else 0
    if circularity > 0.6:
        return "Circle"

    return None


def _classify_size(object_area):
    if object_area < config.PACKAGE_SMALL_TH:
        return "small"
    if object_area < config.PACKAGE_MEDIUM_TH:
        return "medium"
    return "large"
