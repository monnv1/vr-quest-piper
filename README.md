# Quest → Windows → Piper 遥操作

本项目在 Windows 上接收 Meta Quest 手柄数据，并通过 Piper 原装 USB-CAN 控制机械臂。

当前控制方式：

- Quest 与 Windows 通过 Wi-Fi 通信。
- Windows 运行 XRoboToolkit PC Service 和本项目的 Python 后端。
- Python 后端通过 `agx_cando` 连接 Piper。
- 右手 Grip 是运动离合：按住控制，松开保持当前位置。
- 右手 Trigger 控制夹爪。
- Piper 主控通过 `move_p()` 完成 IK 和底层轨迹平滑。
- 第一阶段只控制末端 XYZ，末端姿态保持不变。

## 目录

- PC Service：`D:\XRoboToolkit`
- 本项目：`D:\Xrobottoolkit`
- 主配置：[config.toml](config.toml)
- 遥操作入口：[teleop_piper.py](src/xrobot_piper_host/teleop_piper.py)
- 安全状态机：[teleop_core.py](src/xrobot_piper_host/teleop_core.py)

## 安全要求

实机控制前必须满足：

1. 机械臂周围无人、无障碍物。
2. 物理急停在操作员触手可及的位置。
3. 启动控制程序时右手 Grip 保持松开。
4. 第一次只做 1～2 cm 的小范围移动。
5. 方向错误或运动异常时立即松开 Grip；必要时按物理急停。
6. 不要在机械臂承重或可能下坠时随意失能。

## 首次安装

项目固定使用 uv 和 Python 3.10：

```powershell
git clone https://github.com/monnv1/vr-quest-piper.git
cd vr-quest-piper
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\bootstrap.ps1
.\scripts\install_xr_binding.ps1
```

如果使用本机现有目录：

```powershell
cd D:\Xrobottoolkit
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\bootstrap.ps1
.\scripts\install_xr_binding.ps1
```

`bootstrap.ps1` 会自动将固定版本的 `pyAgxArm`、`python-can-agx-cando` 和 XRoboToolkit Python 绑定拉取到 `third_party`。

检查环境：

```powershell
uv run --offline xrobot-check
```

## 每次启动

### 1. 接通 Piper

1. Piper 上电。
2. 将原装 USB-CAN 接入电脑。
3. 确认 USB-CAN 没有被 WSL、usbipd 或虚拟机占用。

只读检查 CAN 和机械臂反馈：

```powershell
cd D:\Xrobottoolkit
uv run --offline xrobot-check-piper --model piper --firmware default --channel 0 --seconds 10
```

当前检测到的 Piper 固件为 `S-V1.6-5`，应使用：

```toml
[piper]
firmware = "default"
```

### 2. 启动 XRoboToolkit PC Service

打开 PowerShell 窗口 1：

```powershell
cd D:\Xrobottoolkit
.\scripts\start_pc_service.ps1
```

脚本会在后台启动 PC Service。PC Service 已运行时不要重复启动第二个实例。

也可以直接运行：

```powershell
D:\XRoboToolkit\RoboticsServiceProcess.exe
```

### 3. 连接 Quest

在 Quest 中：

1. 打开 XRoboToolkit。
2. 确保 Quest 和电脑连接同一个局域网/Wi-Fi。
3. 连接电脑的局域网 IPv4 地址。
4. 开启 `Controller`。
5. 开启 `Send`。

只检查 Quest 数据：

```powershell
cd D:\Xrobottoolkit
uv run --offline xrobot-check-xr --seconds 10
```

看到持续变化的 `timestamp` 和 `right=[...]` 表示连接正常。

## Dry-run：只计算、不运动

首次使用或修改配置后，先运行 dry-run：

```powershell
cd D:\Xrobottoolkit
uv run --offline xrobot-teleop-piper --seconds 60
```

确认输出：

```text
Mode: DRY-RUN (no enable or motion commands)
fresh=True active=False ... reason=grip released
```

保持手柄静止，然后按住右手 Grip 并缓慢移动。正常输出类似：

```text
fresh=True active=True grip=1.00 trigger=0.00 target=[...] reason=tracking
```

dry-run 不调用 `enable()` 或 `move_*()`，机械臂不会运动。

## 实机控制（初始速度 5%）

打开 [config.toml](config.toml)，确认：

```toml
[quest]
controller = "right"
position_scale = 0.5
grip_threshold = 0.9
control_orientation = false

[safety]
motion_enabled = true
command_hz = 50
watchdog_ms = 150
speed_percent = 5
```

