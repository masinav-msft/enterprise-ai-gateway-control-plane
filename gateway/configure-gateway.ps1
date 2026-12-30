# Configures every Azure AI Gateway asset for the POC (idempotent; re-run safely).
#   Models  : Foundry provider + aliases  chat (gpt-5-mini), chat-economy (gpt-5-nano), embeddings
#   Tools   : MCP servers  account-tools (OpenAPI->MCP, Function key held by gateway), foundry-iq (Foundry IQ KB, gateway MI),
#             fabric-iq (Power BI / Fabric IQ remote MCP, Entra on-behalf-of the signed-in user), learn (baseline/regression)
#   Policies: workspace request-rate + cost floor; per-alias token limits and budgets; per-MCP request-rate limits
#   Access  : AI Gateway roles per workload identity (least privilege)
param(
  [string] $ResourceGroup = 'rg-entai-aigw-poc',
  [string] $Gateway = 'entai-aigw-<suffix>',
  [string] $Foundry = 'entai-foundry-<suffix>',
  [string] $Search = 'entai-iq-<suffix>',
  [string] $FunctionApp = 'entai-acct-fn-<suffix>',
  [string] $OboIdentity = 'entai-aigw-obo-<suffix>',
  [string] $RestrictedUserUpn = 'poc.analyst.central@<tenant>.onmicrosoft.com',
  [switch] $SkipTools
)
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$sub = az account show --query id -o tsv
$common = @('--subscription', $sub, '-g', $ResourceGroup, '--gateway-name', $Gateway, '--only-show-errors')
$gwId = "/subscriptions/$sub/resourceGroups/$ResourceGroup/providers/Microsoft.ApiManagement/aigateways/$Gateway"
$ids = Get-Content "$here\..\evidence\identities.json" | ConvertFrom-Json
$roles = @{ user = 'caad7a21-134e-43f4-a550-c5ffc17e051c'; models = 'a6b68e3d-a1f0-4c60-8678-237c050cf4ea'; tools = 'dce03f8d-857f-4e40-a90d-67770fa6ecd2' }
function Grant($principalId, $type, $role, $scope) {
  $exists = az role assignment list --assignee $principalId --scope $scope --role $role --query "[0].id" -o tsv 2>$null
  if (-not $exists) { az role assignment create --assignee-object-id $principalId --assignee-principal-type $type --role $role --scope $scope -o none --only-show-errors }
}
function TmpJson($obj) { $f = New-TemporaryFile; (ConvertTo-Json -InputObject $obj -Depth 20 -Compress) | Set-Content $f -Encoding utf8; return $f.FullName }

# ---------- Identity + models ----------
az aigateway identity assign --subscription $sub -g $ResourceGroup -n $Gateway --system-assigned true `
  --user-assigned "/subscriptions/$sub/resourceGroups/$ResourceGroup/providers/Microsoft.ManagedIdentity/userAssignedIdentities/$OboIdentity" -o none --only-show-errors
$foundryId = "/subscriptions/$sub/resourceGroups/$ResourceGroup/providers/Microsoft.CognitiveServices/accounts/$Foundry"
$have = az aigateway model-provider list @common --query "[?name=='foundry'].name" -o tsv
if (-not $have) { az aigateway model-provider import @common -n foundry --foundry-resource-id $foundryId -o none }
$modelBase = "$gwId/workspaces/default/modelProviders/foundry/models"

$aliases = @(
  @{ name = 'chat'; model = 'gpt-5-mini'; desc = 'Approved general-purpose reasoning model for enterprise assistants.'
     policies = @(
       @{ type = 'tokenLimit'; scope = 'resource'; count = 40000; period = 'minute'; counterKey = @('identity') },
       @{ type = 'costLimit'; id = 'chat-daily-budget'; scope = 'resource'; amount = 10.0; period = 'day'; counterKey = @('identity') }) },
  @{ name = 'chat-economy'; model = 'gpt-5-nano'; desc = 'Low-cost model for high-volume, low-risk chat. Tight per-app token limit.'
     policies = @(
       @{ type = 'tokenLimit'; scope = 'resource'; count = 3000; period = 'minute'; counterKey = @('identity') }) },
  @{ name = 'embeddings'; model = 'text-embedding-3-small'; desc = 'Approved embedding model.'; policies = @() }
)
foreach ($a in $aliases) {
  $p = TmpJson $a.policies
  az aigateway model-alias set @common -n $a.name --routing-name $a.name --description $a.desc `
    --backend-model "resource-id=$modelBase/$($a.model)" priority=0 weight=100 --policies "@$p" -o none
  Remove-Item $p
}

# ---------- Workspace floor (applies to every model and MCP call) ----------
az aigateway policy set-rate-limit @common --rate-limit 300 --rate-period minute --rate-counter-key Identity -o none
az aigateway policy set-cost-limit @common --amount 25 --period day --counter-key Identity --id workspace-daily-budget -o none

