# v0.2 验收记录 / Validation notes

[项目首页 / Home](../README.md) · [桌面安装 / Desktop setup](desktop.md) · [HTTP API](API.md) · [联调脚本 / Integration tests](../tests/integration/)

**2026-12-29** · 本轮原有修复和界面增强，以及新增的网页中 / English 切换和 ESP32 热点强制门户在 Windows 11、隔离 Ubuntu 环境及连接的 ESP32-S3 上复测。自动化运动测试使用模拟总线；ESP32-S3 保留真实 UART1 配置并完成热点门户的板端回环验证，此前用户手动完成 LX-225 实机验收，全部通过。用户随后用手机手动验证热点自动跳转和中 / EN 语言切换，全部通过。<br>
**2026-12-29** · The earlier fixes and UI enhancements, plus the new Chinese / English switch and ESP32 AP captive portal, were retested on Windows 11, an isolated Ubuntu environment and the connected ESP32-S3. Automated motion tests used `SimUART`. The ESP32-S3 kept its real UART1 configuration and passed loopback checks of the captive portal; the earlier physical LX-225 validation was completed manually by the user and passed. The user then manually verified automatic captive-portal redirection on a phone and the Chinese / English switch; all manual checks passed.

## 环境 / Environment

| 对象<br>Target | 本次组合<br>Test configuration |
| --- | --- |
| Windows 桌面端<br>Windows desktop | Windows 11，CPython 3.12.3，Flask 3.0.3，pySerial 3.5。下文桌面耗时均来自 Windows。<br>Windows 11, CPython 3.12.3, Flask 3.0.3 and pySerial 3.5. Desktop timings below are from Windows. |
| Linux 桌面端<br>Linux desktop | WSL2 中的 Ubuntu 20.04，CPython 3.8.10，Flask 3.0.3，pySerial 3.5。验证命令行启动和本机 HTTP 模拟操作，未验证原生 Linux 图形桌面和实物串口。<br>Ubuntu 20.04 on WSL2, CPython 3.8.10, Flask 3.0.3 and pySerial 3.5. Tests covered shell launch and local HTTP simulation. Native Linux GUI and physical serial access remain untested. |
| 本轮 ESP32-S3 模拟验收<br>ESP32-S3 simulation | 原生 USB `COM19`，160 MHz，MicroPython 1.24.1，`mpy-cross` 1.24.1（mpy v6.3），Microdot 2.3.5。12 个部署文件逐个 SHA-256 一致，`SIMULATE=True` 时验证板端控制器和回环 HTTP。<br>Native USB `COM19`, 160 MHz, MicroPython 1.24.1, `mpy-cross` 1.24.1 (mpy v6.3), Microdot 2.3.5. SHA-256 matched all 12 files. Verified the board controller and loopback HTTP with `SIMULATE=True`. |
| ESP32-S3 实机验收<br>ESP32-S3 hardware | CH340K `COM20` 调试口，MicroPython 1.24.1；舵机总线为真实 UART1，实际 SoC 引脚 **GPIO17 TX / GPIO18 RX**，115200，`SIMULATE=False`。上下拉、低电平连通和 UART 回环排查确认排针标识与 SoC 编号不一致。只读扫描读到 ID 1、2：模式 0、速度 0、未锁定，位置约 252/251，电压约 5.5 V，温度 31 ℃。用户手动完成全部实机测试并通过。<br>CH340K `COM20` console, MicroPython 1.24.1 and real UART1 on actual SoC pins **GPIO17 TX / GPIO18 RX** at 115200 with `SIMULATE=False`. Pull, low-drive continuity and UART loopback checks confirmed header markings did not match SoC GPIO numbers. Read-only scans found IDs 1 and 2: mode 0, speed 0, unlocked, positions about 252/251, voltage about 5.5 V and temperature 31 °C. The user manually completed all hardware tests successfully. |
| 板卡<br>Board | ESP32-C3，160 MHz，MicroPython 1.24.0，`mpy-cross` 1.24.0.post2，Microdot 2.3.5，板载加密热点。前期验收数据。<br>Earlier ESP32-C3 bench at 160 MHz, MicroPython 1.24.0, `mpy-cross` 1.24.0.post2, Microdot 2.3.5 and encrypted AP. |
| 浏览器<br>Browser | Edge 158，Playwright 1.66.1。桌面 1400 × 950，手机模拟视口 390 × 844，离线窄屏 320 × 680。未使用实体手机。<br>Edge 158 with Playwright 1.66.1. Desktop at 1400 × 950, an emulated mobile viewport at 390 × 844 and a narrow offline viewport at 320 × 680. No physical phone was tested. |
| 前期 ESP32-C3 接口<br>Earlier ESP32-C3 interface | UART1，TX GPIO7 / RX GPIO8，115200 波特。配置仅在 RAM 中临时切到真机，查询 ID 0–31，返回空列表，随后释放 UART。<br>UART1, TX GPIO7 / RX GPIO8 at 115200 baud. Hardware mode was enabled in RAM for a read-only scan of IDs 0–31. No devices were found and the UART was released. |

