# OpenServoRobot v0.2 · HTTP API

[项目首页 / Home](../README.md) · [动作格式 / Sequence format](actions.md) · [动作示例 / Examples](../examples/) · [验收 / Tests](TESTING.md)

桌面端和板端共用下述接口。默认地址分别为 `http://127.0.0.1:5000` 和 `http://192.168.4.1`。除分块和旧版表单外，POST 使用 `Content-Type: application/json` 和 UTF-8 对象。只在可信网络内控制一条独占总线。<br>
Both platforms implement the following endpoints. The default addresses are `http://127.0.0.1:5000` and `http://192.168.4.1`. Send UTF-8 objects with `Content-Type: application/json` for POST requests except binary chunks and legacy forms. Use a dedicated bus on a trusted network.

## 最小调用顺序 / Request sequence

在模拟器中扫描、采样一帧并试播。示例需要 `requests`。在实物上运行前请先完成[台架检查](TESTING.md)。<br>
Scan, capture one frame and preview it in the simulator. The example requires `requests`. Follow the [bench checks](TESTING.md) before operating hardware.

```python
import requests
import time

http = requests.Session()
http.trust_env = False
base = 'http://127.0.0.1:5000/api/'

def status():
    r = http.get(base + 'status', timeout=5)
    r.raise_for_status()
    return r.json()

s = status()
if not s['simulated'] or s['preparing'] or s['state'] not in ('idle', 'done', 'stopped'):
    raise RuntimeError('Open an idle simulator first')

def post(op, **data):
    r = http.post(base + op, json=dict(data, control_id=s['control_id']), timeout=10)
    r.raise_for_status()
    return r.json()

try:
    print(post('scan', start=1, end=2))
    post('mode', id=1, mode=0)
    post('mode', id=2, mode=1)
    frame = post('capture', delay=500, hold_ms=200,
                 servos=[{'id': 1, 'mode': 0}, {'id': 2, 'mode': 1, 'speed': -100}])['action']
    post('play', action=frame)
    until = time.monotonic() + 10
    while time.monotonic() < until:
        current = status()
        if current['state'] != 'playing':
            if current['state'] != 'done':
                raise RuntimeError(current)
            break
        time.sleep(0.1)
    else:
        raise TimeoutError('Playback')
    print(post('read', ids=[1, 2]))
finally:
    post('stop')
    http.close()
```

## 状态与总线 / Status and bus

| 方法与路径<br>Method and path | 请求和结果<br>Request and result |
| --- | --- |
| `GET /api/status` | 返回 `platform`、`connected`、`simulated`、`port`、`baudrate`、`control_id`、`state`、`error`。`connected` 表示总线接口可用，是否有舵机需扫描。<br>Returns interface identity, state and errors. `connected` means the bus interface is open. Scan to detect servos. |
| `GET /api/ports` | `ports` 为电脑可用串口。网页另提供 `SIM`。板端返回空列表。<br>`ports` lists desktop serial ports. The UI adds `SIM`. The board returns an empty list. |
| `POST /api/connect` | 桌面专用。`{"port":"SIM","baudrate":115200}` 或实际串口。串口打开失败会返回错误。<br>Desktop only. Use the shown simulator request or an actual serial port. An open failure returns an error. |
| `POST /api/scan` | `{"start":1,"end":31}`，闭区间。每次重新建立 ID 列表。<br>Inclusive ID range. Each scan replaces the previous list. |
| `POST /api/read` | `{"ids":[1,2]}`。与扫描同样返回 `servos` 和 `failed`。`vin` 为 mV，`temp` 为 °C，`speed` 是设定值，未知读数为 `null`。<br>Returns `servos` and `failed` like a scan. Voltage is in mV, temperature in °C, `speed` is a setpoint and unavailable readings are `null`. |
| `POST /api/position` | `{"id":1,"position":550,"delay":500}`。确认位置模式和锁定后写入。<br>Checks position mode and torque before sending the move. |
| `POST /api/mode` | `{"id":2,"mode":1}`。以零速切换并回读。`0` 为位置，`1` 为电机。<br>Switches at zero speed and reads back the mode. Use `0` for position and `1` for motor. |
| `POST /api/lock` | `{"ids":[1,2],"lock":true}`。`false` 卸力。部分失败时也要检查 `success`、`count` 和 `failed`。<br>`false` releases torque. Check `success`, `count` and `failed` for partial failures. |
| `POST /api/rename_id` | `{"id":1,"new_id":11}`。检测占用并回读。254 为广播恢复，要求 `confirm:true` 且物理上只有一台舵机。<br>Checks for conflicts and reads back the ID. ID 254 requests broadcast recovery. It requires `confirm:true` and exactly one physically connected servo. |
| `POST /api/jog` | `{"id":2,"speed":-100,"token":"press-1","seq":1}`。每次按压用新标识，按住时约每 250 ms 续发，序号严格递增。停止续发约 900 ms 后控制器尝试归零。<br>Use a new token per press. Renew about every 250 ms with strictly increasing sequence numbers. The controller attempts to zero the motor after about 900 ms without renewal. |
| `POST /api/jog_end` | `{"token":"press-1"}`。松手后立即发送，令该次按压失效。<br>Send immediately on release to end that press. |

