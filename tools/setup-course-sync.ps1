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
    $projectFile = Join-Path $backendRoot "pyproject.toml"
    $projectVersion = & $venvPython -I -c "import sys, tomllib; print(tomllib.load(open(sys.argv[1], 'rb'))['project']['version'])" $projectFile
    if ($LASTEXITCODE -ne 0 -or -not ($projectVersion -match '^\d+\.\d+\.\d+$')) {
        throw "Could not read the local project version. Restore pyproject.toml before setup."
    }
    $wheelDirectory = Join-Path $backendRoot "wheels"
    if (Test-Path -LiteralPath $wheelDirectory -PathType Container) {
        # Trial bundles install the reviewed wheel; never select a different version by wildcard.
        $wheelName = "unitflow_backend-$projectVersion-py3-none-any.whl"
        $wheelPath = Join-Path $wheelDirectory $wheelName
        $checksumPath = Join-Path $wheelDirectory "SHA256SUMS"
        if (-not (Test-Path -LiteralPath $wheelPath -PathType Leaf) -or -not (Test-Path -LiteralPath $checksumPath -PathType Leaf)) {
            throw "The bundled wheel or SHA256SUMS is missing. Extract a complete trial bundle again."
        }
        $expectedHash = @()
        foreach ($line in Get-Content -LiteralPath $checksumPath) {
            if ($line -match '^([a-fA-F0-9]{64})  (.+)$' -and $Matches[2] -eq $wheelName) {
                $expectedHash += $Matches[1].ToLowerInvariant()
            }
        }
        $actualHash = (Get-FileHash -LiteralPath $wheelPath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($expectedHash.Count -ne 1 -or $expectedHash[0] -ne $actualHash) {
            throw "The bundled wheel checksum did not match. Do not install this copy."
        }
        Write-Host "Installing the local Unitflow trial package..."
        & $venvPython -m pip --isolated --disable-pip-version-check install --no-index --no-deps --force-reinstall $wheelPath
    } else {
        $buildLock = Join-Path $backendRoot "requirements-build.lock"
        if (-not (Test-Path -LiteralPath $buildLock -PathType Leaf)) {
            throw "requirements-build.lock is missing. Restore it before installing this source checkout."
        }
        Write-Host "Preparing the fixed local build backend with hash verification..."
        & $venvPython -m pip --isolated --disable-pip-version-check --cache-dir $cacheRoot install --index-url https://pypi.org/simple --only-binary=:all: --require-hashes -r $buildLock
        if ($LASTEXITCODE -ne 0) { throw "The fixed build backend could not be prepared." }
        Write-Host "Installing this local Unitflow source package..."
        & $venvPython -m pip --isolated --disable-pip-version-check install --no-index --no-deps --no-build-isolation --force-reinstall $backendRoot
    }
    if ($LASTEXITCODE -ne 0) { throw "The local Unitflow package could not be installed." }
    & $venvPython -I -c "import importlib.metadata as m, sys; from unitflow.adapters.edimension import Settings, SyncClient; assert m.version('unitflow-backend') == sys.argv[1]" $projectVersion
    if ($LASTEXITCODE -ne 0) { throw "The installed Unitflow API did not pass its import check." }
    $courseEntry = Join-Path $venvRoot "Scripts/unitflow-course-sync.exe"
    if (-not (Test-Path -LiteralPath $courseEntry -PathType Leaf)) { throw "The course-sync command was not installed." }
    & $courseEntry --help | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "The installed course-sync command did not pass its help check." }
    Write-Host "Ready. Open the launcher in the project root to choose courses and download."
    Write-Host "Microsoft Edge must already be installed. Setup does not open school pages."
    exit 0
} catch {
    Write-Host "Setup failed: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
