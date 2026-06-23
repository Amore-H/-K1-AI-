# K1 智能快递柜工程介绍

最后更新：2026-06-18。当前状态：主线业务正在收敛到 Web/API/UI；硬件动作由 root daemon 执行；大屏控制台用于开发调试，7 寸 kiosk 用于最终触控；今天新增/确认了 OCR 存件、人脸取件、固定演示用户、固定手机号决定包裹大小、演示状态重置、S02 绑定 GPIO50 解锁等规则。

本文档用于快速了解当前工程结构、运行方式、关键参数、硬件 GPIO、柜体坐标、业务数据文件和测试命令。后续如果修改坐标、GPIO、API、启动方式或业务主线，请同步更新本文档、`AGENTS.md` 和 `测试.md`。

## 1. 项目目标

本工程是基于 SpacemiT / 进迭时空 K1 RISC-V 开发板、BianbuOS 的智能快递柜演示系统。

当前目标是完成一条本地闭环业务：

```text
面单/OCR/手动录入 -> 创建包裹 -> 按手机号确定大小 -> 分配柜格 -> 龙门架移动到柜格坐标 -> 推包装入 -> 用户取件 -> 开门/解锁 -> 更新状态
```

当前工程同时保留两类界面：

- 大屏开发控制台：用于 1920x1080 外接显示器调试业务、状态、OCR、人脸、硬件联动和电机逻辑。
- 7 寸触控 kiosk：用于最终 800x480 单点触控屏，无鼠标、无键盘、无系统输入法依赖。

## 2. 当前最重要的业务规则

今天的代码已经不是“前端任意选大小再分配柜格”的逻辑了。当前 `/api/store` 会按手机号查固定大小表，前端传来的 `size` 只作为 UI 辅助，不是可信来源。

### 2.1 固定演示用户

| 手机号 | 姓名 | 包裹大小 | 人脸 ID |
| --- | --- | --- | --- |
| `13682479740` | 张宇星 | 大件 `large` | `zyx`, `张宇星` |
| `18965432107` | 黄桂 | 大件 `large` | `hg`, `黄桂` |
| `18623456789` | 周子浩 | 小件 `small` | `zzh`, `周子浩` |
| `13128726665` | 全泽 | 小件 `small` | `qz`, `quanze`, `全泽` |

未知手机号调用 `/api/store` 会报错：手机号不在固定大小表中。

### 2.2 当前柜格分配池

`config.py -> STORE_LOCKER_POOLS`：

```text
large  -> S01, S02
medium -> M01, M02, L01
small  -> M01, M02, L01
```

这是一条演示规则。它优先服务当前实体柜和演示流程，不完全等同于柜格名字里的 S/M/L 字面含义。

### 2.3 快递单号重复策略

`K1_PACKAGE_DEMO_ALLOW_DUPLICATE_TRACKING` 默认是 `1`。演示模式下，如果重复使用同一个快递单号，系统会自动追加后缀，例如 `SF1234567890-2`。如果后续设置为 `0`，未完成包裹的重复单号会被拒绝。

## 3. 推荐运行方式

正式业务主线推荐运行两个核心进程。

### 3.1 启动硬件 daemon

硬件 daemon 必须用 root/sudo 运行，因为它负责 GPIO/PWM/舵机/门锁。

```bash
cd /Users/huanggui/Desktop/K1_Disk/deliver/k1_smart
sudo python3 daemon/pwm_server.py
```

在 K1 板子上的路径可能不同，请进入实际项目目录后运行。

硬件 daemon 负责：

- X/Y 轴 PWM 输出。
- X/Y 轴方向 GPIO。
- 限位 GPIO 状态读取。
- 推包舵机 GPIO。
- 柜门解锁/开门 GPIO 短脉冲输出。
- `store_to_locker` 这种柜号级硬件动作。

### 3.2 启动 Web/API 服务

Web/API 服务用普通桌面用户运行，不要 sudo。

```bash
python3 ui/server.py --host 0.0.0.0 --port 8000
```

浏览器打开：

```text
大屏开发控制台：http://127.0.0.1:8000/
7寸 kiosk：http://127.0.0.1:8000/kiosk
```

### 3.3 调试硬件 daemon

硬件调试推荐用：

```bash
python3 tools/hardware_client.py
```

常用命令：

```text
status          查看状态
locks           查看 GPIO 占用和冲突
resetpos        软件坐标清零，不运动
goto 9 21       移动到目标坐标 x=9,y=21
home            回 x=0,y=0
store S01       执行 S01 入柜动作：goto + 等待停止 + 推包 + 默认回原点
push            单独执行推杆推出/回收
unlock S02      当前 GPIO50 真实解锁脉冲测试
```

