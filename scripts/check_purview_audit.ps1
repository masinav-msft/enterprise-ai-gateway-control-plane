# Verifies Purview unified audit is on and lists AI interaction records (Foundry / Copilot / agents).
# Usage: pwsh scripts/check_purview_audit.ps1 -Upn admin@<tenant>.onmicrosoft.com [-Hours 24]
param([Parameter(Mandatory)] [string]$Upn, [int]$Hours = 24)

Import-Module ExchangeOnlineManagement
Connect-ExchangeOnline -UserPrincipalName $Upn -ShowBanner:$false -DisableWAM -ErrorAction Stop

$cfg = Get-AdminAuditLogConfig
"UnifiedAuditLogIngestionEnabled : $($cfg.UnifiedAuditLogIngestionEnabled)"
"UnifiedAuditLogFirstOptInDate   : $($cfg.UnifiedAuditLogFirstOptInDate)"
"Organization dehydrated         : $((Get-OrganizationConfig).IsDehydrated)"

$end = (Get-Date).ToUniversalTime().AddMinutes(5)
$r = Search-UnifiedAuditLog -StartDate $end.AddHours(-$Hours) -EndDate $end -ResultSize 5000 -WarningAction SilentlyContinue
"Audit records in last $Hours h  : $(@($r).Count)"
@($r) | Group-Object RecordType | Sort-Object Count -Descending | Select-Object Count, Name | Format-Table -AutoSize

$ai = @($r | Where-Object { $_.RecordType -match 'AIAppInteraction|CopilotInteraction|ConnectedAIAppInteraction' })
"AI interaction records          : $($ai.Count)"
if ($ai.Count) {
    $out = Join-Path $PSScriptRoot '..\evidence\purview-audit-ai-interactions.json'
    $ai | Select-Object CreationDate, RecordType, Operations, UserIds, AuditData | ConvertTo-Json -Depth 4 | Out-File $out -Encoding utf8
    $ai | Select-Object CreationDate, RecordType, Operations, UserIds -First 20 | Format-Table -AutoSize
    "Saved: $out"
}
