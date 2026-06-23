# main.py
import os

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

import re
import time
import config

# 统一导入封装好的三个黑盒模块
from core.business_state import (
    SmartLockerStore,
    extract_parcel_fields,
    normalize_phone,
    normalize_size,
    normalize_tracking_no,
)
from core.locker_controller import LockerController
from core.motor_client import MotorController


def _load_cv2():
    try:
        import cv2
        return cv2
    except ModuleNotFoundError as exc:
        raise RuntimeError("当前 Python 环境缺少 cv2，请安装 opencv-python 或使用带 OpenCV 的环境") from exc


def _gui_preflight(mode_name):
    if not os.environ.get("DISPLAY"):
        print(f"[{mode_name}][错误] 当前终端没有 DISPLAY，OpenCV 窗口无法显示。")
        print("[提示] 请在开发板图形桌面里的终端运行 main.py，或先配置好 X11/显示环境。")
        return False

    if os.geteuid() == 0 and os.environ.get("SUDO_USER") and os.environ.get("K1_ALLOW_ROOT_GUI") != "1":
        print(f"[{mode_name}][错误] 检测到你正在通过 sudo/root 运行 main.py。")
        print("[原因] OpenCV 的 Qt/xcb 窗口通常没有当前桌面用户的 X11 授权，会报 could not connect to display。")
        print("[建议] 只用 sudo 启动 daemon/pwm_server.py，然后用普通用户运行 python3 main.py。")
        print("[覆盖] 如果你已经手动配置了 root 的 X11 授权，可设置 K1_ALLOW_ROOT_GUI=1 后再运行。")
        return False

    return True


def create_store():
    return SmartLockerStore()


def _short_text(text, max_len=48):
    text = (text or "").replace("\n", " ").strip()
    return text if len(text) <= max_len else text[:max_len] + "..."


def _size_label(size):
    return {"small": "小", "medium": "中", "large": "大"}.get(size, size or "未知")


def _fixed_size_from_phone(receiver_phone, raw_text=""):
    phone_map = getattr(config, "PACKAGE_SIZE_BY_PHONE", {})
    normalized_phone = normalize_phone(receiver_phone)
    if normalized_phone in phone_map:
        return normalized_phone, phone_map[normalized_phone]

    digits_text = re.sub(r"\D", "", raw_text or "")
    for phone, size in phone_map.items():
        if phone in digits_text:
            return phone, size

    return normalized_phone, None


def _prompt_missing_field(fields, key, prompt):
    if fields.get(key):
        return fields[key]
    return input(prompt).strip()


def _print_waybill_fields(fields):
    print(">>> [面单解析]")
    print(f"    取件人姓名: {fields.get('receiver_name') or '未识别'}")
    print(f"    地址: {fields.get('receiver_address') or '未识别'}")
    print(f"    电话: {fields.get('receiver_phone') or '未识别'}")
    print(f"    快递单号: {fields.get('tracking_no') or '未识别'}")
    if fields.get("missing_fields"):
        print(f"    缺失字段: {', '.join(fields['missing_fields'])}")


def _handle_camera_read_failure(cap, camera_id, failed_reads, last_log_time, window_name, last_frame):
    cv2 = _load_cv2()
    failed_reads += 1
    now = time.time()

    if failed_reads >= config.CAMERA_REOPEN_FAILURES and now - last_log_time >= config.CAMERA_LOST_LOG_INTERVAL:
        print(f"[Camera] 摄像头 {camera_id} 连续读帧失败。按 'r' 重开摄像头，按 'q' 退出当前模式。")
        last_log_time = now

    if last_frame is not None:
        display = last_frame.copy()
        cv2.putText(
            display,
            "Camera lost - press r to reopen, q to quit",
            (10, 120),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 0, 255),
            2,
        )
        cv2.imshow(window_name, display)

    key = cv2.waitKey(30) & 0xFF
    if key == ord('r'):
        print(f"[Camera] 手动重开摄像头 {camera_id} ...")
        cap.release()
        try:
            new_cap, new_camera_id = reopen_camera(camera_id, config.CAMERA_REOPEN_DELAY)
            return new_cap, new_camera_id, 0, now, "continue"
        except Exception as exc:
            print(f"[Camera][ERROR] 重开失败: {exc}")
            return cap, camera_id, 0, now, "continue"
    if key == ord('q'):
        return cap, camera_id, failed_reads, last_log_time, "quit"

    return cap, camera_id, failed_reads, last_log_time, "continue"


