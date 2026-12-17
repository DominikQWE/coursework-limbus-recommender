param(
    [string]$Page = 'http://127.0.0.1:8000/builder',
    [string]$Debugger = 'http://127.0.0.1:9229',
    [Parameter(Mandatory)][string]$ScreenshotDirectory,
    [switch]$RequireDemoAssets,
    [switch]$VerifyIntegrated
)

$ErrorActionPreference = 'Stop'
$target = (Invoke-RestMethod "$Debugger/json/list") | Where-Object url -eq $Page | Select-Object -First 1
if (!$target) { throw "Open $Page in the isolated Chromium/Edge debug session before running this check." }
$socket = [System.Net.WebSockets.ClientWebSocket]::new()
$script:commandId = 0

function Invoke-CDP([string]$Method, [hashtable]$Parameters) {
    $script:commandId++
    $id = $script:commandId
    $deadline = [System.Threading.CancellationTokenSource]::new(40000)
    try {
        $command = @{id = $id; method = $Method; params = $Parameters} | ConvertTo-Json -Compress -Depth 10
        $bytes = [Text.Encoding]::UTF8.GetBytes($command)
        $socket.SendAsync([ArraySegment[byte]]::new($bytes), [System.Net.WebSockets.WebSocketMessageType]::Text, $true, $deadline.Token).GetAwaiter().GetResult() | Out-Null
        do {
            $stream = [System.IO.MemoryStream]::new()
            try {
                do {
                    $buffer = New-Object byte[] 65536
                    $frame = $socket.ReceiveAsync([ArraySegment[byte]]::new($buffer), $deadline.Token).GetAwaiter().GetResult()
                    if ($frame.MessageType -eq 'Close') { throw 'Browser debugger closed the connection.' }
                    $stream.Write($buffer, 0, $frame.Count)
                } until ($frame.EndOfMessage)
                $reply = [Text.Encoding]::UTF8.GetString($stream.ToArray()) | ConvertFrom-Json
            } finally { $stream.Dispose() }
        } until ($reply.id -eq $id)
        if ($reply.error) { throw $reply.error.message }
        return $reply.result
    } finally { $deadline.Dispose() }
}

function Invoke-Browser([string]$Expression) {
    $reply = Invoke-CDP 'Runtime.evaluate' @{expression = $Expression; awaitPromise = $true; returnByValue = $true}
    if ($reply.exceptionDetails) {
        $description = $reply.exceptionDetails.exception.description
        if (!$description) { $description = $reply.exceptionDetails | ConvertTo-Json -Compress -Depth 8 }
        throw "$Expression - $description"
    }
    return $reply.result.value
}

function Set-Viewport([int]$Width, [int]$Height) {
    $null = Invoke-CDP 'Emulation.setDeviceMetricsOverride' @{width = $Width; height = $Height; deviceScaleFactor = 1; mobile = $false}
}

function Save-Screenshot([string]$Name, [switch]$ViewportOnly) {
    $dimensions = Invoke-Browser '(async () => { scrollTo(0, 0); await new Promise(done => setTimeout(done, 280)); return { width: innerWidth, height: innerHeight, fullHeight: document.documentElement.scrollHeight }; })()'
    $height = if ($ViewportOnly) { $dimensions.height } else { $dimensions.fullHeight }
    $clip = @{x = 0; y = 0; width = $dimensions.width; height = $height; scale = 1}
    $shot = Invoke-CDP 'Page.captureScreenshot' @{format = 'png'; clip = $clip; captureBeyondViewport = $true}
    [IO.File]::WriteAllBytes((Join-Path $ScreenshotDirectory $Name), [Convert]::FromBase64String($shot.data))
}

function Compare-BuilderCli($Generated) {
    $python = Join-Path $PSScriptRoot '../../.venv/Scripts/python.exe'
    $payload = $Generated.request | ConvertTo-Json -Compress -Depth 8
    $raw = $payload | & $python -B -X utf8 -m scripts.demo_optimize_build --builder-request -
    if ($LASTEXITCODE -ne 0) { throw "CLI failed for $($Generated.profile) / $($Generated.policy)" }
    $cli = $raw | ConvertFrom-Json
    $search = $cli.mechanical_search
    $equipment = $cli.ego.equipment.assignments | ForEach-Object { "$($_.assigned_sinner)|$($_.slot)|$($_.ego_id)" }
    if (($cli.roster.active.id_code -join '|') -cne ($Generated.active -join '|') -or
        ($cli.roster.support.id_code -join '|') -cne ($Generated.support -join '|') -or
        ($equipment -join ';') -cne ($Generated.ego -join ';') -or
        ($cli.fixed_identity_ids -join '|') -cne ($Generated.fixed -join '|') -or
        $cli.team_mechanics.schema_version -ne 'team_mechanics_v1' -or
        $search.selected_index -ne $Generated.selected -or $search.mechanical_index -ne $Generated.proposed -or
        $search.evaluated_candidates -ne $Generated.candidates -or $search.reason -ne $Generated.decision -or
        $search.context_sha256 -ne $Generated.context -or $search.manifest_sha256 -ne $Generated.manifest) {
        throw "CLI differs from browser/API for $($Generated.profile) / $($Generated.policy)"
    }
}

