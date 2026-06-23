import cv2
import numpy as np
import math

cap = cv2.VideoCapture(20)

if not cap.isOpened():
    print("无法打开摄像头")
    exit()

# ====== 尺寸分类阈值（需要根据实际调）======
SMALL_TH = 5000
MEDIUM_TH = 15000
MIN_AREA = 1500
# =========================================

while True:
    ret, frame = cap.read()
    if not ret:
        break

    display = frame.copy()

    # ====== 边缘检测（内部用）======
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (7, 7), 0)
    edges = cv2.Canny(blur, 50, 150)

    # ====== 找轮廓 ======
    contours, _ = cv2.findContours(
        edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )

    for cnt in contours:
        area = cv2.contourArea(cnt)

        if area < MIN_AREA:
            continue

        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.04 * peri, True)

        x, y, w, h = cv2.boundingRect(approx)

        # ====== 判断形状 ======
        shape = None

        (cx, cy), radius = cv2.minEnclosingCircle(cnt)
        circle_area = math.pi * radius * radius
        circularity = area / circle_area if circle_area > 0 else 0

        if len(approx) == 4:
            ratio = w / float(h)
            if 0.8 < ratio < 1.2:
                shape = "Square"
            else:
                shape = "Rectangle"

        elif circularity > 0.6:
            shape = "Circle"

        if shape is None:
            continue

        # ====== 尺寸计算（统一用面积）======
        object_area = w * h

        if object_area < SMALL_TH:
            size = "小"
            color = (255, 0, 0)
        elif object_area < MEDIUM_TH:
            size = "中"
            color = (0, 255, 255)
        else:
            size = "大"
            color = (0, 0, 255)

        # ====== 显示结果 ======
        label = f"{shape} {size}"

        cv2.rectangle(display, (x, y), (x + w, y + h), color, 2)
        cv2.putText(display, label,
                    (x, y - 10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7, color, 2)

        # ====== 终端输出 ======
        print(f"检测到 {shape}，尺寸:{size}，面积:{object_area}px")

    cv2.imshow("Detection", display)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()