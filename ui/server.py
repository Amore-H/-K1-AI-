#!/usr/bin/env python3
"""Touch-friendly local web UI for the K1 smart locker demo."""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT_DIR = Path(__file__).resolve().parents[1]
STATIC_DIR = Path(__file__).resolve().parent / "static"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config  # noqa: E402
from core.business_state import (  # noqa: E402
    PARCEL_EXCEPTION,
    PARCEL_PICKED_UP,
    PARCEL_WAITING,
    SIZE_LABELS,
    SmartLockerStore,
    extract_parcel_fields,
    normalize_phone,
    normalize_tracking_no,
)
from core.locker_controller import LockerController  # noqa: E402


STORE_LOCK = threading.Lock()
MOTOR_LOCK = threading.Lock()
OCR_STORE_LOCK = threading.Lock()

STATUS_LABELS = {
    "created": "已创建",
    "stored": "已入柜",
    PARCEL_WAITING: "待取件",
    PARCEL_PICKED_UP: "已取件",
    PARCEL_EXCEPTION: "异常",
}


def _fixed_size_from_phone(receiver_phone: str) -> tuple[str, str | None]:
    phone = normalize_phone(receiver_phone)
    return phone, getattr(config, "PACKAGE_SIZE_BY_PHONE", {}).get(phone)


def _recipient_from_phone(receiver_phone: str) -> tuple[str, dict | None]:
    phone = normalize_phone(receiver_phone)
    return phone, getattr(config, "DEMO_RECIPIENTS", {}).get(phone)


def _phone_from_ocr_text(text: str) -> str:
    digits = "".join(ch for ch in (text or "") if ch.isdigit())
    for phone in getattr(config, "DEMO_RECIPIENTS", {}):
        if phone in digits:
            return phone
    return ""


def _phone_from_face_id(face_id: str) -> str:
    face_id = (face_id or "").strip()
    return getattr(config, "DEMO_FACE_ID_TO_PHONE", {}).get(face_id, "")


def _size_text(size: str | None) -> str:
    return SIZE_LABELS.get(size, size or "")


def _now_ms() -> int:
    return int(time.time() * 1000)


def _public_locker(locker: dict, parcel: dict | None = None) -> dict:
    return {
        "locker_id": locker.get("locker_id"),
        "size": locker.get("size"),
        "size_label": SIZE_LABELS.get(locker.get("size"), locker.get("size")),
        "occupied": bool(locker.get("occupied")),
        "door_open": bool(locker.get("door_open")),
        "parcel_id": locker.get("parcel_id"),
        "parcel": _public_parcel(parcel) if parcel else None,
    }


def _public_parcel(parcel: dict | None) -> dict | None:
    if not parcel:
        return None
    status = parcel.get("status", "")
    return {
        "parcel_id": parcel.get("parcel_id"),
        "tracking_no": parcel.get("tracking_no"),
        "receiver_name": parcel.get("receiver_name"),
        "receiver_phone": parcel.get("receiver_phone"),
        "sender_name": parcel.get("sender_name", ""),
        "size": parcel.get("size"),
        "size_label": SIZE_LABELS.get(parcel.get("size"), parcel.get("size")),
        "locker_id": parcel.get("locker_id"),
        "status": status,
        "status_label": STATUS_LABELS.get(status, status),
        "created_at": parcel.get("created_at"),
        "picked_at": parcel.get("picked_at"),
        "exception_reason": parcel.get("exception_reason", ""),
    }


def _snapshot() -> dict:
    with STORE_LOCK:
        store = SmartLockerStore()
        lockers = list(store.data["lockers"].values())
        parcels = list(store.data["parcels"].values())
        users = list(store.data["users"].values())
        waiting = [item for item in parcels if item.get("status") == PARCEL_WAITING]
        exceptions = [item for item in parcels if item.get("status") == PARCEL_EXCEPTION]
        picked = [item for item in parcels if item.get("status") == PARCEL_PICKED_UP]

        locker_cards = []
        for locker in sorted(lockers, key=lambda item: item.get("locker_id", "")):
            parcel = store.data["parcels"].get(locker.get("parcel_id"))
            locker_cards.append(_public_locker(locker, parcel))

        recent_events = list(reversed(store.data.get("events", [])[-18:]))
        recent_parcels = sorted(
            parcels,
            key=lambda item: item.get("created_at") or 0,
            reverse=True,
        )[:12]
        size_stats = {
            size: {"total": 0, "occupied": 0}
            for size in SIZE_LABELS
        }
        for locker in lockers:
            size = locker.get("size")
            if size not in size_stats:
                size_stats[size] = {"total": 0, "occupied": 0}
            size_stats[size]["total"] += 1
            if locker.get("occupied"):
                size_stats[size]["occupied"] += 1

        return {
            "ok": True,
            "generated_at": _now_ms(),
            "package_size_by_phone": getattr(config, "PACKAGE_SIZE_BY_PHONE", {}),
            "store_locker_pools": getattr(config, "STORE_LOCKER_POOLS", {}),
            "summary": {
                "users": len(users),
                "lockers_total": len(lockers),
                "lockers_occupied": sum(1 for item in lockers if item.get("occupied")),
                "waiting": len(waiting),
                "exceptions": len(exceptions),
                "picked": len(picked),
            },
            "lockers": locker_cards,
            "waiting_parcels": [_public_parcel(item) for item in waiting],
            "exception_parcels": [_public_parcel(item) for item in exceptions],
            "recent_parcels": [_public_parcel(item) for item in recent_parcels],
            "size_stats": size_stats,
            "users": sorted(users, key=lambda item: item.get("created_at") or 0, reverse=True),
            "events": recent_events,
        }


