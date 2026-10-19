$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
$launchArguments = @($args)
$repositoryRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$backendRoot = Join-Path $repositoryRoot "services/backend"
$venvPython = Join-Path $backendRoot ".venv/Scripts/python.exe"
$env:UNITFLOW_HOME = $repositoryRoot
$env:PYTHONUTF8 = "1"

try {
    $needsSetup = -not (Test-Path -LiteralPath $venvPython -PathType Leaf)
    if (-not $needsSetup) {
        # Check local metadata only; this must never open the browser or a school page.
        & $venvPython -I -X utf8 -c "import importlib.metadata as m, sys, tomllib; expected=tomllib.load(open(sys.argv[1], 'rb'))['project']['version']; installed=next(m.distributions(name='unitflow-backend'), None); raise SystemExit(0 if sys.version_info[:2] == (3, 12) and installed and installed.version == expected else 1)" (Join-Path $backendRoot "pyproject.toml") 2>$null
        $needsSetup = $LASTEXITCODE -ne 0
    }
    if ($needsSetup) {
        Write-Host "首次启动或版本更新，正在准备本地运行环境。此步骤需要网络，不会打开学校页面。"
        & powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "setup-course-sync.ps1")
        if ($LASTEXITCODE -ne 0) {
            Write-Host "运行环境尚未准备完成。请根据上方提示处理后，再双击启动。" -ForegroundColor Red
            exit $LASTEXITCODE
        }
    }
    & $venvPython -I -X utf8 -m unitflow.adapters.edimension @launchArguments
    exit $LASTEXITCODE
} catch {
    Write-Host "启动未完成，请检查本地文件、Python 环境和目录权限。" -ForegroundColor Red
    exit 2
}