网页在控制请求中附带从状态读取的 `control_id`。全局停止、重连或控制器重启后它会变化，带旧值的控制请求返回 409。外部程序应在准备操作时读取并保留该值，遇到冲突时先核对设备。停止和结束点动始终可独立发送。该字段不提供身份认证。<br>
The UI includes the current `control_id` with control requests. A global stop, a new bus connection or a controller restart changes it. Stale guarded requests return 409. External clients should capture it before an operation and check the target after a conflict. Global stop and jog release work independently. This field provides no authentication.

## 示教与播放 / Capture and playback

| 方法与路径<br>Method and path | 请求和结果<br>Request and result |
| --- | --- |
| `POST /api/capture` | 参数见上方示例。每个位置条目只需提供 ID 和模式，电机还要提供 `speed`。返回 `action`，由客户端加入草稿。<br>See the example above. Supply ID and mode for a position servo. Include `speed` for a motor. Append the returned `action` to the client draft. |
| `POST /api/play` | 来源三选一，使用 `action` 对象、`name` 文件名或上传完成的 `token`。可附加 `repeat`（1–99）和 `sync`（布尔）。空对象会尝试播放已挂载的动作。<br>Choose one source using `action`, `name` or the completed upload `token`. Optional fields are `repeat` (1–99) and boolean `sync`. An empty object uses the selected sequence. |
| `POST /api/pause` / `POST /api/resume` | 发送 `{}`。暂停时停止运动并保留剩余时间，显式继续才重新下发。<br>Send `{}`. Pause stops motion and retains the time remaining. Explicit resume reissues movement. |
| `POST /api/stop` | 发送 `{}`。取消校验或后续帧并处理已跟踪的电机和位置运动。若返回停止未确认，请先处理机械安全。<br>Send `{}`. Cancels validation or future frames and stops tracked motor and position commands. Secure the mechanism immediately if the stop is unconfirmed. |

`play` 完成整段校验并启动后返回。校验期间可用另一条连接读取 `preparing` 和 `checked`，或发停止请求。播放进度使用 `frame`、`total`、`cycle`、`repeat`。`state` 可能是 `idle`、`jog`、`playing`、`paused`、`done`、`stopped`、`error`。只有 `done` 表示控制器正常完成整段下发和计时，机械到位仍需读反馈。<br>
`play` returns after full validation and startup. During validation use a second connection to read `preparing` and `checked` or to stop. Follow `frame`, `total`, `cycle` and `repeat` for playback progress. See the state names above. Only `done` means the controller completed sending and timing the sequence normally. Check physical feedback separately.

## 文件 / Files

