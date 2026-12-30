// Enterprise AI Governance POC - core platform (resource-group scope).
// Deploys: monitoring, Microsoft Foundry account + project + model deployments, Foundry IQ (Azure AI Search),
// Azure AI Gateway (Microsoft.ApiManagement/aigateways) with system + user-assigned identities, and least-privilege RBAC.
// Gateway assets (providers, aliases, MCP servers, policies, keys, telemetry) are applied by gateway/configure-gateway.ps1.
targetScope = 'resourceGroup'

@description('Short prefix used in every resource name.')
@maxLength(8)
param prefix string = 'entai'

@description('Region for all resources. Must support Azure AI Gateway, Foundry Agent Service and the selected models.')
param location string = resourceGroup().location

@description('Region for Azure AI Search (Foundry IQ). Can differ from the gateway region when search capacity is constrained.')
param searchLocation string = location

@description('Object ID of the deploying administrator (data-plane access for POC operations).')
param adminPrincipalId string

@description('Model deployments behind the gateway.')
param modelDeployments array = [
  { name: 'gpt-5-mini', model: 'gpt-5-mini', version: '2025-08-07', sku: 'GlobalStandard', capacity: 100 }
  { name: 'gpt-5-nano', model: 'gpt-5-nano', version: '2025-08-07', sku: 'GlobalStandard', capacity: 100 }
  { name: 'text-embedding-3-small', model: 'text-embedding-3-small', version: '1', sku: 'GlobalStandard', capacity: 100 }
]

param tags object = {
  workload: 'enterprise-ai-governance-poc'
  environment: 'poc'
  dataClassification: 'synthetic'
}

var token = substring(uniqueString(subscription().id, resourceGroup().id, prefix), 0, 6)
var foundryName = '${prefix}-foundry-${token}'
var projectName = 'enterprise-assistant'
var searchName = '${prefix}-iq-${token}'
var gatewayName = '${prefix}-aigw-${token}'
var lawName = '${prefix}-law-${token}'
var appiName = '${prefix}-appi-${token}'
var oboIdentityName = '${prefix}-aigw-obo-${token}'

// Built-in role definition IDs
var roles = {
  foundryUser: '53ca6127-db72-4b80-b1b0-d745d6d5456d'
  cognitiveServicesOpenAIUser: '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'
  searchIndexDataReader: '1407120a-92aa-4202-b7e9-c0e197c71c8f'
  searchIndexDataContributor: '8ebe5a00-799e-43f5-93ac-243d3dce84a7'
  searchServiceContributor: '7ca78c08-252a-4471-8644-bb5ff32d4ba0'
  aiGatewayUser: 'caad7a21-134e-43f4-a550-c5ffc17e051c'
}

// ---------------- Monitoring ----------------
resource law 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: lawName
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource appi 'Microsoft.Insights/components@2020-02-02' = {
  name: appiName
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: law.id
    #disable-next-line BCP037
    AzureMonitorWorkspaceIngestionMode: 'Enabled'
  }
}

// ---------------- Microsoft Foundry ----------------
resource foundry 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: foundryName
  location: location
  tags: tags
  sku: { name: 'S0' }
  kind: 'AIServices'
  identity: { type: 'SystemAssigned' }
  properties: {
    allowProjectManagement: true
    customSubDomainName: foundryName
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
    networkAcls: { defaultAction: 'Allow' }
  }
}

@batchSize(1)
resource deployments 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = [for d in modelDeployments: {
  parent: foundry
  name: d.name
  sku: { name: d.sku, capacity: d.capacity }
  properties: {
    model: { format: 'OpenAI', name: d.model, version: d.version }
    versionUpgradeOption: 'NoAutoUpgrade'
  }
}]

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' = {
  parent: foundry
  name: projectName
  location: location
  tags: tags
  identity: { type: 'SystemAssigned' }
  properties: {
    displayName: 'Enterprise Knowledge Assistant'
    description: 'Governed enterprise assistant: Fabric IQ facts + Foundry IQ documents, all model and tool traffic via Azure AI Gateway.'
  }
  dependsOn: [ deployments ]
}

