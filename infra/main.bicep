targetScope = 'resourceGroup'

@minLength(3)
@maxLength(15)
@description('Optional. A unique prefix for all resources in this deployment. This should be 3-15 characters long:')
param solutionName string = 'docges'

@minLength(1)
@maxLength(64)
@description('Name of the the environment which is used to generate a short unique hash used in all resources.')
param environmentName string

@minLength(1)
@description('Primary location for all resources')
param location string = resourceGroup().location

@description('Optional. Azure location for the solution. If not provided, it defaults to the resource group location.')
param AZURE_LOCATION string = ''

@description('Location for AI deployments. This should be a valid Azure region where OpenAI services are available.')
param aiDeploymentsLocation string = resourceGroup().location

@minLength(1)
@description('Optional. GPT model deployment type:')
@allowed([
  'Standard'
  'GlobalStandard'
])
param deploymentType string = 'GlobalStandard'

@description('Optional. Name of the GPT model to deploy:')
param gptModelName string = 'gpt-4.1'

@description('Optional. Version of the GPT model to deploy:')
param gptModelVersion string = '2025-04-14'

@description('Optional. API version for Azure OpenAI service. This should be a valid API version supported by the service.')
param azureOpenaiAPIVersion string = '2025-01-01-preview'

@description('Optional. API version for Azure AI Agent service. This should be a valid API version supported by the service.')
param azureAiAgentApiVersion string = '2025-05-01'

@minValue(10)
@description('Optional. Capacity of the GPT deployment:')
// You can increase this, but capacity is limited per model/region, so you will get errors if you go over
// https://learn.microsoft.com/en-us/azure/ai-services/openai/quotas-limits
param gptDeploymentCapacity int = 30

@minLength(1)
@description('Optional. Name of the Text Embedding model to deploy:')
param embeddingModel string = 'text-embedding-ada-002'

//var abbrs = loadJsonContent('./abbreviations.json')
@minValue(10)
@description('Optional. Capacity of the Embedding Model deployment')
param embeddingDeploymentCapacity int = 20

@description('Optional. Image tag for the App Service container. Default is "latest".')
param imageTag string = 'latest'

@description('Optional. Existing Log Analytics Workspace Resource ID')
param existingLogAnalyticsWorkspaceId string = ''

@description('Optional. Use this parameter to use an existing AI project resource ID')
param azureExistingAIProjectResourceId string = ''

param appServicePlanName string = ''
param resourceGroupName string = 'MVP-Gestor-Documental'
param webServiceName string = ''
// serviceName is used as value for the tag (azd-service-name) azd uses to identify
param serviceName string = 'web'

param tags object = {}

var abbrs = loadJsonContent('./abbreviations.json')
var resourceToken = toLower(uniqueString(subscription().id, environmentName, location))
var solutionLocation = empty(AZURE_LOCATION) ? resourceGroup().location : AZURE_LOCATION

@maxLength(5)
@description('Optional. A unique text value for the solution. This is used to ensure resource names are unique for global resources. Defaults to a 5-character substring of the unique string generated from the subscription ID, resource group name, and solution name.')
param solutionUniqueText string = substring(uniqueString(subscription().id, resourceGroup().name, solutionName), 0, 5)

var solutionSuffix = toLower(trim(replace(
  replace(
    replace(replace(replace(replace('${solutionName}${solutionUniqueText}', '-', ''), '_', ''), '.', ''), '/', ''),
    ' ',
    ''
  ),
  '*',
  ''
)))

// ========== Managed Identity ========== //
module managedIdentityModule './modules/deploy_managed_identity.bicep' = {
  name: 'deploy_managed_identity'
  params: {
    solutionName: solutionSuffix
    solutionLocation: solutionLocation
    miName: 'id-${solutionSuffix}'
    tags : tags
  }
  scope: resourceGroup(resourceGroup().name)
}

// ==========Key Vault Module ========== //
module kvault './modules/deploy_keyvault.bicep' = {
  name: 'deploy_keyvault'
  params: {
    solutionName: solutionSuffix
    solutionLocation: solutionLocation
    managedIdentityObjectId: managedIdentityModule.outputs.managedIdentityOutput.objectId
    keyvaultName: 'kv-${solutionSuffix}'
    tags : tags
  }
  scope: resourceGroup(resourceGroup().name)
}

