# Builds the native helpers with the installed MSVC Build Tools. Installs nothing.
$ErrorActionPreference = 'Stop'
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) { throw 'BLOCKED: Visual Studio Build Tools not found' }
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) { throw 'BLOCKED: C++ compiler not found' }
$out = Join-Path $PSScriptRoot 'build'
New-Item -ItemType Directory -Force $out | Out-Null
foreach ($name in 'vg_probe', 'vg_hold', 'selftest') {
  $source = Join-Path $PSScriptRoot "native\$name.cpp"
  cmd /c "`"$vs\VC\Auxiliary\Build\vcvars64.bat`" >nul && cl /nologo /std:c++17 /EHsc /O2 /MT /W4 /WX /utf-8 /Fo`"$out\\`" /Fe`"$out\$name.exe`" `"$source`""
  if ($LASTEXITCODE) { throw "build failed: $name" }
}
