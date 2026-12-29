# MicroPython 板卡部署 / Board deployment

[项目首页 / Home](../README.md) · [板卡入口 / Board entry point](../src/mpy/main.py) · [构建脚本 / Build script](../tools/build.py) · [接线与安全 / Wiring and safety](hardware.md)

按默认配置部署后，ESP32-C3 或 ESP32-S3 启动模拟器。用手机连接 **`OpenServo`** 热点，输入 **`12345678`**，打开 [http://192.168.4.1/](http://192.168.4.1/)，即可[录制和回放动作](actions.md)。热点模式默认启用强制门户，连接后会自动跳转到控制页。当前实测通过的 ESP32-S3 部署副本已改为真实模式，实际接线引脚为 `GPIO17/18`，详见下方“引脚核对”。<br>
With the default settings, ESP32-C3 and ESP32-S3 boards start in simulation. Join **`OpenServo`** on your phone with password **`12345678`**, open [http://192.168.4.1/](http://192.168.4.1/) and follow the [teaching guide](actions.md). AP mode enables a captive portal by default, so joining the hotspot redirects to the control page. The tested ESP32-S3 deployment uses real mode with physical wiring on `GPIO17/18`; see Pin verification below.

**接入真实舵机后，建议自行更换默认热点密码。** `12345678` 便于试用模拟器，但任何连入热点的人都能启动动作。建议在给舵机通电前按第 4 节设置专用密码。<br>
**We recommend changing the default hotspot password when using physical servos.** `12345678` makes it easy to try the simulator, but anyone on the hotspot can start a motion sequence. Follow section 4 to set a private password before powering the servos.

## 1. 选择部署方式 / Choose a deployment format

| 方式<br>Format | 使用哪个目录<br>Folder to use |
| --- | --- |
| 源码部署<br>Python source | [src/mpy/](../src/mpy/) 已含启动文件、共用模块、[离线网页](../src/mpy/index.html)、Microdot 和许可。可直接复制该目录到本地工作目录，安装 `mpremote` 后进入配置步骤。源码加载需要足够的空闲堆。<br>[src/mpy/](../src/mpy/) contains startup files, shared modules, the [offline UI](../src/mpy/index.html), Microdot and licenses. Copy the folder to a local working directory, install `mpremote` and proceed to configuration. Loading source needs enough free heap. |
| 字节码部署<br>Compiled bytecode | 当前 `build/mpy/` 已在 ESP32-S3、MicroPython 1.24.1 验证，包含模拟测试和真实 UART1、两台 LX-225 实板手动验收。仓库模板保持模拟模式；实板部署副本使用 `SIMULATE=False`、`UART_TX=17`、`UART_RX=18`。前期 ESP32-C3 使用 MicroPython 1.24.0。其他固件请匹配其 `.mpy` 格式。<br>The current `build/mpy/` was verified on ESP32-S3 with MicroPython 1.24.1 in simulation and in real UART1 mode with two physical LX-225 servos manually accepted. The repository template stays in simulation; the deployed board copy uses `SIMULATE=False`, `UART_TX=17` and `UART_RX=18`. Earlier ESP32-C3 testing used MicroPython 1.24.0. Match the `.mpy` format for other firmware. |

仅需源码时可用 `python -m pip install mpremote` 安装上传工具。构建字节码时，在仓库根目录执行以下命令。Linux 上可在虚拟环境内执行。<br>
For source deployment, install the transfer tool with `python -m pip install mpremote`. To build bytecode, run the following from the repository root. On Linux you can use a virtual environment.

```sh
python -m pip install mpremote mpy-cross==1.24.1
mpy-cross --version
python tools/build.py --mpy-cross mpy-cross
```

若编译器未加入 PATH，可把最后一个参数换成其可执行文件的完整路径。仅需源码时运行 `python tools/build.py --out build-source`。切换格式请使用新的输出目录，板上同名模块也只保留一种格式，避免旧 `.py` 抢先加载。<br>
If the compiler is outside PATH, supply the full path to its executable as the last argument. For a source build run `python tools/build.py --out build-source`. Use a fresh output directory when switching formats. Keep one format per module on the board so a stale `.py` cannot shadow bytecode.

## 2. 配置 / Configure

编辑部署目录内的 `board_config.py`。首次构建从[配置模板](../src/mpy/board_config.py)复制，重复构建会保留已有的部署配置。请勿把个人 Wi-Fi 密码、`.ap-key` 或带凭据的部署包提交到仓库。<br>
Edit `board_config.py` in the deployment folder. The first build copies the [template](../src/mpy/board_config.py) and later builds preserve the local copy. Keep private Wi-Fi credentials, `.ap-key` and configured packages out of version control.

| 设置<br>Setting | 默认值<br>Default | 说明<br>Notes |
| --- | --- | --- |
| `SIMULATE` | `True` | 使用十台虚拟舵机，不打开物理 UART。确认硬件后才改为 `False`。<br>Use ten virtual servos without opening a physical UART. Set to `False` only after checking the hardware. |
| `UART_PORT` / `UART_TX` / `UART_RX` | `1` / `7` / `8` | 仓库模板中的前期 C3 参考值，只在真实模式下使用。测试通过的 ESP32-S3 实板使用 `1` / `17` / `18`；**必须按实际 SoC GPIO 配置，不能只看排针丝印**。避开 Flash、PSRAM、USB、启动绑带和调试串口引脚。<br>Template defaults are the earlier C3 bench reference and apply only when real mode is enabled. The tested ESP32-S3 board uses `1` / `17` / `18`. **Configure actual SoC GPIO numbers, not header markings alone.** Avoid flash, PSRAM, USB, strapping and console pins. |
| `BAUDRATE` / `HTTP_PORT` | `115200` / `80` | 分别是舵机总线波特率和网页端口。<br>Servo bus baud rate and web port. |
| `STA_SSID` / `STA_PASSWORD` | 空<br>Empty | 可填写可信的 2.4 GHz 网络。若约 10 秒内未连接，会回退到热点。连接成功时从串口查看 IP。<br>Optionally set a trusted 2.4 GHz network. The board falls back to its AP after about 10 seconds without a connection. Check serial output for the assigned IP. |
| `AP_SSID` / `AP_PASSWORD` | `OpenServo` / `12345678` | 固定密码优先于板上的 `.ap-key`。自定义密码建议用 8–63 个可打印 ASCII 字符。设为 `''` 时，板卡会读取 `.ap-key`，文件不存在时才生成并保存随机密码。<br>A fixed password takes priority over `.ap-key`. Use 8–63 printable ASCII characters for a custom password. Set `AP_PASSWORD` to `''` to reuse `.ap-key` or generate and save a random password if the file is missing. |
| `CAPTIVE_PORTAL` | `True` | 仅热点模式下启用强制门户：DNS 将域名解析到板卡 IP，未知 HTTP GET 路径跳转到控制页。设为 `False` 可关闭。旧配置缺少此项时按 `True` 处理。<br>Enables the captive portal in AP mode only: DNS resolves domains to the board IP and unknown HTTP GET paths redirect to the control page. Set to `False` to disable. Older configs without this key default to `True`. |
| `SYNC_IDS` | `()` | 默认关闭。例如 `(1, 2)` 要求每帧的位置组恰好为 1、2。<br>Off by default. With `(1, 2)`, every frame must address exactly IDs 1 and 2 in position mode. |
| `MAX_FILE_BYTES` | `262144` | 默认最大 256 KiB，另需预留临时文件空间。<br>Default limit of 256 KiB. Allow extra space for the temporary file. |

### 引脚核对 / Pin verification

**排针丝印与实际 SoC GPIO 可能对不上。** 本次 ESP32-S3 实板排查中，按丝印或编号猜测的引脚没有收到舵机回复；通过上下拉和连通性检查确认舵机控制板信号实际连到 **GPIO17 和 GPIO18**。使用真实串口前，应按开发板原理图或通断测试查清排针与模组引脚对应关系，再用只读查询验证，避免只凭 `TX/RX` 丝印改配置。<br>
**Header markings may not match the SoC GPIO numbers.** On the tested ESP32-S3 board, guessed pins based on labels produced no replies. Pull and continuity checks identified the servo controller’s two signal points on **GPIO17 and GPIO18**. Check the schematic or continuity between headers and module pads before choosing pins, then confirm with read-only queries instead of trusting `TX/RX` silkscreen alone.

该实板验证通过的部署配置如下；仓库中的[配置模板](../src/mpy/board_config.py)继续保持 `SIMULATE=True` 供首次试用：<br>
The verified deployment settings for that board are below. The repository [template](../src/mpy/board_config.py) keeps `SIMULATE=True` for first use.

```python
SIMULATE = False
UART_PORT = 1
UART_TX = 17
UART_RX = 18
BAUDRATE = 115200
```

使用 CH340K 的 `COM20` 调试口时，舵机总线仍使用独立的 UART1；不要占用调试串口。配置错误或舵机完全无回复时，可先在断电、断开舵机的条件下用跳线短接待测 TX/RX 做回环；若回环正常，再检查实际引脚映射、转接器供电和总线接线。<br>
With a CH340K debug console on `COM20`, the servo bus uses a separate UART1; keep the console pins free. For a completely silent bus, a powered-off servo bus and a jumper loopback between the target TX/RX pins can first verify the UART path. Then check pin mapping, adapter power and bus wiring.

### 热点自动跳转 / Captive portal on the hotspot

开启热点模式且 `CAPTIVE_PORTAL = True` 时，板卡同时监听 UDP 53 的 DNS 和 HTTP 控制服务。所有 IPv4 `A` 域名查询都返回热点地址（默认 `192.168.4.1`），其他查询类型返回空的正常应答，让客户端改用 IPv4。未匹配的 HTTP GET 路径（例如 `/generate_204`、`/hotspot-detect.html`、`/connecttest.txt` 或任意域名下的路径）返回 `302` 跳转到 `http://<热点IP>/`；`/api/*` 接口、已知旧接口和 `POST` 请求保持原有行为。HTTP 端口不是 80 时，跳转地址会带端口。<br>
When AP mode is active and `CAPTIVE_PORTAL = True`, the board listens for DNS on UDP 53 alongside the HTTP service. Every IPv4 `A` query resolves to the hotspot address (default `192.168.4.1`); other query types receive an empty NOERROR response so clients fall back to IPv4. Unmatched HTTP GET paths—such as `/generate_204`, `/hotspot-detect.html`, `/connecttest.txt` or any path on another domain—return a `302` redirect to `http://<hotspot-IP>/`. `/api/*`, known legacy routes and `POST` requests keep their existing behavior. If the HTTP port is not 80, the redirect includes the port.

- **仅热点模式生效。** `STA_SSID` 连接成功后板卡关闭热点并停用劫持，避免影响局域网访问；连接失败回退热点时自动启用。<br>
  **AP mode only.** After `STA_SSID` connects successfully, the board disables the hotspot and hijacking so LAN access is unaffected. The portal starts automatically when the board falls back to AP.
- **手机自动弹出。** 支持强制门户的手机或电脑在加入热点后会自动打开控制页。部分系统只显示“需登录网络”或不会自动弹出，此时手动打开 `http://192.168.4.1/`；仍无法打开时，先忘记热点再重新连接。浏览器占用 HTTPS 或加密 DNS（DoH）的探测不会被本功能拦截。<br>
  **Automatic popup.** Phones and computers with captive-portal support open the control page after joining. Some systems only show a “sign in to network” notice or do not pop up automatically; open `http://192.168.4.1/` manually in that case. If it still fails, forget and rejoin the hotspot. HTTPS probes and encrypted DNS (DoH) are not intercepted.
- **串口提示。** 启动日志出现 `Captive portal http://...` 和 `Captive portal DNS ...` 表示 DNS 已在 53 端口成功绑定。若显示 `Captive portal DNS unavailable`，通常是端口被占用，手动访问控制页仍可使用。无需自动跳转时可在部署配置中设置 `CAPTIVE_PORTAL = False`。<br>
  **Serial diagnostics.** Startup logs `Captive portal http://...` and `Captive portal DNS ...` mean DNS bound successfully on port 53. If `Captive portal DNS unavailable` appears, the port is usually in use; the control page still works manually. Set `CAPTIVE_PORTAL = False` in the deployment config when automatic redirection is unnecessary.
- **安全边界。** 劫持只在热点内生效，不会把请求转发到外网；它改变了 DNS 和未知 HTTP 路径的响应，因此**默认热点密码仍然必须更换**，并只在可信环境使用。<br>
  **Security boundary.** Hijacking is local to the hotspot and never forwards requests to the internet. It changes DNS and unknown HTTP responses, so **changing the default hotspot password remains mandatory** and the board should only be used in a trusted environment.

## 3. 上传和启动 / Upload and boot

以下命令适用于已装 MicroPython 的开发板。把 `COM3` 换成实际 REPL 串口，Linux 上可能为 `/dev/ttyACM0`。先确认设备、备份同名文件和动作，断开实物舵机电源。上传会覆盖同名文件。**只复制部署目录中的文件到板卡根目录**，让 `main.py` 位于根目录。<br>
These commands assume a board with MicroPython installed. Replace `COM3` with the actual REPL port, such as `/dev/ttyACM0` on Linux. Check the device, back up existing files and actions, and disconnect servo power. Upload overwrites matching files. **Copy the contents of the deployment folder to the board root** so `main.py` is at the root.

先列出串口并查看板上文件。若需保留原配置，请从下方上传命令中去掉 `board_config.py`。<br>
List ports and inspect the files on the board first. To preserve existing settings, omit `board_config.py` from the upload command.

```sh
python -m mpremote connect list
python -m mpremote connect COM3 fs ls :
```

**字节码部署**时，在仓库根目录执行以下命令。<br>
**For a bytecode deployment**, run these commands from the repository root.

```sh
cd build/mpy
python -m mpremote connect COM3 fs cp board_config.py main.py portal.mpy readout.py index.html action_core.mpy controller.mpy LX225BusServo_mi.mpy microdot.mpy sim_uart.mpy store.mpy LICENSE Microdot-LICENSE.txt : + reset
```

**源码部署**时，改在 `src/mpy/` 的工作副本或 `build-source/mpy/` 中执行下面的命令。两种方式任选一种。<br>
**For source deployment**, run this command from a working copy of `src/mpy/` or from `build-source/mpy/`. Choose one format per board.

```sh
python -m mpremote connect COM3 fs cp board_config.py main.py portal.py readout.py index.html action_core.py controller.py LX225BusServo_mi.py microdot.py sim_uart.py store.py LICENSE Microdot-LICENSE.txt : + reset
```

**升级已有板卡**时，`board_config.py` 中保留了实板引脚、模拟开关和热点密码，上传列表应去掉 `board_config.py`；新版必须同时上传 `portal.mpy`（源码部署为 `portal.py`）与新的 `main.py`、`index.html`，否则启动会因缺少模块失败。缺少 `CAPTIVE_PORTAL` 的旧配置按默认开启处理。<br>
**When upgrading an existing board**, `board_config.py` holds the deployed pins, simulation flag and hotspot password, so omit it from the upload list. New versions must include `portal.mpy` (`portal.py` for source deployment) together with the new `main.py` and `index.html`, or startup fails on the missing module. Older configs without `CAPTIVE_PORTAL` enable the portal by default.

## 4. 更换热点密码 / Change the hotspot password

1. 保持舵机断电。打开部署目录中的 `board_config.py`，将 `AP_PASSWORD` 改为自己的密码，建议使用 8–63 个可打印 ASCII 字符。保留其他设置。<br>
   Keep servo power disconnected. Edit `AP_PASSWORD` in the deployment copy of `board_config.py`. Use a private password of 8–63 printable ASCII characters and keep the other settings intact.
2. 将修改后的 `board_config.py` 上传到板卡根目录，重启板卡。固定密码优先于 `.ap-key`，无需删除该文件。<br>
   Upload the edited `board_config.py` to the board’s root directory and restart the board. A fixed password takes priority over `.ap-key`, so you can leave that file in place.
3. 用新密码重新连接热点，确认可以打开控制页面。若手机仍使用旧密码，请先忘记该网络再连接。<br>
   Rejoin the hotspot with the new password and check that the control page opens. If your phone still uses the old password, forget the network and reconnect.

重新构建会保留已有的部署配置。旧板卡如需恢复模拟试用的默认密码，可按以上步骤将 `AP_PASSWORD` 设为 `'12345678'`。<br>
Rebuilding preserves existing deployment settings. To restore the default password for simulator use on an older board, follow the steps above with `AP_PASSWORD` set to `'12345678'`.

仅当 `AP_PASSWORD = ''` 时，下列命令读到的才是当前随机密码。请在板卡空闲时运行，`mpremote` 会中断程序并复位板卡。<br>
The command below shows the active random password only when `AP_PASSWORD = ''`. Run it while the board is idle because `mpremote` interrupts the program and resets the board.

```sh
python -m mpremote connect COM3 fs cat :.ap-key + reset
```
