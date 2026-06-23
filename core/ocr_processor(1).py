import threading
import time

import cv2

from base.ocr import OCRProcessor


class AsyncOCR:
    def __init__(self, det_model_path, rec_model_path, rec_dict_path):
        self.det_path = det_model_path
        self.rec_path = rec_model_path
        self.dict_path = rec_dict_path

        self.current_frame = None
        self.last_results = "Waiting for NPU..."
        self.is_running = True
        self._lock = threading.Lock()

        self.ocr_thread = threading.Thread(target=self._ocr_worker, daemon=True)
        self.ocr_thread.start()

    def _ocr_worker(self):
        print("[OCR] Loading OCR model in background...")
        try:
            ocr_processor = OCRProcessor(self.det_path, self.rec_path, self.dict_path)
            print("[OCR] Model loaded, start scanning.")
            self._set_result("Scanning...")
        except Exception as exc:
            print(f"[OCR][ERROR] Model init failed: {exc}")
            self._set_result("Init Error!")
            return

        while self.is_running:
            frame = self._take_frame()
            if frame is None:
                time.sleep(0.01)
                continue

            try:
                small_frame = cv2.resize(frame, (640, 480))
                results = ocr_processor(small_frame)
                detected_texts = [item.get("content", "") for item in results if item.get("content")]

                if detected_texts:
                    final_text = " | ".join(detected_texts)
                    print(f"[OCR] {final_text}")

                self._set_result(" | ".join(detected_texts) if detected_texts else "None")
            except Exception as exc:
                print(f"[OCR][ERROR] Inference failed: {exc}")
                self._set_result("Inference Error!")

    def update_frame(self, frame):
        with self._lock:
            if self.current_frame is None:
                self.current_frame = frame.copy()

    def get_result(self):
        with self._lock:
            return self.last_results

    def stop(self):
        self.is_running = False
        self.ocr_thread.join(timeout=1.0)

    def _take_frame(self):
        with self._lock:
            frame = self.current_frame
            self.current_frame = None
            return frame

    def _set_result(self, result):
        with self._lock:
            self.last_results = result