def register_user_menu():
    store = create_store()
    print("\n>>> 登记人脸用户")
    print("提示：face_id 需要和 faces 目录里的 .npy 文件名一致，例如 zyx.npy 对应 zyx。")
    face_id = input("face_id: ").strip()
    name = input("姓名: ").strip() or face_id
    phone = input("手机号(可空): ").strip()

    try:
        user = store.register_user(name=name, face_id=face_id, phone=phone)
        print(f"[成功] 已登记用户: {user['name']} / face_id={user['face_id']}")
    except Exception as exc:
        print(f"[错误] 登记失败: {exc}")


def show_state_menu():
    store = create_store()
    print("\n>>> 快递柜本地状态")
    for line in store.summary_lines():
        print(line)


def test_servo_push_menu():
    locker = LockerController()
    try:
        locker.push_parcel()
        print("[测试] 已执行舵机推包动作。")
    except Exception as exc:
        print(f"[测试][错误] 舵机推包失败: {exc}")
    finally:
        locker.close()


def set_origin_menu():
    motor = MotorController()
    if not motor.connected:
        return

    try:
        x_text = input("当前X位置cm，回车默认为0: ").strip()
        y_text = input("当前Y位置cm，回车默认为0: ").strip()
        x = float(x_text or 0)
        y = float(y_text or 0)
        resp = motor.send_command({"reset_position": {"x": x, "y": y}})
        if resp and resp.get("ok"):
            print(f"[起点] 已设置当前软件坐标为 x={x}, y={y}")
        else:
            print(f"[起点][错误] {resp}")
    finally:
        motor.close()


def _print_motor_response(resp):
    if resp is None:
        print("[电机][错误] PWM 服务未连接，请先启动 daemon/pwm_server.py。")
        return

    print(f"[电机] 是否成功: {'是' if resp.get('ok') else '否'}")
    if resp.get("error"):
        print(f"[电机] 错误: {resp['error']}")
    if "motor_enabled" in resp:
        print(f"[电机] 是否运行: {'是' if resp['motor_enabled'] else '否'}")
    if "position_xy" in resp:
        pos = resp["position_xy"]
        print(f"[电机] 当前位置: x={pos.get('x')} cm, y={pos.get('y')} cm")
    if "limit_inputs" in resp:
        print(f"[电机] 限位输入: {resp['limit_inputs']}")
    elif "limits" in resp:
        print(f"[电机] 限位状态: {resp['limits']}")
    if "limit_raw_values" in resp:
        print(f"[电机] 限位GPIO原始电平: {resp['limit_raw_values']}")
    if "limit_gpio_by_axis" in resp:
        print(f"[电机] 轴限位GPIO映射: {resp['limit_gpio_by_axis']}")
    if "limit_active_value" in resp:
        print(f"[电机] 限位触发电平: {resp['limit_active_value']}")
    if "limit_active_threshold" in resp:
        print(f"[电机] 限位触发采样阈值: {resp['limit_active_threshold']}")


