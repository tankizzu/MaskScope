# MaskScope - aggiornamento automatico
# Scarica l'ultima versione da GitHub e la mette al posto giusto.
# Lanciato dal pulsante "Aggiorna MaskScope" del nodo in DaVinci.

param([switch]$Auto)   # -Auto: controllo silenzioso all'avvio, senza riavviare DaVinci

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$base  = 'https://raw.githubusercontent.com/tankizzu/MaskScope/main'
$dest  = Join-Path $env:APPDATA 'MaskScope'
$fuses = Join-Path $env:APPDATA 'Blackmagic Design\DaVinci Resolve\Support\Fusion\Fuses'
$effetti = Join-Path $env:APPDATA 'Blackmagic Design\DaVinci Resolve\Support\Fusion\Templates\Edit\Effects'

$esito = Join-Path $dest 'aggiornamento.txt'
try {
    Write-Host ''
    Write-Host '  Aggiorno MaskScope...'
    New-Item -ItemType Directory -Force -Path $dest, $fuses, $effetti | Out-Null
    $prima = ''
    $fv = Join-Path $dest 'versione.txt'
    if (Test-Path $fv) { $prima = (Get-Content $fv -Raw).Trim() }

    if ($Auto) {
        # controllo leggero: scarico tutto solo se su GitHub c'e' una versione diversa
        $remota = (Invoke-WebRequest -UseBasicParsing -Uri ($base + '/versione.txt?t=' + [DateTimeOffset]::UtcNow.ToUnixTimeSeconds())).Content
        if ($remota -is [byte[]]) { $remota = [Text.Encoding]::UTF8.GetString($remota) }
        if ($remota.Trim() -eq $prima) { exit 0 }
    }

    $files = [ordered]@{
        'MaskScope.fuse'      = $fuses
        'MaskScope.setting'   = $effetti
        'SocialOverlay.fuse'  = $fuses
        'SocialOverlay.setting' = $effetti
        'socialoverlay.py'    = $dest
        'maskscope.py'        = $dest
        'maskscope_motore.py' = $dest
        'dipendenze.txt'      = $dest
        'versione.txt'        = $dest
        'aggiorna.ps1'        = $dest
    }
    $stamp = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    foreach ($f in $files.Keys) {
        $tmp = Join-Path $env:TEMP ('maskscope_' + $f)
        Invoke-WebRequest -UseBasicParsing -Uri ($base + '/' + $f + '?t=' + $stamp) -OutFile $tmp
        Move-Item -Force $tmp (Join-Path $files[$f] $f)
        Write-Host ('    ' + $f)
    }

    # l'effetto per la pagina Edit anche nella cartella comune di DaVinci (se Windows lo permette)
    try {
        $comune = Join-Path $env:ProgramData 'Blackmagic Design\DaVinci Resolve\Fusion\Templates\Edit\Effects'
        New-Item -ItemType Directory -Force -Path $comune -ErrorAction Stop | Out-Null
        Copy-Item -Force (Join-Path $effetti 'MaskScope.setting') $comune -ErrorAction Stop
        Copy-Item -Force (Join-Path $effetti 'SocialOverlay.setting') $comune -ErrorAction Stop
        Write-Host '    MaskScope.setting (cartella comune)'
    } catch { Write-Host '    (cartella comune non scrivibile: uso solo quella utente)' }

    # librerie aggiuntive, se una nuova versione ne richiede
    $python = Join-Path $dest 'venv\Scripts\python.exe'
    $uv = Get-ChildItem -Path (Join-Path $dest 'uv') -Filter 'uv.exe' -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    $req = Join-Path $dest 'dipendenze.txt'
    if ($uv -and (Test-Path $python) -and (Test-Path $req) -and ((Get-Content $req | Where-Object { $_ -match '\S' -and $_ -notmatch '^\s*#' }).Count -gt 0)) {
        Write-Host '  Controllo le librerie...'
        & $uv.FullName pip install --python $python -q -r $req
    }

    $v = (Get-Content (Join-Path $dest 'versione.txt') -Raw).Trim()
    Write-Host ''
    Write-Host ('  FATTO: MaskScope versione ' + $v)
    Set-Content -Path $esito -Value ('OK ' + $v)

    if ($Auto) {
        # aggiornamento silenzioso: niente riavvio, il nuovo MaskScope parte al prossimo avvio di DaVinci
        Set-Content -Path $esito -Value ('NUOVA ' + $v)
        exit 0
    }

    # spengo il servizio del motore: alla prossima richiesta riparte con i file nuovi
    $vivo = Join-Path $dest 'servizio_vivo.txt'
    if (Test-Path $vivo) {
        $pidServizio = ((Get-Content $vivo -Raw).Trim() -split '\s+')[1]
        if ($pidServizio) { Stop-Process -Id ([int]$pidServizio) -Force -ErrorAction SilentlyContinue }
        Remove-Item $vivo -Force -ErrorAction SilentlyContinue
    }

    # riavvio automatico di DaVinci: un aiutante invisibile aspetta che questa finestra
    # si chiuda (finche' e' aperta DaVinci e' bloccato), poi chiude DaVinci in modo
    # normale (se il progetto non e' salvato, DaVinci chiede se salvarlo) e lo riapre
    $resolve = Get-Process -Name 'Resolve' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($resolve -and $v -ne $prima) {
        $exe = $resolve.Path
        if (-not $exe) { $exe = Join-Path $env:ProgramFiles 'Blackmagic Design\DaVinci Resolve\Resolve.exe' }
        $aiutante = @"
`$ErrorActionPreference = 'SilentlyContinue'
Wait-Process -Id $PID -Timeout 120
Start-Sleep -Seconds 3
`$r = Get-Process -Id $($resolve.Id)
if (`$r) {
    [void]`$r.CloseMainWindow()
    if (-not `$r.WaitForExit(600000)) { exit }
}
Start-Sleep -Seconds 3
Start-Process -FilePath '$exe'
"@
        $file = Join-Path $env:TEMP 'maskscope_riavvio.ps1'
        Set-Content -Path $file -Value $aiutante -Encoding UTF8
        Start-Process powershell -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $file)
        Write-Host ''
        Write-Host '  Tra poco DaVinci si chiude e si riapre da solo.'
        Write-Host '  Se ti chiede di salvare il progetto, rispondi di si.'
    }
    else {
        Write-Host '  Nessun riavvio necessario.'
    }
}
catch {
    Write-Host ''
    Write-Host ('  ERRORE: ' + $_)
    Set-Content -Path $esito -Value ('ERRORE: ' + $_) -ErrorAction SilentlyContinue
    exit 1
}
