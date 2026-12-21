param(
    [Parameter(Mandatory=$true)][string]$Root,
    [ValidateSet('headless','graphical')][string]$Mode = 'headless',
    [switch]$OpeningTrace
)
$ErrorActionPreference = 'Stop'
$player = Join-Path $Root 'player'
$exe = Join-Path $player 'Cuphead.exe'
$managed = Join-Path $player 'Cuphead_Data/Managed'
$observer = Join-Path $PSScriptRoot 'CupheadUnityBootAudioObservation.cs'
$helper = Join-Path $managed 'CupheadBootAudioObserver.dll'
$receipt = Join-Path $Root 'receipts'
$phase = 'configuration_refused'
$proc = $null
$gameProc = $null
$tracePath = Join-Path $Root 'opening.private.trace'
$rules = @()
function Test-CompleteReceipt([string]$Path, [int]$MaxBytes, [string]$Prefix) {
    try {
        $file = Get-Item -LiteralPath $Path -ErrorAction Stop
        if ($file.PSIsContainer -or $file.Length -gt $MaxBytes -or
            ($file.Attributes -band [System.IO.FileAttributes]::ReparsePoint)) { return $false }
        $content = Get-Content -LiteralPath $Path -Raw -ErrorAction Stop
        return ($content -and $content.StartsWith($Prefix,[System.StringComparison]::Ordinal) -and
                $content -cmatch '(\r?\n)end\r?\n$')
    } catch { return $false }
}

function Find-TracedGame($Launcher,[string]$Expected) {
    $rows = @(Get-CimInstance Win32_Process -Filter "Name='Cuphead.exe' OR Name='inject.exe'" -ErrorAction Stop)
    $matches = @($rows | Where-Object {
        $directParent = $_.ParentProcessId
        $_.ExecutablePath -eq $Expected -and
        ($directParent -eq $Launcher.Id -or
            ($rows | Where-Object { $_.Name -eq 'inject.exe' -and $_.ParentProcessId -eq $Launcher.Id -and
                $_.ProcessId -eq $directParent }))
    })
    if ($matches.Count -ne 1) { throw 'traced player identity unavailable' }
    return (Get-Process -Id $matches[0].ProcessId -ErrorAction Stop)
}

