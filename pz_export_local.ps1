#requires -Version 5.1
<#
.SYNOPSIS
    Export a local Project Zomboid server to a verified ZIP for the Linux importer.
.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File .\pz_export_local.ps1 -Name mrhungry
.EXAMPLE
    .\pz_export_local.ps1 -Name mrhungry -ConfigsOnly -DatabaseOnly
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[A-Za-z0-9_-]{1,80}$')]
    [string]$Name,
    [string]$Source = (Join-Path $env:USERPROFILE 'Zomboid'),
    [string]$Output = (Get-Location).Path,
    [switch]$ConfigsOnly,
    [switch]$WorldOnly,
    [switch]$PlayersOnly,
    [switch]$DatabaseOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Assert-GameClosed {
    if (Get-Process -Name 'ProjectZomboid*' -ErrorAction SilentlyContinue) {
        throw 'Close Project Zomboid and stop its local server before exporting.'
    }
    $java = Get-CimInstance Win32_Process -Filter "Name='java.exe' OR Name='javaw.exe'" -ErrorAction Stop
    if ($java | Where-Object { $_.CommandLine -match 'projectzomboid|zombie\.network\.GameServer|zombie\.gameStates' }) {
        throw 'Stop the local Project Zomboid Java process before exporting.'
    }
}

function Assert-RegularItem($Item) {
    if (($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw "Reparse point is not supported: $($Item.FullName)"
    }
}

function Get-Sha256($Stream) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        return ([BitConverter]::ToString($sha.ComputeHash($Stream))).Replace('-', '').ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
}

function Add-ExportFile($File, [string]$ArchivePath) {
    Assert-RegularItem $File
    if ($File.PSIsContainer) { throw "Expected file: $($File.FullName)" }
    if (-not $paths.Add($ArchivePath)) { throw "Duplicate archive path: $ArchivePath" }
    $files.Add([pscustomobject]@{
        Source = $File.FullName
        Path = $ArchivePath
        Size = [long]$File.Length
        Modified = $File.LastWriteTimeUtc
    })
}

function Add-Tree([string]$Directory, [string]$ArchivePrefix) {
    $item = Get-Item -LiteralPath $Directory -Force
    Assert-RegularItem $item
    if (-not $item.PSIsContainer) { throw "Expected directory: $Directory" }
    foreach ($child in Get-ChildItem -LiteralPath $Directory -Force) {
        Assert-RegularItem $child
        $key = $ArchivePrefix + '/' + $child.Name
        if ($child.PSIsContainer) {
            Add-Tree $child.FullName $key
        } else {
            Add-ExportFile $child $key
        }
    }
}

function Get-OptionalDirectory([string]$Parent, [string]$Child) {
    $path = Join-Path $Parent $Child
    if (-not (Test-Path -LiteralPath $path)) { return $null }
    $item = Get-Item -LiteralPath $path -Force
    Assert-RegularItem $item
    if (-not $item.PSIsContainer) { throw "Expected directory: $path" }
    return $item.FullName
}

function Assert-SourceUnchanged {
    foreach ($file in $files) {
        $item = Get-Item -LiteralPath $file.Source -Force
        Assert-RegularItem $item
        if ($item.PSIsContainer -or $item.Length -ne $file.Size -or $item.LastWriteTimeUtc -ne $file.Modified) {
            throw "Source changed during export: $($file.Source)"
        }
    }
    Assert-GameClosed
}

Assert-GameClosed
$root = Get-Item -LiteralPath $Source -Force
Assert-RegularItem $root
if (-not $root.PSIsContainer) { throw "Not a directory: $Source" }
$Source = $root.FullName
$full = -not ($ConfigsOnly -or $WorldOnly -or $PlayersOnly -or $DatabaseOnly)
$files = [Collections.Generic.List[object]]::new()
$paths = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
$components = [Collections.Generic.List[string]]::new()