## 结果 / Results

| 项目<br>Check | 实测结果<br>Observed result |
| --- | --- |
| 自动化回归<br>Automated regression | Windows 和 Linux 各通过 58 项，覆盖原有驱动、动作、批量位置预检与下发、未锁定拒绝录制、锁定实测目标写入、未锁定“全部移动”先下发目标再自动上力锁定、上传和回滚、控制器冲突、模拟适配器断线后重新打开、串口描述、过期指令、请求限制、共用副本及启动脚本；新增 7 项热点门户测试（DNS 应答格式、非 A 查询、异常包、真实 UDP 查询及 HTTP 重定向路由）和 2 项界面词典、语言持久化一致性测试。<br>All 58 tests passed on both Windows and Linux. Existing coverage includes the driver, motion, batch position preflight and sends, rejection of unlocked capture, measured-target writes on lock, unlocked Move all sending requested targets before enabling torque automatically, uploads and rollback, controller conflicts, reopening after a simulated adapter disconnect, serial descriptions, stale commands, request limits, source copies and launchers. New tests cover the captive portal (DNS reply format, non-A queries, malformed packets, real UDP queries and HTTP redirect routing) and UI dictionary/language-persistence consistency. |
| 实时控制与界面<br>Live controls and UI | Edge 158 / Playwright 实测未锁定录制提示并保持原草稿、手动摆姿后单独锁定刷新实测目标、未锁定修改目标后直接“全部移动”按新目标移动并自动锁定、可修改的下发间隔与输入停顿实际改变调度、录制自动补发并等待设定运动时间后读取实际位置、电压温度位置自动刷新、端口“COM 号 · 描述”显示，以及 800、390、320 像素宽度下四张卡片全部可见且无横向溢出。原有桌面和手机视口的示教、编辑、保存、回放和草稿恢复也通过。新增验证“中 / EN”切换：静态与动态文字、标题、ARIA 标签和按钮同步更新，刷新后保持选择，切到英文后当前界面可见文字无未翻译中文（语言按钮的“中”除外），320 像素下页头不截断按钮；切回中文后状态保持。<br>Edge 158 / Playwright verified the unlocked-capture prompt preserving the draft, live-angle refresh and measured target on separate Lock, Move all from unlocked servos moving to the edited goals before auto-locking, editable send interval/input wait affecting scheduling, capture flushing and waiting the requested motion time before reading actual positions, automatic voltage/temperature/position refresh, “COM name · description” labels, and all four panels visible without horizontal overflow at widths 800, 390 and 320 px. Existing desktop and mobile-viewport teaching, editing, saving, playback and draft recovery also passed. New checks covered the “中 / EN” switch: static and dynamic text, title, ARIA labels and buttons update together, the choice persists after reload, visible English text contains no untranslated Chinese (apart from the “中” language button), header controls do not clip at 320 px, and switching back preserves state. |
| 本轮板端调试<br>Board checks | 模拟阶段在 ESP32-S3 原生 USB `COM19` 验证：12 个文件 SHA-256 一致，板上 `Controller` 通过扫描、未锁定拒绝录制、未锁定两台“全部移动”先下发设定目标再自动上力锁定、随后读数与采集，回环 HTTP 返回完整 98835 字节网页，软复位自动启动模拟模式 `OpenServo`。随后在真实 UART1、GPIO17/18 上完成只读扫描并识别 ID 1、2，实板配置为 `SIMULATE=False`、`UART_TX=17`、`UART_RX=18`；用户手动验收全部通过。<br>During the simulation phase, ESP32-S3 on native USB `COM19` matched all 12 SHA-256 values. On-board `Controller` passed scan, unlocked capture rejection, unlocked two-servo Move all sending requested goals before automatic torque on/lock, readback and capture. Loopback HTTP returned the complete 98835-byte UI, and soft reset auto-started `OpenServo` in simulation. Real UART1 on GPIO17/18 then passed read-only scans identifying IDs 1 and 2. The physical board uses `SIMULATE=False`, `UART_TX=17`, `UART_RX=18`; the user’s manual hardware validation passed completely. |
| 热点自动跳转与双语网页<br>Captive portal and bilingual UI | 在连接的 ESP32-S3（CH340K `COM20`，MicroPython 1.24.1）上保留实板 `board_config.py`（`SIMULATE=False`、`UART_TX=17`、`UART_RX=18`）不变，更新后的 10 个程序与网页文件 SHA-256 全部与 `build/mpy/` 一致。软复位启动日志依次出现 `AP OpenServo password 12345678`、`OpenServoRobot http://192.168.4.1:80/`、`Captive portal http://192.168.4.1/` 和 `Captive portal DNS 192.168.4.1`，绑定 53 端口成功，空闲堆约 100–107 KB。板端 REPL 回环脚本通过：DNS 查询应答 45 字节并返回 `192.168.4.1`；`GET /generate_204` 返回 `HTTP/1.0 302` 且含 `Location: http://192.168.4.1/`、`Cache-Control: no-store`；`GET /api/status` 返回 200 且不跳转；完整 138169 字节双语网页流式返回，SHA-256 与构建文件一致（`9206d75a…`）。用户随后用手机手动验证：加入热点后自动跳转到控制页，中 / EN 切换正常，手动测试全部通过。<br>On the connected ESP32-S3 (CH340K `COM20`, MicroPython 1.24.1) the deployed `board_config.py` (`SIMULATE=False`, `UART_TX=17`, `UART_RX=18`) was left untouched, and all 10 updated program and UI files matched `build/mpy/` by SHA-256. Soft-reset logs showed `AP OpenServo password 12345678`, `OpenServoRobot http://192.168.4.1:80/`, `Captive portal http://192.168.4.1/` and `Captive portal DNS 192.168.4.1`, confirming port 53 bound; free heap was about 100–107 KB. A board REPL loopback script passed: DNS answered a 45-byte query with `192.168.4.1`; `GET /generate_204` returned `HTTP/1.0 302` with `Location: http://192.168.4.1/` and `Cache-Control: no-store`; `GET /api/status` returned 200 without redirecting; and the complete 138169-byte bilingual page streamed with the same SHA-256 as the build (`9206d75a…`). The user then manually verified on a phone that joining the hotspot automatically redirects to the control page and that the Chinese / English switch works; all manual checks passed. |
| 独立运行<br>Standalone launch | 从其他工作目录分别运行 [start.cmd](../src/desktop/start.cmd) 和 [start.sh](../src/desktop/start.sh)，并单独复制桌面目录到含中文、空格和 `&` 的路径。验证首页、模拟连接及扫描。两端还完成了录制、混合回放、点动超时、分块上传、暂停、继续和停止。<br>Launched [start.cmd](../src/desktop/start.cmd) and [start.sh](../src/desktop/start.sh) from other working directories. A standalone desktop copy in a path containing Chinese text, spaces and `&` served the UI, connected to the simulator and scanned IDs. Both systems also passed capture, mixed playback, jog timeout, chunk upload, pause, resume and stop tests. |
| 协议<br>Protocol | 验证回显与无回显、分包、噪声、错误校验和、超时、ID 0、位置 0、速度 ±1000。ID 1 的 −100 速度包为 `55 55 01 07 1d 01 00 9c ff 3e`。<br>Covered echo on/off, fragmented input, noise, invalid checksums, timeouts, ID and position zero, and ±1000 speeds. The hex frame shown commands −100 on ID 1. |
| 网页示教<br>Browser teaching | 两端录到位置 0 和速度 −100。采集中故意改变 2 号模式，后端拒绝该帧，原草稿保持不变。随后录到位置 640 和速度 45，完成编辑、复制、排序、保存、导出、暂停、继续、停止、刷新恢复。<br>Both clients captured position 0 and speed −100. A forced mode mismatch on ID 2 rejected the next capture without changing the draft. Then position 640 and speed 45 were recorded. Editing, copying, reordering, saving, exporting, pausing, resuming, stopping and draft recovery passed. |
| 文件互传<br>File exchange | 双向上传另一端浏览器导出的 406 字节文件，下载逐字节一致，逐帧回放后位置与零速符合预期。两份随附示例在两端通过相同检查。<br>Both platforms accepted the other browser's 406-byte export. Downloads were byte-identical. Playback ended at the expected pose and zero motor setting. Both example files passed the same checks on both platforms. |
| 旧接口<br>Legacy API | 两端都能按中文文件名等待至完成，长动作中途停止返回 409。损坏上传保留旧文件，按名加载失败后执行全部被拒绝。<br>Both platforms waited for completion by Chinese filename and returned 409 on interruption. Bad uploads preserved the old file. Execute-all was rejected after a failed named load. |
| 同步预载<br>Sync preload | 在模拟器注入丢失的预载写入或回读、残余目标和预载中途停止，均无广播启动包。覆盖完整目标后能再次启动。<br>Injected lost preload writes, lost readbacks, a stale target and cancellation during preload. No broadcast launch occurred in these cases. A complete replacement preload launched successfully. |
| 部署和重启<br>Deployment and restart | 板上 12 个程序及许可文件与构建文件 SHA-256 全部一致。软复位后 3 帧正式文件保留，临时草稿已清理。执行 `mpremote reset` 后 `main.py` 自动启动，状态为 `idle`、`simulated=true`、`selected=false`。未实测物理断电冷启。<br>SHA-256 matched all 12 deployment files. A saved three-frame file survived a soft reset and the temporary draft was cleared. After `mpremote reset`, `main.py` served the UI automatically with the idle simulation state shown above. A physical power cycle remains untested. |

