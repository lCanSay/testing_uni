# Runs every load level one after another, each in its own Locust process.
# Start the target first in another terminal:  python target.py
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$HostUrl = "http://127.0.0.1:8000"
$Levels  = @(50, 105, 130, 155, 210)
$RunTime = "150s"
$Pause   = 10

New-Item -ItemType Directory -Force -Path results | Out-Null

try { Invoke-WebRequest -UseBasicParsing "$HostUrl/items" | Out-Null }
catch { Write-Error "target is not answering on $HostUrl, start it with: python target.py"; exit 1 }

$Target = Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" |
  Where-Object { $_.CommandLine -match 'target\.py' } | Select-Object -First 1

foreach ($N in $Levels) {
  Write-Host "== pause ${Pause}s before level $N users"
  Start-Sleep -Seconds $Pause
  Write-Host "== level $N users, $RunTime"
  $locust = Start-Process -FilePath "locust" -NoNewWindow -PassThru -ArgumentList @(
    "-f", "locustfile.py", "--host", $HostUrl, "--headless",
    "--users", $N, "--spawn-rate", $N, "--run-time", $RunTime, "--reset-stats",
    "--csv", "results/u$N", "--only-summary")
  $monArgs = @("monitor.py", "--pid", $locust.Id, "--out", "results/u${N}_cpu.csv")
  if ($Target) { $monArgs += @("--target-pid", $Target.ProcessId) }
  $mon = Start-Process -FilePath "python" -NoNewWindow -PassThru -ArgumentList $monArgs
  $locust.WaitForExit()
  $mon.WaitForExit()
}

Write-Host "done, now run: python summarize.py"
