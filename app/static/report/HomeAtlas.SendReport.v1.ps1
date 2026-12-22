<#PSScriptInfo
.VERSION 1.0.0
.GUID 08e656dd-a400-4292-95f9-c80e72358ad1
.AUTHOR Torsten Weise
.COPYRIGHT (c) Torsten Weise. MIT-Lizenz.
.TAGS HomeAtlas Homelab Monitoring WindowsUpdate Patchstand
.LICENSEURI https://github.com/Qu3ntyn83/HomeAtlas/blob/main/LICENSE
.PROJECTURI https://github.com/Qu3ntyn83/HomeAtlas
.RELEASENOTES Erste Fassung.
#>

#Requires -Version 5.1

<#
.SYNOPSIS
    Meldet Patchstand, Plattenplatz und fehlgeschlagene Dienste eines Windows-Rechners an HomeAtlas.

.DESCRIPTION
    Liest die offenen Windows-Updates (Windows Update Agent), einen ausstehenden Neustart, die Belegung der
    Festplatten und automatisch startende Dienste, die mit Fehler beendet sind, und schickt das Ergebnis an
    HomeAtlas (POST /api/report). Das Skript installiert nichts und ändert nichts am System.

    Einrichtung in zwei Schritten, beide als Administrator:
      1. -SaveToken legt den API-Schlüssel verschlüsselt ab.
      2. -Install legt eine geplante Aufgabe an, die das Skript täglich als SYSTEM startet.

.PARAMETER Url
    Adresse von HomeAtlas, zum Beispiel http://homeatlas:8099

.PARAMETER TokenPath
    Datei mit dem verschlüsselten API-Schlüssel. Standard: %ProgramData%\HomeAtlas\report.token

.PARAMETER SaveToken
    Fragt den API-Schlüssel ab und speichert ihn verschlüsselt unter TokenPath.

.PARAMETER Install
    Legt die geplante Aufgabe "HomeAtlas-Melder" an (täglich, als SYSTEM).

.PARAMETER Uninstall
    Entfernt die geplante Aufgabe und die Schlüsseldatei.

.PARAMETER IntervalHours
    Abstand der Meldungen in Stunden (1 bis 168). HomeAtlas meldet einen Rechner als stumm, wenn länger als
    das Doppelte keine Meldung kommt.

.PARAMETER DryRun
    Gibt den Bericht als Objekt aus, ohne zu senden.

.EXAMPLE
    .\HomeAtlas.SendReport.v1.ps1 -SaveToken
    Fragt den Schlüssel ab und legt ihn ab.

.EXAMPLE
    .\HomeAtlas.SendReport.v1.ps1 -Install -Url http://homeatlas:8099
    Richtet die tägliche Meldung ein.

.EXAMPLE
    .\HomeAtlas.SendReport.v1.ps1 -DryRun | ConvertTo-Json -Depth 5
    Zeigt, was gesendet würde.

.EXAMPLE
    .\HomeAtlas.SendReport.v1.ps1 -Url http://homeatlas:8099
    Sendet einmal sofort.

.NOTES
    Autor:   Torsten Weise
    Version: 1.0.0
    Voraussetzungen: Windows PowerShell 5.1, Windows 10 / Server 2016 oder neuer, Administratorrechte für
    -SaveToken, -Install und -Uninstall.
    Grenzen: Der Schlüssel ist per DPAPI an den Rechner gebunden (Bereich LocalMachine), damit auch das Konto SYSTEM
    ihn lesen kann. Jeder Administrator dieses Rechners kann ihn entschlüsseln. Deshalb in HomeAtlas einen Schlüssel
    mit dem Recht "Melden" verwenden; er darf nur Berichte abliefern.
    Die Suche nach Updates kann mehrere Minuten dauern.
    Exitcode 0 = gesendet oder Aktion erledigt, 1 = Senden fehlgeschlagen, 2 = Konfiguration fehlt oder ungültig.

.LINK
    https://github.com/Qu3ntyn83/HomeAtlas
