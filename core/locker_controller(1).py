import config
from core.motor_client import MotorController


class LockerController:
    def __init__(self, hardware_map=None, motor=None):
        self.hardware_map = hardware_map or config.LOCKER_HARDWARE_MAP
        self.motor = motor or MotorController()

    def open_locker(self, locker_id):
        hardware = self._get_hardware(locker_id)
        print(
            f"[Locker] open {locker_id}: door={hardware.get('door_id')}, "
            f"x={hardware.get('x')}, y={hardware.get('y')}, action={hardware.get('action')}"
        )

        return self.unlock_demo_door(locker_id)

    def store_to_locker(self, locker_id):
        hardware = self._get_hardware(locker_id)
        print(
            f"[Locker] store parcel to {locker_id}: "
            f"x={hardware.get('x')}, y={hardware.get('y')}, action={hardware.get('action')}"
        )

        resp = self.motor.store_to_locker(locker_id)
        self._raise_if_failed(resp, f"入柜 {locker_id}")
        return resp

    def unlock_demo_door(self, locker_id=None):
        resp = self.motor.unlock_demo_door(locker_id)
        self._raise_if_failed(resp, f"打开 {locker_id or '-'} 演示门锁")
        return resp

    def close(self):
        self.motor.close()

    def push_parcel(self):
        resp = self.motor.push_parcel()
        self._raise_if_failed(resp, "执行推包动作")
        return resp

    @staticmethod
    def _raise_if_failed(resp, action):
        if resp is not None and not resp.get("ok", False):
            raise RuntimeError(f"{action}失败: {resp.get('error')}")

    def _get_hardware(self, locker_id):
        locker_id = (locker_id or "").strip().upper()
        if locker_id not in self.hardware_map:
            raise KeyError(f"unknown locker_id: {locker_id}")
        return self.hardware_map[locker_id]
