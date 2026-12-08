# Builds ..\dist\pairboard.apk with Gradle. Android Studio opens this folder as a normal project too.
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$jbr = Get-ChildItem "C:\Program Files\Android" -Directory -ErrorAction SilentlyContinue |
    ForEach-Object { Join-Path $_.FullName 'jbr' } | Where-Object { (Test-Path "$_\lib\jvm.cfg") -and (Test-Path "$_\bin\java.exe") } | Select-Object -First 1   # skips a broken JBR
if (-not $jbr) { $jbr = "$env:USERPROFILE\.jdks\openjdk-25.0.1" }   # a plain JDK also works
$env:JAVA_HOME = $jbr
Push-Location $here
try { & "$here\gradlew.bat" --no-daemon assembleRelease; if ($LASTEXITCODE -ne 0) { throw "gradle build failed" } } finally { Pop-Location }
New-Item -ItemType Directory -Force "$here\..\dist" | Out-Null
Copy-Item "$here\app\build\outputs\apk\release\app-release.apk" "$here\..\dist\pairboard.apk" -Force
Write-Host "BUILD OK: $((Resolve-Path "$here\..\dist\pairboard.apk").Path)"
