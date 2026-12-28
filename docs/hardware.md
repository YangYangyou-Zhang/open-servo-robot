# 接线与停止保护 / Wiring and stopping limits

[项目首页 / Home](../README.md) · [只读诊断 / Read-only diagnostics](../src/shared/readout.py) · [板卡配置 / Board configuration](board.md) · [验收记录 / Tests](TESTING.md)

**首次接入实物前请先断开舵机电源。** 当前的运动测试使用模拟总线，真实 LX-225 仍需空载验证。<br>
**Disconnect servo power before wiring.** Motion tests used a simulated bus. An unloaded bench test with a real LX-225 is still required.

- **供电与接口。** 按 [LX-225 产品规格](https://www.hiwonder.com/products/lx-225)选择独立电源，预留堵转电流并准备物理断电开关。使用兼容的半双工单线总线转接器，共地并核对逻辑电平和收发方向。不要直接并接 TX/RX 或用 ESP 的 3.3 V 引脚给舵机供电。<br>
  **Power and interface.** Size a separate supply to the [LX-225 specifications](https://www.hiwonder.com/products/lx-225), allow for stall current and provide a physical power cutoff. Use a compatible half-duplex single-wire adapter with common ground and appropriate signal levels and direction control. Do not short TX and RX together or power a servo from an ESP 3.3 V pin.
- **只读检查**。先关闭占用该串口的服务，在[桌面目录](../src/desktop/)中使用已安装依赖的 Python 运行 `python readout.py --port COM3 --start 0 --end 31`。Linux 示例为 `.venv/bin/python readout.py --port /dev/ttyUSB0 --start 0 --end 31`。请替换为实际串口，省略 `--port` 则使用模拟器。板端在部署目录运行 `python -m mpremote connect COM3 run readout.py + reset`，沿用板卡配置。诊断脚本仅发送查询指令。<br>
  **Read-only diagnostics**. Close any service using the port. In the [desktop folder](../src/desktop/), use the Python environment with the dependencies installed. Run `python readout.py --port COM3 --start 0 --end 31` on Windows or `.venv/bin/python readout.py --port /dev/ttyUSB0 --start 0 --end 31` on Linux. Substitute the actual port or omit `--port` for simulation. On the board, run `python -m mpremote connect COM3 run readout.py + reset` from the deployment folder to use the board settings. The diagnostic scripts send queries only.
- **停止保护。** 点动每 250 ms 续发，控制器约 900 ms 收不到续发就尝试归零。整段播放独立计时。停止时优先下发电机零速并回读，位置舵机用 `0x0C` 停止，保持加载。若出现“停止未确认”，先确保机械安全并切断驱动电源，再排查接线。断电、断线或控制器失效时，软件无法保证物理停转。<br>
  **Stopping.** Jog messages repeat every 250 ms. The controller attempts zero speed after about 900 ms without a renewal. Sequences have independent timing. Stop prioritizes zero writes and checks motor settings. Position servos receive `0x0C` and remain loaded. If a stop is unconfirmed, secure the mechanism and cut drive power before troubleshooting. Software cannot guarantee a physical stop after a power, bus or controller failure.
- **单机恢复 ID。** 广播地址 254 会影响整条总线。仅在其他舵机已物理断开时使用，勾选确认并输入“确认恢复”。即使扫描也无法排除多台共用同一 ID。<br>
  **ID recovery.** Broadcast ID 254 affects the entire bus. Physically disconnect every other servo, check the confirmation and enter “确认恢复”. A scan cannot rule out several servos sharing one ID.
- **同步启动。** 默认逐台发送。仅对独占且已核对全部 ID 的总线启用同步。位置目标用 `0x07` 预载并经 `0x08` 回读目标和时间，全部一致后才广播 `0x0B`。取消或回读失败时不启动。预载可能残留，请勿由其他主控发送启动。速度指令单独下发。<br>
  **Synchronized start.** Commands normally go out one ID at a time. Enable sync only on an exclusive bus with every ID accounted for. Position targets load via `0x07`. The controller compares each target and duration via `0x08` before broadcasting `0x0B`. Cancellation or failed readback prevents launch. A pending target can remain, so keep other controllers off the bus. Motor commands are sent separately.
- **网络。** 使用板卡热点控制真实舵机时，建议在舵机通电前按[板卡指南第 4 节](board.md)更换默认热点密码。控制页面没有独立登录验证，任何能访问它的人都能启动动作。仅在可信局域网或加密热点使用，禁止公网端口映射。<br>
  **Network.** When controlling physical servos over the board’s hotspot, we recommend changing the default password before powering the servos. See [section 4 of the board guide](board.md). The console has no separate login, so anyone who can reach it can start a motion sequence. Use only a trusted LAN or encrypted hotspot and keep the service off the public internet.
