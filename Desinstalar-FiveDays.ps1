[CmdletBinding()]
param(
    [string]$InstallDir,
    [ValidateSet("PreserveWeights","Full")][string]$Mode,
    [switch]$Preview
)
$ErrorActionPreference = 'Stop'
$AppName = 'FiveDays Community Preview.exe'
$KnownHashes = @(
    'fb0b9b327b0fdfa26491d3459c9b2dce40fa0becaf8811ecb4a1ec8e5d635819',
    'd93bf33520973db5dc488961034892d7c116889d09d310e48fc7b4ad259fada0',
    'c8b53fb873bf88145c2094ab80c19b5522af81db3416bf7c252fa10ecd8c8502',
    '4627e41e52293555a8c340a9f244a198750021569af969b40a2c77cf1ed8ccf6',
    'f3f280392bf1d57b5c2159381ddac1c70dc6e72e04cea2d130a8fd41edfae5f3'
)
$KnownSetupHash = '92cda5e4b197fbba43aa9df096dfa06c9d96fc6639d8068c110d64f28da161bd'
$AllowedFiles = @($AppName,'README.md','MODELOS.md','LLM-INSTALL.md','TREINAMENTO.md','training-plan.json')
$AllowedDirectories = @('local-models','local-data','third-party-notices','.fivedays-update')
function Get-LocalSha256([string]$Path) {
    $stream=[IO.File]::OpenRead($Path)
    $sha=[Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','').ToLowerInvariant()) }
    finally { $sha.Dispose();$stream.Dispose() }
}
function IsPlain($Item) {
    return (($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0)
}
function Get-PlainInstallation([string]$Path) {
    if ([string]::IsNullOrWhiteSpace($Path)) { throw 'Informe uma pasta de instalacao.' }
    if ($Path -notmatch '^[a-zA-Z]:\\') { throw 'Informe o caminho absoluto de uma pasta local do Windows.' }
    $item = Get-Item -LiteralPath $Path -Force
    if (-not $item.PSIsContainer -or $item.PSProvider.Name -ne 'FileSystem') { throw 'A pasta nao e valida.' }
    $root = $item.FullName.TrimEnd('\')
    if ($root -eq [IO.Path]::GetPathRoot($root).TrimEnd('\')) { throw 'Nunca desinstale a raiz de um disco.' }
    $ancestor = $item
    while ($null -ne $ancestor) {
        if (-not (IsPlain $ancestor)) { throw 'Pasta ou ancestral com redirecionamento; nada removido.' }
        $ancestor = $ancestor.Parent
    }
    if (Test-Path -LiteralPath (Join-Path $root '.git')) { throw 'Este e um checkout de codigo-fonte; nada removido.' }
    $here = [IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')
    $prefix = $root + '\'
    if ($here -eq $root -or $here.StartsWith($prefix,[StringComparison]::OrdinalIgnoreCase)) { throw 'Execute o desinstalador de fora da pasta que sera removida.' }
    $app = Get-Item -LiteralPath (Join-Path $root $AppName) -Force
    if ($app.PSIsContainer -or -not (IsPlain $app)) { throw 'Aplicativo desconhecido ou redirecionado.' }
    $hash = (Get-LocalSha256 $app.FullName)
    if ($KnownHashes -notcontains $hash) { throw 'Versao nao reconhecida. Atualize o desinstalador; nada removido.' }
    $preserve = @('local-models','local-data')
    $conditionalModelDirs = @()
    $dataDir = Join-Path $root 'local-data'
    $pref = Join-Path $dataDir 'model-location.json'
    if (Test-Path -LiteralPath $pref -PathType Leaf) {
        if (-not (IsPlain (Get-Item -LiteralPath $dataDir -Force)) -or -not (IsPlain (Get-Item -LiteralPath $pref -Force))) { throw 'Preferencia redirecionada; nada removido.' }
        $selected = (Get-Content -LiteralPath $pref -Raw | ConvertFrom-Json).directory
        if ($selected -isnot [string] -or $selected -notmatch '^[a-zA-Z]:\\') { throw 'Destino de modelos invalido; nada removido.' }
        $modelRoot = [IO.Path]::GetFullPath($selected).TrimEnd('\')
        if ($modelRoot -eq $root) { $conditionalModelDirs += @('models','embedding') }
        elseif ($modelRoot.StartsWith($prefix,[StringComparison]::OrdinalIgnoreCase)) {
            $relative = $modelRoot.Substring($prefix.Length)
            $top = $relative.Split('\')[0]
            if ($AllowedDirectories -contains $top) { $preserve += $top }
            elseif (-not $relative.Contains('\')) { $conditionalModelDirs += $top }
            else { throw 'Pasta de modelos interna nao dedicada; nada removido.' }
        }
    }
    $preserve += $conditionalModelDirs
    $unexpected = @()
    foreach ($entry in Get-ChildItem -LiteralPath $root -Force) {
        if (-not (IsPlain $entry)) { throw 'Redirecionamento encontrado na pasta; nada removido.' }
        if ($entry.PSIsContainer) {
            if ($AllowedDirectories -notcontains $entry.Name -and $conditionalModelDirs -notcontains $entry.Name) { $unexpected += $entry.Name }
        } elseif ($AllowedFiles -contains $entry.Name) {
            continue
        } elseif ($entry.Name -eq 'FiveDays Community Setup.exe') {
            if ((Get-LocalSha256 $entry.FullName) -ne $KnownSetupHash) { $unexpected += $entry.Name }
        } elseif ($entry.Name -match '^FiveDays-(previous|failed)-[0-9a-fA-F]{32}\.bak$') {
            if ($KnownHashes -notcontains (Get-LocalSha256 $entry.FullName)) { $unexpected += $entry.Name }
        } else { $unexpected += $entry.Name }
    }
    if ($unexpected.Count -gt 0) { throw ('Pasta compartilhada ou arquivos desconhecidos: ' + ($unexpected -join ', ') + '. Nada removido.') }
    # Do not traverse reparse points. Enumerate one directory at a time.
    $pending = New-Object 'System.Collections.Generic.Stack[string]'
    $pending.Push($root)
    [long]$bytes = 0
    [long]$count = 0
    while ($pending.Count -gt 0) {
        $dir = $pending.Pop()
        foreach ($entry in Get-ChildItem -LiteralPath $dir -Force) {
            if (-not (IsPlain $entry)) { throw 'Link ou ponto de montagem encontrado; nada removido.' }
            if (-not $entry.FullName.StartsWith($prefix,[StringComparison]::OrdinalIgnoreCase)) { throw 'Arquivo fora do escopo; nada removido.' }
            if ($entry.PSIsContainer) { $pending.Push($entry.FullName) }
            else { $bytes += $entry.Length; $count++ }
        }
    }
    $targets = @(Get-ChildItem -LiteralPath $root -Force | Where-Object { $Mode -eq 'Full' -or $preserve -notcontains $_.Name } | Sort-Object Name)
    return [pscustomobject]@{Root=$root; AppHash=$hash; Files=$count; Bytes=$bytes; Preserve=$preserve; Targets=$targets}
}
function Assert-Closed([string]$Root) {
    $prefix=$Root+'\'
    foreach ($p in @(Get-Process -Name 'FiveDays Community Preview','llama-server','FiveDaysUpdateHelper' -ErrorAction SilentlyContinue)) {
        try { $path=$p.Path } catch { $path=$null }
        if (-not $path) { throw 'Feche o aplicativo e runtimes ativos antes de desinstalar; nada removido.' }
        if ($path.StartsWith($prefix,[StringComparison]::OrdinalIgnoreCase)) { throw 'Feche o FiveDays, seu runtime e atualizador antes de continuar; nada removido.' }
    }
}
function Find-Installations {
    $paths = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    # Existing installer defaults; localized Windows paths use environment variables.
    foreach ($version in @('0.2.4','0.2.3','0.2.2','0.2.1','0.2')) {
        if ($env:LOCALAPPDATA) { [void]$paths.Add((Join-Path $env:LOCALAPPDATA ('FiveDaysCommunity-'+$version))) }
    }
    # A running official application can reveal a custom install path.
    foreach ($proc in @(Get-Process -Name 'FiveDays Community Preview' -ErrorAction SilentlyContinue)) {
        try { if ($proc.Path -and [IO.Path]::GetFileName($proc.Path) -eq $AppName) { [void]$paths.Add([IO.Path]::GetDirectoryName($proc.Path)) } } catch {}
    }
    # Only exact application-named shortcuts/registry entries, never private history.
    foreach ($key in @('HKCU:\Software\Microsoft\Windows\CurrentVersion\App Paths\FiveDays Community Preview.exe','HKLM:\Software\Microsoft\Windows\CurrentVersion\App Paths\FiveDays Community Preview.exe')) {
        try {
            if (Test-Path -LiteralPath $key) {
                $value=(Get-Item -LiteralPath $key).GetValue('')
                if($value -is [string] -and [IO.Path]::GetFileName($value) -eq $AppName){[void]$paths.Add([IO.Path]::GetDirectoryName($value))}
            }
        } catch {}
    }
    $shortcutDirs=@([Environment]::GetFolderPath('DesktopDirectory'),[Environment]::GetFolderPath('Programs'),[Environment]::GetFolderPath('CommonPrograms'))
    try {
        $shell=New-Object -ComObject WScript.Shell
        foreach($dir in $shortcutDirs) {
            if([string]::IsNullOrWhiteSpace($dir) -or -not (Test-Path -LiteralPath $dir -PathType Container)){continue}
            foreach($link in @(Get-ChildItem -LiteralPath $dir -Filter 'FiveDays*.lnk' -File -ErrorAction SilentlyContinue)) {
                if(-not (IsPlain $link)){continue}
                try {
                    $target=$shell.CreateShortcut($link.FullName).TargetPath
                    if($target -and [IO.Path]::GetFileName($target) -eq $AppName){[void]$paths.Add([IO.Path]::GetDirectoryName($target))}
                }catch{}
            }
        }
    }catch{}
    # Bounded one-level lookup of FiveDays-named folders, not a recursive disk search.
    $parents=@($env:LOCALAPPDATA,$env:ProgramFiles,${env:ProgramFiles(x86)})
    foreach($drive in @(Get-PSDrive -PSProvider FileSystem | Where-Object {$_.Root -match '^[a-zA-Z]:\\$' -and -not $_.DisplayRoot})){
        $parents+=@($drive.Root,(Join-Path $drive.Root 'Apps'),(Join-Path $drive.Root 'Applications'))
    }
    foreach($parent in $parents | Where-Object {$_} | Sort-Object -Unique){
        if(-not (Test-Path -LiteralPath $parent -PathType Container)){continue}
        try {
            if(-not (IsPlain (Get-Item -LiteralPath $parent -Force))){continue}
            foreach($dir in @(Get-ChildItem -LiteralPath $parent -Filter 'FiveDays*' -Directory -ErrorAction SilentlyContinue)){
                if(IsPlain $dir){[void]$paths.Add($dir.FullName)}
            }
        } catch {}
    }
    $recognized=@()
    foreach($candidate in $paths){
        if(-not (Test-Path -LiteralPath (Join-Path $candidate $AppName) -PathType Leaf -ErrorAction SilentlyContinue)){continue}
        try {$plan=Get-PlainInstallation $candidate; $recognized+=$plan.Root}catch{}
    }
    return @($recognized|Sort-Object -Unique)
}
try {
    if (-not $InstallDir) {
        Write-Host 'FiveDays Community - localizando instalacoes oficiais...'
        $found=@(Find-Installations)
        if($found.Count -eq 1){
            $InstallDir=$found[0]
            Write-Host ('Detectado automaticamente: '+$InstallDir)
        } elseif($found.Count -gt 1) {
            Write-Host 'Mais de uma instalacao reconhecida; escolha somente a desejada:'
            for($i=0;$i -lt $found.Count;$i++){Write-Host ("{0} - {1}" -f ($i+1),$found[$i])}
            if($Preview){Write-Host 'PREVIA: use -InstallDir com um dos caminhos exibidos. Nada removido.';exit 2}
            $choice=Read-Host 'Numero da instalacao (Enter cancela)'
            $number=0
            if(-not [int]::TryParse($choice,[ref]$number) -or $number -lt 1 -or $number -gt $found.Count){Write-Host 'Cancelado; nada removido.';exit 0}
            $InstallDir=$found[$number-1]
        } else {
            Write-Host 'Nenhuma instalacao reconhecida automaticamente nas pastas comuns.'
            if($Preview){Write-Host 'Execute novamente sem -Preview para selecionar a pasta, ou informe -InstallDir. Nada removido.';exit 2}
            Add-Type -AssemblyName System.Windows.Forms
            $picker=New-Object System.Windows.Forms.FolderBrowserDialog
            try {
                $picker.Description='Selecione a pasta DEDICADA ao FiveDays Community Preview instalado'
                $picker.ShowNewFolderButton=$false
                if($picker.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK){Write-Host 'Cancelado; nada removido.';exit 0}
                $InstallDir=$picker.SelectedPath
            }finally{$picker.Dispose()}
        }
    }
    if (-not $Mode) {
        if ($Preview) { $Mode='PreserveWeights' }
        else {
            Write-Host '1 - Desinstalar aplicativo, manter pesos e dados locais para reinstalar'
            Write-Host '2 - Desinstalar completamente, incluindo pesos e dados dentro da pasta'
            $choice=Read-Host 'Escolha 1 ou 2 (Enter cancela)'
            if ($choice -eq '1') { $Mode='PreserveWeights' }
            elseif ($choice -eq '2') { $Mode='Full' }
            else { Write-Host 'Cancelado; nada removido.'; exit 0 }
        }
    }
    $plan=Get-PlainInstallation $InstallDir
    Write-Host ('Instalacao verificada: '+$plan.Root)
    Write-Host ('Arquivos totais: '+$plan.Files+' | bytes totais: '+$plan.Bytes)
    Write-Host ('Modo: '+$Mode)
    if ($Mode -eq 'Full') {
        Write-Host 'A pasta dedicada inteira sera removida, incluindo executavel, runtime interno, ajustes, dados, modelos e treinamentos existentes DENTRO dela.'
    } else {
        Write-Host 'Executavel, documentos e backups internos serao removidos.'
        Write-Host ('Pastas de pesos e dados preservadas, se existentes: '+(($plan.Preserve|Sort-Object -Unique) -join ', '))
        Write-Host 'Runtime dentro da pasta de modelos tambem fica preservado para reutilizacao.'
    }
    Write-Host 'Pastas externas de modelos, outros programas, repositorios e arquivos fora dessa pasta ficam intactos.'
    Write-Host 'Itens de primeiro nivel que serao removidos:'
    $plan.Targets | ForEach-Object { Write-Host ('  '+$_.Name) }
    if ($Preview) { Write-Host 'PREVIA: nenhum arquivo removido.'; exit 0 }
    Assert-Closed $plan.Root
    Write-Host 'Faca backup dos dados que desejar conservar. Os itens serao enviados a Lixeira; esvazie manualmente apenas se desejar liberar espaco.'
    $expected = if ($Mode -eq 'Full') {'DESINSTALAR COMPLETAMENTE'} else {'DESINSTALAR PRESERVANDO PESOS'}
    $confirm=Read-Host ('Digite '+$expected+' para confirmar')
    if ($confirm -cne $expected) { Write-Host 'Cancelado; nada removido.'; exit 0 }
    # Repeat all scope, hash and tree checks immediately before removing anything.
    $final=Get-PlainInstallation $plan.Root
    if($final.Root -ne $plan.Root -or $final.AppHash -ne $plan.AppHash -or $final.Files -ne $plan.Files -or $final.Bytes -ne $plan.Bytes -or (($final.Targets.Name -join '|') -ne ($plan.Targets.Name -join '|'))){throw 'A instalacao mudou durante a confirmacao; nada removido.'}
    Assert-Closed $final.Root
    Add-Type -AssemblyName Microsoft.VisualBasic
    if ($Mode -eq 'Full') {
        [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($final.Root,[Microsoft.VisualBasic.FileIO.UIOption]::AllDialogs,[Microsoft.VisualBasic.FileIO.RecycleOption]::SendToRecycleBin,[Microsoft.VisualBasic.FileIO.UICancelOption]::ThrowException)
        if (Test-Path -LiteralPath $final.Root) { throw 'A pasta permanece. Confira antes de tentar novamente.' }
    } else {
        foreach ($target in $final.Targets) {
            $item=Get-Item -LiteralPath $target.FullName -Force
            if ($item.DirectoryName -ne $final.Root -and $item.Parent.FullName -ne $final.Root) { throw 'Caminho fora do escopo. Operacao interrompida.' }
            if (-not (IsPlain $item) -or $final.Preserve -contains $item.Name) { throw 'Item protegido. Operacao interrompida.' }
            if ($item.PSIsContainer) {
                [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($item.FullName,[Microsoft.VisualBasic.FileIO.UIOption]::AllDialogs,[Microsoft.VisualBasic.FileIO.RecycleOption]::SendToRecycleBin,[Microsoft.VisualBasic.FileIO.UICancelOption]::ThrowException)
            } else {
                [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($item.FullName,[Microsoft.VisualBasic.FileIO.UIOption]::AllDialogs,[Microsoft.VisualBasic.FileIO.RecycleOption]::SendToRecycleBin,[Microsoft.VisualBasic.FileIO.UICancelOption]::ThrowException)
            }
        }
        if(Test-Path -LiteralPath (Join-Path $final.Root $AppName)){throw 'Executavel permanece na pasta.'}
    }
    Write-Host 'FiveDays desinstalado. Pastas externas preservadas.'
    exit 0
} catch {
    Write-Error $_.Exception.Message -ErrorAction Continue
    exit 1
}