def _open_locker(locker_id: str) -> None:
    with MOTOR_LOCK:
        locker = LockerController()
        try:
            locker.open_locker(locker_id)
        finally:
            locker.close()


def _store_to_locker(locker_id: str) -> None:
    with MOTOR_LOCK:
        locker = LockerController()
        try:
            locker.store_to_locker(locker_id)
        finally:
            locker.close()


def _store_parcel(payload: dict) -> dict:
    receiver_name = (payload.get("receiver_name") or "").strip()
    receiver_phone = normalize_phone(payload.get("receiver_phone") or "")
    tracking_no = normalize_tracking_no(payload.get("tracking_no") or "")
    sender_name = (payload.get("sender_name") or "").strip()
    receiver_phone, size = _fixed_size_from_phone(receiver_phone)
    if not size:
        raise ValueError(
            "手机号不在固定大小表中：大件 13682479740、18965432107；小件 18623456789、13128726665"
        )
    should_open = bool(payload.get("open_locker", True))
    raw_ocr_text = (payload.get("raw_ocr_text") or payload.get("ocr_text") or "manual_touch_ui").strip()

    with STORE_LOCK:
        store = SmartLockerStore()
        parcel = store.create_parcel(
            receiver_name=receiver_name,
            receiver_phone=receiver_phone,
            sender_name=sender_name,
            tracking_no=tracking_no,
            size=size,
            raw_ocr_text=raw_ocr_text,
        )

    if should_open and parcel.get("locker_id"):
        _store_to_locker(parcel["locker_id"])

    return {
        "ok": True,
        "message": f"已按手机号匹配为{_size_text(size)}件，分配柜格 {parcel.get('locker_id')}",
        "size_source": "phone",
        "matched_phone": receiver_phone,
        "parcel": _public_parcel(parcel),
    }

    return {"ok": True, "message": f"已分配柜格 {parcel.get('locker_id')}", "parcel": _public_parcel(parcel)}


def _parse_waybill(payload: dict) -> dict:
    text = (payload.get("text") or payload.get("ocr_text") or payload.get("raw_ocr_text") or "").strip()
    if not text:
        raise ValueError("请提供 OCR 文本或面单文本")

    fields = extract_parcel_fields(text)
    fixed_phone = _phone_from_ocr_text(text)
    fixed_phone, recipient = _recipient_from_phone(fixed_phone or fields.get("receiver_phone", ""))
    normalized = {
        "receiver_name": (recipient or {}).get("name") or (fields.get("receiver_name") or "").strip(),
        "receiver_phone": fixed_phone or normalize_phone(fields.get("receiver_phone") or ""),
        "sender_name": (fields.get("sender_name") or "").strip(),
        "tracking_no": normalize_tracking_no(fields.get("tracking_no") or ""),
        "receiver_address": fields.get("receiver_address") or "",
        "missing_fields": fields.get("missing_fields") or [],
        "confidence": fields.get("confidence") or {},
        "is_complete": bool(fields.get("is_complete")),
        "raw_ocr_text": text,
    }
    matched_phone, fixed_size = _fixed_size_from_phone(normalized["receiver_phone"])
    if fixed_size:
        normalized["receiver_phone"] = matched_phone
    normalized["size"] = fixed_size or ""
    normalized["size_label"] = _size_text(fixed_size)
    normalized["size_source"] = "phone" if fixed_size else ""
    normalized["is_complete"] = not any(
        not normalized.get(key)
        for key in ("receiver_name", "receiver_phone", "tracking_no")
    )
    normalized["missing_fields"] = [
        key
        for key in ("receiver_name", "receiver_phone", "tracking_no")
        if not normalized.get(key)
    ]

    return {
        "ok": True,
        "message": "面单解析完成" if normalized["is_complete"] else "面单解析完成，请补全缺失字段",
        "fields": normalized,
    }