#>
[CmdletBinding(SupportsShouldProcess = $true, DefaultParameterSetName = 'Send')]
param(
    [Parameter(ParameterSetName = 'Send')]
    [Parameter(ParameterSetName = 'Install', Mandatory = $true)]
    [ValidatePattern('^https?://')]
    [string]$Url,

    [ValidateNotNullOrEmpty()]
    [string]$TokenPath = (Join-Path -Path $env:ProgramData -ChildPath 'HomeAtlas\report.token'),

    [Parameter(ParameterSetName = 'SaveToken', Mandatory = $true)]
    [switch]$SaveToken,

    [Parameter(ParameterSetName = 'Install', Mandatory = $true)]
    [switch]$Install,

    [Parameter(ParameterSetName = 'Uninstall', Mandatory = $true)]
    [switch]$Uninstall,

    [ValidateRange(1, 168)]
    [int]$IntervalHours = 24,

    [Parameter(ParameterSetName = 'DryRun', Mandatory = $true)]
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$AgentVersion = 'windows-1.0'
$TaskName = 'HomeAtlas-Melder'
# Kategorie "Sicherheitsupdates" des Windows Update Agent; sprachneutral über die GUID
$SecurityCategoryId = '0fa1201d-4330-4fa8-8ae9-b877473b6441'

function Test-Administrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object -TypeName Security.Principal.WindowsPrincipal -ArgumentList $identity
    # Administratoren über die SID, nicht über den lokalisierten Namen
    $adminSid = New-Object -TypeName Security.Principal.SecurityIdentifier -ArgumentList 'S-1-5-32-544'
    return $principal.IsInRole($adminSid)
}

function Protect-Token {
    param([Parameter(Mandatory = $true)][string]$Token, [Parameter(Mandatory = $true)][string]$Path)
    Add-Type -AssemblyName System.Security
    $folder = Split-Path -Path $Path -Parent
    if (-not (Test-Path -LiteralPath $folder)) { $null = New-Item -ItemType Directory -Path $folder -Force }
    $bytes = [Text.Encoding]::UTF8.GetBytes($Token)
    $sealed = [Security.Cryptography.ProtectedData]::Protect($bytes, $null, [Security.Cryptography.DataProtectionScope]::LocalMachine)
    [IO.File]::WriteAllBytes($Path, $sealed)
    # Nur SYSTEM (S-1-5-18) und Administratoren (S-1-5-32-544) dürfen die Datei lesen
    $acl = New-Object -TypeName Security.AccessControl.FileSecurity
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($sid in 'S-1-5-18', 'S-1-5-32-544') {
        $account = New-Object -TypeName Security.Principal.SecurityIdentifier -ArgumentList $sid
        $rule = New-Object -TypeName Security.AccessControl.FileSystemAccessRule -ArgumentList $account, 'FullControl', 'Allow'
        $acl.AddAccessRule($rule)
    }
    Set-Acl -LiteralPath $Path -AclObject $acl
}

function Unprotect-Token {
    param([Parameter(Mandatory = $true)][string]$Path)
    Add-Type -AssemblyName System.Security
    $sealed = [IO.File]::ReadAllBytes($Path)
    $bytes = [Security.Cryptography.ProtectedData]::Unprotect($sealed, $null, [Security.Cryptography.DataProtectionScope]::LocalMachine)
    return [Text.Encoding]::UTF8.GetString($bytes)
}

