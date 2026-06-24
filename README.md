# K1 Smart Locker

基于 SpacemiT K1 RISC-V 开发板的智能快递柜演示系统。项目把 OCR 面单识别、人脸识别取件、本地快递业务状态、Web 前端和二维龙门架/门锁硬件控制串成一个本地闭环，用于课程设计、硬件演示和业务流程联调。

> 当前重点是业务线和前后端整合：固定演示收件人、OCR 存件、人脸取件、柜格状态显示、7 寸触控 Kiosk，以及通过 root 硬件 daemon 安全控制电机、推杆和门锁。

## 功能概览

- **OCR 存件**：从摄像头或粘贴的面单文本中解析手机号、收件人和快递单号。
- **固定演示用户**：后端根据手机号匹配姓名、包裹大小和人脸 ID，不信任前端随意传入的包裹大小。
- **柜格分配**：按演示规则自动分配空柜格，并维护本地 JSON 状态。
- **硬件入柜**：后端调用 `LockerController.store_to_locker()`，硬件 daemon 执行龙门架 `goto`、等待运动完成、推杆推出/回收、可选回原点。
- **人脸取件**：摄像头识别人脸 ID，映射手机号，查询待取包裹并打开对应柜格。
- **双前端**：
  - 大屏控制台：开发、调试、状态检查、OCR 文本解析、用户登记和安全测试。
  - 7 寸 Kiosk：单触控演示界面，内置数字键盘和一键 OCR/刷脸流程。
- **硬件安全边界**：普通 Web/API 进程不直接操作 GPIO/PWM，真实硬件动作统一交给 root daemon。

## 系统架构

```text
浏览器前端
  ├─ 大屏控制台: ui/static/index.html, app.js, styles.css
  └─ 7寸 Kiosk: ui/static/kiosk.html, kiosk.js, kiosk.css
        │
        ▼
本地 HTTP API: ui/server.py
        │
        ├─ 业务状态: core/business_state.py + data/smart_locker_state.json
        ├─ OCR/人脸: core/ocr_processor.py, core/face_processor.py, base/*
        └─ 硬件封装: core/locker_controller.py, core/motor_client.py
                 │ Unix socket: /run/pwm_control_uds.sock
                 ▼
root 硬件 daemon: daemon/pwm_server.py
        ├─ X/Y 步进电机 PWM + 方向 GPIO
        ├─ 推包舵机 GPIO49
        └─ 门锁脉冲 GPIO50 / 模拟开门
```

`main.py` 仍保留为终端/OpenCV 单功能调试入口，但当前演示主线推荐使用 `ui/server.py` 和浏览器前端。

## 目录结构

```text
.
├── base/                       # OCR、人脸检测/识别基础封装
├── core/
│   ├── business_state.py       # 用户、柜格、包裹、事件和状态流转
│   ├── locker_controller.py    # 业务层柜格硬件动作封装
│   ├── motor_client.py         # 普通用户 Unix socket 硬件客户端
│   ├── face_processor.py       # 异步人脸识别处理
│   ├── ocr_processor.py        # 异步 OCR 处理
│   └── waybill_parser.py       # 面单文本解析
├── daemon/
│   └── pwm_server.py           # root 硬件 daemon，管理 PWM/GPIO/门锁/推杆
├── ui/
│   ├── server.py               # HTTP API + 静态文件服务
│   └── static/                 # 大屏控制台和 Kiosk 前端
├── tools/
│   └── hardware_client.py      # 硬件 daemon 调试客户端
├── data/
│   └── smart_locker_state.json # 本地业务状态数据库
├── faces/                      # 人脸特征 .npy，文件名即 face_id
├── models/                     # OCR 与人脸 ONNX 模型
├── config.py                   # 摄像头、用户、柜格、GPIO、坐标等配置
└── main.py                     # 终端调试入口
```

## 演示用户与柜格规则

当前 `/api/store`、`/api/ocr-store` 会按手机号固定包裹大小：

| 手机号 | 姓名 | 包裹大小 | 人脸 ID |
| --- | --- | --- | --- |
| `13682479740` | 张宇星 | `large` | `zyx`, `张宇星` |
| `18965432107` | 黄桂 | `large` | `hg`, `黄桂` |
| `18623456789` | 周子浩 | `small` | `zzh`, `周子浩` |
| `13128726665` | 全泽 | `small` | `qz`, `quanze`, `全泽` |

未知手机号会拒绝存件。当前演示柜格池：

| 包裹大小 | 分配柜格 |
| --- | --- |
| `large` | `S01`, `S02` |
| `medium` | `M01`, `M02`, `L01` |
| `small` | `M01`, `M02`, `L01` |

说明：这里的分配规则服务于当前物理演示柜，不完全等同于柜格名称里的 `S/M/L` 标签。

## 硬件配置摘要

柜格坐标在 `config.LOCKER_HARDWARE_MAP` 中维护，单位为厘米：

| 柜格 | 坐标 `(x, y)` | 门锁 GPIO |
| --- | --- | --- |
| `S01` | `(9, 21)` | 空，模拟开门 |
| `S02` | `(9, 54)` | `GPIO50` |
| `M01` | `(33, 8)` | 空，模拟开门 |
| `M02` | `(33, 34)` | 空，模拟开门 |
| `L01` | `(33, 54)` | 空，模拟开门 |