`store S01`、`push`、`unlock S02` 会触发真实硬件，测试前确认机械区域安全。

`store S01` 的硬件顺序必须是：

```text
龙门架 goto 柜格坐标 -> 等待 X/Y 轴运动结束 -> 推包舵机动作 -> 默认回原点
```

推包舵机不能和 X/Y 轴运动同时执行。

## 4. 进程与模块职责

### 4.1 `daemon/pwm_server.py`

root 运行的硬件 daemon。虽然文件名仍叫 `pwm_server.py`，但现在已经是统一硬件服务。

职责：

- 控制步进电机 PWM。
- 控制方向 GPIO。
- 维护软件坐标 `position_xy`。
- 执行 `move`、`goto`、`goto_xy`、`home`。
- 执行 `store_to_locker(locker_id)`。
- 控制推包舵机。
- 控制解锁/开门高电平短脉冲。
- 初始化已配置 unlock GPIO 为低电平空闲态。
- 通过 Unix socket `/run/pwm_control_uds.sock` 接收客户端命令。

### 4.2 `ui/server.py`

普通用户运行的 Web/API 服务。

职责：

- 提供静态页面 `/` 和 `/kiosk`。
- 提供业务 API。
- 读写本地业务 JSON 数据库。
- 调用摄像头 OCR 和人脸识别流程。
- 需要真实硬件动作时，通过 `LockerController -> MotorController -> daemon` 调用硬件 daemon。

### 4.3 `main.py`

当前是开发测试集合体，不建议作为最终主程序。

主要用于：

- OCR/OpenCV 单项测试。
- 人脸识别单项测试。
- 手动设置龙门架原点。
- 手动移动龙门架。
- 查看业务状态。
- 测试推杆。

长期方向：逐渐把主业务收敛到 Web/API/UI，`main.py` 保留为开发调试入口。

### 4.4 `core/`

`core/` 是业务和硬件客户端模块，不需要单独运行。

重要文件：

- `core/business_state.py`：业务状态机、本地 JSON 数据读写、柜格分配、包裹状态流转。
- `core/locker_controller.py`：柜号级硬件门面，校验柜号后调用硬件 daemon。
- `core/motor_client.py`：Unix socket 客户端。
- `core/ocr_processor.py`：异步 OCR 处理。
- `core/face_processor.py`：异步人脸识别处理。
- `core/camera.py`：摄像头打开、重连、候选设备扫描。
- `core/package_detector.py`：包裹视觉检测，当前会裁剪 ROI 并过滤白色面单标签。
- `core/gpio_actuators.py`：底层 GPIO/舵机函数，现在主要由硬件 daemon 调用。

## 5. 业务数据文件

业务数据库文件：

```text
data/smart_locker_state.json
```

配置来源：

```python
STATE_DB_PATH = os.path.join(ROOT_DIR, "data", "smart_locker_state.json")
```

主要内容：

- `users`：用户、手机号、人脸 `face_id`。
- `lockers`：柜格状态、占用状态、关联包裹。
- `parcels`：包裹信息、快递单号、收件人、手机号、柜号、状态。
- `events`：业务事件流水。

不要随意删除或覆盖该文件，除非明确是在重置演示数据。`/api/reset-state` 会清空包裹、事件和柜格占用，但保留用户。

## 6. 柜体布局与坐标

当前柜体是横向 2 列、纵向 3 行，其中 `(1,3)` 暂无柜格。

坐标单位是厘米，表示龙门架软件坐标目标点，不是脉冲数。

| 柜格 | grid | x | y | size | unlock_gpio |
| --- | --- | ---: | ---: | --- | --- |
| `S01` | `(1,1)` | 9 | 21 | small | 空，当前模拟开门 |
| `S02` | `(1,2)` | 9 | 54 | small | `50` |
| `M01` | `(2,1)` | 33 | 8 | medium | 空，当前模拟开门 |
| `M02` | `(2,2)` | 33 | 34 | medium | 空，当前模拟开门 |
| `L01` | `(2,3)` | 33 | 54 | large | 空，当前模拟开门 |

配置位置：

```text
config.py -> LOCKER_HARDWARE_MAP
```

允许坐标默认值：

```text
K1_X_ALLOWED_POSITIONS_CM=0,9,33
K1_Y_ALLOWED_POSITIONS_CM=0,8,21,34,54
```

`move` 和 `goto` 区别：

```text
move x 1      相对移动，当前位置 x += 1
goto x 9      绝对目标，移动到 x=9
goto 33 54    绝对目标，移动到 x=33,y=54
```

