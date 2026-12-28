# 录制、编排与动作文件 / Teaching, playback and files

[项目首页 / Home](../README.md) · [桌面启动 / Desktop](desktop.md) · [板卡部署 / Board](board.md) · [控制接口 / HTTP API](API.md)

## 动作示例 / Examples

首次体验建议用模拟器。选择“动作” → “导入 JSON”，打开[单舵机位置示例](../examples/position.json)或[位置与速度混合示例](../examples/mixed.json)，再点“播放草稿”。[原始动作](../examples/legacy/)保留六个可导入的旧版文件。<br>
Start in simulation. In Actions, choose Import JSON, open the [position example](../examples/position.json) or the [mixed example](../examples/mixed.json) and press Play draft. The [legacy examples](../examples/legacy/) contain six original sequences.

## 手机示教 / Teaching from a phone

<img src="images/mobile-controls.png" width="240" alt="舵机控制 / Servo controls"> <img src="images/mobile-actions.png" width="240" alt="录制与编排 / Teaching and editing"> <img src="images/mobile-files.png" width="240" alt="设备文件 / Device files">

1. **选择舵机。** 在“舵机”页扫描并勾选本帧要用的 ID。可查看电压、温度、锁定状态、实测位置或回读速度设定。修改 ID 后检查草稿，旧帧会保留原 ID。<br>
   **Select servos.** Scan in “舵机” and check the IDs for this frame. Read voltage, temperature, torque status, measured position or the stored speed setting. Renaming an ID leaves existing frames unchanged, so review the draft.
2. **摆姿。** 锁定后拖动滑块或输入位置，点“移动”或按回车发送。微调键会立即移动。手动摆姿前托稳机构，解锁、摆好、重新锁定，再等运动结束。<br>
   **Set a pose.** With torque enabled, drag the slider or enter a position, then press “移动” (Move) or Enter. Fine adjustment buttons move immediately. For hand teaching, support the mechanism, release torque, pose it, re-enable torque and wait for motion to settle.
3. **设置电机。** 把对应 ID 切换到“速度模式”，输入正负速度。设定值本身不会启动电机。“按住点动”用于试转，松手发送零速。“归零”只把待录制的输入值设为 0。<br>
   **Set a motor.** Select “速度模式” and enter a signed speed. Entering a value does not start the motor. Hold “按住点动” to test, then release to send zero. “归零” sets the draft input to zero.
4. **录制一帧。** 指定动作时间和到位停留，点“录到末尾”“插到帧前”或“覆盖选中帧”。位置模式会重新读轴位置，速度模式记录输入的设定值，电机可以静止。任一必要读数失败或模式变化都会保留原草稿并提示 ID。<br>
   **Capture a frame.** Set motion duration and hold time. Append, insert before the selection or overwrite it. Position servos are sampled again. Motor entries use the entered speed even at standstill. A failed required read or mode mismatch reports the ID and preserves the draft.
5. **编排和播放。** 在“动作”页新建、编辑、复制、移动或删除帧。先试播单帧，再按 1–99 次播放草稿。暂停会停止运动，继续时按剩余时长重新下发。顶部“停止”可中止校验或播放，桌面播放中也可按 Esc。<br>
   **Edit and play.** In “动作”, add, edit, copy, reorder or delete frames. Preview one frame, then play the draft 1–99 times. Pause stops motion. Resume reissues the remaining motion duration. Press “停止” to cancel validation or playback. Esc also stops desktop playback.
6. **保存和互传。** 网页自动保存本浏览器的草稿。点“保存到设备”可写入 `actions/`。点“导出 JSON”保存到手机或电脑，再在另一端导入。文件页的“上传”保留当前草稿，“打开”把文件读入编辑器。重启后正式文件保留，临时草稿清理，无自动播放。<br>
   **Save and transfer.** The browser retains its own draft. “保存到设备” writes to `actions/`. Export JSON to the phone or PC and import it on the other platform. Upload keeps the current browser draft. Open loads a file into the editor. Saved files survive a restart, temporary device drafts are cleared and nothing plays automatically.

直接用浏览器打开 [index.html](../src/web/index.html) 也能离线新建、导入、编辑和导出。浏览器草稿按访问地址隔离，清除站点数据会丢失本地草稿。重要动作请另存 JSON。<br>
Opening [index.html](../src/web/index.html) directly supports offline creation, import, editing and export. Each browser origin has its own draft. Clearing site data can erase it. Keep a JSON backup of important sequences.

## 动作格式 / Sequence format

```json
{
  "metadata": {"controller": "LX225BusServo", "total_actions": 1},
  "actions": [
    {
      "delay": 500,
      "hold_ms": 200,
      "servos": [
        {"id": 1, "mode": 0, "position": 550},
        {"id": 2, "mode": 1, "speed": -100}
      ]
    }
  ]
}
```

| 字段<br>Field | 行为<br>Behavior |
| --- | --- |
| `metadata` / `actions` | UTF-8 JSON。设备要求对象内有非空的 `actions` 数组，按真实帧数校验。网页也接受裸数组，导出时重建元数据和 `export_time`。<br>Use UTF-8 JSON. The device requires an object with a nonempty `actions` array and counts actual frames. The browser also imports bare arrays and rebuilds metadata and `export_time` on export. |
| `delay` / `hold_ms` | 整数毫秒。`delay` 是本帧运动时间 0–30000，非零速度要求至少 1。发完一帧后计时一次，随后速度归零，再额外停留 0–60000，默认 0。<br>Integer milliseconds. `delay` is motion duration from 0 to 30000. Nonzero speed needs at least 1. Timing starts once all frame commands are sent. Motor commands return to zero before the optional 0–60000 hold, which defaults to 0. |
| `servos` / `id` | 每帧至少一台，整数 ID 0–253，同一帧禁止重复。只给参与的 ID 下发目标。<br>At least one servo per frame. Use unique integer IDs 0–253. Only listed IDs receive targets. |
| `mode=0` | `position` 为 0–1000 的整数。v0.1 纯位置文件允许省略 `mode`。0 是合法位置。<br>`position` is an integer from 0 to 1000. Legacy position entries can omit `mode`. Zero is valid. |
| `mode=1` | 必须明确提供整数 `speed`，范围 −1000 到 1000，负值反向，零停止。含 `position` 的速度条目会被拒绝。`0x1E` 回读的是速度设定，单位不等同于 RPM。<br>Supply an integer `speed` from −1000 to 1000. Negative values reverse direction and zero stops. Motor entries containing `position` are rejected. `0x1E` returns the speed command. Measuring shaft RPM requires separate feedback. |

单帧 JSON 最多 4096 字节、512 个值，嵌套深度限制为 12。文件名含 `.json` 最多 96 个 UTF-8 字节，支持常用汉字、字母、数字、空格及 `_-+()（）—，、`。旧版板卡根目录的合法动作可只读访问，同名时优先使用 `actions/`。<br>
Each frame allows 4096 JSON bytes, 512 values and a nesting depth of 12. Filenames including `.json` allow 96 UTF-8 bytes. Use common Chinese characters, letters, digits, spaces and `_-+()（）—，、`. Valid legacy files in the board root are read-only. A matching name in `actions/` takes priority.