if ($full -or $ConfigsOnly) {
    $dir = Get-OptionalDirectory $Source 'Server'
    $before = $files.Count
    if ($dir) {
        $configs = @(Get-ChildItem -LiteralPath $dir -Force -File)
        # Prefer the longest matching known server name, so foo does not collect foo_bar configs.
        $otherNames = @($configs | Where-Object { $_.Extension -ieq '.ini' } |
            ForEach-Object { $_.BaseName } | Where-Object { $_ -ine $Name })
        foreach ($file in $configs) {
            if (-not ($file.Name.StartsWith($Name + '.', [StringComparison]::OrdinalIgnoreCase) -or
                      $file.Name.StartsWith($Name + '_', [StringComparison]::OrdinalIgnoreCase))) { continue }
            $belongsElsewhere = $false
            foreach ($other in $otherNames) {
                if ($other.Length -gt $Name.Length -and
                    ($file.Name.StartsWith($other + '.', [StringComparison]::OrdinalIgnoreCase) -or
                     $file.Name.StartsWith($other + '_', [StringComparison]::OrdinalIgnoreCase))) {
                    $belongsElsewhere = $true
                    break
                }
            }
            if ($belongsElsewhere) { continue }
            $suffix = $file.Name.Substring($Name.Length)
            if ($suffix -ieq '.ini') { $suffix = '.ini' }
            if ($suffix -ieq '_SandboxVars.lua') { $suffix = '_SandboxVars.lua' }
            Add-ExportFile $file ('Server/' + $Name + $suffix)
        }
    }
    if ($files.Count -eq $before) { throw "No server configs found for $Name" }
    $components.Add('configs')
}

if ($full -or $DatabaseOnly) {
    $dir = Get-OptionalDirectory $Source 'db'
    if (-not $dir) { throw 'Missing db directory.' }
    $dbName = $Name + '.db'
    $db = Join-Path $dir $dbName
    if (-not (Test-Path -LiteralPath $db -PathType Leaf)) { throw "Missing database: $db" }
    foreach ($suffix in @('', '-wal', '-shm', '-journal')) {
        $path = Join-Path $dir ($dbName + $suffix)
        if (Test-Path -LiteralPath $path) {
            Add-ExportFile (Get-Item -LiteralPath $path -Force) ('db/' + $dbName + $suffix)
        }
    }
    $components.Add('database')
}

if ($full -or $WorldOnly -or $PlayersOnly) {
    $saves = Get-OptionalDirectory $Source 'Saves'
    $multi = if ($saves) { Get-OptionalDirectory $saves 'Multiplayer' } else { $null }
    if (-not $multi) { throw 'Missing Saves/Multiplayer directory.' }
    if ($full -or $WorldOnly) {
        $world = Get-OptionalDirectory $multi $Name
        if (-not $world) { throw "Missing world: $Name" }
        $before = $files.Count
        Add-Tree $world ('Saves/Multiplayer/' + $Name)
        if ($files.Count -eq $before) { throw "Empty world: $world" }
        $components.Add('world')
    }
    if ($full -or $PlayersOnly) {
        $playerName = $Name + '_player'
        $players = Get-OptionalDirectory $multi $playerName
        if ($players) {
            $before = $files.Count
            Add-Tree $players ('Saves/Multiplayer/' + $playerName)
            if ($files.Count -gt $before) { $components.Add('players') }
            else { throw "Empty player directory: $players" }
        } elseif ($PlayersOnly) {
            throw "Missing player directory: $playerName"
        } else {
            Write-Host '[INFO] Optional _player directory does not exist.'
        }
    }
}