常用硬件默认值：

- OCR 摄像头：`K1_OCR_CAMERA_ID=22`
- 人脸摄像头：`K1_FACE_CAMERA_ID=20`
- 推包舵机：`GPIO49`
- S02 门锁：`GPIO50`，短脉冲高电平开锁，默认低电平
- X/Y 允许坐标：`x=0,9,33`，`y=0,8,21,34,54`

## 安装依赖

建议在 K1 / BianbuOS 上使用 Python 3.10+。模型运行依赖 OpenCV、NumPy、SpaceMIT/ONNX Runtime 等，参考：

```bash
python3 -m pip install -r requirements.txt
```

如果 `requirements.txt` 中出现平台相关版本冲突，以 K1 上实际可安装的 `spacemit-ort` / `onnxruntime` 版本为准。

## 启动方式

### 1. 启动硬件 daemon

真实电机、推杆或门锁动作需要先启动 root daemon：

```bash
sudo python3 daemon/pwm_server.py
```

仅做前端和业务状态调试时，可以不启动 daemon；硬件客户端连接失败时会禁用真实动作。

### 2. 启动 Web/API 服务

用普通桌面用户启动：

```bash
python3 ui/server.py --host 0.0.0.0 --port 8000
```

打开：

```text
http://127.0.0.1:8000/
http://127.0.0.1:8000/kiosk
```

最终触控屏可用 Chromium kiosk 模式：

```bash
chromium --kiosk http://127.0.0.1:8000/kiosk
```

## API 简表

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/api/state` | 返回柜格、包裹、用户、事件和统计信息 |
| `POST` | `/api/store` | 手动创建包裹，按手机号确定大小和分配柜格 |
| `POST` | `/api/ocr-store` | 摄像头 OCR 存件，可选真实入柜动作 |
| `POST` | `/api/pickup` | 按手机号或包裹 ID 取件 |
| `POST` | `/api/face-pickup` | 摄像头人脸识别取件 |
| `POST` | `/api/open` | 打开指定柜格，真实或模拟 |
| `POST` | `/api/users` | 登记用户 |
| `POST` | `/api/parse-waybill` | 解析粘贴的 OCR/面单文本 |
| `POST` | `/api/reset-state` | 清空包裹、事件和柜格占用，保留用户 |

安全提示：普通 API 测试优先传 `open_locker:false`，确认业务状态正确后再开启真实硬件动作。

示例：

```bash
curl -fsS http://127.0.0.1:8000/api/state

curl -fsS -X POST http://127.0.0.1:8000/api/parse-waybill \
  -H 'Content-Type: application/json' \
  --data '{"text":"取件人姓名：黄桂 电话：18965432107 快递单号：SF1234567890"}'

curl -fsS -X POST http://127.0.0.1:8000/api/store \
  -H 'Content-Type: application/json' \
  --data '{"receiver_name":"黄桂","receiver_phone":"18965432107","tracking_no":"SF1234567890","open_locker":false}'
```

## 硬件调试

推荐使用：

```bash
python3 tools/hardware_client.py
```

常用命令：

```text
status          查看状态
locks           查看 GPIO 占用和门锁配置
resetpos        软件坐标清零，不移动硬件
goto 9 21       移动到目标坐标
home            回到 x=0,y=0
store S01       执行柜格级入柜动作
push            单独执行推杆动作
unlock S02      脉冲 GPIO50 打开 S02
```

`resetpos` 只修改软件坐标，只有确认物理龙门架在原点时才使用。

## 状态机

包裹状态流转：

```text
created -> stored -> waiting_pickup -> picked_up
created/stored/waiting_pickup -> exception
```

取件成功后会释放柜格，将柜格 `occupied=false`，并记录 `parcel_picked_up` 事件。演示状态保存在：

```text
data/smart_locker_state.json
```

## 开发检查

语法检查：

```bash
python3 -m py_compile \
  config.py core/business_state.py core/locker_controller.py core/motor_client.py \
  daemon/pwm_server.py tools/hardware_client.py main.py ui/server.py

node --check ui/static/app.js
node --check ui/static/kiosk.js
```

前端/API 冒烟检查：

```bash
python3 ui/server.py --host 127.0.0.1 --port 8000

curl -fsS http://127.0.0.1:8000/ >/tmp/k1_console.html
curl -fsS http://127.0.0.1:8000/kiosk >/tmp/k1_kiosk.html
curl -fsS http://127.0.0.1:8000/api/state >/tmp/k1_state.json
```

## 硬件安全

- 不要用 `sudo` 运行 `ui/server.py` 或浏览器前端。
- 不要在普通 UI 验证中直接调用 `/api/open` 或 `open_locker:true`，除非现场确认硬件安全。
- `store_to_locker` 的顺序必须是：移动 X/Y 到目标坐标 -> 等待运动完成 -> 推杆动作 -> 可选回原点。
- `GPIO50` 只用于 S02 门锁短脉冲，不能长时间保持高电平。
- 如果 PWM、GPIO、Unix socket、摄像头、OCR 或人脸识别失败，应记录具体错误，不要盲目重试真实动作。

## 相关文档

- `AGENTS.md`：项目当前上下文、硬件安全规则和调试约定。
- `introduce.md`：面向汇报/交接的项目介绍与参数说明。
- `测试.md`：硬件调试和下一次测试清单。