function Get-PendingUpdate {
    $result = [ordered]@{ manager = 'Windows Update'; total = $null; security = $null; reboot = $false; error = ''; packages = @() }
    try {
        $session = New-Object -ComObject Microsoft.Update.Session
        $searcher = $session.CreateUpdateSearcher()
        $found = $searcher.Search('IsInstalled=0 and IsHidden=0')
        $packages = New-Object -TypeName System.Collections.Generic.List[object]
        $securityCount = 0
        foreach ($update in $found.Updates) {
            $isSecurity = $false
            foreach ($category in $update.Categories) {
                if ($category.CategoryID -eq $SecurityCategoryId) { $isSecurity = $true }
            }
            if ($update.MsrcSeverity) { $isSecurity = $true }
            if ($isSecurity) { $securityCount++ }
            $kb = ''
            if ($update.KBArticleIDs.Count -gt 0) { $kb = 'KB' + $update.KBArticleIDs.Item(0) }
            $packages.Add([ordered]@{ name = [string]$update.Title; from = ''; to = $kb; security = $isSecurity })
        }
        $result.total = $packages.Count
        $result.security = $securityCount
        $result.packages = $packages.ToArray()
    }
    catch {
        $result.error = 'Windows Update Agent: ' + $_.Exception.Message
    }
    $rebootKeys = @(
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending',
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired'
    )
    foreach ($key in $rebootKeys) {
        if (Test-Path -LiteralPath $key) { $result.reboot = $true }
    }
    return $result
}

function Get-FailedService {
    # Automatisch startende Dienste, die mit Fehler beendet sind. Dienste mit Auslöser (TriggerInfo) starten nur bei Bedarf.
    $failed = New-Object -TypeName System.Collections.Generic.List[string]
    $services = Get-CimInstance -ClassName Win32_Service -Filter "StartMode='Auto' AND State<>'Running'"
    foreach ($service in $services) {
        if ($service.ExitCode -eq 0) { continue }
        $trigger = 'HKLM:\SYSTEM\CurrentControlSet\Services\{0}\TriggerInfo' -f $service.Name
        if (Test-Path -LiteralPath $trigger) { continue }
        $failed.Add($service.Name)
    }
    return $failed.ToArray()
}