def manual_gantry_menu():
    motor = MotorController()
    if not motor.connected:
        return

    def wait_until_stopped():
        deadline = time.time() + config.GANTRY_MOVE_TIMEOUT_S
        while time.time() < deadline:
            status = motor.status()
            if not status or not status.get("motor_enabled"):
                return status
            time.sleep(0.1)
        raise TimeoutError("等待龙门架运动结束超时")

    print("\n>>> 龙门架手动移动")
    print("提示：距离单位为 cm；move 是相对运动距离，goto 是目标软件坐标。")
    print("命令:")
    print("  move x 20       X轴软件坐标 +20cm")
    print("  move x -20      X轴软件坐标 -20cm")
    print("  move y 20       Y轴软件坐标 +20cm")
    print("  move y -20      Y轴软件坐标 -20cm")
    print("  goto x 9        移动到X轴目标坐标 9cm")
    print("  goto y 21       移动到Y轴目标坐标 21cm")
    print("  goto 33 54      同步移动到目标坐标 x=33,y=54")
    print("  home            回到初始设置点 x=0,y=0")
    print("  resetpos        将当前位置记录为 x=0,y=0，不驱动电机")
    print("  status          查看累计位置")
    print("  stop            停止所有电机")
    print("  q               返回主菜单")

    try:
        while True:
            command = input("gantry> ").strip().lower()
            if command in ("q", "quit", "exit"):
                break
            if not command:
                continue

            parts = command.split()
            try:
                if command == "status":
                    resp = motor.status()
                elif command == "stop":
                    resp = motor.stop()
                elif command == "home":
                    resp = motor.home()
                    _print_motor_response(resp)
                    resp = wait_until_stopped()
                elif command == "resetpos":
                    resp = motor.send_command({"reset_position": True})
                elif len(parts) == 3 and parts[0] == "move" and parts[1] in ("x", "y"):
                    distance = float(parts[2])
                    resp = motor.send_command({"axis": parts[1], "signed_move": distance})
                    _print_motor_response(resp)
                    resp = wait_until_stopped()
                elif len(parts) == 3 and parts[0] == "goto" and parts[1] in ("x", "y"):
                    target = float(parts[2])
                    resp = motor.send_command({"axis": parts[1], "goto": target})
                    _print_motor_response(resp)
                    resp = wait_until_stopped()
                elif len(parts) == 3 and parts[0] == "goto":
                    x = float(parts[1])
                    y = float(parts[2])
                    resp = motor.send_command({"goto_xy": {"x": x, "y": y}})
                    _print_motor_response(resp)
                    resp = wait_until_stopped()
                else:
                    print("[龙门架] 未知命令，请按上面的格式输入。")
                    continue

                _print_motor_response(resp)
            except ValueError as exc:
                print(f"[电机] 参数格式错误: {exc}")
            except Exception as exc:
                print(f"[电机][错误] 命令执行失败: {exc}")
    finally:
        motor.close()


