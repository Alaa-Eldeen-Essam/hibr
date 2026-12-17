# Capture the README screenshots from the real desktop app (demo mode). Start a warm `hibr serve` first.
#   powershell -File scripts/take_screenshots.ps1
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root "desktop\src-tauri\target\release\hibr-desktop.exe"
$out = Join-Path $root "docs\screenshots"
New-Item -ItemType Directory -Force $out | Out-Null
if (-not $env:HIBR_HOME) { $env:HIBR_HOME = "D:/hibr_models" }

$shots = @(
  @{ name = "read";       hash = "/read?sample=1";             wait = 25 },
  @{ name = "compare";    hash = "/compare?sample=1";          wait = 45 },
  @{ name = "models";     hash = "/models";                    wait = 12 },
  @{ name = "read-light"; hash = "/read?sample=1&theme=light"; wait = 25 }
)
foreach ($s in $shots) {
  $env:HIBR_UI_HASH = $s.hash
  Start-Process $exe
  Start-Sleep 3
  & (Join-Path $PSScriptRoot "capture_window.ps1") -Process hibr-desktop -Out (Join-Path $out "$($s.name).png") -WaitSeconds $s.wait
  (Get-Process hibr-desktop).CloseMainWindow() | Out-Null
  Start-Sleep 3
}
