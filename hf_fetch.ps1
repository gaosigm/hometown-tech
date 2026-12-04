<#
.SYNOPSIS
  Fetch a large file (Hugging Face or any HTTPS host) with several parallel range
  requests, verify its SHA-256, and put it where it is wanted.

.DESCRIPTION
  Built for the case where a single-connection download stalls behind a proxy or a
  flaky CDN DNS: eight connections each pull one contiguous range, the parts are
  joined, and the result is checked against -Sha256 before it is moved into place.
  Nothing is left behind on failure; the parts stay in -WorkDir so a rerun can be
  inspected.

.EXAMPLE
  .\hf_fetch.ps1 -Url 'https://huggingface.co/incoai/Qwen3.8-Flash-Next-DFlash2/resolve/<rev>/model.safetensors' `
      -Size 1206140008 -Sha256 'd6723f2a...' -OutFile 'E:\Strata-data\dflash2\src\model.safetensors'
#>
param(
    [Parameter(Mandatory = $true)][string]$Url,
    [Parameter(Mandatory = $true)][long]$Size,
    [Parameter(Mandatory = $true)][string]$Sha256,
    [Parameter(Mandatory = $true)][string]$OutFile,
    [int]$Connections = 8,
    [string]$WorkDir = (Join-Path $env:TEMP 'hf-fetch-work')
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$sha = $Sha256.ToLower()

New-Item -ItemType Directory -Force -Path $WorkDir, (Split-Path -Parent $OutFile) | Out-Null
$chunk = [math]::Ceiling($Size / $Connections)
Write-Host ("fetching {0:N0} bytes in {1} parts -> {2}" -f $Size, $Connections, $OutFile)

$jobs = for ($i = 0; $i -lt $Connections; $i++) {
    $s = $i * $chunk
    $e = [math]::Min($s + $chunk - 1, $Size - 1)
    $out = Join-Path $WorkDir ("part{0:D2}.bin" -f $i)
    Remove-Item -LiteralPath $out -ErrorAction SilentlyContinue
    Start-Job -ScriptBlock {
        param($url, $s, $e, $out)
        & curl.exe -sS -L --retry 5 --retry-delay 2 --max-time 3600 -r "$s-$e" -o $out $url
        if (Test-Path $out) { (Get-Item $out).Length } else { 0 }
    } -ArgumentList $Url, $s, $e, $out
}

$jobs | Wait-Job -Timeout 7200 | Out-Null
$stuck = $jobs | Where-Object { $_.State -ne 'Completed' }
if ($stuck) { $jobs | Stop-Job; $jobs | Remove-Job -Force; throw "download timed out: $($stuck.Name -join ',')" }

$total = 0
for ($i = 0; $i -lt $Connections; $i++) { $total += (Get-Item (Join-Path $WorkDir ("part{0:D2}.bin" -f $i))).Length }
$jobs | Remove-Job -Force
if ($total -ne $Size) { throw "size mismatch: got $total, wanted $Size" }

$tmp = Join-Path $WorkDir 'assembled.bin'
Remove-Item -LiteralPath $tmp -ErrorAction SilentlyContinue
$fs = [IO.File]::Create($tmp)
try {
    for ($i = 0; $i -lt $Connections; $i++) {
        $in = [IO.File]::OpenRead((Join-Path $WorkDir ("part{0:D2}.bin" -f $i)))
        try { $in.CopyTo($fs) } finally { $in.Dispose() }
    }
} finally { $fs.Dispose() }

$got = (Get-FileHash -LiteralPath $tmp -Algorithm SHA256).Hash.ToLower()
if ($got -ne $sha) { throw "sha256 mismatch: got $got, wanted $sha" }

Move-Item -LiteralPath $tmp -Destination $OutFile -Force
Write-Host "ok: $OutFile ($Size bytes, sha256 verified)"
