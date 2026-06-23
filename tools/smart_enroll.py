import cv2
import numpy as np
import os
import re
import sys
import time
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from base.detection import Detection
from base.recognition import Recognition
from core.camera import open_camera
import config

SAMPLES_REQUIRED = 15
MIN_SAMPLE_INTERVAL = 0.25


def sanitize_face_id(name):
    name = name.strip()
    name = re.sub(r"[^\w\u4e00-\u9fa5-]+", "_", name)
    return name.strip("_")


def save_face_vector_atomic(save_path, features):
    final_vector = np.mean(np.vstack(features), axis=0).reshape(1, -1).astype(np.float32)
    norm = np.linalg.norm(final_vector)
    if norm == 0:
        raise ValueError("采样得到空特征，无法保存")

    final_vector /= norm
    tmp_path = f"{save_path}.tmp.{os.getpid()}.npy"
    np.save(tmp_path, final_vector)
    os.replace(tmp_path, save_path)
    return final_vector


def record_robust_face(person_name, samples_required=SAMPLES_REQUIRED):
    face_id = sanitize_face_id(person_name)
    if not face_id:
        raise ValueError("姓名/face_id 不能为空")

    os.makedirs(config.FACES_DIR, exist_ok=True)
    save_path = os.path.join(config.FACES_DIR, f"{face_id}.npy")
    if os.path.exists(save_path):
        answer = input(f"{save_path} 已存在，是否覆盖？(y/N): ").strip().lower()
        if answer != "y":
            print("已取消录入。")
            return

    det = Detection(config.FACE_DET_MODEL, conf_thres=0.5, use_cpu=config.FACE_USE_CPU)
    rec = Recognition(config.FACE_REC_MODEL, config.FACES_DIR, use_cpu=config.FACE_USE_CPU)
    cap, camera_id = open_camera(config.CAMERA_SOURCE, scan=config.CAMERA_AUTO_SCAN)
    features = []
    last_sample_time = 0
    
    print(f"正在为 [{face_id}] 录入底库，请缓慢转头，保持画面中只有一个人脸。")
    print("按 q 取消。")
    while len(features) < samples_required:
        ret, frame = cap.read()
        if not ret:
            time.sleep(0.02)
            continue

        face_imgs, boxes = det.infer_face(frame)
        for box in boxes:
            x1, y1, x2, y2 = map(int, box)
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)

        if len(face_imgs) == 1:
            now = time.time()
            if now - last_sample_time >= MIN_SAMPLE_INTERVAL:
                features.append(rec.infer(face_imgs[0]))
                last_sample_time = now
                print(f"进度: {len(features)}/{samples_required}", end="\r")
        elif len(face_imgs) > 1:
            cv2.putText(frame, "Only one face allowed", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)

        cv2.putText(
            frame,
            f"Enroll {face_id}: {len(features)}/{samples_required}",
            (10, 60),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 255),
            2,
        )
        cv2.imshow("Enroll", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()

    if len(features) == samples_required:
        vector = save_face_vector_atomic(save_path, features)
        print(f"\n录入成功: {save_path}, shape={vector.shape}")
    else:
        print(f"\n录入取消，已采样 {len(features)}/{samples_required}，未保存。")


if __name__ == "__main__":
    name = input("请输入姓名/face_id: ").strip()
    record_robust_face(name)
