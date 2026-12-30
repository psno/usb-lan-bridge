# USB LAN Bridge — U 盘内网远控桥

把 U 盘插到学校 / 公司里那些**没有网络打印能力、只有 USB 直连打印机的老式 Windows 电脑**上，运行一个 bat，这台电脑就接入了内网控制桥。之后可以从自己的电脑或 AI Agent 远程下发 PowerShell 命令、查日志、装补丁、重启服务——**全程只在局域网 / 内网闭环，不碰公网**。

> 典型用途：给无联网能力的老打印机做远程运维，配合 [lan-print-center](https://github.com/psno/lan-print-center) 把老打印机变成内网共享打印中心。本仓库本身是**通用的内网 U 盘远程执行通道**，与打印解耦。

## 为什么需要它

老电脑常常：系统 Win7 / Win10、没有 SSH、没有 WinRM、不在域里、不方便让人坐在旁边操作。U 盘方案绕开这些限制：代理只用 Python 标准库，跑在 U 盘上，不改动系统（除非你主动运行安装脚本）。

```
你的电脑 / AI Agent ──HTTP /exec──> Linux 控制机 :18080
                                     │ 按 target 定向派发
                                     ▼ /poll
                     U 盘端 bridge_agent.py（Win7/Win10）
                                     │ PowerShell
                                     ▼
                        老电脑（USB 打印机 / 日志 / 服务）
```

## 目录

```
server/bridge_server.py       Linux 控制桥（18080，systemd 可托管）
usb/bridge_agent.py           U 盘端执行代理（Python 3.8+，仅标准库）
usb/START/START_WIN7.bat      Win7 启动器（GBK，先自检）
usb/START/START_WIN10.bat     Win10 启动器（UTF-8，先自检）
usb/START/START_HOTSPOT.bat   热点/跨网段手动输入控制机 IP
usb/START/START_RELAY.bat     通用中继启动器：任意 Win7/10/11 现场机连手机/PC 中继
phone/start-relay-termux.sh   Android Termux 中继桥启动器（Tailscale 直通）
usb/START/INSTALL_AUTOSTART_WIN10.bat / .ps1   脱离 U 盘的开机自启安装器
usb/START/watchdog.py         18081 服务看门狗（可选）
hermes_ctl.py                 控制机命令行客户端
skills/usb-lan-bridge/SKILL.md  Agent 技能（见下文）
```

`usb/py38/` 与 `usb/ssh/` 是第三方预编译运行时，为减小仓库体积**不随源码附带**；按 `usb/fetch-runtime.ps1` 或自行准备 Python 3.8 embed x64（Win7 兼容）放到 `usb/py38/`。

## 快速开始

### 1. 控制机（Linux）

```bash
export HERMES_USB_BRIDGE_TOKEN="$(openssl rand -hex 16)"
python3 server/bridge_server.py
```

建议用 systemd 常驻，并只监听内网接口。API：

- `GET /health` — 查看已上线客户端与心跳 `age`
- `POST /exec` — `{"target":"<主机名或IP>","command":"<PowerShell>","timeout":120}`
- `GET /poll` / `POST /result` — 代理内部使用

### 2. U 盘端（Win7 / Win10）

把整个 `usb/` 目录拷到 U 盘，管理员运行 `START/START_WIN7.bat` 或 `START_WIN10.bat`。脚本会先跑 `--selftest`（写 `logs/selftest.txt`），再启动代理并保持窗口打开。修改 bat 里的 `TOKEN` 与 `ARCH`（控制机 IP）。

### 3. 下发命令

```bash
HERMES_USB_BRIDGE_TOKEN=<token> python3 hermes_ctl.py "Get-Printer"
# 或
curl -H "X-Hermes-Token: <token>" -H "Content-Type: application/json" \
  -d '{"target":"CLIENT_ID_A","command":"Get-Printer","timeout":30}' \
  http://<controller>:18080/exec
```

## 手机中继模式（Tailscale ⇄ 现场局域网，通用远修）

修白板、同事电脑、任意不在自己网段的 Windows 机时，不必在对方机器装 Tailscale，也不必在手机上做子网路由：

```
待修 Windows PC (白板 OPS / 同事电脑 / 打印机宿主)
   插 U 盘 → START_RELAY.bat，填手机 WiFi IP
        │ 同一个 WiFi / 局域网
        ▼
一加 8T（Termux 跑 bridge_server.py，监听 0.0.0.0:18080）
        │ Tailscale 直通
        ▼
Win11 / WSL2 的 Hermes AI ──/exec──> 手机 Tailscale IP:18080
```

- **手机端**：`pkg install python` + 登录 Tailscale，然后 `sh phone/start-relay-termux.sh <token>`；脚本会打印手机 LAN IP 与 Tailscale IP。iPhone/iOS 不能做网关，只当聊天入口。
- **U 盘端**：管理员运行 `usb/START/START_RELAY.bat`，输入上面的手机 LAN IP（会记到 `usb/controller.txt`，下次可复用）。Win7 / Win10 / Win11 通用，不针对白板。
- **控制端**：`python3 hermes_ctl.py --host <手机TailscaleIP> --token <token> --target <主机名> "hostname"`；先 `--health` 看在线设备。
- 白板 agent 是**主动轮询拉模式**，所以不需要端口映射、不需要公网、不需要对方开防火墙入站；只要手机 WiFi 能到白板即可。
- 手机做中继时建议插电并加 Termux wake-lock，避免息屏被系统杀后台。

## 开机自启（可选，脱离 U 盘）

在目标机**原生盘**上管理员运行 `usb/START/INSTALL_AUTOSTART_WIN10.bat`：
- 把 `py38` + `bridge_agent.py` + `watchdog.py` 复制到 `C:\HermesPrintService`；若 U 盘 kit 附带 `hermes_print_service.py` / `hermes_gdi_print.py` 且目标机缺失，也会补齐（不覆盖已有版本）
- 注册三个 SYSTEM / ONSTART / HIGHEST 计划任务：`HermesPrintService`、`HermesBridgeAgent`、`HermesPrintWatchdog`
- 看门狗每 30 秒检查 `18081/health`，掉线自动拉起（防 ONSTART 偶发竞态）
- 日志：`C:\HermesPrintService\autostart_install.log`、`watchdog.log`

> **系统重装后**：原生盘 `C:\HermesPrintService` 常被清空而计划任务仍在，会出现 `HermesPrintService` 反复启动失败、看门狗空转。重新插 U 盘跑一次本安装器即可恢复缺失的打印服务与 GDI 模块；注意重装后主机名可能改变，定向派发 `/exec` 时需用新主机名或 IP。

## 诊断日志

U 盘 `logs/` 下：`selftest.txt`（自检）、`heartbeat.txt`（实时心跳）、`commands.log`（每条命令完整 stdout/stderr）、`agent.log`（全量事件与 traceback）。控制机侧事件日志路径由 `bridge_server.py` 顶部的 `LOGFILE` 常量控制，按需修改即可。

## 随项目附带的 Agent Skill

`skills/usb-lan-bridge/SKILL.md` 是给 Claude Code / Hermes / Codex 等 Agent 用的技能文件，包含部署顺序、排障顺序和踩坑纪律。复制到你的 `~/.claude/skills/` 或 `~/.hermes/skills/` 即可在对话里自动触发。

## 安全边界

- **仅限可信内网**：不要把 18080 暴露到公网；token 只是内网隔离手段，不是公网认证。
- 代理以管理员权限执行 PowerShell——**只插自己信任的 U 盘，只连自己信任的控制机**。
- 未经授权不得对目标机执行打印、重启或破坏性命令。
- **占位符不可直接运行**：`CHANGE_ME_INTERNAL_TOKEN` 与 `CONTROLLER_HOST` 只是占位符，必须通过 `HERMES_USB_BRIDGE_TOKEN` / `HERMES_CONTROLLER_HOST` 或脚本顶部变量填入真实值才能启动。

## License

MIT