### 旧版动作 / Legacy sequences

可控时钟下比对了 6 个原始文件的 57 帧、554 条位置指令，顺序、目标和时长全部一致。下表是另一次真实 HTTP 回放实测，包含播放预检、下发、等待、网络和 250 ms 状态轮询。已核实每个文件的最终姿态。<br>
A controlled clock verified the order, target and duration of 554 position commands across 57 frames in six original files. The separate HTTP run below includes preflight, command dispatch, motion timing, network overhead and status polling every 250 ms. The final pose was checked after every file.

| 文件<br>File | 帧 / 位置指令<br>Frames / targets | 设定时长<br>Nominal | 桌面总耗时<br>Desktop total | C3 预检响应<br>C3 start response | C3 总耗时<br>C3 total |
| --- | ---: | ---: | ---: | ---: | ---: |
| `json_test.json` | 2 / 4 | 2.50 s | 2.66 s | 0.22 s | 3.14 s |
| `俯卧撑——倒下，左单手.json` | 14 / 140 | 14 s | 14.10 s | 1.12 s | 16.92 s |
| `前翻滚.json` | 10 / 100 | 10 s | 10.29 s | 0.83 s | 12.10 s |
| `双手俯卧撑——起立.json` | 11 / 110 | 11 s | 11.06 s | 0.90 s | 13.33 s |
| `右侧翻.json` | 6 / 60 | 6 s | 6.05 s | 0.57 s | 7.56 s |
| `右手俯卧撑.json` | 14 / 140 | 14 s | 14.16 s | 1.09 s | 17.09 s |