使用 `goto` 前必须先确认机械原点和软件原点一致。可用 `resetpos` 将当前位置记录为 `x=0,y=0`，但它不会驱动电机。

`GANTRY_RETURN_HOME` 当前默认开启：

```python
GANTRY_RETURN_HOME = os.environ.get("K1_GANTRY_RETURN_HOME", "1") == "1"
```

所以 `store_to_locker` 完成推包后默认回到 `x=0,y=0`。如需临时关闭，可在启动前设置：

```bash
export K1_GANTRY_RETURN_HOME=0
```

## 7. GPIO 与硬件引脚

当前默认 GPIO 占用：

| GPIO | 作用 | 备注 |
| ---: | --- | --- |
| `GPIO37` / PWM7 | X 轴脉冲 PWM | `/sys/class/pwm/pwmchip1/pwm0` |
| PWM4 | Y 轴脉冲 PWM | `/sys/class/pwm/pwmchip0/pwm0` |
| `GPIO70` | X 轴方向输出 | `K1_X_DIR_GPIO` / `K1_DIR_GPIO` |
| `GPIO72` | Y 轴方向输出 | `K1_Y_DIR_GPIO` |
| `GPIO71` | X 轴限位输入 | 默认安全/负限位 |
| `GPIO73` | Y 轴限位输入 | 默认安全/负限位 |
| `GPIO74` | Y 轴正限位预留 | 后续启用正限位时使用 |
| `GPIO49` | 推包舵机输出 | `K1_SERVO_GPIO` |
| `GPIO50` | S02 电子门锁解锁输出 | 默认低电平，开锁时高电平短脉冲，来自 `S02.unlock_gpio` |
| 空 | 兜底解锁 GPIO | `K1_DEMO_LOCK_GPIO` 当前默认空字符串 |

注意：当前代码历史配置里 `GPIO72` 也可能作为 X 轴正限位默认值出现，但现在 `GPIO72` 实际用于 Y 轴方向输出。不要同时把 `GPIO72` 接成限位输入。

查看当前程序认为的 GPIO 占用：

```bash
python3 tools/hardware_client.py
```

输入：

```text
locks
```

如果某个 GPIO 被多个角色使用，会显示 `[冲突]`。

## 8. 解锁/开门控制安全规则

当前电子门锁只负责自动解锁/开门，不负责自动上锁或关门；关门由人工手动完成。GPIO 输出默认必须保持低电平，解锁时输出高电平短脉冲，不能长时间保持高电平。超过 2 秒可能损坏线圈或驱动。

当前真实 GPIO50 绑定在 `S02`：

```python
"S02": {"unlock_gpio": "50", ...}
```

当前兜底 GPIO 默认没有启用：

```python
DEMO_LOCK_GPIO = os.environ.get("K1_DEMO_LOCK_GPIO", "").strip()
```

因此：

```text
unlock S02 -> 真实 GPIO50 短脉冲
unlock S01/M01/M02/L01 -> 当前模拟开门，不真实拉 GPIO
```

安全限制：

```python
MAX_LOCK_PULSE_S = 2.0
DEMO_LOCK_PULSE_S = min(_env_float("K1_DEMO_LOCK_PULSE_S", 0.5), MAX_LOCK_PULSE_S)
```

硬件 daemon 开锁时会再次用 `min(..., MAX_LOCK_PULSE_S)` 限制脉冲时间。

### 8.1 给单个柜格配置解锁 GPIO

例如 `S01` 使用 `GPIO76`：

```python
"S01": {
    "door_id": 1,
    "size": "small",
    "x": 9,
    "y": 21,
    "action": "gantry_xy",
    "grid": [1, 1],
    "unlock_gpio": "76",
},
```

然后重启硬件 daemon：

```bash
sudo python3 daemon/pwm_server.py
```

测试：

```bash
python3 tools/hardware_client.py
```

输入：

```text
unlock S01
```

优先级：

```text
单柜 unlock_gpio > 无单柜 GPIO 时模拟开门
无 locker_id 的兜底开锁命令才会使用 K1_DEMO_LOCK_GPIO
```

## 9. 关键配置参数

### 9.1 摄像头

```python
CAMERA_ID = 22
CAMERA_SOURCE = K1_OCR_CAMERA_SOURCE or CAMERA_ID
FACE_CAMERA_ID = 20
FACE_CAMERA_SOURCE = K1_FACE_CAMERA_SOURCE or FACE_CAMERA_ID
CAMERA_CANDIDATES = "20,21,22"
```

### 9.2 PWM / 电机

