# Installs the real setup file on a Windows machine, then runs the app and the tool the way the user and Claude do.
$ErrorActionPreference = "Stop"
function Check($ok, $what) { if (-not $ok) { throw "FAILED: $what" }; Write-Host "ok: $what" }

Start-Process dist\JobAgent-Setup.exe -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART" -Wait
$dir = "$env:LOCALAPPDATA\Programs\JobAgent"
Check (Test-Path "$dir\JobAgent.exe") "installed"
Check (Test-Path "$([Environment]::GetFolderPath('Desktop'))\Job Agent.lnk") "desktop shortcut"

$app = Start-Process "$dir\JobAgent.exe" -PassThru
$url = $null
foreach ($i in 1..60) {
  Start-Sleep 1
  foreach ($p in 47615..47624) {
    try { if ((Invoke-RestMethod "http://127.0.0.1:$p/ping" -TimeoutSec 1).app -eq "jobagent") { $url = "http://127.0.0.1:$p" } } catch {}
  }
  if ($url) { break }
}
Check $url "app is running"
Start-Sleep 8
$app.Refresh()
$log = Get-Content "$env:USERPROFILE\JobAgent\work\app.log" -Raw
Write-Host $log
Check (-not $app.HasExited) "app stays open"
Check ($log -notmatch "Traceback") "no errors in the log"
Check ($app.MainWindowTitle -eq "Job Agent") "own window is open"

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
[System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen(0, 0, 0, 0, $bmp.Size)
$bmp.Save("$PWD\dist\screen.png")

# upload a CV as the page does, then act as Claude
$h = @{ Origin = $url; "X-Name" = "cv.txt" }
$cv = [Text.Encoding]::UTF8.GetBytes(("Dana Example, dana@example.com. " * 6) + "מעצבת")
Invoke-RestMethod "$url/api/upload" -Method Post -Headers $h -Body $cv | Out-Null
Set-Location "$env:USERPROFILE\JobAgent"
Check ((Get-Content .claude\settings.json -Raw | ConvertFrom-Json).model -eq "opus") "agent folder is ready"
./jobtool.cmd cv-text; Check ($LASTEXITCODE -eq 0) "cv-text"
Check ((Get-Content work\cv_text.txt -Raw -Encoding utf8) -match "מעצבת") "Hebrew survives"
$here = $PSScriptRoot
Copy-Item "$here\sample\*.json" work\
./jobtool.cmd save-profile work/profile.json; Check ($LASTEXITCODE -eq 0) "save-profile"
./jobtool.cmd add-jobs work/new_jobs.json; Check ($LASTEXITCODE -eq 0) "add-jobs"
./jobtool.cmd render general work/cv.json; Check ($LASTEXITCODE -eq 0) "render"
Check (Test-Path "CVs\General\*.pdf") "PDF"
Copy-Item work\preview.png "$here\..\dist\cv.png"
$state = Invoke-RestMethod "$url/api/state"
Check ($state.jobs.Count -eq 1 -and $state.general) "app shows the results"
if (Get-Command bash -ErrorAction SilentlyContinue) { bash -c "./jobtool.cmd status"; Check ($LASTEXITCODE -eq 0) "works from Git Bash too" }

Stop-Process $app -Force
Start-Sleep 2
Start-Process "$dir\unins000.exe" -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES" -Wait
Start-Sleep 3
Check (-not (Test-Path "$dir\JobAgent.exe")) "uninstalled"
Check (Test-Path "$env:USERPROFILE\JobAgent\profile.json") "personal files stay after uninstall"
