# AGENTS.md

Last updated: 2026-06-18. Current focus: frontend/API business integration, OCR store, face pickup, fixed demo recipients, and safe hardware daemon control. Use current code as source of truth when this file and code disagree.

This file gives Codex and other coding agents project-specific context for the K1 smart locker workspace. Read it before changing code.

## Project Goal

This project is a K1-based smart parcel locker demo for the SpacemiT / 进迭时空 K1 RISC-V development board running BianbuOS. It connects these pieces into a local business loop:

- Store parcel: OCR, pasted waybill text, or manual UI records receiver, phone, tracking number, and package size.
- Allocate locker: local state assigns an available locker from demo-specific locker pools.
- Move gantry: `LockerController` calls the root hardware daemon to move to the configured locker coordinate.
- Push parcel: the pusher servo runs only after X/Y movement is confirmed finished.
- Pickup parcel: phone or face recognition finds waiting parcels and opens the locker action.
- Visual clients: a large-screen console and a separate 7-inch kiosk UI display state and drive business flows.

The project runs on K1 hardware, but UI and state logic can be developed on the 1920x1080 external monitor first, then tested on the 800x480 7-inch touch screen.

## Current Architecture

- `main.py`: terminal/OpenCV debug entrypoint. It is now a collection of single-function tests, not the final main application.
- `config.py`: central demo configuration for cameras, locker layout, hardware coordinates, fixed demo recipients, package size mapping, GPIO, servo timing, and package detector thresholds.
- `core/business_state.py`: local JSON state model for users, lockers, parcels, events, allocation, and status transitions.
- `core/locker_controller.py`: logical locker hardware wrapper. It validates locker IDs and calls `core.motor_client.MotorController`; it should not directly touch GPIO.
- `core/motor_client.py`: normal-user Unix socket client for the hardware daemon.
- `daemon/pwm_server.py`: root-owned hardware daemon using `/run/pwm_control_uds.sock`. It owns PWM, direction GPIO, limit GPIO reading, pusher servo GPIO, unlock GPIO pulses, gantry `goto`, and locker-level `store_to_locker`.
- `tools/hardware_client.py`: preferred hardware daemon debug client. It supports `status`, `locks`, `resetpos`, `move`, `goto`, `home`, `store S01`, `push`, and `unlock S02`.
- `ui/server.py`: local HTTP API and static file server for both browser clients.
- `ui/static/index.html`, `ui/static/styles.css`, `ui/static/app.js`: large-screen development/control console.
- `ui/static/kiosk.html`, `ui/static/kiosk.css`, `ui/static/kiosk.js`: 7-inch single-touch kiosk UI with page-owned keypads and no system IME dependency.
- `data/smart_locker_state.json`: local business state database. Treat it as demo data unless explicitly testing.
- `introduce.md`: human-readable project introduction and parameter reference. Keep it in sync with hardware coordinates, GPIO usage, startup commands, API behavior, and data-file locations.
- `测试.md`: handoff checklist for the next hardware/debug session.
- `faces/`: local face embedding `.npy` files. `face_id` should match the filename without `.npy`.
- `models/`: ONNX models for OCR and face detection/recognition.

## Recommended UI Stack

Prefer the lightweight browser-client route:

- Backend/API: Python, currently `http.server`; FastAPI is a reasonable future upgrade if API complexity grows.
- Frontend: HTML/CSS/JavaScript. Vue 3 + Vite is acceptable later if the UI becomes component-heavy.
- Runtime: Chromium or browser kiosk mode on BianbuOS.
- State updates: polling is currently OK; use WebSocket or SSE later for true real-time door/motor updates.

Avoid Electron, Flutter, or heavy native UI stacks unless there is a strong reason. On RISC-V K1, dependency availability and build complexity matter more than novelty.

## Demo Business Rules

Current demo store flow is intentionally constrained by fixed demo recipients.

### Fixed Recipients And Package Sizes

`/api/store` does not trust arbitrary package size from the frontend. It normalizes the receiver phone and then uses `config.PACKAGE_SIZE_BY_PHONE`:

| Phone | Name | Size | Face IDs |
| --- | --- | --- | --- |
| `13682479740` | 张宇星 | `large` | `zyx`, `张宇星` |
| `18965432107` | 黄桂 | `large` | `hg`, `黄桂` |
| `18623456789` | 周子浩 | `small` | `zzh`, `周子浩` |
| `13128726665` | 全泽 | `small` | `qz`, `quanze`, `全泽` |

