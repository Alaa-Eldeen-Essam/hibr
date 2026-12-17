# Capture a top-level window to PNG (works for WebView2/Tauri windows even when they are behind others).
#   powershell -File scripts/capture_window.ps1 -Process hibr-desktop -Out shot.png -WaitSeconds 40
param([string]$Process = "hibr-desktop", [string]$Out = "shot.png", [int]$WaitSeconds = 0)

Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class Win {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr h, int attr, out RECT r, int size);
}
"@
[Win]::SetProcessDPIAware() | Out-Null
if ($WaitSeconds -gt 0) { Start-Sleep -Seconds $WaitSeconds }

$p = Get-Process -Name $Process -ErrorAction Stop | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
$h = $p.MainWindowHandle
$r = New-Object Win+RECT
# DWMWA_EXTENDED_FRAME_BOUNDS (9): the visible window without the invisible resize border.
[Win]::DwmGetWindowAttribute($h, 9, [ref]$r, [System.Runtime.InteropServices.Marshal]::SizeOf($r)) | Out-Null
$full = New-Object Win+RECT
[Win]::GetWindowRect($h, [ref]$full) | Out-Null

$bmp = New-Object System.Drawing.Bitmap ($full.Right - $full.Left), ($full.Bottom - $full.Top)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$hdc = $g.GetHdc()
[Win]::PrintWindow($h, $hdc, 2) | Out-Null   # PW_RENDERFULLCONTENT
$g.ReleaseHdc($hdc); $g.Dispose()

$crop = New-Object System.Drawing.Rectangle ($r.Left - $full.Left), ($r.Top - $full.Top), ($r.Right - $r.Left), ($r.Bottom - $r.Top)
$bmp.Clone($crop, $bmp.PixelFormat).Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
Write-Output "saved $Out ($($crop.Width)x$($crop.Height))"