// The application frontend
module web './modules/appservice.bicep' = {
  name: serviceName
  scope: resourceGroup()
  params: {
    name: !empty(webServiceName) ? webServiceName : '${abbrs.webSitesAppService}web-${resourceToken}'
    location: location
    appServicePlanId: appServicePlan.outputs.id
    runtimeName: 'python'
    runtimeVersion: '3.8'
    scmDoBuildDuringDeployment: true
    imageTag: imageTag
    applicationInsightsId: aifoundry.outputs.applicationInsightsId
    // identity:managedIdentityModule.outputs.managedIdentityOutput.id
    solutionName: solutionSuffix
    aiSearchService: aifoundry.outputs.aiSearchService
    aiSearchName: aifoundry.outputs.aiSearchName
    azureAiAgentApiVersion: azureAiAgentApiVersion
    azureOpenAIEndpoint: aifoundry.outputs.aoaiEndpoint
    azureOpenAIModel: gptModelName
    azureOpenAIApiVersion: azureOpenaiAPIVersion //'2024-02-15-preview'
    azureOpenaiResource: aifoundry.outputs.aiFoundryName
    aiFoundryProjectName: aifoundry.outputs.aiFoundryProjectName
    aiFoundryName: aifoundry.outputs.aiFoundryName
    aiFoundryProjectEndpoint: aifoundry.outputs.aiFoundryProjectEndpoint
    USE_CHAT_HISTORY_ENABLED: 'True'
    AZURE_COSMOSDB_ACCOUNT: cosmosDBModule.outputs.cosmosAccountName
    // AZURE_COSMOSDB_ACCOUNT_KEY: keyVault.getSecret('AZURE-COSMOSDB-ACCOUNT-KEY')
    AZURE_COSMOSDB_CONVERSATIONS_CONTAINER: cosmosDBModule.outputs.cosmosContainerName
    AZURE_COSMOSDB_DATABASE: cosmosDBModule.outputs.cosmosDatabaseName
    appInsightsConnectionString: aifoundry.outputs.applicationInsightsConnectionString
    azureCosmosDbEnableFeedback: 'True'
    aiSearchProjectConnectionName: aifoundry.outputs.aiSearchConnectionName
    azureExistingAIProjectResourceId: azureExistingAIProjectResourceId
  }
}

// Create an App Service Plan to group applications under the same payment plan and SKU
module appServicePlan './modules/appserviceplan.bicep' = {
  name: 'appserviceplan'
  scope: resourceGroup()
  params: {
    name: !empty(appServicePlanName) ? appServicePlanName : '${abbrs.webServerFarms}${resourceToken}'
    location: location
    sku: {
      name: 'B1'
    }
  }
}

@description('Contains WebApp URL')
output webAppUrl string = web.outputs.webAppUrl

// ==========AI Foundry and related resources ========== //
module aifoundry './modules/deploy_ai_foundry.bicep' = {
  name: 'deploy_ai_foundry'
  params: {
    solutionName: solutionSuffix
    solutionLocation: aiDeploymentsLocation
    keyVaultName: kvault.outputs.keyvaultName
    deploymentType: deploymentType
    gptModelName: gptModelName
    gptModelVersion: gptModelVersion
    azureOpenaiAPIVersion: azureOpenaiAPIVersion
    gptDeploymentCapacity: gptDeploymentCapacity
    embeddingModel: embeddingModel
    embeddingDeploymentCapacity: embeddingDeploymentCapacity
    managedIdentityObjectId: managedIdentityModule.outputs.managedIdentityOutput.objectId
    existingLogAnalyticsWorkspaceId: existingLogAnalyticsWorkspaceId
    azureExistingAIProjectResourceId: azureExistingAIProjectResourceId
    tags : tags
  }
  scope: resourceGroup(resourceGroup().name)
}


module storageAccount './modules/storage.bicep' = {
  name: 'deploy_storage_account'
  params: {
    solutionName: solutionSuffix
    solutionLocation: solutionLocation
    keyVaultName: kvault.outputs.keyvaultName
    managedIdentityObjectId: managedIdentityModule.outputs.managedIdentityOutput.objectId
    saName: 'st${solutionSuffix}'
    tags : tags
  }
  scope: resourceGroup(resourceGroup().name)
}


//========== Updates to Key Vault ========== //
resource keyVault 'Microsoft.KeyVault/vaults@2022-07-01' existing = {
  name: aifoundry.outputs.keyvaultName
  scope: resourceGroup(resourceGroup().name)
}