Unknown receiver phones fail store creation with a fixed-size-table error. Use these phones in API/UI tests unless intentionally testing validation.

### Store Locker Pools

`config.STORE_LOCKER_POOLS` overrides ordinary size-up allocation for the current demo:

- `large`: `S01`, `S02`
- `medium`: `M01`, `M02`, `L01`
- `small`: `M01`, `M02`, `L01`

This means the logical `size` label on a locker is not the only allocation rule. Large demo packages use the left-column small-labelled lockers because that matches the current physical/demo plan.

### Tracking Number Behavior

`K1_PACKAGE_DEMO_ALLOW_DUPLICATE_TRACKING` defaults to `1`. When enabled, duplicate active tracking numbers are made unique with suffixes such as `SF1234567890-2` instead of being rejected. If set to `0`, duplicate unfinished tracking numbers are rejected.

### Parcel Status Flow

```text
created -> stored -> waiting_pickup -> picked_up
created/stored/waiting_pickup -> exception
```

Creating a parcel validates receiver name, phone, tracking number, and size; allocation immediately marks it waiting for pickup. Pickup releases the locker and marks the parcel `picked_up`.

## Hardware And Display Notes

- Target board: SpacemiT / 进迭时空 K1, RISC-V, BianbuOS.
- Current development display: external 1920x1080 monitor.
- Future display: 7-inch DSI touch screen, 800x480.
- Assume single-touch-friendly UX unless the touch driver is confirmed to expose multitouch.
- Touchscreen UI must use large buttons, no tiny hover-only controls, no double-click requirement, no drag-only flows, and no multi-finger gestures.
- Browser kiosk mode is the expected display path for the final terminal.

## Camera Defaults

Current camera defaults in `config.py`:

- OCR camera: `K1_OCR_CAMERA_ID`, default `22`.
- Face camera: `K1_FACE_CAMERA_ID`, default `20`.
- Candidate camera scan list: `20,21,22`.
- `main.py` OpenCV/Qt windows need the desktop user's X11 session. Do not run `main.py` with sudo unless you intentionally configured root GUI access.

## Locker Coordinates

The physical cabinet uses a 2-column by 3-row coordinate layout with five populated lockers. Coordinates are centimeter targets in the gantry software coordinate system and are used by `config.LOCKER_HARDWARE_MAP`.

| Locker | Grid | x | y | Configured unlock GPIO |
| --- | --- | ---: | ---: | --- |
| `S01` | `(1, 1)` | 9 | 21 | empty, simulated unlock unless fallback is configured |
| `S02` | `(1, 2)` | 9 | 54 | `GPIO50` |
| `M01` | `(2, 1)` | 33 | 8 | empty, simulated unlock unless fallback is configured |
| `M02` | `(2, 2)` | 33 | 34 | empty, simulated unlock unless fallback is configured |
| `L01` | `(2, 3)` | 33 | 54 | empty, simulated unlock unless fallback is configured |

The gantry service must allow these targets:

- `K1_X_ALLOWED_POSITIONS_CM=0,9,33`
- `K1_Y_ALLOWED_POSITIONS_CM=0,8,21,34,54`

`move` is relative distance. `goto` is an absolute software target coordinate. `store_to_locker` reads the locker target coordinate and internally computes the signed distance from the recorded current position.

Use `resetpos` only when the physical gantry is actually at the intended software origin. `resetpos` changes software coordinates and does not move hardware.

`GANTRY_RETURN_HOME` defaults to true via `K1_GANTRY_RETURN_HOME=1`, so `store_to_locker` returns to `x=0,y=0` after pushing unless disabled.

Motor direction is logically separated from DIR GPIO output. Positive `move` values and positive `goto` deltas mean increasing software coordinates. Current hardware wiring needs DIR output inversion by default (`K1_INVERT_DIR=1`). This flips the physical DIR output without changing software position accumulation.

## Hardware GPIO Map

Current GPIO usage and defaults:

