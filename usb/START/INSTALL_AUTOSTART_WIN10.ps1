﻿param([switch]$NoPause)
# Win10 公共机一键自启安装器：同时注册「18081 打印服务」和「18080 控制桥代理」开机自启
# 幂等：重复运行只会更新同名计划任务，不会产生重复项
$ErrorActionPreference = 'Continue'
$TOKEN = if ($env:HERMES_USB_BRIDGE_TOKEN) { $env:HERMES_USB_BRIDGE_TOKEN } else { 'CHANGE_ME_INTERNAL_TOKEN' }
$ARCH  = if ($env:HERMES_CONTROLLER_HOST) { $env:HERMES_CONTROLLER_HOST } else { 'CONTROLLER_HOST' }
$LOG   = 'C:\HermesPrintService\autostart_install.log'

function Write-Log($m) {
  $line = ('[' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '] ' + $m)
  Write-Host $line
  try { Add-Content -Path $LOG -Value $line -Encoding UTF8 } catch {}
}

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Write-Host '需要管理员权限，正在请求提权...'
  try {
    Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"' + $MyInvocation.MyCommand.Path + '"')) | Out-Null
  } catch { Write-Host ('提权失败: ' + $_.Exception.Message) }
  if (-not $NoPause) { Read-Host '按回车键关闭' }
  exit 1
}

Write-Log '==== autostart install start ===='
$DST = 'C:\HermesPrintService'
$USB = $env:HERMES_USB_KIT
if (-not $USB) {
  # 从 U 盘或本脚本所在目录找 kit
  foreach ($cand in @((Split-Path -Parent $MyInvocation.MyCommand.Path), (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)))) {
    if ((Test-Path (Join-Path $cand 'bridge_agent.py')) -and (Test-Path (Join-Path $cand 'py38\python.exe'))) { $USB = $cand; break }
  }
}
if (-not $USB) { Write-Log 'ERROR: 未找到含 bridge_agent.py 与 py38\python.exe 的 U 盘 kit'; exit 2 }
Write-Log ('KIT=' + $USB)

# 1. 把 Python 3.8 运行时 + bridge_agent.py 复制到 C:\HermesPrintService（脱离 U 盘，重启后不依赖盘符）
if (-not (Test-Path $DST)) { New-Item -ItemType Directory -Path $DST -Force | Out-Null }
Copy-Item -Path (Join-Path $USB 'py38\*') -Destination $DST -Force -ErrorAction Stop
Copy-Item -LiteralPath (Join-Path $USB 'bridge_agent.py') -Destination (Join-Path $DST 'bridge_agent.py') -Force -ErrorAction Stop
Write-Log 'copied py38 runtime + bridge_agent.py to C:\HermesPrintService'

# 2. 注册计划任务：开机/登录时以 SYSTEM 最高权限启动常驻进程
#    任务 A：HermesPrintService（18081 打印服务）
#    任务 B：HermesBridgeAgent（18080 桥代理，负责 /poll 远程控制）
#    任务 C：HermesPrintWatchdog（18081 看门狗，每 30 秒自愈；须在 runtime 复制后创建）
$py = Join-Path $DST 'python.exe'
$svc = Join-Path $DST 'hermes_print_service.py'
$agent = Join-Path $DST 'bridge_agent.py'
$watchdog = Join-Path $DST 'watchdog.py'
Copy-Item -LiteralPath (Join-Path $USB 'watchdog.py') -Destination $watchdog -Force -ErrorAction SilentlyContinue
Write-Log 'copied watchdog.py to C:\HermesPrintService'
# 系统重装后 C:\HermesPrintService 里的打印服务与 GDI 模块会丢失，导致计划任务空转；
# 若 U 盘 kit 附带这两个文件，则补齐（不覆盖已有文件，避免破坏线上自定义版本）。
foreach ($f in @('hermes_print_service.py','hermes_gdi_print.py')) {
  $src = Join-Path $USB $f
  $dst = Join-Path $DST $f
  if ((Test-Path $src) -and -not (Test-Path $dst)) {
    Copy-Item -LiteralPath $src -Destination $dst -Force
    Write-Log ('restored missing ' + $f + ' from kit')
  }
}
if (-not (Test-Path $svc)) { Write-Log 'WARNING: hermes_print_service.py 缺失，HermesPrintService 无法启动'; }

function Register-HermesTask($name, $argString, $desc) {
  $exist = schtasks /Query /TN $name 2>$null
  if ($LASTEXITCODE -eq 0) { schtasks /Delete /TN $name /F 2>&1 | Out-Null }
  # /SC ONSTART 以 SYSTEM 运行，无需登录；/RL HIGHEST 保证管理员权限
  $r = schtasks /Create /TN $name /TR $argString /SC ONSTART /RU SYSTEM /RL HIGHEST /F 2>&1 | Out-String
  Write-Log ('task ' + $name + ': ' + $r.Trim())
  return ($LASTEXITCODE -eq 0)
}

$ok1 = Register-HermesTask 'HermesPrintService' ('"' + $py + '" "' + $svc + '"') 'Hermes 18081 local print service'
$ok2 = Register-HermesTask 'HermesBridgeAgent' ('"' + $py + '" "' + $agent + '" ' + $TOKEN + ' ' + $ARCH) 'Hermes 18080 control bridge agent'
$ok3 = $true
if (Test-Path $watchdog) {
  $ok3 = Register-HermesTask 'HermesPrintWatchdog' ('"' + $py + '" "' + $watchdog + '"') 'Hermes 18081 watchdog'
}
if (-not ($ok1 -and $ok2 -and $ok3)) { Write-Log 'ERROR: 计划任务创建失败'; exit 3 }

# 3. 立刻启动所有任务（不重启、不打印）
foreach ($name in @('HermesPrintService','HermesBridgeAgent','HermesPrintWatchdog')) {
  if ($name -eq 'HermesPrintWatchdog' -and -not (Test-Path $watchdog)) { continue }
  $r = schtasks /Run /TN $name 2>&1 | Out-String
  Write-Log ('run ' + $name + ': ' + $r.Trim())
}
Start-Sleep -Seconds 6

# 4. 自检 18081 /health 与 18080 桥心跳
try {
  $h = & $py -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:18081/health',timeout=5).read().decode())" 2>&1 | Out-String
  Write-Log ('18081 health: ' + $h.Trim())
} catch { Write-Log ('18081 health ERR: ' + $_.Exception.Message) }
try {
  $code = "import urllib.request,json,os;req=urllib.request.Request('http://' + os.environ.get('HERMES_CONTROLLER_HOST','CONTROLLER_HOST') + ':18080/health',headers={'X-Hermes-Token':os.environ.get('HERMES_USB_BRIDGE_TOKEN','CHANGE_ME_INTERNAL_TOKEN')});print(json.load(urllib.request.urlopen(req,timeout=5))['clients'])"
  $b = & $py -c $code 2>&1 | Out-String
  Write-Log ('18080 bridge client: ' + $b.Trim())
} catch { Write-Log ('18080 bridge ERR: ' + $_.Exception.Message) }

Write-Log '==== autostart install done ===='
Write-Host ''
Write-Host '安装完成：HermesPrintService + HermesBridgeAgent 已设为开机自启并启动。'
if (-not $NoPause) { Read-Host '按回车键关闭' }
