import json
import os
import re
import time
import uuid
from dataclasses import asdict, dataclass

import config
from core.waybill_parser import parse_waybill_text


PARCEL_CREATED = "created"
PARCEL_STORED = "stored"
PARCEL_WAITING = "waiting_pickup"
PARCEL_PICKED_UP = "picked_up"
PARCEL_EXCEPTION = "exception"

PARCEL_STATUS_FLOW = {
    PARCEL_CREATED: {PARCEL_STORED, PARCEL_EXCEPTION},
    PARCEL_STORED: {PARCEL_WAITING, PARCEL_EXCEPTION},
    PARCEL_WAITING: {PARCEL_PICKED_UP, PARCEL_EXCEPTION},
    PARCEL_PICKED_UP: set(),
    PARCEL_EXCEPTION: set(),
}

PHONE_PATTERN = re.compile(r"^1[3-9]\d{9}$")
TRACKING_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9-]{7,23}$")

RECEIVER_LABELS = ("收件人", "收件", "收方", "收货人", "取件人", "姓名", "客户")
SENDER_LABELS = ("寄件人", "寄件", "寄方", "发件人", "发货人")
TRACKING_LABELS = ("运单号", "快递单号", "单号", "物流单号", "tracking", "waybill")

SIZE_ORDER = ("small", "medium", "large")
SIZE_LABELS = {
    "small": "小",
    "medium": "中",
    "large": "大",
}


@dataclass
class Locker:
    locker_id: str
    size: str
    occupied: bool = False
    door_open: bool = False
    parcel_id: str | None = None


@dataclass
class User:
    user_id: str
    name: str
    face_id: str
    phone: str = ""
    created_at: float = 0.0


@dataclass
class Parcel:
    parcel_id: str
    tracking_no: str
    sender_name: str
    receiver_name: str
    receiver_phone: str
    size: str
    locker_id: str | None
    status: str
    raw_ocr_text: str
    created_at: float
    status_updated_at: float
    picked_at: float | None = None
    exception_reason: str = ""


