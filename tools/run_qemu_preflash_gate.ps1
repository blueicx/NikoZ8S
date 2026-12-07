[CmdletBinding()]
param(
    [string]$Root = 'D:\NIK',
    [string]$Distribution = 'Ubuntu',
    [string]$RunRoot,
    [string]$LinuxQemuBinary,
    [switch]$PrepareOnly,
    [switch]$SkipMenu,
    [switch]$SkipPrerequisiteCheck,
    [ValidateRange(30, 1800)][int]$BootTimeout = 240,
    [ValidateRange(10, 600)][int]$ActionTimeout = 90
)

$ErrorActionPreference = 'Stop'
$Runner = Join-Path $Root 'NikoZ8S\tools\run_qemu_preflash_gate.py'
if (-not (Test-Path -LiteralPath $Runner -PathType Leaf)) {
    throw "QEMU gate runner not found: $Runner"
}

if ($PrepareOnly) {
    $arguments = @($Runner, '--root', $Root, '--prepare-only')
    if ($RunRoot) {
        $arguments += @('--run-root', $RunRoot)
    }
    & python @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "QEMU input preparation failed with exit code $LASTEXITCODE."
    }
    return
}

& wsl.exe --status *> $null
if ($LASTEXITCODE -ne 0) {
    throw (
        'WSL2 is not ready. Install/enable WSL2 with Ubuntu, reboot if requested, ' +
        'then rerun this wrapper. The upstream QEMU Lab does not support native Windows.'
    )
}

$LinuxHome = (& wsl.exe -d $Distribution --exec printenv HOME).Trim()
if ($LASTEXITCODE -ne 0 -or -not $LinuxHome.StartsWith('/')) {
    throw "Cannot use WSL distribution '$Distribution'."
}
$LinuxRoot = (& wsl.exe -d $Distribution --exec wslpath -u $Root).Trim()
if ($LASTEXITCODE -ne 0 -or -not $LinuxRoot.StartsWith('/')) {
    throw "Cannot translate workspace path into WSL: $Root"
}

if (-not $RunRoot) {
    $LinuxRunRoot = "$LinuxHome/.local/share/niko-z8s/qemu-gate"
} else {
    $LinuxRunRoot = (& wsl.exe -d $Distribution --exec wslpath -u $RunRoot).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $LinuxRunRoot.StartsWith('/')) {
        throw "Cannot translate run root into WSL: $RunRoot"
    }
}

if (-not $LinuxQemuBinary) {
    $LinuxQemuBinary = (
        "$LinuxHome/.local/share/nikon-z8-qemu/work/build/qemu-system-aarch64"
    )
} else {
    $LinuxQemuBinary = (
        & wsl.exe -d $Distribution --exec wslpath -u $LinuxQemuBinary
    ).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $LinuxQemuBinary.StartsWith('/')) {
        throw "Cannot translate QEMU path into WSL: $LinuxQemuBinary"
    }
}

$LinuxRunner = "$LinuxRoot/NikoZ8S/tools/run_qemu_preflash_gate.py"
$arguments = @(
    $LinuxRunner,
    '--root', $LinuxRoot,
    '--run-root', $LinuxRunRoot,
    '--qemu', $LinuxQemuBinary,
    '--boot-timeout', $BootTimeout.ToString(),
    '--action-timeout', $ActionTimeout.ToString()
)
if ($SkipMenu) {
    $arguments += '--skip-menu'
}
if ($SkipPrerequisiteCheck) {
    $arguments += '--skip-prerequisite-check'
}

& wsl.exe -d $Distribution --exec python3 @arguments
if ($LASTEXITCODE -ne 0) {
    throw "QEMU preflash gate failed with exit code $LASTEXITCODE."
}