| 方法与路径<br>Method and path | 请求和结果<br>Request and result |
| --- | --- |
| `GET /api/files` | 返回 `files`，并刷新板端状态中的 `storage_free`。`free` 单独表示空闲堆。<br>Returns `files` and refreshes board `storage_free`. The separate `free` field reports free heap. |
| `GET /api/download?name=mixed.json` | 原始 JSON。查询参数和路径名按 UTF-8 URL 编码一次，JSON 正文使用原名。<br>Returns raw JSON. URL-encode names once in query strings and paths. Use the original name in JSON bodies. |
| `POST /api/begin` | `{"name":"mixed.json","size":452}`。`size` 是实际字节数，返回新 `token`。空名称写入临时草稿。<br>Pass the actual byte count in `size`. Returns a new `token`. An empty name selects the temporary draft. |
| `POST /api/chunk?token=…&offset=0` | 正文为 1–4096 字节的二进制块，使用 `application/octet-stream`。从 0 起，偏移量按已成功写入的字节数累加。<br>Send 1–4096 raw bytes as `application/octet-stream`. Start at zero and advance by accepted byte counts. |
| `POST /api/finish` | `{"token":"…"}`。检查长度、语法和每帧数据，成功后才替换并挂载，返回 `count` 和 `token`。<br>Verifies length, syntax and every frame before replacing and selecting the file. Returns `count` and `token`. |
| `POST /api/rename` | `{"name":"mixed.json","new_name":"demo.json"}`。目标已存在则拒绝。<br>Renames a file and rejects an existing destination. |
| `POST /api/delete` | `{"name":"demo.json"}`。仅删除动作目录中的目标。<br>Deletes a managed action file only. |

单个请求体上限 16 KiB。一个服务同一时刻只维护一次上传和一份挂载选择。开始新上传会使旧上传失效。首次上传校验失败或按名加载失败后，请重新选择有效动作。播放大文件期间请勿从其他程序改写动作目录。<br>
Request bodies are limited to 16 KiB. Each service manages one upload and one active selection. A new upload supersedes the previous one. Select a valid sequence again after an upload validation or named load fails. Leave the action folder untouched during streamed playback.

## 兼容接口与错误 / Compatibility and errors

- `GET /load_and_run_actions/<filename>` 和 `GET /execute_all_actions` 保持等待完成的语义。正常完成返回 200，播放被中断返回 409。它们会启动动作，避免放入会自动预览或预取的页面。<br>
  These GET endpoints start motion and wait for completion. Successful completion returns 200. Interrupted playback returns 409. Keep them out of pages with link preview or prefetch.
- `POST /upload` 仅保存，`POST /upload_json` 保存并挂载，`POST /import_sequence` 导入临时序列。旧表单使用单个 `file` 字段，含表单头在内最多 16 KiB。`GET /get_all_json` 列出文件，`GET /remove_action/<filename>` 删除受管文件。<br>
  `/upload` saves only, `/upload_json` saves and selects, and `/import_sequence` imports a temporary sequence. Use one multipart `file` field within the 16 KiB request limit including form headers. `/get_all_json` lists files and `/remove_action/<filename>` deletes a managed file.
- 桌面端还保留旧的串口和动作编辑入口，包括 `/open_serial`、`/save_action`、`/get_actions`、`/execute_action`、`/delete_action`、`/export_sequence`。新程序应使用统一的 `/api/` 接口与客户端草稿。<br>
  Desktop also retains the legacy serial and action editing routes listed above. New clients should use `/api/` and a local draft.
- 常见响应包括 400 参数或动作错误、403 跨站请求被拒、409 忙或取消、413 请求过大、503 总线或存储异常、507 内存不足。检查响应中的 `error` 并读取当前状态。运动请求超时后不要盲目重发。<br>
  Common responses include 400 for invalid input, 403 for rejected cross-site requests, 409 for conflicts or cancellation, 413 for oversized requests, 503 for bus or storage errors and 507 for low memory. Check `error` and current status. Avoid blindly retrying a timed-out movement request.