- `GPIO37` / PWM7: X axis pulse PWM, `/sys/class/pwm/pwmchip1/pwm0`.
- PWM4: Y axis pulse PWM, `/sys/class/pwm/pwmchip0/pwm0`.
- `GPIO70`: X axis direction output.
- `GPIO72`: Y axis direction output by default. Older config also mentions X positive limit defaulting to GPIO72; do not wire that conflicting role while GPIO72 is used for Y direction.
- `GPIO71`: X axis negative/safety limit input by default.
- `GPIO73`: Y axis negative/safety limit input by default.
- `GPIO74`: Y axis positive limit placeholder if positive limits are enabled later.
- `GPIO49`: parcel pusher servo output by default (`K1_SERVO_GPIO`).
- `GPIO50`: current S02 electronic unlock/open pulse output via `LOCKER_HARDWARE_MAP["S02"]["unlock_gpio"]`.
- `K1_DEMO_LOCK_GPIO`: fallback/demo unlock output, currently defaults to empty string, not GPIO50.

Door unlock outputs are high-level pulse outputs and must not be held active. Unlock GPIOs must idle low; `daemon/pwm_server.py` initializes configured unlock GPIOs such as S02's `GPIO50` as output low on startup. Unlock/open drives high only for a short pulse; closing is manual and not controlled by software.

`config.MAX_LOCK_PULSE_S` is `2.0`, and `DEMO_LOCK_PULSE_S` is clamped to that value. Before adding a new unlock GPIO, run `python3 tools/hardware_client.py` and use `locks` or `status` to check `hardware_gpios` for conflicts.

Important current unlock behavior:

- `unlock S02` should pulse `GPIO50`.
- `unlock S01`, `unlock M01`, `unlock M02`, and `unlock L01` currently simulate open because their per-locker `unlock_gpio` is empty and `K1_DEMO_LOCK_GPIO` defaults empty.
- Calling the daemon's unlock command without a locker can use `K1_DEMO_LOCK_GPIO` only if that environment variable is set.

## UI Entrypoints

There are two browser clients and they serve different purposes:

- Large-screen console: `http://127.0.0.1:8000/`
  - Use for 1920x1080 development, debugging, state inspection, OCR text parsing, OCR-camera store, face pickup, user registration, and motor/gantry logic tests.
  - Includes a `真实开柜动作` toggle. When disabled, large-screen store/pickup/OCR/face flows send `open_locker:false` and should not move real hardware.
- 7-inch kiosk: `http://127.0.0.1:8000/kiosk`
  - Use for the 800x480 touch terminal.
  - Designed for single touch, no mouse, no keyboard, and no system IME.
  - Includes built-in numeric keypads and quick buttons for OCR store, face pickup, and demo-state reset.
  - Current kiosk store, pickup, OCR store, and face pickup send `open_locker:true`. Be careful during repeated tests.

Keep the large-screen console and kiosk UI separate unless the user explicitly asks to unify them.

## Current UI Behavior

- The large-screen console has a visible `真实开柜动作` switch.
- Large-screen manual store parses pasted OCR/waybill text through `/api/parse-waybill`, fills receiver name, phone, tracking number, and stores the original OCR text as `raw_ocr_text`.
- Large-screen `OCR智能存件` calls `/api/ocr-store` and uses the hardware toggle through `open_locker`.
- Large-screen `刷脸取件` calls `/api/face-pickup` and uses the hardware toggle through `open_locker`.
- Kiosk `OCR识别存件` calls `/api/ocr-store` with `open_locker:true`.
- Kiosk `刷脸取件` calls `/api/face-pickup` with `open_locker:true`.
- Kiosk `清空演示状态` calls `/api/reset-state`, clearing parcels/events/locker occupancy while preserving users.
- Kiosk manual store uses page-owned keypads. It still validates/fixes size by phone.
- Kiosk status flow lets the user tap a locker, confirms, then calls `/api/open`. This is a real hardware action.

## API Surface

Current local HTTP API in `ui/server.py`:

- `GET /api/state`: returns lockers, parcels, users, recent events, capacity stats, summary counts, `package_size_by_phone`, and `store_locker_pools`.
- `POST /api/store`: creates a parcel, forces size from receiver phone, allocates a locker, and when `open_locker=true` calls `LockerController.store_to_locker()`.
- `POST /api/ocr-store`: captures OCR from camera, parses a fixed demo phone, creates/stores a parcel, and optionally runs hardware store.
- `POST /api/pickup`: picks up by `parcel_id` or `phone`, optionally opens hardware via `open_locker`.
- `POST /api/face-pickup`: captures face from camera, maps face ID to a fixed demo phone, then performs pickup.
- `POST /api/open`: opens a specific locker through `LockerController.open_locker()`.
- `POST /api/users`: registers a user with `name`, `phone`, and `face_id`.
- `POST /api/parse-waybill`: parses pasted OCR/waybill text, maps known demo phones/names, and returns fixed size if recognized.
- `POST /api/reset-state`: clears parcels, events, and locker occupancy; preserves users.

