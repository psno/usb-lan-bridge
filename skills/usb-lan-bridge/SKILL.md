---
name: usb-lan-bridge
description: 用 U 盘代理把内网老式 Windows 电脑变成可由 Linux/AI Agent 远程执行的节点，用于无联网打印机的运维与共享。当用户提到 USB 桥、U 盘代理、远程控制老电脑、内网控制桥 18080 或 bridge_agent 时触发。
metadata:
  origin: community
---

# USB LAN Bridge 运维技能

一套**仅限内网**的 U 盘远程执行代理：把 U 盘插到 Win7/Win10 老电脑并运行一个 bat，该机即通过内网向 Linux 控制桥报到，之后可以从控制机（或 AI Agent）下发 PowerShell 命令、查日志、装补丁、重启服务。

项目地址：https://github.com/psno/usb-lan-bridge

## 三部分组成

| 组件 | 位置 | 作用 |
|---|---|---|
| `server/bridge_server.py` | Linux 控制机，18080 | `/health`、`/exec`、`/poll`、`/result`；按 `target` 定向派发任务 |
| `usb/bridge_agent.py` | U 盘 / 目标机，Python 3.8+ 仅标准库 | 每秒 `/poll`，执行 PowerShell 并回传结果，写 `logs/` 诊断日志 |
| `hermes_ctl.py` | 控制机 CLI | `python3 hermes_ctl.py "<PowerShell 命令>"` |

## 快速使用

1. 控制机：`HERMES_USB_BRIDGE_TOKEN=<强随机值> python3 server/bridge_server.py`（建议 systemd 托管）。
2. U 盘拷贝整个 `usb/` 目录，按系统管理员运行 `START/START_WIN7.bat` 或 `START_WIN10.bat`（会先 `--selftest` 再启动 agent，窗口需保持打开）。
3. 控制机：`curl -H "X-Hermes-Token: <token>" http://<controller>:18080/health` 看各客户端 `age < 3s`。
4. 下发命令：`python3 hermes_ctl.py "Get-Printer"`（默认连 127.0.0.1:18080，可改 `ARCH`）。

## 开机自启（脱离 U 盘）

在原生盘（非影子模式）管理员运行 `usb/START/INSTALL_AUTOSTART_WIN10.bat`：
- 把 `py38` + `bridge_agent.py` + `watchdog.py` 复制到 `C:\HermesPrintService`
- 创建三个 SYSTEM / ONSTART / HIGHEST 计划任务：`HermesPrintService`、`HermesBridgeAgent`、`HermesPrintWatchdog`
- 看门狗每 30 秒检查 `18081/health`，掉线自动拉起（防 ONSTART 偶发竞态）
- 日志：`C:\HermesPrintService\autostart_install.log`、`watchdog.log`、`logs/agent.log`

## 排障顺序

1. `GET /health` 看 `clients` 中目标机 `age` 是否 < 3s；过大说明 agent 没在跑（重启或自启失败）。
2. U 盘 `logs/selftest.txt`：Python / OS / 管理员权限 / PowerShell / 控制机连通性一目了然。
3. U 盘 `logs/heartbeat.txt`：`STARTED` / `POLLING` / `EXECUTING` / `ERROR` 实时状态。
4. U 盘 `logs/commands.log`：每条命令的完整 stdout/stderr（JSONL）。
5. `/exec` 超时：检查目标机是否正忙、是否被杀掉；Arch 侧 `events.log` 记录每次 `exec/poll/result`。

## 硬性纪律（踩过的坑）

- **不要用 18080 `/exec` 同步执行重启 18081 服务的命令**：18081 服务进程同时是控制桥代理，会杀掉自己导致任务无回执、重复触发自启循环。用 `Start-Process powershell ... -File patch.ps1` 分离启动并立即返回。
- **BAT 判管理员不要用 `net session`**：Server 服务停止时会误判；用 `[Security.Principal.WindowsPrincipal]` 检查。BAT 保持纯 ASCII，PS1 用 UTF-8 BOM + CRLF。
- **不要自提权重启自己**：易造成闪窗循环；`echo ... ->` 的 `>` 还会生成名为“以管理员身份运行”的文件。
- **影子系统电脑**：在影子模式里装的东西重启后会丢；需要持久必须退出影子、在原生盘安装。
- **仅限内网**：不要暴露 18080 到公网；token 只是内网隔离，不是公网认证。未获用户明确同意不得执行任何打印或破坏性命令。
