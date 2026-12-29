# Windows 与 Linux 桌面端 / Windows and Linux desktop

[项目首页 / Home](../README.md) · [桌面目录 / Desktop folder](../src/desktop/) · [ESP32-C3](board.md) · [录制与回放 / Teaching](actions.md) · [接线与安全 / Wiring and safety](hardware.md)

## 首次安装 / First run

打开 [src/desktop/](../src/desktop/) 并在该目录启动终端。这里已经包含[程序](../src/desktop/desktop.py)、[依赖清单](../src/desktop/requirements.txt)、共用模块和[网页](../src/desktop/index.html)。也可以单独复制整个文件夹，或在 `build/py/` 中执行相同命令。换电脑时请重新创建虚拟环境。<br>
Open a terminal in [src/desktop/](../src/desktop/). It includes the [app](../src/desktop/desktop.py), [requirements](../src/desktop/requirements.txt), shared modules and [web page](../src/desktop/index.html). The same commands work in a standalone copy of that folder or in `build/py/`. Recreate the virtual environment when moving to a new machine.

### Windows

安装 Python 3 并将其加入 PATH。在 PowerShell 或命令提示符中执行以下命令。以后可直接双击 [start.cmd](../src/desktop/start.cmd)。<br>
Install Python 3 and add it to PATH. Run these commands in PowerShell or Command Prompt. On subsequent launches you can double-click [start.cmd](../src/desktop/start.cmd).

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start.cmd --simulate
```

### Linux

准备 Python 3 和 `venv`。Debian 或 Ubuntu 若提示缺少 `ensurepip`，请先安装与 Python 版本匹配的 `python3-venv` 软件包。<br>
Install Python 3 with `venv`. If Debian or Ubuntu reports a missing `ensurepip`, install the matching `python3-venv` package first.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./start.sh --simulate
```

之后直接运行 [./start.sh](../src/desktop/start.sh)。若解压后缺少执行权限，可运行 `sh start.sh --simulate` 或用 `chmod +x start.sh` 恢复权限。<br>
Run [./start.sh](../src/desktop/start.sh) on subsequent launches. If extraction stripped the executable bit, use `sh start.sh --simulate` or restore it with `chmod +x start.sh`.

## 连接控制台 / Connect to the console