When adding frontend features, prefer reusing these endpoints before adding another server path.

## Deployment Notes

Run the hardware daemon first if any real hardware action is needed:

```bash
sudo python3 daemon/pwm_server.py
```

Run the Python UI service as the normal desktop user:

```bash
python3 ui/server.py --host 0.0.0.0 --port 8000
```

For final kiosk-like launch, use browser fullscreen/kiosk mode where available:

```bash
chromium --kiosk http://127.0.0.1:8000/kiosk
```

The exact browser binary name may differ on BianbuOS. Check installed browsers before hard-coding startup scripts.

## Hardware Safety Rules

Be careful with actions that trigger real motors, GPIO, PWM, doors, cameras, or gantry movement.

- Current priority is business/frontend-backend integration. Do not modify limit-switch logic unless the user explicitly returns to that task.
- Keep the permission boundary clean: run `daemon/pwm_server.py` as root; run `main.py`, `ui/server.py`, and browser clients as the normal desktop user.
- Do not call `/api/open`, `LockerController.open_locker`, `LockerController.store_to_locker`, `/api/ocr-store` with `open_locker:true`, `/api/face-pickup` with `open_locker:true`, or motor client commands during ordinary UI verification unless explicitly intended.
- `store_to_locker` must run in this order: gantry `goto_xy`, wait for all moving axes to finish, run the pusher servo, optionally return home. Do not let the pusher start while X/Y axes are still moving.
- Prefer `open_locker:false` when testing `/api/store`, `/api/pickup`, `/api/ocr-store`, and `/api/face-pickup` unless the user explicitly wants hardware motion.
- The large-screen UI `真实开柜动作` toggle is the safest UI-level way to test state flow without hardware movement.
- The 7-inch kiosk UI currently defaults to `open_locker:true` for store, pickup, OCR store, and face pickup.
- Before testing real hardware, ensure `daemon/pwm_server.py` is running and the gantry/locker area is physically safe.
- If PWM, GPIO, Unix socket, camera, OCR, or face commands fail, report the exact error instead of retrying blindly.
- If a test writes temporary parcel data into `data/smart_locker_state.json`, clean it up with `/api/reset-state` only when that is intended. Never reset real demo state without asking.
- GPIO50 is currently wired as S02's unlock output. It must idle low and must only pulse high briefly. Do not hold high for more than 2 seconds.

## Package Detection Notes

`core/package_detector.py` now ignores bright waybill labels and crops an ROI before classifying package body size. Relevant config keys include:

- `PACKAGE_LABEL_WHITE_MIN`
- `PACKAGE_LABEL_WHITE_RATIO_MAX`
- `PACKAGE_ROI_LEFT_RATIO`
- `PACKAGE_ROI_RIGHT_RATIO`
- `PACKAGE_ROI_TOP_RATIO`
- `PACKAGE_ROI_BOTTOM_RATIO`
- `PACKAGE_MAX_AREA_RATIO`
- `PACKAGE_BORDER_MARGIN_PX`

The current UI/API store path uses fixed phone-to-size mapping, not free package detector size, but detector parameters still matter for camera demos and future auto-size flows.

## Testing Expectations

- For large-screen console changes, verify `/`, `/api/state`, and `ui/static/app.js` syntax.
- For kiosk changes, verify `/kiosk`, `/api/state`, and `ui/static/kiosk.js` syntax.
- For OCR/waybill parsing changes, verify `POST /api/parse-waybill` with a fixed demo phone and confirm the store form still submits `raw_ocr_text`.
- For OCR store or face pickup changes, test with `open_locker:false` first from API or large-screen toggle before real hardware.
- Prefer API-level tests with `open_locker:false` for store/pickup unless the user explicitly wants hardware motion.
- Do not leave temporary parcels, test users, or test events in `data/smart_locker_state.json` unless they are intentional demo data.
- If local macOS Python is too old for project syntax, use Python 3.10+ for checks; do not downgrade project code just to satisfy Python 3.9.