电机相关配置主要在 `daemon/pwm_server.py` 中读取环境变量。

常用默认：

```text
K1_DM542_COMMON_ANODE=1
K1_INVERT_DIR=1
K1_X_DIR_GPIO=70
K1_Y_DIR_GPIO=72
K1_X_ALLOWED_POSITIONS_CM=0,9,33
K1_Y_ALLOWED_POSITIONS_CM=0,8,21,34,54
K1_PWM_PERIOD_NS=625000
K1_MAX_RUN_MS=120000
K1_LIMITS_ENABLED=0
```

当前方向语义：

```text
move x 1  软件坐标 x += 1
move y 1  软件坐标 y += 1
K1_INVERT_DIR=1 只翻转 DIR GPIO 输出，不改变软件坐标累计
```

### 9.3 推包舵机

```python
SERVO_GPIO = "49"
SERVO_CENTER_US = 1215
SERVO_DELTA_US = 500
SERVO_PUSH_OUT_S = 5.8
SERVO_PULL_BACK_S = 5.58
SERVO_PERIOD_S = 0.02
```

### 9.4 包裹视觉检测

`core/package_detector.py` 当前会裁剪 ROI，并尽量过滤白色面单标签，避免把面单误认为包裹本体。

相关参数：

```python
PACKAGE_LABEL_WHITE_MIN = 200
PACKAGE_LABEL_WHITE_RATIO_MAX = 0.55
PACKAGE_ROI_LEFT_RATIO = 0.08
PACKAGE_ROI_RIGHT_RATIO = 0.92
PACKAGE_ROI_TOP_RATIO = 0.12
PACKAGE_ROI_BOTTOM_RATIO = 0.95
PACKAGE_MAX_AREA_RATIO = 0.45
PACKAGE_BORDER_MARGIN_PX = 8
```

当前 Web/API 主线按手机号固定大小，不直接信任视觉检测出来的大小。

## 10. API 端点

API 服务由 `ui/server.py` 提供。

| 方法 | 路径 | 作用 | 硬件风险 |
| --- | --- | --- | --- |
| GET | `/api/state` | 查看用户、柜格、包裹、事件、容量统计、固定大小表 | 无 |
| POST | `/api/store` | 创建包裹、按手机号固定大小、分配柜格，可选真实入柜 | `open_locker=true` 会动硬件 |
| POST | `/api/ocr-store` | 摄像头 OCR 识别面单并创建包裹，可选真实入柜 | 会用摄像头，`open_locker=true` 会动硬件 |
| POST | `/api/pickup` | 按手机号或包裹 ID 取件，可选开锁 | `open_locker=true` 会开柜动作 |
| POST | `/api/face-pickup` | 摄像头识别人脸，映射手机号后取件 | 会用摄像头，`open_locker=true` 会开柜动作 |
| POST | `/api/open` | 手动发送指定柜格开门动作 | 会触发真实或模拟开门 |
| POST | `/api/users` | 登记用户、手机号、face_id | 写数据，无硬件 |
| POST | `/api/parse-waybill` | 解析 OCR/面单文本，匹配固定手机号和大小 | 无 |
| POST | `/api/reset-state` | 清空包裹、事件、柜格占用，保留用户 | 写数据，无硬件 |

### 10.1 安全测试 store

不触发硬件，但会写入业务数据：

```bash
curl -fsS -X POST http://127.0.0.1:8000/api/store \
  -H 'Content-Type: application/json' \
  --data '{"receiver_name":"黄桂","receiver_phone":"18965432107","tracking_no":"SF1234567890","open_locker":false}'
```

触发真实入柜：

```bash
curl -fsS -X POST http://127.0.0.1:8000/api/store \
  -H 'Content-Type: application/json' \
  --data '{"receiver_name":"黄桂","receiver_phone":"18965432107","tracking_no":"SF1234567891","open_locker":true}'
```

`open_locker=true` 会执行：

```text
create parcel -> allocate locker -> daemon store_to_locker -> goto coordinate -> wait axes done -> push parcel -> default return home
```

### 10.2 面单解析测试

```bash
curl -fsS -X POST http://127.0.0.1:8000/api/parse-waybill \
  -H 'Content-Type: application/json' \
  --data '{"text":"取件人姓名：黄桂 电话：18965432107 快递单号：SF1234567890"}'
```

### 10.3 OCR 存件测试

先不触发硬件：

```bash
curl -fsS -X POST http://127.0.0.1:8000/api/ocr-store \
  -H 'Content-Type: application/json' \
  --data '{"open_locker":false,"timeout_s":8}'
```