Windows 上原先每次下发后等待 1 ms 的线程事件，实际平均等待约 15.5 ms。改为逐台下发间让出执行、仅在定时阶段睡眠后，两条 14 秒动作从 21.46 / 21.65 秒缩短至 14.10 / 14.16 秒。板端会为较小的动作保留紧凑副本，超过约 8 KiB 缓存预算后改为逐帧读取。<br>
A requested 1 ms event wait on Windows took about 15.5 ms on average. Yielding between commands and sleeping during timed phases reduced the two 14-second runs from 21.46 / 21.65 seconds to 14.10 / 14.16 seconds. The controller caches small validated sequences compactly and streams larger ones above an approximate 8 KiB cache budget.

### 停止与大文件 / Stop and large-file behavior

| 工况<br>Scenario | 结果<br>Result |
| --- | --- |
| 5 秒混合帧，暂停、继续后停止<br>5 s mixed frame, stop after pause and resume | HTTP 停止确认耗时，桌面 2.6 ms，C3 163.8 ms。<br>HTTP stop acknowledgement took 2.6 ms on desktop and 163.8 ms on the C3. |
| 10 台电机，8 ms 帧，99 次循环中断<br>Ten motors, 8 ms frames, interrupt during 99 repeats | 桌面 2.4 ms，C3 158.6 ms。停止后读回十台速度均为 0，恢复位置模式。8 ms 是请求的帧时间。<br>Desktop 2.4 ms, C3 158.6 ms. All ten motors read back zero after stop and were restored to position mode. The 8 ms figure is the requested duration. |
| C3 首个零速包<br>First C3 zero command | 五次从 `Controller.dispatch` 入口到模拟 UART 首个 `0x1D` 零速写入，依次为 2443、2089、1911、1900、1896 μs，中位数 1911 μs。对应 HTTP 往返中位数 146.2 ms。<br>Five runs measured entry to `Controller.dispatch` through the first simulated UART zero write. Median dispatch time was 1911 μs and median HTTP round trip was 146.2 ms. |
| C3 大文件<br>Large C3 upload | 249413 字节、4300 帧。上传 14.26 秒，首次校验 35.74 秒，采样最低空闲堆 27632 字节。上传校验与播放预检均可查看进度。<br>249413 bytes and 4300 frames. Upload took 14.26 s and initial validation took 35.74 s. Minimum sampled free heap was 27632 bytes. Both validation passes exposed progress. |
| 校验取消<br>Cancel validation | 对 500 帧上传在第 58 帧采样后停止，对 4300 帧播放预检在第 56 帧采样后停止。停止请求分别耗时 519.5 / 498.4 ms，原请求返回 409，未开始播放。<br>Stopped a 500-frame upload check after observing frame 58 and the 4300-frame playback preflight after observing frame 56. Stop acknowledgements took 519.5 / 498.4 ms. Both original requests returned 409 before playback. |

