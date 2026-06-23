import json
import socket


SOCK_PATH = "/run/pwm_control_uds.sock"


def send(sock, reader, payload):
    sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
    return json.loads(reader.readline())


def print_response(resp):
    print("回复:")
    print(f"  是否成功: {'是' if resp.get('ok') else '否'}")

    if "error" in resp:
        print(f"  错误: {resp['error']}")

    if "direction" in resp:
        print(f"  当前方向: {resp['direction']}")
    if "dir_gpio_value" in resp:
        print(f"  方向GPIO输出值: {resp['dir_gpio_value']}")
    if "motor_enabled" in resp:
        print(f"  电机是否运行: {'是' if resp['motor_enabled'] else '否'}")
    if "pwm_frequency_hz" in resp:
        print(f"  PWM频率: {resp['pwm_frequency_hz']:.2f} Hz")
    if "motion_speed" in resp:
        print(f"  运动换算speed: {resp['motion_speed']}")
    if "motion_distance_unit" in resp:
        print(f"  距离单位: {resp['motion_distance_unit']}")
    if "motion_formula" in resp:
        print(f"  距离换算公式: {resp['motion_formula']}")
    if "position_cm" in resp:
        print(f"  当前X累计位置: {resp['position_cm']} cm")
    if "position_xy" in resp:
        pos = resp["position_xy"]
        print(f"  当前二维位置: x={pos.get('x')} cm, y={pos.get('y')} cm")
    if "allowed_x_positions_cm" in resp:
        print(f"  可用X位置: {resp['allowed_x_positions_cm']} cm")
    if "allowed_y_positions_cm" in resp:
        print(f"  可用Y位置: {resp['allowed_y_positions_cm']} cm")
    if "axes" in resp:
        print("  两轴状态:")
        for axis, info in resp["axes"].items():
            print(
                f"    {axis.upper()}: pos={info.get('position_cm')} cm, "
                f"running={'是' if info.get('motor_enabled') else '否'}, dir={info.get('direction')}, "
                f"limits={info.get('limits')}"
            )
    if "dm542_common_anode" in resp:
        print(f"  DM542共阳极接法: {'是' if resp['dm542_common_anode'] else '否'}")
    if "pwm_polarity" in resp:
        print(f"  PWM极性: {resp['pwm_polarity']}")
    if "limits_enabled" in resp:
        print(f"  限位检测启用: {'是' if resp['limits_enabled'] else '否'}")
    if "limit_active_value" in resp:
        print(f"  限位触发电平: {resp['limit_active_value']}")
    if "limit_gpio_inputs" in resp:
        print(f"  限位GPIO输入: {resp['limit_gpio_inputs']}")
    if "limit_gpio_by_axis" in resp:
        print(f"  轴限位GPIO映射: {resp['limit_gpio_by_axis']}")
    if "limit_debounce_reads" in resp:
        print(f"  限位消抖读取次数: {resp['limit_debounce_reads']}")
    if "limit_active_threshold" in resp:
        print(f"  限位触发采样阈值: {resp['limit_active_threshold']}")
    if "limit_raw_values" in resp:
        print(f"  限位GPIO原始电平: {resp['limit_raw_values']}")
    if "limit_inputs" in resp:
        print(f"  限位输入状态: {resp['limit_inputs']}")
    if "limits" in resp:
        print(f"  限位状态: {resp['limits']}")
    if "active_direction_limits" in resp:
        print(f"  当前方向触发的限位: {resp['active_direction_limits']}")
    if "hardware_gpios" in resp:
        print("  当前硬件GPIO占用:")
        for item in resp["hardware_gpios"]:
            conflict = " [冲突]" if item.get("conflict") else ""
            print(f"    GPIO{item['gpio']}: {', '.join(item.get('roles', []))}{conflict}")
    if "motion_history" in resp:
        print("  最近运动记录:")
        if not resp["motion_history"]:
            print("    暂无")
        history = resp["motion_history"]
        items = []
        if isinstance(history, dict):
            for axis, axis_items in history.items():
                for item in axis_items:
                    item = dict(item)
                    item.setdefault("axis", axis)
                    items.append(item)
        else:
            items = history
        for item in items:
            distance_text = "未记录距离" if item.get("distance") is None else f"距离 {item['distance']} cm"
            signed_text = "" if item.get("signed_distance") is None else f"，有符号位移 {item['signed_distance']} cm"
            position_text = "" if item.get("position_cm") is None else f"，累计位置 {item['position_cm']} cm"
            target_text = "" if item.get("target_ms") is None else f"，目标 {item['target_ms']:.2f} ms"
            axis_text = f"{item.get('axis', 'x').upper()}轴"
            print(
                f"    {axis_text} 方向 {item['direction']}，{distance_text}{signed_text}，持续 {item['duration_ms']} ms{target_text}{position_text}，"
                f"原因: {item['reason']}"
            )


sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
sock.connect(SOCK_PATH)
reader = sock.makefile("r", encoding="utf-8")

print("支持的硬件 daemon 命令:")
print("  DM542 共阳极接法:")
print("    PUL+ -> +5V, PUL- -> K1 PWM 输出")
print("    DIR+ -> +5V, DIR- -> K1 GPIO70")
print("  限位输入:")
print("    X轴限位 OUT -> K1 GPIO71")
print("    Y轴限位 OUT -> K1 GPIO73")
print("    限位GPIO为输入模式：高电平=未触发，低电平=触发并停止 PWM")
print("  start     启动电机")
print("  x start   启动X轴电机")
print("  y start   启动Y轴电机")
print("  stop      停止电机")
print("  dir 0     设置方向 0")
print("  dir 1     设置方向 1")
print("  y dir 0   设置Y轴方向 0；run/move/goto 也支持前缀 x/y")
print("  run1s     运行 1 秒，或触发限位后停止")
print("  run 500   运行指定毫秒数，例如 500 ms")
print("  move 10   按距离运动：软件坐标正方向 +10 cm")
print("  move -5   按距离运动：软件坐标负方向 -5 cm")
print("  move 0 10 兼容旧格式：逻辑方向 0，距离 10 cm")
print("  goto 9    移动到指定X位置，只允许 0/9/33 cm")
print("  goto 33 54 同步移动到二维位置 x=33, y=54")
print("  home      回到初始位置 x=0, y=0")
print("  store S01 按柜号执行入柜：goto坐标 + 推包 + 可选回原点")
print("  push      单独执行推杆推出/回收")
print("  unlock S01 单独执行解锁/开门高电平短脉冲")
print("  resetpos  将当前位置记录清零，不驱动电机")
print("  history   查看最近运动记录")
print("  locks     查看GPIO占用和解锁脉冲配置")
print("  status    读取限位和电机状态")
print("  q         退出")

while True:
    s = input("> ").strip()
    if s == "q":
        break

    try:
        if s == "start":
            resp = send(sock, reader, {"enable": 1})
        elif s == "stop":
            resp = send(sock, reader, {"stop_all": True})
        elif s == "run1s" or s.endswith(" run1s"):
            parts = s.split()
            payload = {"run1s": True}
            if len(parts) == 2:
                payload["axis"] = parts[0]
            resp = send(sock, reader, payload)
        else:
            parts = s.split()
            axis = None
            if parts and parts[0] in ("x", "y"):
                axis = parts.pop(0)
            cmd = parts[0] if parts else ""
            payload_axis = {"axis": axis} if axis else {}

            if cmd == "dir" and len(parts) == 2:
                resp = send(sock, reader, {**payload_axis, "dir": int(parts[1])})
            elif cmd == "start" and len(parts) == 1:
                resp = send(sock, reader, {**payload_axis, "enable": 1})
            elif cmd == "stop" and len(parts) == 1:
                resp = send(sock, reader, {"stop_all": True})
            elif cmd == "run" and len(parts) == 2:
                resp = send(sock, reader, {**payload_axis, "run_ms": int(parts[1])})
            elif cmd == "move":
                if len(parts) == 2:
                    resp = send(sock, reader, {**payload_axis, "signed_move": float(parts[1])})
                elif len(parts) == 3:
                    resp = send(sock, reader, {**payload_axis, "dir": int(parts[1]), "move": float(parts[2])})
                else:
                    print("move 命令格式错误：move 10 或 move 0 10")
                    continue
            elif cmd == "goto" and len(parts) == 2:
                resp = send(sock, reader, {**payload_axis, "goto": float(parts[1])})
            elif cmd == "goto" and len(parts) == 3 and not axis:
                resp = send(sock, reader, {"goto_xy": {"x": float(parts[1]), "y": float(parts[2])}})
            elif cmd == "home":
                resp = send(sock, reader, {"goto_xy": {"x": 0, "y": 0}})
            elif cmd == "store" and len(parts) == 2:
                resp = send(sock, reader, {"store_to_locker": parts[1].upper()})
            elif cmd == "push" and len(parts) == 1:
                resp = send(sock, reader, {"push_parcel": True})
            elif cmd == "unlock" and len(parts) == 2:
                resp = send(sock, reader, {"unlock_demo_door": True, "locker_id": parts[1].upper()})
            elif cmd == "resetpos":
                resp = send(sock, reader, {"reset_position": True})
            elif cmd == "history":
                resp = send(sock, reader, {"history": True})
            elif cmd in ("status", "locks"):
                resp = send(sock, reader, {})
            else:
                print("未知命令")
                continue

        print_response(resp)
    except Exception as exc:
        print("命令执行错误:", exc)

reader.close()
sock.close()