def _capture_ocr_text(timeout_s: float | None = None) -> str:
    from core.camera import open_camera
    from core.ocr_processor import AsyncOCR

    timeout_s = float(timeout_s or getattr(config, "UI_OCR_STORE_TIMEOUT_S", 12.0))
    cap = None
    ocr_proc = None
    try:
        cap, _ = open_camera(config.CAMERA_SOURCE, scan=False)
        ocr_proc = AsyncOCR(config.OCR_DET, config.OCR_REC, config.OCR_DICT)
        deadline = time.time() + timeout_s
        best_text = ""
        while time.time() < deadline:
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.05)
                continue

            ocr_proc.update_frame(frame)
            text = (ocr_proc.get_result() or "").strip()
            if text and text not in ("None", "Scanning...", "Waiting for NPU...", "Init Error!", "Inference Error!"):
                best_text = text
                fields = extract_parcel_fields(best_text)
                if _phone_from_ocr_text(best_text):
                    return best_text
            time.sleep(0.05)

        if best_text:
            return best_text
        raise RuntimeError("OCR 未识别到有效面单文本")
    finally:
        if ocr_proc is not None:
            ocr_proc.stop()
        if cap is not None:
            cap.release()


def _ocr_store(payload: dict) -> dict:
    if not OCR_STORE_LOCK.acquire(blocking=False):
        raise RuntimeError("OCR 存件正在进行中，请稍候")
    try:
        text = _capture_ocr_text(payload.get("timeout_s"))
        parsed = _parse_waybill({"text": text})["fields"]
        if not parsed.get("receiver_phone"):
            raise RuntimeError("OCR 未识别到固定手机号")
        if not parsed.get("tracking_no"):
            parsed["tracking_no"] = f"DEMO{parsed['receiver_phone'][-4:]}{int(time.time())}"

        result = _store_parcel(
            {
                "receiver_name": parsed["receiver_name"],
                "receiver_phone": parsed["receiver_phone"],
                "tracking_no": parsed["tracking_no"],
                "sender_name": parsed.get("sender_name", ""),
                "raw_ocr_text": text,
                "open_locker": payload.get("open_locker", True),
            }
        )
        result["ocr_text"] = text
        result["fields"] = parsed
        result["message"] = f"OCR识别完成，{result.get('message', '')}"
        return result
    finally:
        OCR_STORE_LOCK.release()


def _capture_face_id(timeout_s: float | None = None) -> str:
    from core.camera import open_camera
    from core.face_processor import AsyncFaceTracker

    timeout_s = float(timeout_s or getattr(config, "UI_FACE_PICKUP_TIMEOUT_S", 12.0))
    cap = None
    face_proc = None
    try:
        cap, _ = open_camera(config.FACE_CAMERA_SOURCE, scan=False)
        face_proc = AsyncFaceTracker(config.FACE_DET_MODEL, config.FACE_REC_MODEL, config.FACES_DIR)
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.05)
                continue

            face_proc.update_frame(frame)
            face_dict = face_proc.get_result()
            known_faces = [name for name in face_dict if "unknown" not in name]
            for face_id in known_faces:
                if _phone_from_face_id(face_id):
                    return face_id
            time.sleep(0.05)
        raise RuntimeError("未识别到已绑定的人脸")
    finally:
        if face_proc is not None:
            face_proc.stop()
        if cap is not None:
            cap.release()


def _face_pickup(payload: dict) -> dict:
    face_id = _capture_face_id(payload.get("timeout_s"))
    phone = _phone_from_face_id(face_id)
    if not phone:
        raise RuntimeError(f"人脸 {face_id} 未绑定手机号")

    phone, recipient = _recipient_from_phone(phone)
    result = _pickup({"phone": phone, "open_locker": payload.get("open_locker", True)})
    result["face_id"] = face_id
    result["receiver_phone"] = phone
    result["receiver_name"] = (recipient or {}).get("name", face_id)
    result["message"] = f"识别到{result['receiver_name']}，{result.get('message', '')}"
    return result