两个脚本优先使用同目录 `.venv` 中的 Python，找不到时分别使用 PATH 中的 `python` 或 `python3`。脚本会尝试打开浏览器，也可手动访问 [http://127.0.0.1:5000/](http://127.0.0.1:5000/)。<br>
Both launchers prefer Python in the adjacent `.venv`. Otherwise Windows uses `python` and Linux uses `python3` from PATH. They try to open a browser. You can also visit [http://127.0.0.1:5000/](http://127.0.0.1:5000/) manually.

带 `--simulate` 启动会连接模拟器。无参数启动时串口保持断开，在“串口”中选择“模拟器”并连接。串口下拉项显示“COM 号 · 设备描述”，例如 `COM3 · USB-SERIAL CH340`，省去打开设备管理器核对。使用实物前先查看[接线与安全](hardware.md)，再选择实际总线转接器和 115200 波特率。Windows 串口示例为 `COM3`，Linux 为 `/dev/ttyUSB0` 或 `/dev/ttyACM0`。若 Linux 提示权限不足，请检查当前账号对相应设备的读写权限。<br>
Use `--simulate` to connect to the simulator at startup. Without arguments, select “模拟器” (Simulator) under “串口” (Port) and connect. Port entries show the COM name followed by the device description, for example `COM3 · USB-SERIAL CH340`, so you can identify the adapter without opening Device Manager. For hardware, check the [wiring guide](hardware.md) first, then select the actual bus adapter at 115200 baud. Example ports include `COM3` on Windows and `/dev/ttyUSB0` or `/dev/ttyACM0` on Linux. If Linux denies access, check your account’s read and write permissions for that device.

**断线重连。** 若拔掉或重新插上 USB 转串口，先点“刷新串口”更新列表。再选择对应端口并点“重新连接”或“连接串口”。即使端口和波特率没有变化，页面也会关闭旧连接、清除旧任务并重新打开串口；随后重新扫描。仅关闭串口而不重开不能恢复控制。连接并扫描后，无需手动操作读数：网页空闲时约每 2.3 秒自动更新电压、温度、位置和状态，正在编辑数值或拖动时暂停更新，聚焦输入框会延后刷新，失焦后恢复。<br>
**Reconnect after a cable reset.** After unplugging or replugging a USB adapter, press “刷新串口” (Refresh ports), select the port and press “重新连接” (Reconnect) or “连接串口”. Even with unchanged port and baud settings, the page closes the old interface, clears stale tasks and reopens it. Scan again afterwards. Closing without reopening cannot restore control. Once servos are listed, the idle page automatically refreshes voltage, temperature, position and status about every 2.3 seconds without pressing Scan or Refresh readings. It pauses while you interact with or type into a servo field and resumes after blur.

**持续移动和录制保护。** “持续下发间隔”（默认 85 ms）和“数值输入停顿”（默认 350 ms）在舵机面板中直接修改。录制要求所有选中舵机已锁定；点击“锁定”会先刷新实时角度并更新目标，在重新上力前后写入实测目标。“全部移动”可以从已解锁的位置舵机开始，按界面设定目标先下发位置和运动时间，再自动上力锁定，完成后即可录制。若舵机不可响应或角度读取失败，将取消该次锁定或移动并提示 ID。<br>
**Continuous movement and capture protection.** “持续下发间隔” (send interval, default 85 ms) and “数值输入停顿” (numeric input wait, default 350 ms) are editable in the servo panel. Recording requires every selected servo to be locked. Pressing Lock first refreshes live angles, updates goals and writes the measured targets before and after enabling torque. Move all can start from released position servos: it sends the configured targets and move duration first, then enables torque automatically and locks them for recording. A failed read cancels the lock or move and reports the affected IDs.

**界面语言。** 顶部“中 / EN”按钮在中文和 English 之间切换，默认中文。选择保存在当前浏览器的 `localStorage`，刷新或重新打开后保持；中文与英文内容、动态状态、提示和常见服务端错误都会同步切换。切换不会清空草稿、选中舵机、正在编辑的动作或设备文件；普通动作文件名和用户输入的名称保持原样。直接以文件方式离线打开网页也可切换。<br>
**Interface language.** The “中 / EN” buttons in the header switch between Chinese and English, defaulting to Chinese. The choice is stored in the current browser's `localStorage` and survives reloads. Static labels, live state, notifications and common server errors switch together. Changing language does not clear the draft, selected servos, frames being edited or device files; action filenames and user-entered names remain unchanged. The switch also works when the page is opened directly from disk.

## 试播示例 / Try a sequence

1. 核对顶部显示“模拟 · 已连接”。输入 ID 范围 1 到 2，点“扫描”。完整模拟器提供 1 到 10 号舵机，初始位置 500。默认扫描 1 到 31，支持 0 到 253。<br>
   Check for “模拟 · 已连接” (simulator connected). Scan IDs 1 through 2 with “扫描”. The simulator provides IDs 1–10 at position 500. The default scan covers 1–31 and accepts any range within 0–253.
2. 在“动作”中点“导入 JSON”，选择 [mixed.json](../examples/mixed.json)，再点“播放草稿”。1 号先到 550 再回到 500，2 号先反向后正向，结束时回读速度设定为 0。要试单台位置动作，请用 [position.json](../examples/position.json)。<br>
   In “动作” (Actions), select “导入 JSON” (Import), open [mixed.json](../examples/mixed.json) and press “播放草稿” (Play draft). ID 1 goes to 550 and back to 500. ID 2 reverses, runs forward and finishes with a speed setting of zero. Use [position.json](../examples/position.json) for a single position servo.

<img src="images/desktop.png" width="600" alt="桌面模拟器录制两帧混合动作 / Two mixed frames in the desktop simulator">

## 启动参数 / Launch options

| 参数<br>Option | 用途<br>Use |
| --- | --- |
| `--simulate` | 启动时连接模拟器。脚本自带 `--open`，直接运行 `desktop.py` 时也可手动加上。<br>Connect to the simulator at startup. Both scripts pass `--open` automatically. Add it manually when invoking `desktop.py` to open a browser. |
| `--port 5000` | 端口冲突时换成空闲端口。<br>Choose another free port if needed. |
| `--directory actions` | 指定动作目录，相对路径从启动命令所在的工作目录计算。省略时，仓库内默认使用根目录 `actions/`，单独复制的桌面目录和部署包使用各自的 `actions/`。一个目录只运行一个服务。<br>Set the recording folder relative to the current working directory or use an absolute path. The default is the repository’s top-level `actions/` or the local `actions/` in a detached folder or build. Run one service per folder. |
| `--host 0.0.0.0` | 允许同一可信局域网的手机通过电脑 IP 访问。默认仅本机。<br>Allow phones on the same trusted LAN to connect to the PC's IP. The default is loopback only. |
| `--sync-ids 1,2` | 配置独占总线的完整位置组，网页才会显示同步选项。<br>Specify the complete position group on a dedicated bus to enable the sync option. |

结束前点“停止”，等状态确认后在终端按 Ctrl+C。仅关闭浏览器不会停止已启动的整段动作。<br>
Press “停止” (Stop), check the status, then press Ctrl+C in the terminal. Closing a browser leaves a running sequence under controller control.