try {
    $socket.ConnectAsync([uri]$target.webSocketDebuggerUrl, [System.Threading.CancellationToken]::None).GetAwaiter().GetResult() | Out-Null
    $null = Invoke-CDP 'Page.reload' @{ignoreCache = $true}
    Start-Sleep -Milliseconds 600
    New-Item -Path $ScreenshotDirectory -ItemType Directory -Force | Out-Null
    $ScreenshotDirectory = (Resolve-Path -LiteralPath $ScreenshotDirectory).ProviderPath
    $null = Invoke-Browser (Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $PSScriptRoot 'builder_smoke.js'))
    Invoke-Browser 'builderSmoke.roster()' | ConvertTo-Json -Compress
    foreach ($width in 1920, 1366, 768, 390) {
        Set-Viewport $width 970
        Invoke-Browser "builderSmoke.layout($width)" | ConvertTo-Json -Compress
    }
    $null = Invoke-Browser 'builderSmoke.details()'
    $null = Invoke-CDP 'Input.dispatchKeyEvent' @{type = 'keyDown'; key = 'Escape'; code = 'Escape'; windowsVirtualKeyCode = 27}
    $null = Invoke-Browser 'builderSmoke.closed()'
    Set-Viewport 1440 1000
    if ($RequireDemoAssets) { Invoke-Browser 'builderSmoke.visuals("roster")' | ConvertTo-Json -Compress }
    Save-Screenshot '01-roster.png'
    $null = Invoke-Browser 'builderSmoke.details()'
    if ($RequireDemoAssets) { $null = Invoke-Browser 'document.querySelector("#identity-skills .skill-detail details").open = true' }
    Save-Screenshot '02-identity.png' -ViewportOnly
    $null = Invoke-Browser 'document.getElementById("identity-dialog-close").click()'
    $null = Invoke-Browser 'builderSmoke.closed()'
    $null = Invoke-Browser 'builderSmoke.mechanics()'
    Save-Screenshot '03-mechanics.png'
    $null = Invoke-Browser 'builderSmoke.ego()'
    if ($RequireDemoAssets) { Invoke-Browser 'builderSmoke.visuals("ego")' | ConvertTo-Json -Compress }
    Save-Screenshot '04-ego.png' -ViewportOnly
    $null = Invoke-Browser 'builderSmoke.supportComparison()'
    $null = Invoke-Browser 'builderSmoke.compare()'
    Save-Screenshot '05-comparison.png'
    Set-Viewport 390 850
    $null = Invoke-Browser 'builderSmoke.mobilePanels()'
    Set-Viewport 1440 1000
    Invoke-Browser 'builderSmoke.demo("bleed")' | ConvertTo-Json -Compress
    if ($RequireDemoAssets) { Invoke-Browser 'builderSmoke.visuals("roster")' | ConvertTo-Json -Compress }
    Save-Screenshot '06-bleed.png'
    Invoke-Browser 'builderSmoke.demo("burn")' | ConvertTo-Json -Compress
    if ($RequireDemoAssets) { Invoke-Browser 'builderSmoke.visuals("roster")' | ConvertTo-Json -Compress }
    Save-Screenshot '07-burn.png'
    $null = Invoke-Browser 'builderSmoke.controls()'
    if ($VerifyIntegrated) {
        foreach ($profile in @('bleed', 'burn', 'charge', 'poise', 'rupture', 'sinking', 'tremor')) {
            $generated = Invoke-Browser ('builderSmoke.generated("' + $profile + '")')
            Compare-BuilderCli $generated
            $generated | ConvertTo-Json -Compress -Depth 8
            if ($profile -eq 'charge' -or $profile -eq 'tremor') {
                Save-Screenshot "$profile-mechanical.png" -ViewportOnly
            }
        }
        $baseline = Invoke-Browser 'builderSmoke.generated("charge", "baseline")'
        Compare-BuilderCli $baseline
        $baseline | ConvertTo-Json -Compress -Depth 8
        Save-Screenshot 'charge-baseline.png' -ViewportOnly
        $fixed = Invoke-Browser 'builderSmoke.generated("charge", "mechanical", "lcb_sinner_faust")'
        Compare-BuilderCli $fixed
        $fixed | ConvertTo-Json -Compress -Depth 8
        Save-Screenshot 'charge-fixed.png' -ViewportOnly
    }
    'Browser scenarios passed.'
} finally {
    $socket.Dispose()
}
