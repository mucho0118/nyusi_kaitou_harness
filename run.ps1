# Windows launcher for AI/administrators. No admin privileges or global Python install.
# First use may retrieve a signed-distribution ZIP from python.org, with a pinned SHA-256.
# This script itself follows the machine's PowerShell execution policy.
$ErrorActionPreference = 'Stop'
$arguments = @($args)
$forcePortable = $false
if ($arguments.Count -gt 0 -and $arguments[0] -eq '--portable-python') {
    $forcePortable = $true
    $arguments = @($arguments | Select-Object -Skip 1)
}
$root = $PSScriptRoot
$version = '3.15.3'
$hashes = @{
    amd64 = '7a81e95e5d28752c0a22b3eb6511738ce22749c78d58785bcd41678477b1be50'
    win32 = '182d117abedca7bc2741039fef538c4048c144262ea421cff82bf3252b6db55c'
    arm64 = '6f31ac98574250e30522ca0e09fce5b1489ac89857b84091c0ec7955afee87d2'
}

function Test-Python([string] $exe) {
    if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { return $false }
    try {
        & $exe -I -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

function Assert-RealDirectory([string] $path) {
    if (Test-Path -LiteralPath $path) {
        $item = Get-Item -LiteralPath $path -Force
        if (-not $item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Unexpected folder or reparse point: $path"
        }
    }
}

function Get-PortablePython {
    $arch = $env:PROCESSOR_ARCHITEW6432
    if (-not $arch) { $arch = $env:PROCESSOR_ARCHITECTURE }
    switch ($arch.ToUpperInvariant()) {
        'AMD64' { $tag = 'amd64' }
        'X86'   { $tag = 'win32' }
        'ARM64' { $tag = 'arm64' }
        default { throw "Unsupported Windows CPU architecture: $arch" }
    }
    $cache = Join-Path $root '.runtime'
    Assert-RealDirectory $cache
    [void][IO.Directory]::CreateDirectory($cache)
    $target = Join-Path $cache "python-$version-$tag"
    Assert-RealDirectory $target
    $python = Join-Path $target 'python.exe'
    if (Test-Path -LiteralPath $target) {
        if (Test-Python $python) {
            Write-Host "Reusing local Python $version ($tag)."
            return $python
        }
        throw "Existing local runtime is incomplete. Stop; inspect the workspace before retrying."
    }

    $stage = Join-Path $cache ('.stage-' + [Guid]::NewGuid().ToString('N'))
    $zip = $stage + '.zip'
    try {
        Write-Host "Preparing Python $version ($tag) in the project folder; no global install."
        $url = "https://www.python.org/ftp/python/$version/python-$version-embed-$tag.zip"
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip -TimeoutSec 120
        $actual = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actual -ne $hashes[$tag]) {
            throw 'Python download SHA-256 did not match the official pinned checksum.'
        }
        [void][IO.Directory]::CreateDirectory($stage)
        Expand-Archive -LiteralPath $zip -DestinationPath $stage
        $pth = @(Get-ChildItem -LiteralPath $stage -Filter 'python*._pth' -File)
        if ($pth.Count -ne 1) { throw 'Unexpected embedded Python package layout.' }
        # Embedded Python ignores the ordinary script directory. Add only our repo root.
        $lines = @(Get-Content -LiteralPath $pth[0].FullName)
        $lines += '..\..'
        Set-Content -LiteralPath $pth[0].FullName -Value $lines -Encoding Ascii
        if (-not (Test-Python (Join-Path $stage 'python.exe'))) {
            throw 'The downloaded Python runtime could not start.'
        }
        if (Test-Path -LiteralPath $target) { throw 'Another setup is already preparing the runtime. Retry later.' }
        Move-Item -LiteralPath $stage -Destination $target
        if (-not (Test-Python $python)) { throw 'Local Python validation failed.' }
        Write-Host 'Local Python is ready.'
        return $python
    } finally {
        if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    }
}

$code = 1
Push-Location -LiteralPath $root
try {
    $python = $null
    if (-not $forcePortable) {
        foreach ($name in @('python.exe','python3.exe')) {
            foreach ($candidate in @(Get-Command $name -CommandType Application -All -ErrorAction SilentlyContinue)) {
                # A Windows Store alias is not an installed interpreter: do not launch the Store.
                if ($candidate.Source -match '[\\/]WindowsApps[\\/]') { continue }
                if (Test-Python $candidate.Source) { $python = $candidate.Source; break }
            }
            if ($python) { break }
        }
    }
    if (-not $python) { $python = Get-PortablePython }
    else { Write-Host 'Using existing Python.' }
    if ($arguments.Count -eq 0) { $arguments = @('doctor') }
    if ($arguments[0] -eq '--test') {
        & $python -X utf8 -m unittest discover -s $root -v
    } elseif ($arguments[0] -eq '--app') {
        $rest = @($arguments | Select-Object -Skip 1)
        & $python -X utf8 (Join-Path $root 'app.py') @rest
    } else {
        & $python -X utf8 (Join-Path $root 'harness.py') @arguments
    }
    $code = $LASTEXITCODE
} catch {
    Write-Error -ErrorAction Continue $_
    $code = 1
} finally {
    Pop-Location
}
exit $code
