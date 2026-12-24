# The database's private address, resolvable only inside our network
resource "azurerm_private_dns_zone" "database" {
  name                = "${var.name}.private.postgres.database.azure.com"
  resource_group_name = azurerm_resource_group.main.name
}

resource "azurerm_private_dns_zone_virtual_network_link" "database" {
  name                = "${var.name}-vnet"
  private_dns_zone_id = azurerm_private_dns_zone.database.id
  virtual_network_id  = azurerm_virtual_network.main.id
}

resource "azurerm_postgresql_flexible_server" "main" {
  name                = "${var.name}-db" # unique across all of Azure
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  version             = "17" # same as docker-compose.yml

  # The 12-month free offer: B1ms, 32 GB of storage, 32 GB of backups. Bigger is billed.
  sku_name          = "B_Standard_B1ms"
  storage_mb        = 32768
  storage_tier      = "P4"
  auto_grow_enabled = false

  backup_retention_days        = 7 # the minimum; runs are deleted after 12 hours anyway
  geo_redundant_backup_enabled = false

  public_network_access_enabled = false
  delegated_subnet_id           = azurerm_subnet.database.id
  private_dns_zone_id           = azurerm_private_dns_zone.database.id

  administrator_login               = "resume_admin" # migrations only; the API gets its own role
  administrator_password_wo         = ephemeral.azurerm_key_vault_secret.db_admin.value
  administrator_password_wo_version = var.db_admin_password_version

  lifecycle {
    ignore_changes = [zone] # Azure picks the data center
  }

  depends_on = [
    azurerm_private_dns_zone_virtual_network_link.database,
    azurerm_subnet_network_security_group_association.database,
  ]
}

resource "azurerm_postgresql_flexible_server_database" "resume" {
  name      = "resume"
  server_id = azurerm_postgresql_flexible_server.main.id
}