def _pickup(payload: dict) -> dict:
    parcel_id = (payload.get("parcel_id") or "").strip()
    phone = normalize_phone(payload.get("phone") or "")
    should_open = bool(payload.get("open_locker", True))

    if not parcel_id and not phone:
        raise ValueError("请输入取件手机号，或选择一个待取包裹")

    with STORE_LOCK:
        store = SmartLockerStore()
        parcels = list(store.data["parcels"].values())
        if parcel_id:
            targets = [store.data["parcels"].get(parcel_id)]
        else:
            targets = [
                item
                for item in parcels
                if item.get("status") == PARCEL_WAITING
                and normalize_phone(item.get("receiver_phone", "")) == phone
            ]
        targets = [item for item in targets if item]
        if not targets:
            raise ValueError("没有找到待取包裹")

        opened = []
        for parcel in targets:
            if parcel.get("status") != PARCEL_WAITING:
                raise RuntimeError(f"包裹 {parcel.get('parcel_id')} 不是待取状态")
            locker_id = parcel.get("locker_id")
            picked = store.mark_picked_up(parcel["parcel_id"])
            opened.append({"locker_id": locker_id, "parcel": _public_parcel(picked)})

    if should_open:
        for item in opened:
            if item.get("locker_id"):
                _open_locker(item["locker_id"])

    return {"ok": True, "message": f"已完成 {len(opened)} 个包裹取件", "opened": opened}


def _test_open(payload: dict) -> dict:
    locker_id = (payload.get("locker_id") or "").strip().upper()
    if not locker_id:
        raise ValueError("柜格编号不能为空")
    _open_locker(locker_id)
    return {"ok": True, "message": f"已发送打开 {locker_id} 的动作"}


def _register_user(payload: dict) -> dict:
    name = (payload.get("name") or "").strip()
    face_id = (payload.get("face_id") or "").strip()
    phone = normalize_phone(payload.get("phone") or "")
    if not name:
        raise ValueError("姓名不能为空")
    if not face_id:
        raise ValueError("face_id 不能为空")

    with STORE_LOCK:
        store = SmartLockerStore()
        user = store.register_user(name=name, face_id=face_id, phone=phone)

    return {"ok": True, "message": f"已登记用户 {user.get('name')}", "user": user}


def _reset_demo_state(payload: dict) -> dict:
    with STORE_LOCK:
        store = SmartLockerStore()
        for locker in store.data.get("lockers", {}).values():
            locker["occupied"] = False
            locker["door_open"] = False
            locker["parcel_id"] = None
        store.data["parcels"] = {}
        store.data["events"] = []
        store.add_event("demo_state_reset", {"source": payload.get("source", "kiosk")})
        store.save()
    return {"ok": True, "message": "已清空演示包裹和柜格占用状态，用户信息已保留"}


class KioskHandler(BaseHTTPRequestHandler):
    server_version = "K1SmartUI/0.1"

    def do_GET(self):  # noqa: N802
        path = urlparse(self.path).path
        if path == "/api/state":
            self._send_json(_snapshot())
            return
        if path in ("/", "/index.html"):
            self._send_file(STATIC_DIR / "index.html")
            return
        if path in ("/kiosk", "/kiosk.html"):
            self._send_file(STATIC_DIR / "kiosk.html")
            return
        self._send_file(STATIC_DIR / path.lstrip("/"))

    def do_POST(self):  # noqa: N802
        path = urlparse(self.path).path
        try:
            payload = self._read_json()
            if path == "/api/store":
                result = _store_parcel(payload)
            elif path == "/api/ocr-store":
                result = _ocr_store(payload)
            elif path == "/api/pickup":
                result = _pickup(payload)
            elif path == "/api/face-pickup":
                result = _face_pickup(payload)
            elif path == "/api/open":
                result = _test_open(payload)
            elif path == "/api/users":
                result = _register_user(payload)
            elif path == "/api/parse-waybill":
                result = _parse_waybill(payload)
            elif path == "/api/reset-state":
                result = _reset_demo_state(payload)
            else:
                self.send_error(404, "Unknown API")
                return
            self._send_json(result)
        except Exception as exc:  # Keep kiosk responses user-readable.
            self._send_json({"ok": False, "error": str(exc)}, status=400)

    def log_message(self, fmt, *args):
        print(f"[UI] {self.address_string()} - {fmt % args}")

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw or "{}")

    def _send_json(self, payload: dict, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, file_path: Path):
        try:
            resolved = file_path.resolve()
            if STATIC_DIR.resolve() not in resolved.parents and resolved != STATIC_DIR.resolve():
                self.send_error(403)
                return
            if not resolved.exists() or not resolved.is_file():
                self.send_error(404)
                return
            body = resolved.read_bytes()
            content_type = mimetypes.guess_type(str(resolved))[0] or "application/octet-stream"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except OSError as exc:
            self.send_error(500, str(exc))


def main():
    parser = argparse.ArgumentParser(description="Start the K1 smart locker touch UI")
    parser.add_argument("--host", default=os.environ.get("K1_UI_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("K1_UI_PORT", "8000")))
    args = parser.parse_args()

    httpd = ThreadingHTTPServer((args.host, args.port), KioskHandler)
    print(f"[UI] K1 Smart UI running at http://{args.host}:{args.port}")
    print("[UI] On the K1 screen, open http://127.0.0.1:%d" % args.port)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[UI] shutting down")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
