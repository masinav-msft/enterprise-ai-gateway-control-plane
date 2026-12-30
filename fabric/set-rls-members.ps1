# Adds Entra members to the semantic model's RLS role over the XMLA endpoint (TOM), using the signed-in Azure CLI identity.
# Item-definition APIs (TMDL) don't carry role membership, so membership is managed here.
param(
  [string] $Workspace = '<fabric-workspace>',
  [string] $Model = 'Enterprise Revenue Model',
  [string] $Role = 'Central Region Analysts',
  [string[]] $Members = @('poc.analyst.central@<tenant>.onmicrosoft.com'),
  [string] $TomPath = "$env:TEMP\tom\pkg\lib\netcoreapp3.0"
)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path "$TomPath\Microsoft.AnalysisServices.Tabular.dll")) {
  New-Item -ItemType Directory -Force "$env:TEMP\tom" | Out-Null
  Invoke-WebRequest "https://www.nuget.org/api/v2/package/Microsoft.AnalysisServices.NetCore.retail.amd64" -OutFile "$env:TEMP\tom\tom.zip"
  Expand-Archive "$env:TEMP\tom\tom.zip" "$env:TEMP\tom\pkg" -Force
}
foreach ($dll in 'Microsoft.AnalysisServices.Runtime.Core', 'Microsoft.AnalysisServices.Runtime.Windows', 'Microsoft.AnalysisServices.Core', 'Microsoft.AnalysisServices.Tabular.Json', 'Microsoft.AnalysisServices.Tabular') {
  Add-Type -Path "$TomPath\$dll.dll"
}
$tok = az account get-access-token --resource https://analysis.windows.net/powerbi/api -o json | ConvertFrom-Json
$server = New-Object Microsoft.AnalysisServices.Tabular.Server
$server.Connect("Data Source=powerbi://api.powerbi.com/v1.0/myorg/$Workspace;Password=$($tok.accessToken)")
$db = $server.Databases.GetByName($Model)
$r = $db.Model.Roles.Find($Role)
foreach ($m in $Members) {
  if (-not ($r.Members | Where-Object { $_.MemberName -eq $m })) {
    $mem = New-Object Microsoft.AnalysisServices.Tabular.ExternalModelRoleMember
    $mem.MemberName = $m
    $mem.IdentityProvider = 'AzureAD'
    $r.Members.Add($mem)
  }
}
$db.Model.SaveChanges() | Out-Null
"Role '$Role' members: " + (($r.Members | ForEach-Object MemberName) -join ', ')
$server.Disconnect()
