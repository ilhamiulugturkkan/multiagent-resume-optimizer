data "azurerm_client_config" "me" {} # whoever runs Terraform

resource "azurerm_key_vault" "main" {
  name                = "${var.name}-kv" # unique across all of Azure
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  tenant_id           = data.azurerm_client_config.me.tenant_id
  sku_name            = "standard"

  rbac_authorization_enabled = true  # access through Azure roles only
  soft_delete_retention_days = 7     # the shortest: how long a deleted vault can be recovered
  purge_protection_enabled   = false # true would block rebuilding under the same name
}

# Even the subscription's owner can't read or write secrets without a role like this one
resource "azurerm_role_assignment" "my_secrets" {
  scope                = azurerm_key_vault.main.id
  role_definition_name = "Key Vault Secrets Officer"
  principal_id         = data.azurerm_client_config.me.object_id
}

# A placeholder: the real key is set by hand, so it never passes through Terraform.
# "_wo" (write-only) arguments are not saved in the state file.
resource "azurerm_key_vault_secret" "anthropic" {
  name             = "anthropic-api-key"
  key_vault_id     = azurerm_key_vault.main.id
  value_wo         = "set-me"
  value_wo_version = 1

  lifecycle {
    ignore_changes = [tags] # the CLI adds one; an update here could overwrite the real key
  }

  depends_on = [azurerm_role_assignment.my_secrets]
}
