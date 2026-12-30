// Operational alerting for the AI Gateway POC: per-caller usage spike + denial spike, routed to the AI platform team.
param location string = resourceGroup().location
param logAnalyticsName string
param notifyEmail string
param spikeThreshold int = 25

resource law 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: logAnalyticsName
}

resource ag 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: 'ag-entai-ai-platform'
  location: 'global'
  properties: {
    groupShortName: 'aiplatform'
    enabled: true
    emailReceivers: [ { name: 'platform-ai', emailAddress: notifyEmail, useCommonAlertSchema: true } ]
  }
}

var callerExpr = 'tostring(coalesce(a[\'azure.ai_gateway.identity.claims.azp\'], a[\'azure.ai_gateway.identity.claims.appid\'], a[\'azure.ai_gateway.identity.claims.oid\']))'

resource spike 'Microsoft.Insights/scheduledQueryRules@2023-12-01' = {
  name: 'aigw-usage-spike-per-caller'
  location: location
  properties: {
    displayName: 'AI Gateway - usage spike by a single caller'
    description: 'More than ${spikeThreshold} model/tool calls by one caller identity within 5 minutes.'
    severity: 2
    enabled: true
    scopes: [ law.id ]
    evaluationFrequency: 'PT5M'
    windowSize: 'PT5M'
    autoMitigate: true
    criteria: {
      allOf: [
        {
          query: 'OTelLogs | extend a = parse_json(Attributes) | where isnotempty(a[\'gen_ai.operation.name\']) | extend caller = ${callerExpr} | summarize requests = count() by caller'
          timeAggregation: 'Total'
          metricMeasureColumn: 'requests'
          dimensions: [ { name: 'caller', operator: 'Include', values: [ '*' ] } ]
          operator: 'GreaterThan'
          threshold: spikeThreshold
          failingPeriods: { numberOfEvaluationPeriods: 1, minFailingPeriodsToAlert: 1 }
        }
      ]
    }
    actions: { actionGroups: [ ag.id ] }
  }
}

resource denials 'Microsoft.Insights/scheduledQueryRules@2023-12-01' = {
  name: 'aigw-denials-per-caller'
  location: location
  properties: {
    displayName: 'AI Gateway - repeated denials (401/403/429) for a caller'
    description: 'More than 10 denied gateway calls by one caller within 15 minutes (possible misuse or misconfiguration).'
    severity: 3
    enabled: true
    scopes: [ law.id ]
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    autoMitigate: true
    criteria: {
      allOf: [
        {
          query: 'OTelSpans | extend a = parse_json(Attributes) | where tostring(a[\'http.route\']) startswith \'/default/\' | extend status = toint(a[\'http.response.status_code\']) | where status in (401, 403, 429) | extend caller = ${callerExpr} | summarize denied = count() by caller'
          timeAggregation: 'Total'
          metricMeasureColumn: 'denied'
          dimensions: [ { name: 'caller', operator: 'Include', values: [ '*' ] } ]
          operator: 'GreaterThan'
          threshold: 10
          failingPeriods: { numberOfEvaluationPeriods: 1, minFailingPeriodsToAlert: 1 }
        }
      ]
    }
    actions: { actionGroups: [ ag.id ] }
  }
}

output spikeRuleId string = spike.id
output denialRuleId string = denials.id