if ($full) {
    foreach ($key in @("Server/$Name.ini", "Server/$($Name)_SandboxVars.lua", "db/$Name.db")) {
        if (-not $paths.Contains($key)) { throw "Incomplete full export; missing $key" }
    }
}
foreach ($file in $files) {
    if (($file.Path -ieq "Server/$Name.ini" -or
         $file.Path -ieq "Server/$($Name)_SandboxVars.lua" -or
         $file.Path -ieq "db/$Name.db") -and $file.Size -eq 0) {
        throw "Empty critical file: $($file.Source)"
    }
}
if ($files.Count -eq 0) { throw 'No files selected.' }

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$outputPath = [IO.Path]::GetFullPath($Output)
[void][IO.Directory]::CreateDirectory($outputPath)
$sourcePrefix = $Source.TrimEnd('\') + '\'
if ($outputPath.Equals($Source, [StringComparison]::OrdinalIgnoreCase) -or
    $outputPath.StartsWith($sourcePrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Output must be outside the Zomboid source directory.'
}
$stamp = Get-Date -Format 'yyyy-MM-dd_HH-mm-ss'
$destination = Join-Path $outputPath ($Name + '_' + $stamp + '.zip')
if (Test-Path -LiteralPath $destination) {
    $destination = Join-Path $outputPath ($Name + '_' + $stamp + '_' + [Guid]::NewGuid().ToString('N').Substring(0,8) + '.zip')
}
$temporary = Join-Path $outputPath ('.pz-export-' + [Guid]::NewGuid().ToString('N') + '.part')
$entries = [Collections.Generic.List[object]]::new()
$mode = if ($full) { 'full' } else { 'partial' }

try {
    $zip = [IO.Compression.ZipFile]::Open($temporary, [IO.Compression.ZipArchiveMode]::Create)
    try {
        $index = 0
        foreach ($file in $files) {
            $inputStream = [IO.File]::Open($file.Source, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
            try {
                if ($inputStream.Length -ne $file.Size) { throw "Source size changed: $($file.Source)" }
                $hash = Get-Sha256 $inputStream
                $inputStream.Position = 0
                $entry = $zip.CreateEntry($file.Path, [IO.Compression.CompressionLevel]::Optimal)
                $entryStream = $entry.Open()
                try { $inputStream.CopyTo($entryStream) } finally { $entryStream.Dispose() }
            } finally {
                $inputStream.Dispose()
            }
            $entries.Add([ordered]@{ path = $file.Path; size = $file.Size; sha256 = $hash })
            $index++
            if ($index % 100 -eq 0 -or $index -eq $files.Count) {
                Write-Progress -Activity 'Packaging Zomboid' -Status "$index / $($files.Count)" -PercentComplete (100 * $index / $files.Count)
            }
        }
        Write-Progress -Activity 'Packaging Zomboid' -Completed
        $manifest = [ordered]@{
            format_version = 1
            server = $Name
            mode = $mode
            components = @($components.ToArray())
            files = @($entries.ToArray())
        }
        $json = ConvertTo-Json -InputObject $manifest -Depth 6
        $entryStream = $zip.CreateEntry('manifest.json').Open()
        try {
            $bytes = [Text.UTF8Encoding]::new($false).GetBytes($json)
            $entryStream.Write($bytes, 0, $bytes.Length)
        } finally {
            $entryStream.Dispose()
        }
    } finally {
        $zip.Dispose()
    }

    Write-Host '[INFO] Verifying ZIP SHA-256...'
    $zip = [IO.Compression.ZipFile]::OpenRead($temporary)
    try {
        if ($zip.Entries.Count -ne ($entries.Count + 1) -or $null -eq $zip.GetEntry('manifest.json')) {
            throw 'ZIP entry count or manifest mismatch.'
        }
        foreach ($record in $entries) {
            $entry = $zip.GetEntry($record.path)
            if ($null -eq $entry -or $entry.Length -ne $record.size) { throw "Missing or truncated ZIP entry: $($record.path)" }
            $stream = $entry.Open()
            try { $actual = Get-Sha256 $stream } finally { $stream.Dispose() }
            if ($actual -ne $record.sha256) { throw "ZIP SHA-256 mismatch: $($record.path)" }
        }
    } finally {
        $zip.Dispose()
    }
    Assert-SourceUnchanged
    [IO.File]::Move($temporary, $destination)
    Write-Host "[OK] $mode export: $($files.Count) files; components: $($components -join ', ')"
    Write-Host "[OK] Archive: $destination"
    Write-Host '[INFO] Upload only this ZIP to /home/zomboid/import/ on the VPS.'
} finally {
    if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary -Force }
}
