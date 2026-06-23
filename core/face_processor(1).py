import threading
import time
import numpy as np

import config
from base.detection import Detection
from base.recognition import Recognition


class AsyncFaceTracker:
    def __init__(self, det_path, rec_path, faces_path):
        self.det_path = det_path
        self.rec_path = rec_path
        self.faces_path = faces_path

        self.current_frame = None
        self.last_results = {}
        self.is_running = True
        self._lock = threading.Lock()

        self.thread = threading.Thread(target=self._worker, daemon=True)
        self.thread.start()

    def _worker(self):
        print("[Face] Loading detection and recognition models in background...")
        try:
            use_cpu = config.FACE_USE_CPU
            try:
                det = Detection(self.det_path, conf_thres=0.65, use_cpu=use_cpu)
                rec = Recognition(self.rec_path, self.faces_path, use_cpu=use_cpu)
            except Exception:
                if use_cpu:
                    raise
                print("[Face][WARN] SpaceMIT provider init failed, fallback to CPU.")
                use_cpu = True
                det = Detection(self.det_path, conf_thres=0.65, use_cpu=True)
                rec = Recognition(self.rec_path, self.faces_path, use_cpu=True)

            provider_name = "CPUExecutionProvider" if use_cpu else "SpaceMITExecutionProvider"
            print(f"[Face] Inference provider: {provider_name}")
            print("[Face] Models loaded, start tracking.")
        except Exception as exc:
            print(f"[Face][ERROR] Model init failed: {exc}")
            return

        while self.is_running:
            frame_to_process = self._take_frame()
            if frame_to_process is None:
                time.sleep(0.01)
                continue

            try:
                face_imgs, boxes = det.infer_face(frame_to_process)
                results = {}

                for index, (face_img, box) in enumerate(zip(face_imgs, boxes)):
                    face_vector = rec.infer(face_img)
                    face_name = self._match_face(face_vector, rec.face_bank)

                    if face_name:
                        results[face_name] = box
                    else:
                        results[f"unknown_{index}"] = box

                self._set_result(results)
            except Exception as exc:
                print(f"[Face][ERROR] Inference failed: {exc}")

    @staticmethod
    def _match_face(face_vector, face_bank, threshold=0.6):
        best_name = None
        best_score = threshold

        for name, bank_vector in face_bank.items():
            # Support both (1, N) and (N,) embeddings from model/face-bank files.
            fv = np.asarray(face_vector, dtype=np.float32).reshape(-1)
            bv = np.asarray(bank_vector, dtype=np.float32).reshape(-1)
            if fv.size == 0 or bv.size == 0 or fv.shape[0] != bv.shape[0]:
                continue
            score = float(np.dot(fv, bv))
            if score > best_score:
                best_score = score
                best_name = name

        return best_name

    def update_frame(self, frame):
        with self._lock:
            if self.current_frame is None:
                self.current_frame = frame.copy()

    def get_result(self):
        with self._lock:
            return dict(self.last_results)

    def stop(self):
        self.is_running = False
        self.thread.join(timeout=1.0)

    def _take_frame(self):
        with self._lock:
            frame = self.current_frame
            self.current_frame = None
            return frame

    def _set_result(self, result):
        with self._lock:
            self.last_results = result
