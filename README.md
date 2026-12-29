# OpenServoRobot

by 洋洋柚

用 Windows、Linux 电脑或手机控制 LX-225 总线舵机，逐帧录制姿态、编排位置和速度、保存并回放动作。Python 桌面端与 MicroPython 板卡端共用一套离线网页，界面可在中文和 English 之间切换。<br>
Control LX-225 bus servos from Windows, Linux or a phone. Teach poses, combine position and speed commands, then save and replay sequences. The Python desktop app and MicroPython board share one offline web interface with a Chinese / English language switch.

## 使用导航 / Start here

| 要做什么<br>Task | 从哪里开始<br>Guide |
| --- | --- |
| 在 Windows 或 Linux 上运行<br>Run on Windows or Linux | [桌面安装、启动与串口选择 / Desktop setup and ports](docs/desktop.md) |
| 用手机连接 ESP32-C3<br>Connect to an ESP32-C3 | [源码部署、字节码构建与热点密码 / Board setup, bytecode and Wi-Fi](docs/board.md) |
| 录制和编辑动作<br>Teach and edit motions | [逐帧示教、回放与 JSON 格式 / Teaching and file format](docs/actions.md) |
| 连接真实舵机<br>Connect hardware | [供电、接线与停止保护 / Wiring and safety](docs/hardware.md) |
| 从其他程序调用<br>Integrate a client | [HTTP 接口与调用示例 / API and examples](docs/API.md) |
| 查看实测范围<br>Check test coverage | [测试结果与复测步骤 / Results and reproduction](docs/TESTING.md) |

## 板卡快速连接 / Board quick start

使用[默认配置](src/mpy/board_config.py)时，连接热点 **`OpenServo`**，输入密码 **`12345678`**。板卡热点默认启用强制门户：DNS 指向板卡，未匹配的 HTTP 地址自动跳转到控制页；若手机没有自动弹出，请手动打开 [http://192.168.4.1/](http://192.168.4.1/)。可用 `CAPTIVE_PORTAL = False` 关闭，详见[板卡指南](docs/board.md)。<br>
With the [default settings](src/mpy/board_config.py), join **`OpenServo`** with password **`12345678`**. The hotspot enables a captive portal by default: DNS points to the board and unmatched HTTP requests redirect to the control page. If your phone does not open it automatically, visit [http://192.168.4.1/](http://192.168.4.1/). Set `CAPTIVE_PORTAL = False` to disable it; see the [board guide](docs/board.md).

**接入真实舵机后，建议在首次给舵机通电前自行更换默认热点密码。** 默认密码公开，其他人连入热点后也能启动动作。更换方法见[板卡指南第 4 节](docs/board.md)。<br>
**Once you connect physical servos, we recommend changing the default hotspot password before powering them on.** The password is public, and anyone who joins the hotspot can start a motion sequence. See [section 4 of the board guide](docs/board.md).

## 桌面快速试用 / Desktop quick start

先按[桌面指南](docs/desktop.md)安装依赖。在 [src/desktop/](src/desktop/) 中运行对应命令。只复制这个文件夹也能启动，两个脚本都自动打开浏览器。<br>
[Install the desktop dependencies](docs/desktop.md), then run the command for your system inside [src/desktop/](src/desktop/). You can also use a standalone copy of that folder. Both launchers open the browser.

| 系统<br>System | 启动脚本<br>Launcher | 连接模拟器<br>Start in simulation |
| --- | --- | --- |
| Windows | [start.cmd](src/desktop/start.cmd) | `.\start.cmd --simulate` |
| Linux | [start.sh](src/desktop/start.sh) | `./start.sh --simulate` |

打开[控制台](http://127.0.0.1:5000/)，确认显示“模拟 · 已连接”。在“动作”中导入[位置示例](examples/position.json)或[混合示例](examples/mixed.json)，点击“播放草稿”。<br>
Open the [console](http://127.0.0.1:5000/) and check that the simulator is connected. In Actions, import the [position example](examples/position.json) or [mixed example](examples/mixed.json), then press Play draft.

<img src="docs/images/desktop.png" width="600" alt="桌面模拟器中的位置和速度动作 / Position and speed commands in the desktop simulator">

**实物接线前请先阅读[安全说明](docs/hardware.md)。** 运动测试使用模拟总线。<br>
**Read the [safety guide](docs/hardware.md) before wiring servos.** Motion tests used a simulated bus.

## 开发导航 / Source map

| 目录<br>Directory | 主要内容<br>Contents |
| --- | --- |
| [src/desktop/](src/desktop/) | Windows 和 Linux 启动脚本、[桌面服务](src/desktop/desktop.py)、[依赖清单](src/desktop/requirements.txt)、共用模块和网页副本。<br>Windows and Linux launchers, [desktop server](src/desktop/desktop.py), [dependencies](src/desktop/requirements.txt) and local copies of the modules and UI. |
| [src/mpy/](src/mpy/) | [板卡入口](src/mpy/main.py)、[配置](src/mpy/board_config.py)、共用模块和网页副本、Microdot 及许可。<br>[Board entry point](src/mpy/main.py), [settings](src/mpy/board_config.py), local modules and UI, Microdot and licenses. |
| [src/shared/](src/shared/) | 共用模块原件，包括[驱动](src/shared/LX225BusServo_mi.py)、[播放器](src/shared/action_core.py)、[控制器](src/shared/controller.py)和[存储](src/shared/store.py)。<br>Original modules for the [driver](src/shared/LX225BusServo_mi.py), [player](src/shared/action_core.py), [controller](src/shared/controller.py) and [storage](src/shared/store.py). |
| [src/web/](src/web/) | [离线网页原件 / Original offline UI](src/web/index.html) |
| [examples/](examples/) | [示例动作 / Examples](examples/) · [六份原始动作 / Legacy sequences](examples/legacy/) |
| [tools/](tools/) | [同步副本、检查一致性与构建 / Sync, verify and build](tools/build.py) |
| [tests/](tests/) | [单元测试 / Unit tests](tests/) · [网页与设备联调 / Integration tests](tests/integration/) |
| [vendor/](vendor/) | [Microdot 核心与许可 / Microdot and license](vendor/microdot/) |

两端运行时读取各自目录中的文件。要修改共用功能，请编辑 `src/shared/` 或 `src/web/` 中的原件，再从仓库根目录执行以下命令。`--sync` 会覆盖两端的共用副本，保留平台入口、启动脚本和板卡配置。`--check` 只检查差异。<br>
Each platform runs from its own files. Edit shared code in `src/shared/` or the UI in `src/web/`, then run these commands from the repository root. `--sync` replaces the distributed copies and leaves platform entry points, launchers and board settings intact. `--check` only reports differences.

```sh
python tools/build.py --sync
python tools/build.py --check
```

[构建脚本](tools/build.py)从外层原件生成 `build/py/` 和 `build/mpy/`。在仓库内运行桌面端时，用户动作保存在根目录 `actions/`。Git 忽略构建目录和用户动作。<br>
The [build script](tools/build.py) uses the originals to create `build/py/` and `build/mpy/`. Running the desktop app in the repository saves recordings in the top-level `actions/` folder. Git ignores builds and user recordings.

## 许可 / License

[GNU GPL v3](LICENSE) 允许商用、修改和再分发。分发时须遵守 GPLv3 的许可和对应源码要求，并保留 [Microdot 的 MIT 声明](vendor/microdot/LICENSE)。<br>
[GNU GPL v3](LICENSE) allows commercial use, modification and redistribution. When distributing, follow GPLv3 licensing and corresponding-source requirements and keep the [Microdot MIT notice](vendor/microdot/LICENSE).
