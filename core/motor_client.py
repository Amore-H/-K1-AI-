import json
import socket

import config


class MotorController:
    def __init__(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.connected = False

        try:
            self.sock.connect(config.PWM_SOCK_PATH)
            self.connected = True
            print("[Motor] Connected to PWM server.")
        except Exception as exc:
            print(f"[Motor] PWM server is unavailable, motor commands disabled: {exc}")
            self.close()

    def send_command(self, cmd_dict):
        if not self.connected or self.sock is None:
            return None

        try:
            self.sock.sendall((json.dumps(cmd_dict) + "\n").encode("utf-8"))
            data = self._recv_line()
            if data:
                return json.loads(data)
        except Exception as exc:
            print(f"[Motor] Command failed, disabling motor client: {exc}")
            self.close()

        return None

    def _recv_line(self):
        chunks = []
        while True:
            chunk = self.sock.recv(256)
            if not chunk:
                break
            chunks.append(chunk)
            if b"\n" in chunk:
                break
        return b"".join(chunks).split(b"\n", 1)[0].decode("utf-8")

    def start(self):
        return self.send_command({"enable": 1})

    def stop(self):
        return self.send_command({"stop_all": True})

    def set_direction(self, direction):
        return self.send_command({"dir": int(direction)})

    def run_1s(self):
        return self.send_command({"run1s": True})

    def run_ms(self, milliseconds):
        return self.send_command({"run_ms": int(milliseconds)})

    def move_distance(self, direction, distance):
        return self.send_command({"dir": int(direction), "move": float(distance)})

    def goto_x(self, x_cm):
        return self.send_command({"goto": float(x_cm)})

    def goto_xy(self, x_cm, y_cm):
        return self.send_command({"goto_xy": {"x": float(x_cm), "y": float(y_cm)}})

    def home(self):
        home = getattr(config, "GANTRY_HOME_POSITION", {"x": 0, "y": 0})
        return self.goto_xy(home.get("x", 0), home.get("y", 0))

    def push_parcel(self):
        return self.send_command({"push_parcel": True})

    def unlock_demo_door(self, locker_id=None):
        return self.send_command({"unlock_demo_door": True, "locker_id": locker_id})

    def store_to_locker(self, locker_id):
        return self.send_command({"store_to_locker": locker_id})

    def status(self):
        return self.send_command({})

    def close(self):
        try:
            if self.sock is not None:
                self.sock.close()
        except Exception:
            pass
        finally:
            self.sock = None
            self.connected = False