这会调用摄像头和 OCR，需要面单在画面中，且面单中最好包含四个固定手机号之一。

### 10.4 人脸取件测试

先不触发硬件：

```bash
curl -fsS -X POST http://127.0.0.1:8000/api/face-pickup \
  -H 'Content-Type: application/json' \
  --data '{"open_locker":false,"timeout_s":8}'
```

这会调用人脸摄像头和 `faces/` 里的人脸库。识别到的 `face_id` 必须能映射到固定手机号。

### 10.5 重置演示状态

会清空包裹、事件、柜格占用，但保留用户：

```bash
curl -fsS -X POST http://127.0.0.1:8000/api/reset-state \
  -H 'Content-Type: application/json' \
  --data '{"source":"manual_test"}'
```

不要在需要保留演示包裹时调用。

## 11. UI 入口

### 11.1 大屏开发控制台

```text
http://127.0.0.1:8000/
```

用途：

- 大屏调试。
- 查看业务状态。
- 手动录入存件。
- 粘贴 OCR 文本并自动解析。
- 调用摄像头 OCR 存件。
- 调用人脸取件。
- 登记用户。
- 通过“真实开柜动作”开关避免反复触发硬件。

### 11.2 7 寸 kiosk

```text
http://127.0.0.1:8000/kiosk
```

设计原则：

- 800x480。
- 单点触控。
- 不依赖鼠标、键盘、系统输入法。
- 使用页面内数字键盘和快递单号输入组件。

当前 kiosk 功能：

- OCR 识别存件，默认 `open_locker:true`。
- 刷脸取件，默认 `open_locker:true`。
- 手机号取件，默认 `open_locker:true`。
- 手动存件，默认 `open_locker:true`。
- 柜格状态查看与测试开柜。
- 清空演示状态，调用 `/api/reset-state`。

重复测试前建议优先用大屏关闭“真实开柜动作”，或用 API 传 `open_locker:false`。

## 12. OCR 与人脸

模型路径：

```python
OCR_DET = models/ppocr3_det_fixed.onnx
OCR_REC = models/ppocr_rec_fixed.onnx
OCR_DICT = models/rec_word_dict.txt
FACE_DET_MODEL = models/yolov5n-face_320_cut.q.onnx
FACE_REC_MODEL = models/arcface_mobilefacenet_cut.q.onnx
FACES_DIR = faces
```

OpenCV 窗口模式注意：

```text
main.py 不要 sudo 运行，否则 root 可能没有 X11/Qt 显示权限。
硬件 GPIO 已经下沉到 daemon，所以 main.py 不需要 sudo。
```

Web/API 的 `/api/ocr-store` 和 `/api/face-pickup` 没有弹出 OpenCV 窗口，但仍需要摄像头、模型和运行环境正常。

## 13. 常见问题

### 13.1 为什么 main.py 不用 sudo？

因为 GPIO/PWM/舵机/门锁动作都在 `daemon/pwm_server.py` 中执行。`main.py` 只作为普通客户端调用 daemon。这样可以避免 OCR/OpenCV 窗口因为 root 没有 X11 权限而失败。

### 13.2 为什么硬件 daemon 仍叫 pwm_server.py？

历史原因。它最早只负责 PWM 电机，后来逐步收敛成统一硬件 daemon。后续可以考虑重命名为 `hardware_daemon.py`，但当前为避免路径和脚本断裂，暂不改名。

### 13.3 如何新增一个柜门解锁 GPIO？

1. 先运行 `tools/hardware_client.py` 输入 `locks`，确认新 GPIO 没有冲突。
2. 在 `config.py` 的 `LOCKER_HARDWARE_MAP` 中给目标柜格填写 `unlock_gpio`。
3. 重启 `sudo python3 daemon/pwm_server.py`。
4. 使用 `unlock Sxx` 小心测试。

### 13.4 为什么 `unlock S01` 没拉 GPIO50？

因为当前 GPIO50 配在 `S02.unlock_gpio`，不是全局默认 fallback。`K1_DEMO_LOCK_GPIO` 当前默认空。要测 GPIO50，请用：

```text
unlock S02
```

### 13.5 API store 为什么 13900001111 报错？

因为当前 `/api/store` 只接受固定演示手机号。请使用 `13682479740`、`18965432107`、`18623456789`、`13128726665` 之一。

### 13.6 如何避免误触发硬件？

- API 测试使用 `open_locker:false`。
- 大屏页面关闭“真实开柜动作”。
- 不要随便调用 `store S01`、`push`、`unlock S02`。
- 调试前确认机械区域无人手、无线缆干涉、解锁线圈不会长时间通电。
