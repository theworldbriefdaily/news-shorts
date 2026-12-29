$bat = Join-Path $PSScriptRoot 'daily_laptop.bat'
$a  = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c `"$bat`"" -WorkingDirectory $PSScriptRoot
$t1 = New-ScheduledTaskTrigger -Daily -At 10:00AM
$t2 = New-ScheduledTaskTrigger -AtLogOn
$t2.Delay = 'PT2M'
$s  = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName 'PlanetWiseDaily' -Action $a -Trigger $t1,$t2 -Settings $s -Force | Out-Null
Write-Host 'Done. Task "PlanetWiseDaily" will run every day at 10:00 (or 2 minutes after you log in).'