## Useful Commands

Start hardware daemon:

```bash
sudo python3 daemon/pwm_server.py
```

Start UI server:

```bash
python3 ui/server.py --host 0.0.0.0 --port 8000
```

Open UIs:

```text
http://127.0.0.1:8000
http://127.0.0.1:8000/kiosk
```

Check state API:

```bash
curl -fsS http://127.0.0.1:8000/api/state
```

Run syntax checks:

```bash
python3 -m py_compile config.py core/business_state.py core/locker_controller.py core/motor_client.py daemon/pwm_server.py tools/hardware_client.py main.py ui/server.py
node --check ui/static/app.js
node --check ui/static/kiosk.js
```

Check both UI entries without triggering hardware:

```bash
curl -fsS http://127.0.0.1:8000/ >/tmp/k1_console.html
curl -fsS http://127.0.0.1:8000/kiosk >/tmp/k1_kiosk.html
curl -fsS http://127.0.0.1:8000/api/state >/tmp/k1_state.json
```

Check OCR/waybill parsing without triggering hardware:

```bash
curl -fsS -X POST http://127.0.0.1:8000/api/parse-waybill \
  -H 'Content-Type: application/json' \
  --data '{"text":"取件人姓名：黄桂 电话：18965432107 快递单号：SF1234567890"}'
```

Test store/pickup without hardware movement. This writes demo state, so reset only if intentional:

```bash
curl -fsS -X POST http://127.0.0.1:8000/api/store \
  -H 'Content-Type: application/json' \
  --data '{"receiver_name":"黄桂","receiver_phone":"18965432107","tracking_no":"SF1234567890","open_locker":false}'

curl -fsS -X POST http://127.0.0.1:8000/api/pickup \
  -H 'Content-Type: application/json' \
  --data '{"phone":"18965432107","open_locker":false}'
```

Reset demo parcels/events/occupancy while preserving users:

```bash
curl -fsS -X POST http://127.0.0.1:8000/api/reset-state \
  -H 'Content-Type: application/json' \
  --data '{"source":"manual_test"}'
```

Debug hardware daemon directly:

```bash
python3 tools/hardware_client.py
```

Useful hardware client commands:

```text
status
locks
resetpos
goto 9 21
home
store S01
push
unlock S02
```

`unlock S02` is the current GPIO50 real-pulse test. `unlock S01` currently simulates unless S01 gets an `unlock_gpio` or fallback `K1_DEMO_LOCK_GPIO` is configured.

In `main.py`, enter the gantry/manual movement menu and use:

```text
resetpos
move x 1
status
move x -1
goto x 9
goto y 21
goto 33 54
home
```

## Python Version Note

The project uses Python 3.10+ syntax in places such as `str | None`. If local macOS `/usr/bin/python3` is 3.9, use a newer Python runtime for checks and local server runs. On K1/BianbuOS, prefer Python 3.10+.

## Editing Guidelines For Agents

- Read this file and `README.md` before large changes.
- Use `rg` for searches.
- Do not revert unrelated user changes.
- Do not remove AppleDouble `._*` files unless the user asks; they may appear because this workspace is on external/macOS-managed storage.
- Keep hardware-triggering behavior opt-in during tests.
- When changing the large-screen UI, verify `/api/state` still loads and `app.js` passes syntax checks.
- When changing the kiosk UI, verify `/kiosk` still loads and `kiosk.js` passes syntax checks.
- When changing business logic, verify state transitions and avoid corrupting `data/smart_locker_state.json`.
- Keep `AGENTS.md` updated when project-level assumptions change, especially around hardware safety, UI entrypoints, demo recipient mappings, API endpoints, and BianbuOS deployment.
- Keep `introduce.md` updated when user-facing project parameters change, especially locker coordinates, GPIO assignments, daemon/client startup order, API endpoints, fixed demo recipients, camera defaults, and business data locations.
- Keep `测试.md` updated when the next hardware handoff would otherwise run stale commands.

## Recent Project Direction

Limit-switch work is paused. The main direction is to complete the business line and frontend-backend integration for parcel store, pickup, user registration, OCR/waybill parsing, OCR-camera store, face pickup, state display, safe demo reset, and hardware daemon coordination. Keep the 1920x1080 large-screen console for development and motor logic testing, while maintaining a separate 7-inch kiosk UI for final single-touch operation.