// ---------------- Foundry IQ (Azure AI Search) ----------------
resource search 'Microsoft.Search/searchServices@2025-05-01' = {
  name: searchName
  location: searchLocation
  tags: tags
  sku: { name: 'basic' }
  identity: { type: 'SystemAssigned' }
  properties: {
    replicaCount: 1
    partitionCount: 1
    hostingMode: 'Default'
    semanticSearch: 'free'
    publicNetworkAccess: 'enabled'
    authOptions: { aadOrApiKey: { aadAuthFailureMode: 'http401WithBearerChallenge' } }
  }
}

// ---------------- Azure AI Gateway ----------------
resource oboIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: oboIdentityName
  location: location
  tags: tags
}

#disable-next-line BCP081
resource gateway 'Microsoft.ApiManagement/aigateways@2026-11-01' = {
  name: gatewayName
  location: location
  tags: tags
  // System identity: Foundry, Foundry IQ and telemetry. User-assigned identity: signs in as the OBO token-exchange app.
  identity: {
    type: 'SystemAssigned, UserAssigned'
    userAssignedIdentities: {
      '${oboIdentity.id}': {}
    }
  }
  properties: {}
}

// ---------------- RBAC ----------------
// Gateway -> Foundry models (keyless backend auth)
resource gwFoundryUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: foundry
  name: guid(foundry.id, gateway.id, roles.foundryUser)
  properties: {
    principalId: gateway.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.foundryUser)
  }
}

// Gateway -> Foundry IQ knowledge base MCP (read-only)
resource gwSearchReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: search
  name: guid(search.id, gateway.id, roles.searchIndexDataReader)
  properties: {
    principalId: gateway.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.searchIndexDataReader)
  }
}

// Search -> Foundry (embeddings + query planning for the knowledge base)
resource searchFoundryUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: foundry
  name: guid(foundry.id, search.id, roles.cognitiveServicesOpenAIUser)
  properties: {
    principalId: search.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.cognitiveServicesOpenAIUser)
  }
}

// Project managed identity -> gateway (models + tools) so Foundry agents reach models/tools only through the gateway
resource projectGatewayUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: gateway
  name: guid(gateway.id, project.id, roles.aiGatewayUser)
  properties: {
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.aiGatewayUser)
  }
}

// Admin data-plane access for building the POC
resource adminFoundryUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: foundry
  name: guid(foundry.id, adminPrincipalId, roles.foundryUser)
  properties: {
    principalId: adminPrincipalId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.foundryUser)
  }
}

resource adminOpenAIUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: foundry
  name: guid(foundry.id, adminPrincipalId, roles.cognitiveServicesOpenAIUser)
  properties: {
    principalId: adminPrincipalId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.cognitiveServicesOpenAIUser)
  }
}

resource adminSearchContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: search
  name: guid(search.id, adminPrincipalId, roles.searchServiceContributor)
  properties: {
    principalId: adminPrincipalId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.searchServiceContributor)
  }
}

resource adminSearchDataContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: search
  name: guid(search.id, adminPrincipalId, roles.searchIndexDataContributor)
  properties: {
    principalId: adminPrincipalId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.searchIndexDataContributor)
  }
}

output gatewayName string = gateway.name
output gatewayId string = gateway.id
output gatewayUrl string = 'https://${gateway.properties.frontend.defaultHostname}'
output gatewayPrincipalId string = gateway.identity.principalId
output oboIdentityId string = oboIdentity.id
output oboIdentityClientId string = oboIdentity.properties.clientId
output oboIdentityPrincipalId string = oboIdentity.properties.principalId
output foundryName string = foundry.name
output foundryId string = foundry.id
output foundryEndpoint string = foundry.properties.endpoint
output projectName string = project.name
output projectPrincipalId string = project.identity.principalId
output projectEndpoint string = 'https://${foundryName}.services.ai.azure.com/api/projects/${projectName}'
output searchName string = search.name
output searchId string = search.id
output searchEndpoint string = 'https://${search.name}.search.windows.net'
output searchPrincipalId string = search.identity.principalId
output appInsightsId string = appi.id
output appInsightsConnectionString string = appi.properties.ConnectionString
output logAnalyticsId string = law.id
output logAnalyticsCustomerId string = law.properties.customerId