// ========== Cosmos DB module ========== //
module cosmosDBModule './modules/deploy_cosmos_db.bicep' = {
  name: 'deploy_cosmos_db'
  params: {
    solutionName: solutionSuffix
    solutionLocation: solutionLocation
    keyVaultName: kvault.outputs.keyvaultName
    accountName: 'cosmos-${solutionSuffix}'
    tags : tags
  }
  scope: resourceGroup(resourceGroup().name)
}


@description('Contains Storage Account Name')
output STORAGE_ACCOUNT_NAME string = storageAccount.outputs.storageName

@description('Contains Storage Container Name')
output STORAGE_CONTAINER_NAME string = storageAccount.outputs.storageContainer

@description('Contains KeyVault Name')
output KEY_VAULT_NAME string = kvault.outputs.keyvaultName

@description('Contains CosmosDB Account Name')
output COSMOSDB_ACCOUNT_NAME string = cosmosDBModule.outputs.cosmosAccountName

@description('Contains Resource Group Name')
output RESOURCE_GROUP_NAME string = resourceGroup().name

@description('Contains AI Foundry Name')
output AI_FOUNDRY_NAME string = aifoundry.outputs.aiFoundryName

@description('Contains AI Foundry RG Name')
output AI_FOUNDRY_RG_NAME string = aifoundry.outputs.aiFoundryRgName

@description('Contains AI Foundry Resource ID')
output AI_FOUNDRY_RESOURCE_ID string = aifoundry.outputs.aiFoundryId

@description('Contains AI Search Service Name')
output AI_SEARCH_SERVICE_NAME string = aifoundry.outputs.aiSearchService

@description('Contains Azure Search Connection Name')
output AZURE_SEARCH_CONNECTION_NAME string = aifoundry.outputs.aiSearchConnectionName

@description('Contains OpenAI Title Prompt')
output AZURE_OPENAI_TITLE_PROMPT string = web.outputs.azureOpenAiTitlePrompt

@description('Contains OpenAI Generate Section Content Prompt')
output AZURE_OPENAI_GENERATE_SECTION_CONTENT_PROMPT string = web.outputs.azureOpenAiGenerateSectionContentPrompt

@description('Contains OpenAI Template System Message')
output AZURE_OPENAI_TEMPLATE_SYSTEM_MESSAGE string = web.outputs.azureOpenAiTemplateSystemMessage

@description('Contains OpenAI System Message')
output AZURE_OPENAI_SYSTEM_MESSAGE string = web.outputs.azureOpenAISystemMessage

@description('Contains OpenAI Model')
output AZURE_OPENAI_MODEL string = web.outputs.azureOpenAIModel

@description('Contains OpenAI Resource')
output AZURE_OPENAI_RESOURCE string = web.outputs.azureOpenAIResource

@description('Contains Azure Search Service')
output AZURE_SEARCH_SERVICE string = web.outputs.aiSearchService

@description('Contains Azure Search Index')
output AZURE_SEARCH_INDEX string = web.outputs.AzureSearchIndex

@description('Contains CosmosDB Account')
output AZURE_COSMOSDB_ACCOUNT string = cosmosDBModule.outputs.cosmosAccountName

@description('Contains CosmosDB Database')
output AZURE_COSMOSDB_DATABASE string = cosmosDBModule.outputs.cosmosDatabaseName

@description('Contains CosmosDB Conversations Container')
output AZURE_COSMOSDB_CONVERSATIONS_CONTAINER string = cosmosDBModule.outputs.cosmosContainerName

@description('Contains CosmosDB Enabled Feedback')
output AZURE_COSMOSDB_ENABLE_FEEDBACK string = web.outputs.azureCosmosDbEnableFeedback

@description('Contains Search Query Type')
output AZURE_SEARCH_QUERY_TYPE string = web.outputs.AzureSearchQueryType

@description('Contains Search Vector Columns')
output AZURE_SEARCH_VECTOR_COLUMNS string = web.outputs.AzureSearchVectorFields

@description('Contains AI Agent Endpoint')
output AZURE_AI_AGENT_ENDPOINT string = aifoundry.outputs.aiFoundryProjectEndpoint

@description('Contains AI Agent API Version')
output AZURE_AI_AGENT_API_VERSION string = azureAiAgentApiVersion

@description('Contains AI Agent Model Deployment Name')
output AZURE_AI_AGENT_MODEL_DEPLOYMENT_NAME string = web.outputs.azureOpenAIModel

@description('Contains Application Insights Connection String')
output AZURE_APPLICATION_INSIGHTS_CONNECTION_STRING string = aifoundry.outputs.applicationInsightsConnectionString

@description('Contains Application Environment.')
output APP_ENV string  = web.outputs.appEnv

