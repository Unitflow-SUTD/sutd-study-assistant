param(
    [string]$PythonPath = ""
)

$ErrorActionPreference = "Stop"
$repositoryRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$backendRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot "../services/backend"))
$venvRoot = Join-Path $backendRoot ".venv"
$venvPython = Join-Path $venvRoot "Scripts/python.exe"
$cacheRoot = Join-Path $repositoryRoot ".local/pip-cache"
$temporaryRoot = Join-Path $repositoryRoot ".local/python-temp"

function Test-UsablePython {
    param([string]$Executable, [string[]]$Prefix = @())
    if (-not $Executable -or -not (Test-Path -LiteralPath $Executable -PathType Leaf)) {
        return $false
    }
    if ($Executable -match '[\\/]Microsoft[\\/]WindowsApps[\\/]') {
        return $false
    }
    try {
        & $Executable @Prefix -c "import platform, struct, sys; ok = platform.python_implementation() == 'CPython' and sys.version_info[:2] == (3, 12) and platform.machine().lower() in ('amd64', 'x86_64') and struct.calcsize('P') == 8; raise SystemExit(0 if ok else 1)" 2>$null
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    }
}

try {
    $requirementsLock = Join-Path $backendRoot "requirements.lock"
    if (-not (Test-Path -LiteralPath $requirementsLock -PathType Leaf)) {
        throw "requirements.lock is missing. Restore it from this checkout before setup."
    }
    [IO.Directory]::CreateDirectory($cacheRoot) | Out-Null
    [IO.Directory]::CreateDirectory($temporaryRoot) | Out-Null
    $env:TEMP = $temporaryRoot
    $env:TMP = $temporaryRoot
    if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
        $selectedPython = $null
        $pythonPrefix = @()
        if ($PythonPath) {
            $candidate = [IO.Path]::GetFullPath($PythonPath)
            if (-not (Test-UsablePython -Executable $candidate)) {
                throw "PythonPath must point to Windows x64 CPython 3.12; the current lock does not support other versions or architectures."
            }
            $selectedPython = $candidate
        } else {
            $launcher = Get-Command py -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($launcher -and (Test-UsablePython -Executable $launcher.Source -Prefix @("-3.12"))) {
                $selectedPython = $launcher.Source
                $pythonPrefix = @("-3.12")
            }
            if (-not $selectedPython) {
                foreach ($commandName in @("python", "python3")) {
                    $candidates = @(Get-Command $commandName -CommandType Application -All -ErrorAction SilentlyContinue)
                    foreach ($command in $candidates) {
                        if (Test-UsablePython -Executable $command.Source) {
                            $selectedPython = $command.Source
                            break
                        }
                    }
                    if ($selectedPython) { break }
                }
            }
        }
        if (-not $selectedPython) {
            throw "Windows x64 CPython 3.12 was not found. Install it or use -PythonPath <python.exe>. The current lock does not support other versions or architectures."
        }
        Write-Host "Preparing a project-local Python environment..."
        & $selectedPython @pythonPrefix -m venv $venvRoot
        if ($LASTEXITCODE -ne 0) { throw "Could not create the project-local environment." }
    }
    if (-not (Test-UsablePython -Executable $venvPython)) {
        throw "The existing environment is not Windows x64 CPython 3.12. Check services/backend/.venv; the current lock does not support other versions or architectures."
    }
    & $venvPython -c "import importlib.util; raise SystemExit(0 if importlib.util.find_spec('pip') else 1)"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Finishing the project-local package installer..."
        & $venvPython -m ensurepip --upgrade --default-pip
        if ($LASTEXITCODE -ne 0) { throw "Could not prepare the project-local package installer." }
    }
    Write-Host "Installing the pinned connector dependencies with hash verification..."
    & $venvPython -m pip --isolated --disable-pip-version-check --cache-dir $cacheRoot install --index-url https://pypi.org/simple --only-binary=:all: --require-hashes -r $requirementsLock
    if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed. Check the network and Python environment." }
    Write-Host "Ready. Run start-course-sync.cmd to choose courses and download."
    Write-Host "Microsoft Edge must already be installed. Setup does not open school pages."
    exit 0
} catch {
    Write-Host "Setup failed: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
