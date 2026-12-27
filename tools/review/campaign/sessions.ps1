# SPDX-License-Identifier: GPL-3.0-or-later
# Read only model sessions. Only JSON requests go back to the local editor.
param([Parameter(Mandatory)][string]$Folder, [int]$Workers=3)
$ErrorActionPreference='Stop'
$homeDir=(Resolve-Path -LiteralPath $Folder).Path
$exe=(Get-Command codex -CommandType Application|Select-Object -First 1).Source
1..$Workers | ForEach-Object -Parallel {
    $ErrorActionPreference='Stop'
    $worker=$_
    $manifest=Get-Content -Raw -LiteralPath (Join-Path $using:homeDir '../manifest.json') | ConvertFrom-Json
    $base=$using:homeDir
    $app=$using:exe
    $OutputEncoding=[Text.UTF8Encoding]::new($false)
    while (!(Test-Path -LiteralPath "$base/STOP")){
        $files=Get-ChildItem -LiteralPath $base -Filter '*.prompt' -File|Sort-Object LastWriteTime
        $worked=$false
        foreach ($f in $files) {
            if ($f.Name -notmatch '^([a-z0-9-]+)\.([123])\.prompt$'){continue}
            $key=$Matches[1]
            $index=[array]::IndexOf($manifest,$key)
            if ($index -lt 0 -or ($index % $using:Workers) -ne ($worker-1)){continue}
            $step=[int]$Matches[2]
            $work="$base/$key.$step"
            [IO.File]::Move($f.FullName,"$work.in")
            if (![IO.File]::Exists("$work.in")){continue}
            $worked=$true
            $dir="$base/$key"
            [IO.Directory]::CreateDirectory($dir)|Out-Null
            Set-Location -LiteralPath $dir
            $clock=[Diagnostics.Stopwatch]::StartNew()
            $response=@{duration=0;error='no final answer'}
            try {
                $request=[IO.File]::ReadAllText("$work.in")
                $common=@('exec','--skip-git-repo-check','--no-subagents','--no-read-memories','--web-search','disabled','-s','read-only','-m','gpt-6.3-astra','--effort','medium','-c','features.shell_tool=false','--json','-')
                if($step -gt 1){
                    $thread=[IO.File]::ReadAllText("$dir/thread")
                    if($thread -notmatch '^[0-9a-f-]{36}$'){throw 'invalid thread'}
                    $common=@('exec','resume','--skip-git-repo-check','--json',$thread,'-')
                }
                $events=$request | & $app @common 2> "$work.err"
                $events|Set-Content -LiteralPath "$work.log"
                foreach($line in $events) {
                    $evt=$line | ConvertFrom-Json -Depth 80
                    if($evt.type -eq 'thread.started'){
                        if($step -eq 1){[IO.File]::WriteAllText("$dir/thread",$evt.thread_id)}
                        elseif ($thread -ne $evt.thread_id){throw 'wrong session'}
                    }
                    if($evt.type -eq 'turn.completed'){$response.usage=$evt.usage}
                    if($evt.type -eq 'item.completed' -and $evt.item.type -eq 'agent_message'){
                        $response.text=$evt.item.text
                        $response.Remove('error')
                    }
                    if($evt.type -eq 'item.completed' -and $evt.item.type -in 'command_execution','mcp_tool_call','web_search','file_change'){throw 'nonprotocol tool call'}
                }
            } catch {$response.error=$_.Exception.Message}
            $response.duration=$clock.Elapsed.TotalSeconds
            $response|ConvertTo-Json -Depth 20 -Compress|Set-Content -LiteralPath "$work.tmp"
            Move-Item -LiteralPath "$work.tmp" -Destination "$work.json"
            Set-Location -LiteralPath $base
            break
        }
        if(!$worked){Start-Sleep -Milliseconds 750}
    }
} -ThrottleLimit $Workers
