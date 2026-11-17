param([string]$AmdRoot = 'D:/software/AMD/2025.2')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$toolchain = Join-Path $AmdRoot 'gnu/aarch32/nt/gcc-arm-none-eabi/bin'
New-Item -ItemType Directory -Path (Join-Path $projectRoot 'build') -Force | Out-Null
& (Join-Path $toolchain 'arm-none-eabi-gcc.exe') -mcpu=cortex-a9 -marm -nostdlib '-Wl,-Ttext,0x0f000000' '-Wl,-e,entry' '-Wl,--build-id=none' -o "$projectRoot/build/cache_sync.elf" "$projectRoot/src/cache_sync.S"
if ($LASTEXITCODE -ne 0) { throw 'Cache helper build failed' }
& (Join-Path $toolchain 'arm-none-eabi-objcopy.exe') -O binary "$projectRoot/build/cache_sync.elf" "$projectRoot/build/cache_sync.bin"
if ($LASTEXITCODE -ne 0) { throw 'Cache helper export failed' }
