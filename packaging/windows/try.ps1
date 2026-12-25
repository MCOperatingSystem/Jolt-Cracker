# Installs the built installer, opens the app like a person would, and removes it again.
$ErrorActionPreference = "Stop"
$setup = Get-ChildItem out\*-windows-setup.exe | Select-Object -First 1
$p = Start-Process $setup.FullName "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG=$env:RUNNER_TEMP\setup.log" -PassThru -Wait
if ($p.ExitCode -ne 0) { Get-Content "$env:RUNNER_TEMP\setup.log"; throw "the installer failed: $($p.ExitCode)" }
$app = "$env:LOCALAPPDATA\Programs\Jolt Cracker"
if (-not (Test-Path "$app\Jolt Cracker.exe")) { $app = "$env:ProgramFiles\Jolt Cracker" }
# a video with one hard cut, written back with the cut marked
$env:PATH = "$app\_internal\tools;$env:PATH"
ffmpeg -v error -y -f lavfi -i testsrc2=size=640x360:rate=30:duration=4 -f lavfi -i smptebars=size=640x360:rate=30:duration=3 -filter_complex "[0][1]concat=n=2:v=1[v]" -map "[v]" "$env:RUNNER_TEMP\t é.mp4"
$log = & "$app\jolt-cracker.exe" "$env:RUNNER_TEMP\t é.mp4" -o "$env:RUNNER_TEMP\out.mp4" | Out-String
$log
if ($log -notmatch "0:04\.00") { throw "the cut wasn't found" }
ffprobe -v error "$env:RUNNER_TEMP\out.mp4"
if ($LASTEXITCODE -ne 0) { throw "the marked video is broken" }
$p = Start-Process "$app\Jolt Cracker.exe" -PassThru
$title = ""
for ($i = 0; $i -lt 60 -and -not $title; $i++) { Start-Sleep 1; $p.Refresh(); $title = $p.MainWindowTitle }
Start-Sleep 8
$p.Refresh()
# a look at it, in the log of pull requests (base64 of a .jpg)
if ($env:GITHUB_EVENT_NAME -eq "pull_request") {
  Add-Type -AssemblyName System.Windows.Forms, System.Drawing
  $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
  [System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen(0, 0, 0, 0, $bmp.Size)
  $bmp.Save("$env:RUNNER_TEMP\look.jpg", [System.Drawing.Imaging.ImageFormat]::Jpeg)
  "PICTURE " + [Convert]::ToBase64String([IO.File]::ReadAllBytes("$env:RUNNER_TEMP\look.jpg"))
}
if ($p.HasExited) { throw "the app closed by itself: $($p.ExitCode)" }
Write-Host "Window: $($p.MainWindowTitle)"
if ($p.MainWindowTitle -notlike "*Jolt Cracker*") { throw "the app's window didn't open" }
taskkill /F /T /PID $p.Id
Start-Sleep 2
$p = Start-Process "$app\unins000.exe" "/VERYSILENT /SUPPRESSMSGBOXES" -PassThru -Wait
if ($p.ExitCode -ne 0) { throw "removing it failed" }
Write-Host "Installed, opened and removed."
exit 0