if (-not $SkipTools) {
  # ---------- MCP: account-tools (OpenAPI -> MCP, function key injected by the gateway) ----------
  $fnHost = az resource show -g $ResourceGroup -n $FunctionApp --resource-type Microsoft.Web/sites --query properties.defaultHostName -o tsv
  $fnKey = az functionapp keys list -g $ResourceGroup -n $FunctionApp --query functionKeys.default -o tsv
  $spec = (Get-Content "$here\..\functions\account-status\openapi.template.json" -Raw).Replace('__FUNCTION_HOST__', $fnHost)
  $specB64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($spec))
  $acctEndpoints = TmpJson @(@{ kind = 'openApi'; namespace = 'accounts'; required = $true
      openApi = @{ specSource = @{ type = 'inline'; contentBase64 = $specB64 } }
      credentials = @{ type = 'header'; headers = @{ 'x-functions-key' = @($fnKey) } } })
  $acctPolicies = TmpJson @(@{ type = 'requestRateLimit'; scope = 'resource'; callsPerPeriod = 10; periodSeconds = 60; counterKey = @('identity') })
  $verb = if (az aigateway mcp list @common --query "[?name=='account-tools'].name" -o tsv) { 'update' } else { 'create' }
  az aigateway mcp $verb @common -n account-tools --display-name 'Account Status Tools' `
    --description 'Read-only operational status for customer accounts (synthetic). Backed by an Azure Function; the gateway holds the backend key.' `
    --endpoints "@$acctEndpoints" --allow-list accounts_get_account_status --policies "@$acctPolicies" -o none
  Remove-Item $acctEndpoints, $acctPolicies

  # ---------- MCP: foundry-iq (Foundry IQ knowledge base, gateway managed identity) ----------
  $kbUrl = "https://$Search.search.windows.net/knowledgebases/enterprise-kb/mcp?api-version=2026-10-01"
  $kbEndpoints = TmpJson @(@{ kind = 'mcp'; namespace = 'foundryiq'; required = $true
      mcp = @{ url = $kbUrl; transport = 'streamableHttp' }
      credentials = @{ type = 'managedIdentity'; managedIdentity = @{ resource = 'https://search.azure.com' } } })
  $kbPolicies = TmpJson @(@{ type = 'requestRateLimit'; scope = 'resource'; callsPerPeriod = 60; periodSeconds = 60; counterKey = @('identity') })
  $verb = if (az aigateway mcp list @common --query "[?name=='foundry-iq'].name" -o tsv) { 'update' } else { 'create' }
  az aigateway mcp $verb @common -n foundry-iq --display-name 'Foundry IQ Enterprise Knowledge' `
    --description 'Retrieves approved enterprise documents (account notes, segment reports, policies) from the Foundry IQ knowledge base.' `
    --endpoints "@$kbEndpoints" --allow-list foundryiq_knowledge_base_retrieve --policies "@$kbPolicies" -o none
  Remove-Item $kbEndpoints, $kbPolicies

  # ---------- MCP: fabric-iq (Power BI / Fabric IQ remote MCP, on-behalf-of the user so RLS applies) ----------
  $txAppId = $ids.'entai-aigw-token-exchange'.appId
  $uamiClient = az identity show -g $ResourceGroup -n $OboIdentity --query clientId -o tsv
  $fabEndpoints = TmpJson @(@{ kind = 'mcp'; namespace = 'fabriciq'; required = $true
      mcp = @{ url = 'https://api.fabric.microsoft.com/v1/mcp/powerbi'; transport = 'streamableHttp' }
      authentication = @{ oauth2 = @{ grantType = 'tokenExchange'; tokenExchange = @{
        profile = 'entraOnBehalfOf'
        federatedClientApplication = @{ applicationId = $txAppId; appCredential = @{ type = 'userAssignedManagedIdentity'; clientId = $uamiClient } }
        scopes = @('https://analysis.windows.net/powerbi/api/Dataset.Read.All') } } } })
  $fabPolicies = TmpJson @(@{ type = 'requestRateLimit'; scope = 'resource'; callsPerPeriod = 60; periodSeconds = 60; counterKey = @('identity') })
  $verb = if (az aigateway mcp list @common --query "[?name=='fabric-iq'].name" -o tsv) { 'update' } else { 'create' }
  az aigateway mcp $verb @common -n fabric-iq --display-name 'Fabric IQ Semantic Models' `
    --description 'Governed business metrics from Power BI / Fabric semantic models. Runs as the signed-in user (OBO) so row-level security applies.' `
    --endpoints "@$fabEndpoints" --policies "@$fabPolicies" -o none
  Remove-Item $fabEndpoints, $fabPolicies

  # ---------- MCP: learn (pre-existing public server used as the regression baseline) ----------
  if (-not (az aigateway mcp list @common --query "[?name=='learn'].name" -o tsv)) {
    az aigateway mcp create @common -n learn --display-name 'Microsoft Learn' --description 'Baseline MCP server used for regression checks.' `
      --url https://learn.microsoft.com/api/mcp -o none
  }
}

# ---------- Access (least privilege) ----------
$ws = "$gwId/workspaces/default"
Grant $ids.'entai-app-finance-assistant'.spId ServicePrincipal $roles.user $ws          # approved app: models + tools
Grant $ids.'entai-app-marketing-chat'.spId ServicePrincipal $roles.models "$ws/aliases/chat-economy"   # one cheap model, no tools
$me = az ad signed-in-user show --query id -o tsv
Grant $me User $roles.user $ws
$ru = az ad user show --id $RestrictedUserUpn --query id -o tsv
Grant $ru User $roles.user $ws
Write-Host "Gateway configuration applied."
az aigateway model-alias list @common -o table
az aigateway mcp list @common -o table