class SmartLockerStore:
    def __init__(self, db_path=None, locker_layout=None):
        self.db_path = db_path or config.STATE_DB_PATH
        self.locker_layout = locker_layout or config.LOCKER_LAYOUT
        self.data = self._load()

    def _empty_state(self):
        now = time.time()
        lockers = {
            item["locker_id"]: asdict(Locker(item["locker_id"], item["size"]))
            for item in self.locker_layout
        }
        return {
            "version": 2,
            "created_at": now,
            "updated_at": now,
            "lockers": lockers,
            "users": {},
            "parcels": {},
            "events": [],
        }

    def _load(self):
        if not os.path.exists(self.db_path):
            return self._empty_state()

        with open(self.db_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        data.setdefault("lockers", {})
        data.setdefault("users", {})
        data.setdefault("parcels", {})
        data.setdefault("events", [])
        data.setdefault("version", 1)

        for item in self.locker_layout:
            locker = data["lockers"].setdefault(
                item["locker_id"],
                asdict(Locker(item["locker_id"], item["size"])),
            )
            locker["size"] = item["size"]

        now = time.time()
        for parcel in data["parcels"].values():
            parcel.setdefault("status", PARCEL_WAITING)
            parcel.setdefault("locker_id", None)
            parcel.setdefault("status_updated_at", parcel.get("created_at", now))
            parcel.setdefault("exception_reason", "")
            parcel.setdefault("picked_at", None)

        return data

    def save(self):
        self.data["updated_at"] = time.time()
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with open(self.db_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def add_event(self, event_type, payload):
        self.data["events"].append(
            {"event_type": event_type, "payload": payload, "created_at": time.time()}
        )
        self.data["events"] = self.data["events"][-200:]

    def register_user(self, name, face_id, phone=""):
        face_id = face_id.strip()
        if not face_id:
            raise ValueError("face_id 不能为空")

        user_id = face_id
        user = asdict(
            User(
                user_id=user_id,
                name=name.strip() or face_id,
                face_id=face_id,
                phone=normalize_phone(phone),
                created_at=time.time(),
            )
        )
        self.data["users"][user_id] = user
        self.add_event("user_registered", {"user_id": user_id, "face_id": face_id})
        self.save()
        return user

    def get_user_by_face(self, face_id):
        for user in self.data["users"].values():
            if user.get("face_id") == face_id:
                return user
        return None

    def find_available_locker(self, required_size):
        required_size = normalize_size(required_size)
        locker_pools = getattr(config, "STORE_LOCKER_POOLS", {})
        pool = locker_pools.get(required_size)

        if pool:
            for locker_id in pool:
                locker = self.data["lockers"].get(locker_id)
                if locker and not locker["occupied"]:
                    return locker
            return None

        start = SIZE_ORDER.index(required_size) if required_size in SIZE_ORDER else 0
        allowed_sizes = SIZE_ORDER[start:]

        for size in allowed_sizes:
            for layout_item in self.locker_layout:
                locker = self.data["lockers"].get(layout_item["locker_id"])
                if not locker:
                    continue
                if locker["size"] == size and not locker["occupied"]:
                    return locker
        return None

    def create_parcel(
        self,
        receiver_name,
        receiver_phone="",
        sender_name="",
        tracking_no="",
        size="small",
        raw_ocr_text="",
    ):
        receiver_name = (receiver_name or "").strip()
        receiver_phone = normalize_phone(receiver_phone)
        sender_name = (sender_name or "").strip()
        tracking_no = normalize_tracking_no(tracking_no)
        size = normalize_size(size)

        self._validate_create_fields(
            receiver_name=receiver_name,
            receiver_phone=receiver_phone,
            tracking_no=tracking_no,
            size=size,
        )
        if getattr(config, "PACKAGE_DEMO_ALLOW_DUPLICATE_TRACKING", False):
            tracking_no = self._unique_tracking_no(tracking_no)
        else:
            self._ensure_tracking_unique(tracking_no)

        now = time.time()
        parcel_id = uuid.uuid4().hex[:12]
        parcel = asdict(
            Parcel(
                parcel_id=parcel_id,
                tracking_no=tracking_no,
                sender_name=sender_name,
                receiver_name=receiver_name,
                receiver_phone=receiver_phone,
                size=size,
                locker_id=None,
                status=PARCEL_CREATED,
                raw_ocr_text=raw_ocr_text,
                created_at=now,
                status_updated_at=now,
            )
        )

        self.data["parcels"][parcel_id] = parcel
        self.add_event("parcel_created", {"parcel_id": parcel_id, "tracking_no": tracking_no})

        locker = self.find_available_locker(size)
        if locker is None:
            self.transition_parcel_status(
                parcel_id,
                PARCEL_EXCEPTION,
                reason=f"没有可用的 {SIZE_LABELS.get(size, size)} 号柜",
            )
            self.save()
            raise RuntimeError(f"没有可用的 {SIZE_LABELS.get(size, size)} 号柜")

        locker["occupied"] = True
        locker["door_open"] = False
        locker["parcel_id"] = parcel_id
        parcel["locker_id"] = locker["locker_id"]

        self.transition_parcel_status(parcel_id, PARCEL_STORED)
        self.transition_parcel_status(parcel_id, PARCEL_WAITING)
        self.add_event("parcel_stored", {"parcel_id": parcel_id, "locker_id": locker["locker_id"]})

        self.save()
        return parcel

    def waiting_parcels_for_user(self, user):
        names = {user.get("name", "").strip(), user.get("face_id", "").strip()}
        phone = normalize_phone(user.get("phone", ""))
        results = []

        for parcel in self.data["parcels"].values():
            if parcel.get("status") != PARCEL_WAITING:
                continue

            receiver_name = parcel.get("receiver_name", "").strip()
            receiver_phone = normalize_phone(parcel.get("receiver_phone", ""))
            if receiver_name in names or (phone and receiver_phone == phone):
                results.append(parcel)

        return results

    def mark_picked_up(self, parcel_id):
        if parcel_id not in self.data["parcels"]:
            raise KeyError(f"parcel_id 不存在: {parcel_id}")

        parcel = self.data["parcels"][parcel_id]
        if parcel.get("status") != PARCEL_WAITING:
            raise RuntimeError(f"包裹状态不是待取件，当前为 {parcel.get('status')}")

        self.transition_parcel_status(parcel_id, PARCEL_PICKED_UP)
        parcel = self.data["parcels"][parcel_id]

        locker_id = parcel.get("locker_id")
        if locker_id and locker_id in self.data["lockers"]:
            locker = self.data["lockers"][locker_id]
            locker["occupied"] = False
            locker["door_open"] = True
            locker["parcel_id"] = None

        parcel["picked_at"] = time.time()
        self.add_event("parcel_picked_up", {"parcel_id": parcel_id, "locker_id": locker_id})
        self.save()
        return parcel

    def mark_exception(self, parcel_id, reason):
        self.transition_parcel_status(parcel_id, PARCEL_EXCEPTION, reason=reason)
        self.save()

    def transition_parcel_status(self, parcel_id, new_status, reason=""):
        if parcel_id not in self.data["parcels"]:
            raise KeyError(f"parcel_id 不存在: {parcel_id}")
        if new_status not in PARCEL_STATUS_FLOW:
            raise ValueError(f"不支持的目标状态: {new_status}")

        parcel = self.data["parcels"][parcel_id]
        old_status = parcel.get("status", PARCEL_CREATED)

        if old_status == new_status:
            return parcel

        allowed = PARCEL_STATUS_FLOW.get(old_status, set())
        if new_status not in allowed:
            raise RuntimeError(f"非法状态流转: {old_status} -> {new_status}")

        parcel["status"] = new_status
        parcel["status_updated_at"] = time.time()
        if new_status == PARCEL_EXCEPTION:
            parcel["exception_reason"] = (reason or "").strip()

        self.add_event(
            "parcel_status_changed",
            {
                "parcel_id": parcel_id,
                "from": old_status,
                "to": new_status,
                "reason": (reason or "").strip(),
            },
        )
        return parcel

    def _ensure_tracking_unique(self, tracking_no):
        for parcel in self.data["parcels"].values():
            if normalize_tracking_no(parcel.get("tracking_no", "")) != tracking_no:
                continue
            status = parcel.get("status")
            if status not in (PARCEL_PICKED_UP, PARCEL_EXCEPTION):
                raise ValueError(f"快递单号重复，已有未完成包裹: {tracking_no}")

    def _unique_tracking_no(self, tracking_no):
        tracking_no = normalize_tracking_no(tracking_no)
        existing = {
            normalize_tracking_no(parcel.get("tracking_no", ""))
            for parcel in self.data["parcels"].values()
            if parcel.get("status") not in (PARCEL_PICKED_UP, PARCEL_EXCEPTION)
        }
        if tracking_no not in existing:
            return tracking_no

        suffix = 2
        while f"{tracking_no}-{suffix}" in existing:
            suffix += 1
        return f"{tracking_no}-{suffix}"

    @staticmethod
    def _validate_create_fields(receiver_name, receiver_phone, tracking_no, size):
        if not receiver_name:
            raise ValueError("取件人姓名不能为空")
        if not receiver_phone:
            raise ValueError("取件人手机号不能为空")
        if not is_valid_phone(receiver_phone):
            raise ValueError(f"手机号格式不正确: {receiver_phone}")
        if not tracking_no:
            raise ValueError("快递单号不能为空")
        if not is_valid_tracking_no(tracking_no):
            raise ValueError(f"快递单号格式不正确: {tracking_no}")
        if size not in SIZE_ORDER:
            raise ValueError(f"包裹大小不支持: {size}")

    def summary_lines(self):
        lockers = list(self.data["lockers"].values())
        parcels = list(self.data["parcels"].values())
        users = list(self.data["users"].values())
        waiting = [item for item in parcels if item.get("status") == PARCEL_WAITING]
        exceptions = [item for item in parcels if item.get("status") == PARCEL_EXCEPTION]

        lines = [
            f"用户数: {len(users)}",
            f"柜格: {sum(1 for item in lockers if item['occupied'])}/{len(lockers)} 已占用",
            f"待取包裹: {len(waiting)}",
            f"异常包裹: {len(exceptions)}",
        ]

        if waiting:
            lines.append("待取明细:")
            for parcel in waiting:
                lines.append(
                    f"  - {parcel['parcel_id']} | {parcel['receiver_name']} | "
                    f"{parcel['locker_id']} | {SIZE_LABELS.get(parcel['size'], parcel['size'])}"
                )

        return lines


def normalize_size(value):
    value = (value or "").strip().lower()
    mapping = {
        "s": "small",
        "small": "small",
        "小": "small",
        "m": "medium",
        "medium": "medium",
        "中": "medium",
        "l": "large",
        "large": "large",
        "大": "large",
    }
    return mapping.get(value, "small")


def extract_parcel_fields(ocr_text):
    text = ocr_text or ""
    parsed = parse_waybill_text(text)
    receiver_name = parsed["receiver_name"] or _extract_after_label(text, RECEIVER_LABELS)
    sender_name = _extract_after_label(text, SENDER_LABELS)
    receiver_phone = parsed["receiver_phone"] or _extract_phone(text)
    tracking_no = parsed["tracking_no"] or _extract_tracking_no(text)

    confidence = {
        "receiver_name": 1.0 if parsed["receiver_name"] else (0.9 if receiver_name else 0.0),
        "receiver_address": 1.0 if parsed["receiver_address"] else 0.0,
        "receiver_phone": 1.0 if receiver_phone else 0.0,
        "tracking_no": 1.0 if tracking_no else 0.0,
    }

    missing_fields = [
        key
        for key, value in {
            "receiver_name": receiver_name,
            "receiver_phone": receiver_phone,
            "tracking_no": tracking_no,
        }.items()
        if not value
    ]

    return {
        "receiver_name": receiver_name,
        "receiver_address": parsed["receiver_address"],
        "receiver_phone": receiver_phone,
        "sender_name": sender_name,
        "tracking_no": tracking_no,
        "confidence": confidence,
        "missing_fields": missing_fields,
        "is_complete": not missing_fields,
    }


def _extract_after_label(text, labels):
    for label in labels:
        match = re.search(
            rf"{label}\s*[:：]?\s*([\u4e00-\u9fa5A-Za-z0-9_-]{{1,16}})",
            text,
            re.IGNORECASE,
        )
        if match:
            return match.group(1)
    return ""


def _extract_phone(text):
    compact = re.sub(r"\s+", "", text)
    compact = compact.replace("+86", "")
    phone_match = re.search(r"1[3-9]\d{9}", compact)
    return phone_match.group(0) if phone_match else ""


def _extract_tracking_no(text):
    for label in TRACKING_LABELS:
        match = re.search(rf"{label}\s*[:：]?\s*([A-Za-z0-9-]{{8,24}})", text, re.IGNORECASE)
        if match:
            candidate = normalize_tracking_no(match.group(1))
            if is_valid_tracking_no(candidate):
                return candidate

    compact = re.sub(r"\s+", "", text)
    fallback_patterns = (
        r"[A-Za-z]{1,4}\d{8,20}",
        r"\d{10,20}",
    )
    for pattern in fallback_patterns:
        match = re.search(pattern, compact)
        if match:
            candidate = normalize_tracking_no(match.group(0))
            if is_valid_tracking_no(candidate):
                return candidate

    return ""


def normalize_phone(phone):
    value = (phone or "").strip()
    digits = re.sub(r"\D", "", value)
    if digits.startswith("86") and len(digits) > 11:
        digits = digits[-11:]
    return digits


def normalize_tracking_no(tracking_no):
    return re.sub(r"\s+", "", (tracking_no or "").strip().upper())


def is_valid_phone(phone):
    return bool(PHONE_PATTERN.match((phone or "").strip()))


def is_valid_tracking_no(tracking_no):
    return bool(TRACKING_PATTERN.match((tracking_no or "").strip().upper()))
