# Creates the POC's Microsoft Entra identities (idempotent). Requires Global Admin / Application Admin + Privileged Role Admin.
#   Workload client apps (service principals) used to prove allow/deny and per-app FinOps attribution:
#     entai-app-finance-assistant   -> approved: models + tools
#     entai-app-marketing-chat      -> models only, economy alias only (no MCP tools)
#     entai-app-unregistered        -> no gateway role at all (must be denied)
#   OBO token-exchange app used by the gateway to call Fabric IQ (Power BI MCP) as the signed-in user:
#     entai-aigw-token-exchange     -> federated credential trusting the gateway UAMI, admin consent for Power BI Dataset.Read.All
# Secrets are written to .secrets/ (git-ignored) and never printed.
param(
  [Parameter(Mandatory)] [string] $OboUamiPrincipalId,
  [string] $SecretsDir = "$PSScriptRoot\..\.secrets"
)
$ErrorActionPreference = 'Stop'
$tenantId = az account show --query tenantId -o tsv
$aiGatewayAppId = '18550318-e177-4205-a743-6816d6fcdc3f'
$powerBiAppId = '00000009-0000-0000-c000-000000000000'
New-Item -ItemType Directory -Force $SecretsDir | Out-Null
$result = [ordered]@{}

function Get-OrCreateApp([string]$name) {
  $app = az ad app list --display-name $name --query "[0]" -o json | ConvertFrom-Json
  if (-not $app) { $app = az ad app create --display-name $name --sign-in-audience AzureADMyOrg -o json | ConvertFrom-Json }
  $sp = az ad sp list --filter "appId eq '$($app.appId)'" --query "[0]" -o json | ConvertFrom-Json
  if (-not $sp) { $sp = az ad sp create --id $app.appId -o json | ConvertFrom-Json }
  return @{ appId = $app.appId; objectId = $app.id; spId = $sp.id }
}

# Ensure the Azure AI Gateway first-party service principal exists in the tenant
$gwSp = az ad sp list --filter "appId eq '$aiGatewayAppId'" --query "[0].id" -o tsv
if (-not $gwSp) { $gwSp = az ad sp create --id $aiGatewayAppId --query id -o tsv }

foreach ($n in 'entai-app-finance-assistant', 'entai-app-marketing-chat', 'entai-app-unregistered') {
  $a = Get-OrCreateApp $n
  $secretFile = Join-Path $SecretsDir "$n.json"
  if (-not (Test-Path $secretFile)) {
    $pw = az ad app credential reset --id $a.appId --display-name 'poc' --years 1 --query password -o tsv --only-show-errors
    @{ tenantId = $tenantId; clientId = $a.appId; clientSecret = $pw } | ConvertTo-Json | Set-Content $secretFile
  }
  $result[$n] = $a
}

# ---- OBO token exchange app ----
$tx = Get-OrCreateApp 'entai-aigw-token-exchange'
$fedScopeId = [guid]::NewGuid().ToString()
$existing = az ad app show --id $tx.appId --query "api.oauth2PermissionScopes[?value=='FederationApp.Access'].id | [0]" -o tsv
if ($existing) { $fedScopeId = $existing }
$pbiSp = az ad sp list --filter "appId eq '$powerBiAppId'" --query "[0]" -o json | ConvertFrom-Json
$datasetReadId = ($pbiSp.oauth2PermissionScopes | Where-Object value -eq 'Dataset.Read.All').id

$patch = @{
  identifierUris = @("api://$($tx.appId)")
  api = @{
    requestedAccessTokenVersion = 2
    oauth2PermissionScopes = @(@{
      id = $fedScopeId; value = 'FederationApp.Access'; type = 'User'; isEnabled = $true
      adminConsentDisplayName = 'Exchange user tokens through Azure AI Gateway'
      adminConsentDescription = 'Allows Azure AI Gateway to exchange the signed-in user token through this app.'
      userConsentDisplayName = 'Let Azure AI Gateway act on your behalf'
      userConsentDescription = 'Allows Azure AI Gateway to call backend tools on your behalf.'
    })
  }
  requiredResourceAccess = @(@{ resourceAppId = $powerBiAppId; resourceAccess = @(@{ id = $datasetReadId; type = 'Scope' }) })
} | ConvertTo-Json -Depth 8
$f = New-TemporaryFile; Set-Content $f $patch
az rest -m PATCH -u "https://graph.microsoft.com/v1.0/applications/$($tx.objectId)" --headers "Content-Type=application/json" --body "@$f" -o none
# Pre-authorization must be set after the scope exists
$pre = @{ api = @{ preAuthorizedApplications = @(@{ appId = $aiGatewayAppId; delegatedPermissionIds = @($fedScopeId) }) } } | ConvertTo-Json -Depth 6
Set-Content $f $pre
az rest -m PATCH -u "https://graph.microsoft.com/v1.0/applications/$($tx.objectId)" --headers "Content-Type=application/json" --body "@$f" -o none

# Federated credential: the gateway's user-assigned managed identity signs in as this app (no secret)
$fics = az rest -m GET -u "https://graph.microsoft.com/v1.0/applications/$($tx.objectId)/federatedIdentityCredentials" --query "value[].name" -o json | ConvertFrom-Json
if ($fics -notcontains 'ai-gateway-uami') {
  $fic = @{ name = 'ai-gateway-uami'; issuer = "https://login.microsoftonline.com/$tenantId/v2.0"; subject = $OboUamiPrincipalId
            audiences = @('api://AzureADTokenExchange'); description = 'Azure AI Gateway user-assigned managed identity' } | ConvertTo-Json
  Set-Content $f $fic
  az rest -m POST -u "https://graph.microsoft.com/v1.0/applications/$($tx.objectId)/federatedIdentityCredentials" --headers "Content-Type=application/json" --body "@$f" -o none
}

# Tenant-wide admin consent: token exchange app -> Power BI Dataset.Read.All (delegated, users keep their own permissions/RLS)
$grant = az rest -m GET -u "https://graph.microsoft.com/v1.0/oauth2PermissionGrants?`$filter=clientId eq '$($tx.spId)' and resourceId eq '$($pbiSp.id)'" --query "value[0].id" -o tsv
if (-not $grant) {
  Set-Content $f (@{ clientId = $tx.spId; consentType = 'AllPrincipals'; resourceId = $pbiSp.id; scope = 'Dataset.Read.All' } | ConvertTo-Json)
  az rest -m POST -u "https://graph.microsoft.com/v1.0/oauth2PermissionGrants" --headers "Content-Type=application/json" --body "@$f" -o none
}
Remove-Item $f
$result['entai-aigw-token-exchange'] = $tx
$result | ConvertTo-Json -Depth 4 | Set-Content "$PSScriptRoot\..\evidence\identities.json"
$result | ConvertTo-Json -Depth 4
