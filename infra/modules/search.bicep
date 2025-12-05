param location string

resource search 'Microsoft.Search/searchServices@2023-11-01' = {
  name: 'srch-${uniqueString(resourceGroup().id)}'
  location: location
  sku: { name: 'basic' } // Puedes usar 'standard' si necesitas más
  properties: {
    hostingMode: 'Default'
    partitionCount: 1
    replicaCount: 1
    publicNetworkAccess: 'enabled'
  }
}

resource adminKey 'Microsoft.Search/searchServices/adminKeys@2023-11-01' = {
  name: 'default'
  parent: search
}

output searchEndpoint string = 'https://${search.name}.search.windows.net'//'https://' + search.name + '.search.windows.net'
output searchKey string = adminKey.listQueryKeys().primaryKey