try {
    if ($OpeningTrace -and $Mode -ne 'graphical') { throw 'trace mode requires graphics' }
    if (!(Test-Path -LiteralPath $exe -PathType Leaf) -or (Test-Path -LiteralPath $helper)) { throw 'unexpected player' }
    New-Item -ItemType Directory -Path $receipt | Out-Null
    $phase = 'observer_compile_refused'
    $csc = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    $core = Join-Path $managed 'UnityEngine.CoreModule.dll'
    $audio = Join-Path $managed 'UnityEngine.AudioModule.dll'
    $mscorlib = Join-Path $managed 'mscorlib.dll'
    if (!(Test-Path -LiteralPath $mscorlib -PathType Leaf)) {
        $phase = 'original_mono_core_unavailable'
        throw 'original Mono profile missing'
    }
    & $csc /nologo /noconfig /nostdlib+ /target:library "/reference:$mscorlib" "/reference:$core" "/reference:$audio" "/out:$helper" "$observer" *> $null
    if ($LASTEXITCODE -ne 0) { throw 'observer compiler' }
    $phase = 'weaver_build_refused'
    $project = Join-Path $PSScriptRoot 'BootAudioWeaver/BootAudioWeaver.csproj'
    $build = Join-Path $Root 'weaver'
    & dotnet build "$project" -c Release -o "$build" --nologo *> $null
    if ($LASTEXITCODE -ne 0) { throw 'weaver build' }
    $phase = 'edition_or_weave_refused'
    $original = (Get-FileHash -LiteralPath (Join-Path $managed 'Assembly-CSharp.dll')).Hash
    $openingArgs = @()
    if ($Mode -eq 'graphical') { $openingArgs += (Join-Path $receipt 'opening-keys.private.txt') }
    $weave = @(& dotnet (Join-Path $build 'BootAudioWeaver.dll') "$managed" "$helper" @openingArgs 2>$null)
    if ($LASTEXITCODE -ne 0 -or $weave.Count -ne 1 -or $weave[0] -cne 'weave_complete') {
        $weavePhases = @(
            'weave_configuration_refused','weave_game_digest_refused','weave_module_read_refused',
            'weave_assembly_scope_refused','weave_observer_scope_refused','weave_manager_prefix_refused',
            'weave_selection_prefix_refused','weave_write_refused','weave_write_resolution_refused',
            'weave_event_scope_refused','weave_event_epilogue_refused','weave_event_readback_refused',
            'weave_events_body_refused','weave_events_target_refused','weave_events_ctor_refused',
            'weave_events_predicate_list_refused','weave_events_accessor_refused','weave_events_slot_refused',
            'weave_events_order_refused','weave_fx_prefix_refused','weave_fx_readback_refused','weave_title_prefix_refused','weave_title_readback_refused','weave_readback_refused','weave_replace_refused',
            'weave_startup_handoff_prefix_refused','weave_startup_handoff_readback_refused',
            'weave_startup_progress_prefix_refused','weave_startup_progress_readback_refused',
            'weave_cuphead_init_prefix_refused','weave_cuphead_init_readback_refused',
            'weave_online_boundary_prefix_refused','weave_online_boundary_readback_refused',
            'weave_opening_blit_refused','weave_opening_blit_readback_refused','weave_opening_keys_refused',
            'weave_opening_order_refused','weave_opening_order_readback_refused'
        )
        if ($weave.Count -eq 1 -and $weavePhases -ccontains $weave[0]) { $phase = $weave[0] }
        throw 'weave refused'
    }
    Write-Host 'Original boot audio player: weave_complete=true playability=false'

    $phase = 'network_isolation_unavailable'
    $connections = @(Get-NetConnectionProfile)
    if (!$connections.Count) { throw 'profile unavailable' }
    foreach ($connection in $connections) {
        $category = [string]$connection.NetworkCategory
        if ($category -eq 'DomainAuthenticated') { $category = 'Domain' }
        if (!(Get-NetFirewallProfile -Name $category).Enabled) { throw 'inactive firewall profile' }
    }
    foreach ($direction in @('Inbound','Outbound')) {
        $name = 'CupheadBootAudioObservation-' + [guid]::NewGuid().ToString()
        New-NetFirewallRule -Name $name -DisplayName $name -Direction $direction -Action Block -Enabled True -Profile Any -Program $exe | Out-Null
        $rules += $name
        if ((Get-NetFirewallRule -Name $name -PolicyStore ActiveStore).Enabled -ne 'True') {
            throw 'inactive isolation rule'
        }
    }

    $engine = Join-Path $player 'UnityPlayer.dll'
    if (!(Test-Path -LiteralPath $engine -PathType Leaf)) { $engine = $exe }
    $engineHash = (Get-FileHash -LiteralPath $engine).Hash
    $prefs = Join-Path $Root 'profile'
    New-Item -ItemType Directory -Path $prefs | Out-Null
    $launch = New-Object System.Diagnostics.ProcessStartInfo
    $launch.FileName = $exe
    $launch.WorkingDirectory = $player
    $launch.UseShellExecute = $false
    $launch.CreateNoWindow = ($Mode -eq 'headless')
    $launch.RedirectStandardOutput = $true
    $launch.RedirectStandardError = $true
    $launch.Environment.Clear()
    foreach ($key in @('SystemRoot','windir','SystemDrive','ComSpec','PATH')) {
        $value = [Environment]::GetEnvironmentVariable($key)
        if ($value) { $launch.Environment[$key] = $value }
    }
    foreach ($key in @('TEMP','TMP','APPDATA','LOCALAPPDATA','USERPROFILE')) { $launch.Environment[$key] = $prefs }
    $launch.Environment['CUPHEAD_AUDIO_PROBE_PRIVATE'] = $receipt
    if ($Mode -eq 'headless') {
        $launch.ArgumentList.Add('-batchmode')
        $launch.ArgumentList.Add('-nographics')
    } else {
        $launch.Environment['CUPHEAD_GRAPHICAL_READBACK'] = '1'
        if (!$OpeningTrace) {
            $launch.Environment['CUPHEAD_OPENING_CLOCK_PROBE'] = '1'
            $launch.Environment['CUPHEAD_OPENING_EFFECT_ORDER_PROBE'] = '1'
            $launch.Environment['CUPHEAD_OPENING_PRE_EFFECT_PROBE'] = '1'
        }
    }
    if ($OpeningTrace) {
        $phase = 'trace_launcher_unavailable'
        $traceTool = Join-Path $Root 'trace-tool'
        $traceBinary = Get-Content -LiteralPath (Join-Path $traceTool 'path.txt') -Raw -Encoding utf8
        if (!(Test-Path -LiteralPath $traceBinary -PathType Leaf) -or
            !$traceBinary.StartsWith("$traceTool\",[System.StringComparison]::OrdinalIgnoreCase) -or
            (Test-Path -LiteralPath $tracePath)) { throw 'bad trace launcher' }
        $launch.FileName = $traceBinary
        foreach ($arg in @('trace','--api','dxgi','--output',$tracePath,$exe)) { $launch.ArgumentList.Add($arg) }
        $launch.Environment['FLUSH_EVERY_MS'] = '1000'
        $launch.Environment['CUPHEAD_OPENING_TRACE_SURFACES'] = '1'
    }
    $launch.ArgumentList.Add('-logFile')
    $launch.ArgumentList.Add((Join-Path $Root 'unity.private.log'))
    Write-Host "Original Windows startup trial: launch_mode=$Mode; azahar=false"
    $phase = 'startup_callbacks_not_observed'
    $proc = [System.Diagnostics.Process]::Start($launch)
    $proc.BeginOutputReadLine()
    $proc.BeginErrorReadLine()
    $manager = Join-Path $receipt 'manager.private.txt'
    $selection = Join-Path $receipt 'selection.private.txt'
    $events = Join-Path $receipt 'events.private.txt'
    $fx = Join-Path $receipt 'screen-fx.private.txt'
    $titleCast = Join-Path $receipt 'title-cast.private.txt'
    $titleBranch = Join-Path $receipt 'title-branch.private.txt'
    $openingBlit = Join-Path $receipt 'opening-material-blit.private.txt'
    $openingRgba = Join-Path $receipt 'opening-rgba.private.txt'
    $openingTime = Join-Path $receipt 'opening-time.private.txt'
    $effectOrder = Join-Path $receipt 'opening-effect-entry-05.private.txt'
    $eventGrace = $null
    $clockGrace = $null
    $deadline = [DateTime]::UtcNow.AddSeconds(125)
    $managerValid = $false
    $selectionValid = $false
    while (!$proc.HasExited -and [DateTime]::UtcNow -lt $deadline) {
        Start-Sleep -Milliseconds 150
        if ($OpeningTrace -and (Test-Path -LiteralPath $tracePath -PathType Leaf) -and
            (Get-Item -LiteralPath $tracePath).Length -gt 2147483648) {
            $phase = 'trace_size_limit'
            throw 'private trace too large'
        }
        $managerValid = Test-CompleteReceipt $manager 262144 'cuphead-boot-audio-preawake-v2 '
        $selectionValid = Test-CompleteReceipt $selection 65536 'cuphead-noise-selection-v5 '
        if ($selectionValid -and ($managerValid -or (Test-Path -LiteralPath "$manager.refused" -PathType Leaf))) {
            if ($null -eq $eventGrace) { $eventGrace = [DateTime]::UtcNow.AddSeconds(95) }
            $eventsDone = (Test-CompleteReceipt $events 65536 'cuphead-boot-audio-add-events-v1 ') -or
                          (Test-Path -LiteralPath "$events.refused" -PathType Leaf)
            $fxDone = (Test-CompleteReceipt $fx 8388608 'cuphead-screen-fx-order-v1 ') -or
                      (Test-Path -LiteralPath "$fx.refused" -PathType Leaf)
            $titleDone = (Test-CompleteReceipt $titleCast 160 'cuphead-title-object-v1 ') -or
                (Test-CompleteReceipt $titleBranch 160 'cuphead-title-branch-v1 0')
            $blitDone = $Mode -eq 'headless' -or
                (Test-Path -LiteralPath "$openingBlit.refused" -PathType Leaf) -or
                ((Test-CompleteReceipt $openingBlit 512 'cuphead-opening-material-blit-v1 ') -and
                 ((Test-CompleteReceipt $openingRgba 384 'cuphead-opening-rgba-v1') -or
                  (Test-Path -LiteralPath "$openingRgba.refused" -PathType Leaf)))
            if ($OpeningTrace -and $blitDone -and $fxDone) { break }
            $regularDone = $eventsDone -and $fxDone -and $titleDone -and $blitDone
            if ($regularDone) {
                if ($Mode -eq 'headless' -or $OpeningTrace) { break }
                if ($null -eq $clockGrace) { $clockGrace = [DateTime]::UtcNow.AddSeconds(3) }
                $clockDone = (Test-CompleteReceipt $openingTime 1024 'cuphead-opening-coroutine-time-v1') -or
                    (Test-Path -LiteralPath "$openingTime.refused" -PathType Leaf)
                $effectSampled = Test-CompleteReceipt $effectOrder 256 'cuphead-opening-effect-entry-v2 '
                if (($clockDone -and $effectSampled) -or [DateTime]::UtcNow -ge $clockGrace) { break }
            }
            if ([DateTime]::UtcNow -ge $eventGrace) { break }
        }
    }
    if (!$selectionValid -or $proc.HasExited) {
        if ($proc.HasExited) { $phase = 'player_exited_before_capture' }
        elseif ($managerValid) { $phase = 'selection_callback_not_observed' }
        else { $phase = 'startup_callbacks_timed_out' }
        throw 'startup observations missing'
    }
    $phase = 'loaded_engine_identity_unverified'
    $gameProc = if ($OpeningTrace) { Find-TracedGame $proc $exe } else { $proc }
    if ($gameProc.Path -ne $exe) { throw 'unexpected executable identity' }
    $loaded = @($gameProc.Modules | Where-Object { $_.FileName -eq $engine })
    if ($loaded.Count -ne 1 -or (Get-FileHash -LiteralPath $loaded[0].FileName).Hash -ne $engineHash) {
        throw 'unexpected engine identity'
    }
    $phase = 'ambiguous_startup_instances'
    if (@(Get-ChildItem -LiteralPath $receipt -Filter '*.duplicate' | Where-Object { $_.Name -cne 'screen-fx.private.txt.duplicate' -and $_.Name -cne 'boot-prefab-awake.private.txt.duplicate' -and $_.Name -cnotmatch '^title-(boot-start|request|awake|enter|branch|load|clone|cast)\.private\.txt\.duplicate$' }).Count -or
        (Test-Path -LiteralPath "$selection.refused")) { throw 'ambiguous selection observation' }
    python -m tools.cuphead_builder.cuphead_title_audio_observation "$receipt" 2>$null
    python -m tools.cuphead_builder.cuphead_boot_audio_launch_status "$Root" 2>$null
    if ($Mode -ne 'headless' -and !$OpeningTrace) {
        python -m tools.cuphead_builder.cuphead_opening_pre_effect_observation "$receipt" 2>$null
    }
    if (Test-Path -LiteralPath "$manager.refused") { $managerValid = $false }
    $managerBit = if ($managerValid) { 'true' } else { 'false' }
    $phase = 'identity_receipt_not_published'
    Write-Output "prepatch_managed_sha256=$original" "loaded_engine_sha256=$engineHash" "manager_complete=$managerBit" |
        Set-Content -LiteralPath (Join-Path $receipt 'identity.private.txt') -Encoding ascii
    if (!$managerValid) {
        $phase = 'manager_observation_incomplete'
        throw 'manager observation missing'
    }
    Write-Host 'Original boot audio player: callbacks_observed=true playability=false scope_admission=false'
    if ($OpeningTrace) {
        $phase = 'trace_finish_unverified'
        if (!$gameProc.HasExited -and $gameProc.CloseMainWindow()) { $null = $gameProc.WaitForExit(6000) }
        if (!$gameProc.HasExited) { $gameProc.Kill(); $null = $gameProc.WaitForExit(5000) }
        if (!$proc.WaitForExit(8000)) { throw 'trace writer did not finish' }
        python -m tools.cuphead_builder.cuphead_opening_trace verify "$Root"
        if ($LASTEXITCODE -ne 0) { throw 'trace verification failed' }
        python -m tools.cuphead_builder.cuphead_opening_swapchain_observation "$Root"
    }
    exit 0
} catch {
    Write-Host "Original boot audio player: phase=$phase; playability=false"
    if ($null -ne $proc) {
        try {
            # Read only a bounded portion of the private log. Only fixed
            # diagnostic flags from the classifier appear in workflow output.
            python -m tools.cuphead_builder.cuphead_boot_audio_launch_status "$Root" 2>$null
        } catch {}
    }
    exit 1
} finally {
    if ($proc -and !$proc.HasExited) { try { $proc.Kill($true); $proc.WaitForExit(5000) | Out-Null } catch {} }
    foreach ($rule in $rules) { Remove-NetFirewallRule -Name $rule -ErrorAction SilentlyContinue }
}