以上均为本次台架观测。网络往返、控制器下发、舵机收到命令和负载实际停转是不同的时间点。堆采样间隔可能漏掉更低瞬时值。大文件完成了整份校验和预检取消，未连续播放全部 4300 帧。<br>
These are bench observations. HTTP latency, command dispatch, receipt by the actuator and physical stopping are separate events. Heap sampling can miss lower instantaneous values. The large-file test covered complete validation and preflight cancellation. It did not run all 4300 frames to completion.

## 复测 / Reproduction

按[桌面指南](desktop.md)安装依赖后，在仓库根目录使用相同的 Python 环境。若按指南创建了虚拟环境，在每个终端先执行 `src\desktop\.venv\Scripts\activate.bat`（Windows 命令提示符）或 `. src/desktop/.venv/bin/activate`（Linux）。<br>
Install the [desktop dependencies](desktop.md) and use the same Python environment at the repository root. If you created the virtual environment in that guide, start each terminal with `src\desktop\.venv\Scripts\activate.bat` (Windows Command Prompt) or `. src/desktop/.venv/bin/activate` (Linux).

回归测试直接使用[六份原始动作](../examples/legacy/)。HTTP 和浏览器脚本会改动模拟状态和临时草稿。请使用空闲的专用模拟器，每个实例串行执行，禁止连接实物。<br>
Regression tests use the [six original sequences](../examples/legacy/). HTTP and browser scripts change simulated state and the temporary draft. Use an isolated simulator with no other operators, run one script at a time per instance and keep hardware disconnected.