def run_face_mode():
    """分支模式 1：独立运行的人脸识别"""
    print("\n[提示] 正在初始化人脸识别模块，请稍候...")
    if not _gui_preflight("Face"):
        return
    cv2 = _load_cv2()
    from core.camera import open_camera, reopen_camera
    from core.face_processor import AsyncFaceTracker
    
    try:
        print(f"[Camera] 人脸识别请求摄像头: {config.FACE_CAMERA_SOURCE}")
        cap, camera_id = open_camera(config.FACE_CAMERA_SOURCE, scan=False)
    except Exception as exc:
        print(f"[错误] 无法打开摄像头: {exc}")
        return

    # 摄像头可用后再加载模型和电机，避免硬件失败时后台线程空转。
    store = create_store()
    locker = LockerController()
    face_proc = AsyncFaceTracker(config.FACE_DET_MODEL, config.FACE_REC_MODEL, config.FACES_DIR)

    print("\n>>> 人脸识别模式已启动！")
    print(">>> 提示：激活弹出窗口后，按 'q' 键退出本模式返回主菜单。")
    
    last_pickup_time = 0
    failed_reads = 0
    last_log_time = 0
    last_frame = None
    exit_after_pickup = False

    while True:
        ret, frame = cap.read()
        if not ret:
            if config.CAMERA_AUTO_REOPEN and failed_reads >= config.CAMERA_REOPEN_FAILURES:
                cap.release()
                try:
                    cap, camera_id = reopen_camera(camera_id, config.CAMERA_REOPEN_DELAY)
                except Exception as exc:
                    print(f"[Camera][ERROR] 自动重连失败: {exc}")
                failed_reads = 0
                continue

            cap, camera_id, failed_reads, last_log_time, action = _handle_camera_read_failure(
                cap, camera_id, failed_reads, last_log_time, "Face Detection Mode", last_frame
            )
            if action == "quit":
                break
            continue
        failed_reads = 0
        last_frame = frame.copy()
            
        # 喂图并异步获取识别状态
        face_proc.update_frame(frame)
        face_dict = face_proc.get_result()
        
        # 业务联动：识别到已登记用户后，查询待取包裹并模拟打开对应柜门。
        current_time = time.time()
        known_faces = [name for name in face_dict if "unknown" not in name]

        if known_faces and (current_time - last_pickup_time > 3.0):
            face_id = known_faces[0]
            user = store.get_user_by_face(face_id)

            if user is None:
                print(f">>> [取件] 识别到 {face_id}，但尚未登记业务用户。请先在主菜单登记。")
            else:
                parcels = store.waiting_parcels_for_user(user)
                if not parcels:
                    print(f">>> [取件] {user['name']} 当前无待取包裹。")
                else:
                    print(f">>> [取件] {user['name']} 有 {len(parcels)} 个待取包裹，准备打开柜门。")
                    for parcel in parcels:
                        print(f"    - 打开 {parcel['locker_id']}，快递单号 {parcel['tracking_no']}")
                        locker.open_locker(parcel["locker_id"])
                        store.mark_picked_up(parcel["parcel_id"])
                        time.sleep(0.2)
                    exit_after_pickup = True

            last_pickup_time = current_time
            if exit_after_pickup:
                break

        # 绘制人脸检测框与标签
        for name, box in face_dict.items():
            color = (0, 255, 0) if "unknown" not in name else (0, 0, 255)
            x1, y1, x2, y2 = map(int, box)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            if "unknown" not in name:
                cv2.putText(frame, name, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
                
        cv2.imshow("Face Detection Mode", frame)
        
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
            
    # 退出当前模式，彻底注销黑盒实例，释放系统内存与摄像头
    face_proc.stop()
    locker.close()
    cap.release()
    cv2.destroyAllWindows()
    print("[提示] 已安全退出人脸识别模式。")

def run_ocr_mode():
    """分支模式 2：独立运行的 OCR 识别"""
    print("\n[提示] 正在初始化 OCR 识别模块，请稍候...")
    if not _gui_preflight("OCR"):
        return
    cv2 = _load_cv2()
    from core.camera import open_camera, reopen_camera
    from core.ocr_processor import AsyncOCR
    
    try:
        print(f"[Camera] OCR 请求摄像头: {config.CAMERA_SOURCE}")
        cap, camera_id = open_camera(config.CAMERA_SOURCE, scan=False)
    except Exception as exc:
        print(f"[错误] 无法打开摄像头: {exc}")
        return

    # 摄像头可用后再加载 OCR 和电机，降低摄像头不稳定时的资源占用。
    store = create_store()
    locker = LockerController()
    ocr_proc = AsyncOCR(config.OCR_DET, config.OCR_REC, config.OCR_DICT)

    print("\n>>> OCR 识别模式已启动！")
    print(">>> 提示：激活弹出窗口后，按 'q' 键退出本模式返回主菜单。")
    
    last_registered_text = ""
    last_package_detection = None
    failed_reads = 0
    last_log_time = 0
    last_frame = None
    exit_after_store = False
    print(">>> 操作：系统按手机号固定匹配大小；按 's' 入柜，按 'q' 退出。")

    while True:
        ret, frame = cap.read()
        if not ret:
            if config.CAMERA_AUTO_REOPEN and failed_reads >= config.CAMERA_REOPEN_FAILURES:
                cap.release()
                try:
                    cap, camera_id = reopen_camera(camera_id, config.CAMERA_REOPEN_DELAY)
                except Exception as exc:
                    print(f"[Camera][ERROR] 自动重连失败: {exc}")
                failed_reads = 0
                continue

            cap, camera_id, failed_reads, last_log_time, action = _handle_camera_read_failure(
                cap, camera_id, failed_reads, last_log_time, "OCR Detection Mode", last_frame
            )
            if action == "quit":
                break
            continue
        failed_reads = 0
        last_frame = frame.copy()
            
        # 喂图并异步获取文本数据
        ocr_proc.update_frame(frame)
        ocr_text = ocr_proc.get_result()
        
        # 实时绘制 OCR 简要文本内容
        cv2.putText(frame, f"OCR Res: {_short_text(ocr_text)}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        cv2.putText(
            frame,
            "Size by phone: 13682479740/18965432107=large, 18623456789/13128726665=small",
            (10, 120),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 255),
            2,
        )
        cv2.imshow("OCR Detection Mode", frame)
        
        key = cv2.waitKey(1) & 0xFF
        if key == ord('s'):
            current_text = ocr_text.strip()
            if not current_text or current_text in ("None", "Scanning...", "Waiting for NPU..."):
                print("[入柜] 当前没有有效 OCR 文本，暂不登记。")
            else:
                print("[入柜] 已冻结当前画面，停止 OCR/摄像头后开始登记和硬件动作。")
                ocr_proc.stop()
                cap.release()
                cv2.destroyWindow("OCR Detection Mode")
                fields = extract_parcel_fields(current_text)
                _print_waybill_fields(fields)
                receiver_name = _prompt_missing_field(fields, "receiver_name", "OCR 未解析到取件人姓名，请输入: ")
                receiver_phone = _prompt_missing_field(fields, "receiver_phone", "OCR 未解析到手机号，请输入11位手机号: ")
                tracking_no = _prompt_missing_field(fields, "tracking_no", "OCR 未解析到快递单号，请输入: ")
                receiver_phone = normalize_phone(receiver_phone)
                tracking_no = normalize_tracking_no(tracking_no)
                matched_phone, phone_size = _fixed_size_from_phone(receiver_phone, current_text)
                if not phone_size:
                    print(f"[包裹识别][错误] 手机号 {receiver_phone or '未识别'} 不在固定大小表中，已取消入柜。")
                    print("[包裹识别] 大件手机号: 13682479740, 18965432107")
                    print("[包裹识别] 小件手机号: 18623456789, 13128726665")
                    exit_after_store = True
                    break

                receiver_phone = matched_phone
                size = phone_size
                if phone_size:
                    print(f"[包裹识别] 手机号 {receiver_phone} 固定匹配大小: {_size_label(size)}")

                try:
                    parcel = store.create_parcel(
                        receiver_name=receiver_name,
                        receiver_phone=receiver_phone,
                        sender_name=fields["sender_name"],
                        tracking_no=tracking_no,
                        size=size,
                        raw_ocr_text=current_text,
                    )
                    print(
                        f">>> [入柜] 已登记包裹 {parcel['parcel_id']}，"
                        f"取件人 {parcel['receiver_name']}，大小 {_size_label(parcel['size'])}，柜格 {parcel['locker_id']}"
                    )
                    locker.store_to_locker(parcel["locker_id"])
                    last_registered_text = current_text
                except Exception as exc:
                    print(f"[入柜][错误] {exc}")
                finally:
                    exit_after_store = True
                    break
        elif key == ord('q'):
            break
            
    # 模式退出，同步释放硬件与后台线程
    if not exit_after_store:
        ocr_proc.stop()
        cap.release()
        cv2.destroyAllWindows()
    locker.close()
    print("[提示] 已安全退出 OCR 识别模式。")

def main():
    """主菜单控制循环"""
    while True:
        print("\n" + "="*30)
        print("    K1 智能快递柜演示")
        print("="*30)
        print("  [1] 设置龙门架当前起点")
        print("  [2] 手动移动龙门架/回起点")
        print("  [3] 存快递：OCR识别并入柜")
        print("  [4] 取快递：人脸识别开柜")
        print("  [5] 查看快递柜状态")
        print("  [6] 测试推杆推出/回收")
        print("  [0] 退出系统")
        print("="*30)
        
        choice = input("请输入选项 (0-6): ").strip()
        
        if choice == '1':
            set_origin_menu()
        elif choice == '2':
            manual_gantry_menu()
        elif choice == '3':
            run_ocr_mode()
        elif choice == '4':
            run_face_mode()
        elif choice == '5':
            show_state_menu()
        elif choice == '6':
            test_servo_push_menu()
        elif choice == '0':
            print("\n感谢使用，系统已安全退出。")
            break
        else:
            print("\n[错误] 输入无效，请输入数字 0 到 6！")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n收到中断，系统已退出。")