function Get-Report {
    $os = Get-CimInstance -ClassName Win32_OperatingSystem
    $disks = @(Get-CimInstance -ClassName Win32_LogicalDisk -Filter 'DriveType=3' | Where-Object -FilterScript { $_.Size -gt 0 } | ForEach-Object -Process {
            [ordered]@{
                mount    = $_.DeviceID
                used_pct = [int][math]::Round(($_.Size - $_.FreeSpace) * 100 / $_.Size)
                size_gb  = [int][math]::Round($_.Size / 1GB)
            }
        })
    $addresses = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object -FilterScript { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
            ForEach-Object -Process { $_.IPAddress })
    $load = (Get-CimInstance -ClassName Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average
    $memory = 0
    if ($os.TotalVisibleMemorySize -gt 0) {
        $memory = [int][math]::Round(($os.TotalVisibleMemorySize - $os.FreePhysicalMemory) * 100 / $os.TotalVisibleMemorySize)
    }
    $epoch = [int][double]::Parse((Get-Date -Date (Get-Date).ToUniversalTime() -UFormat '%s'), [Globalization.CultureInfo]::InvariantCulture)
    return [ordered]@{
        host         = $env:COMPUTERNAME
        ips          = $addresses
        os           = ('{0} ({1})' -f $os.Caption.Trim(), $os.Version)
        kernel       = [string]$os.BuildNumber
        agent        = $AgentVersion
        interval_h   = $IntervalHours
        now          = $epoch
        updates      = Get-PendingUpdate
        disks        = $disks
        failed_units = @(Get-FailedService)
        load         = @{ pct = [int]$load }
        mem_pct      = $memory
        uptime_h     = [int]((Get-Date) - $os.LastBootUpTime).TotalHours
    }
}

function Send-Report {
    param([Parameter(Mandatory = $true)][string]$BaseUrl, [Parameter(Mandatory = $true)][string]$Token, [Parameter(Mandatory = $true)]$Report)
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $body = [Text.Encoding]::UTF8.GetBytes(($Report | ConvertTo-Json -Depth 6 -Compress))
    $target = $BaseUrl.TrimEnd('/') + '/api/report'
    $lastError = $null
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        try {
            return Invoke-RestMethod -Uri $target -Method Post -Body $body -ContentType 'application/json; charset=utf-8' `
                -Headers @{ Authorization = "Bearer $Token" } -TimeoutSec 60
        }
        catch {
            $lastError = $_
            Write-Warning -Message ("Versuch {0} an {1} fehlgeschlagen: {2}" -f $attempt, $target, $_.Exception.Message)
            if ($attempt -lt 3) { Start-Sleep -Seconds (15 * [math]::Pow(2, $attempt - 1)) }
        }
    }
    throw $lastError
}

try {
    switch ($PSCmdlet.ParameterSetName) {
        'SaveToken' {
            if (-not (Test-Administrator)) { Write-Error -Message 'Bitte als Administrator ausführen.' -ErrorAction Continue; exit 2 }
            $secure = Read-Host -Prompt 'API-Schlüssel aus HomeAtlas (Recht "Melden")' -AsSecureString
            $plain = (New-Object -TypeName Management.Automation.PSCredential -ArgumentList 'x', $secure).GetNetworkCredential().Password
            if (-not $plain.StartsWith('ha_')) { Write-Error -Message 'Das sieht nicht nach einem HomeAtlas-Schlüssel aus (beginnt mit ha_).' -ErrorAction Continue; exit 2 }
            if ($PSCmdlet.ShouldProcess($TokenPath, 'Schlüssel verschlüsselt speichern')) {
                Protect-Token -Token $plain -Path $TokenPath
                Write-Host -Object "Schlüssel gespeichert: $TokenPath"
            }
            exit 0
        }
        'Install' {
            if (-not (Test-Administrator)) { Write-Error -Message 'Bitte als Administrator ausführen.' -ErrorAction Continue; exit 2 }
            if (-not (Test-Path -LiteralPath $TokenPath)) { Write-Error -Message "Schlüssel fehlt. Zuerst -SaveToken aufrufen." -ErrorAction Continue; exit 2 }
            $argument = '-NoProfile -ExecutionPolicy Bypass -File "{0}" -Url "{1}" -TokenPath "{2}" -IntervalHours {3}' -f $PSCommandPath, $Url, $TokenPath, $IntervalHours
            $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $argument
            $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours $IntervalHours)
            $principal = New-ScheduledTaskPrincipal -UserId 'S-1-5-18' -LogonType ServiceAccount -RunLevel Highest
            $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)
            if ($PSCmdlet.ShouldProcess($TaskName, 'Geplante Aufgabe anlegen')) {
                $null = Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force
                Write-Host -Object "Aufgabe '$TaskName' angelegt. Erste Meldung in 5 Minuten, danach alle $IntervalHours Stunden."
            }
            exit 0
        }
        'Uninstall' {
            if (-not (Test-Administrator)) { Write-Error -Message 'Bitte als Administrator ausführen.' -ErrorAction Continue; exit 2 }
            if ($PSCmdlet.ShouldProcess($TaskName, 'Geplante Aufgabe und Schlüssel entfernen')) {
                Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
                if (Test-Path -LiteralPath $TokenPath) { Remove-Item -LiteralPath $TokenPath -Force }
                Write-Host -Object 'Entfernt.'
            }
            exit 0
        }
        'DryRun' {
            Get-Report
            exit 0
        }
        default {
            if (-not $Url) { Write-Error -Message 'Parameter -Url fehlt.' -ErrorAction Continue; exit 2 }
            if (-not (Test-Path -LiteralPath $TokenPath)) { Write-Error -Message "Schlüssel fehlt unter $TokenPath. Zuerst -SaveToken aufrufen." -ErrorAction Continue; exit 2 }
            $token = Unprotect-Token -Path $TokenPath
            $answer = Send-Report -BaseUrl $Url -Token $token -Report (Get-Report)
            $answer
            exit 0
        }
    }
}
catch {
    Write-Error -Message ("HomeAtlas-Melder: {0} (Zeile {1})" -f $_.Exception.Message, $_.InvocationInfo.ScriptLineNumber) -ErrorAction Continue
    exit 1
}