```sh
python tools/build.py --check
python -B -m unittest discover -s tests -q
python -m pip install requests playwright
python -c "from pathlib import Path; Path('build/test-actions').mkdir(parents=True, exist_ok=True)"
python src/desktop/desktop.py --simulate --port 18532 --directory build/test-actions
```

保持服务运行，在另一终端执行下列命令。浏览器脚本默认调用已安装的 Edge，输出目录必须是新目录。没有 Edge 时可安装 Playwright Chromium 并附加 `--channel chromium`。请按实际地址替换板卡 URL。<br>
Leave the server running and use another terminal for the scripts that take a URL. Browser tests default to an installed Edge browser and require fresh output folders. Alternatively install Playwright Chromium and add `--channel chromium`. Substitute the actual board URL where needed. `ui_features.py` starts its own isolated local simulator and takes only a fresh output folder; run it on Windows or Linux with a graphical browser installed, never against the board.

```sh
python tests/integration/ui_features.py build/test-ui-features
python tests/integration/bench.py http://127.0.0.1:18532
python tests/integration/legacy_samples.py http://127.0.0.1:18532
python tests/integration/browser.py http://127.0.0.1:18532 build/test-py
python tests/integration/bench.py http://192.168.4.1
python tests/integration/legacy_samples.py http://192.168.4.1
python tests/integration/browser.py http://192.168.4.1 build/test-mpy --mobile
python tests/integration/exchange.py http://127.0.0.1:18532 build/test-mpy/export.json
python tests/integration/exchange.py http://192.168.4.1 build/test-py/export.json
python tests/integration/stress.py http://192.168.4.1
```

可选计时测试在 RAM 内临时包装模拟 UART，复位即可恢复。仅在已部署模拟模式的空闲测试板运行。把 `COM3` 换成实际 REPL 端口。若复位后热点仍显示连接但网页无响应，请用测试设备重新关联热点。<br>
The optional timing test wraps the simulated UART in RAM until reset. Use an idle board running the simulation build. Replace `COM3` with the actual REPL port. Rejoin the test AP if a reset leaves Wi-Fi connected with an unresponsive page.

```sh
python -m mpremote connect COM3 soft-reset run --no-follow tests/integration/trace_stop_mpy.py
python tests/integration/stop_latency.py http://192.168.4.1
python -m mpremote connect COM3 reset
```

## 接入 LX-225 后 / Once an LX-225 is available

1. 确认半双工适配器、供电、共地和物理断电手段。先接一台空载舵机，读取 ID、模式、位置、电压、温度和加载状态，记录是否收到回显。<br>
   Verify the half-duplex adapter, supply, common ground and physical cutoff. Start with one unloaded unit. Check ID, mode, position, voltage, temperature, torque state and echo behavior.
2. 托稳机构，先检查锁定、卸力及小范围位置移动。验证 `0x0C` 的保持效果和断线处置。<br>
   Support the mechanism. Check torque enable, release and small position moves. Verify `0x0C` holding behavior and how to handle a lost link.
3. 在无机械干涉的电机工位，先确认切模式时为零速，再测试短时低速正反转、松手、心跳丢失、暂停、停止及切回位置。对照 `0x1E` 和实际轴运动。<br>
   On an unobstructed motor bench, verify zero on entry. Check brief low speeds in both directions, release, lost renewals, pause, stop and transition back to position. Compare `0x1E` with actual shaft motion.
4. 最后验证多舵机混合帧、单机改 ID、同步预载和中断。物理断电重启、其他 ESP32 系列和 ESP8266/8285 的内存及稳定性仍需另测。<br>
   Then test mixed frames, isolated ID changes, synchronized preload and interruption. Physical power cycles, other ESP32 variants and ESP8266/8285 memory and stability still need separate checks.

参考资料 / References · [LX-225](https://www.hiwonder.com/products/lx-225) · [Hiwonder 总线协议 / Bus protocol](https://wiki.hiwonder.com/projects/ROS-Robot-Control-Board/en/latest/docs/3_RosRobot_Controller_Program_Analysis.html#_3-8-rrc-bus-servo-control-and-source-code-analysis) · [预载指令表 / Preload commands](https://engineering.purdue.edu/477grp4/Team/journal/img%20-%20Juho/week7/servo%20bus%20protocol.pdf)