保持右手 Grip 松开，然后在 PowerShell 窗口 2 运行：

```powershell
cd D:\Xrobottoolkit
uv run --offline xrobot-teleop-piper --enable-motion
```

看到以下内容表示已进入实机模式：

```text
Mode: LIVE MOTION
Piper firmware: S-V1.6-5
```

操作方法：

- 按住右手 Grip：记录当前手柄和末端位置，开始跟踪。
- 保持 Grip 并移动手柄：控制机械臂末端位置。
- 松开 Grip：停止跟踪并保持机械臂当前位置。
- Trigger 从 `0 → 1`：夹爪从张开逐渐闭合。
- 松开 Grip 后再次按住：重新建立相对参考点。

速度在程序启动时由 `speed_percent = 5` 设置为 5%。

## 坐标和目标值

终端中的：

```text
target=[x, y, z, roll, pitch, yaw]
```

表示 Piper 底座坐标系下的绝对目标位姿：

- `x, y, z` 单位为米。
- `roll, pitch, yaw` 单位为弧度。
- 当前 `control_orientation = false`，后三个姿态值保持为按下 Grip 时的机械臂末端姿态。

发送给 Piper 的是绝对目标，但目标由一次 Grip 按住期间的手柄变化量计算：

```text
Piper 绝对目标位置
= 按下 Grip 时的 Piper 末端位置
+ 手柄相对按下时刻的位移 × position_scale
```

当前坐标增量映射：

```text
Piper ΔX = -Quest ΔZ
Piper ΔY = -Quest ΔX
Piper ΔZ =  Quest ΔY
```

`position_scale = 0.5` 表示手柄移动 10 cm，机械臂目标移动约 5 cm。

## 日志

默认每秒在终端打印一行：

```text
fresh=True active=True grip=1.00 trigger=0.50 target=[...] reason=tracking
```

字段说明：

- `fresh`：Quest 数据是否在 watchdog 时间内持续更新。
- `active`：Grip 离合是否激活。
- `grip`、`trigger`：右手控制器输入。
- `target`：计算或发送给 Piper 的目标位姿。
- `reason`：当前状态。

同时显示并保存日志：

```powershell
cd D:\Xrobottoolkit
uv run --offline xrobot-teleop-piper --enable-motion 2>&1 |
    Tee-Object -FilePath ".\teleop.log"
```

追加到已有日志：

```powershell
uv run --offline xrobot-teleop-piper --enable-motion 2>&1 |
    Tee-Object -FilePath ".\teleop.log" -Append
```

## 停止和关闭

### 停止机械臂控制程序

在运行 `xrobot-teleop-piper` 的窗口按：

```text
Ctrl+C
```

程序退出前会发送当前反馈位置作为保持目标，然后断开 CAN。程序不会自动失能机械臂，以免机械臂失去支撑后下坠。

### 停止 PC Service

如果通过 `start_pc_service.ps1` 启动，服务运行在后台，使用：

```powershell
Get-Process RoboticsServiceProcess -ErrorAction SilentlyContinue
Stop-Process -Name RoboticsServiceProcess
```

权限不足时，在管理员 PowerShell 中执行：

```powershell
Stop-Process -Name RoboticsServiceProcess -Force
```

没有进程输出表示服务已停止：

```powershell
Get-Process RoboticsServiceProcess -ErrorAction SilentlyContinue
```

注意：关闭 PC Service 只会断开 Quest 数据，不会自动关闭或失能 Piper。

## 常见状态

### `fresh=False` / `XR watchdog timeout`

检查：

- PC Service 是否运行。
- Quest 是否连接到正确的电脑 IP。
- Quest 是否开启 `Controller` 和 `Send`。
- Windows 防火墙是否允许 PC Service。

连接恢复后必须先松开 Grip，再重新按住，程序才会恢复控制。

### `Piper status feedback is not healthy`

检查 Piper 电源、USB-CAN、急停状态和 CAN 占用情况，然后运行只读检查：

```powershell
uv run --offline xrobot-check-piper --model piper --firmware default --channel 0 --seconds 10
```

### 程序显示 `DRY-RUN`

实机运动要求同时满足：

1. `config.toml` 中 `motion_enabled = true`。
2. 启动命令包含 `--enable-motion`。

缺少任意一个条件都不会发送运动命令。

## 测试

运行安全状态机测试：

```powershell
cd D:\Xrobottoolkit
uv run --offline python -m unittest discover -s tests -v
```
