resource "azurerm_public_ip" "server" {
  name                = "${var.name}-ip"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  allocation_method   = "Static" # the domain points here
  sku                 = "Standard"
}

resource "azurerm_network_interface" "server" {
  name                = "${var.name}-nic"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  ip_configuration {
    name                          = "main"
    subnet_id                     = azurerm_subnet.server.id
    private_ip_address_allocation = "Dynamic"
    public_ip_address_id          = azurerm_public_ip.server.id
  }

  depends_on = [azurerm_subnet_network_security_group_association.server] # firewall first
}

resource "azurerm_linux_virtual_machine" "server" {
  name                  = "${var.name}-server"
  resource_group_name   = azurerm_resource_group.main.name
  location              = azurerm_resource_group.main.location
  size                  = var.server_size
  network_interface_ids = [azurerm_network_interface.server.id]
  custom_data           = base64encode(file("${path.module}/server-init.yaml"))

  # Azure requires a login. SSH is closed and this key's private half was deleted.
  admin_username                  = "ops"
  disable_password_authentication = true
  admin_ssh_key {
    username   = "ops"
    public_key = file("${path.module}/unused_ssh_key.pub")
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "ubuntu-24_04-lts"
    sku       = "server"
    version   = "latest"
  }

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "StandardSSD_LRS"
    disk_size_gb         = 32
  }

  # Only signed boot software runs
  secure_boot_enabled = true
  vtpm_enabled        = true

  # Azure installs security updates and restarts when one needs it; cut-off runs resume
  patch_mode     = "AutomaticByPlatform"
  reboot_setting = "IfRequired"

  boot_diagnostics {} # the startup log, the only view inside if the server doesn't come up

  identity {
    type = "SystemAssigned"
  }

  lifecycle {
    ignore_changes = [source_image_reference[0].version]
  }
}

# The server can read this one secret and nothing else in the vault
resource "azurerm_role_assignment" "server_anthropic_key" {
  scope                = azurerm_key_vault_secret.anthropic.resource_versionless_id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_linux_virtual_machine.server.identity[0].principal_id
  principal_type       = "ServicePrincipal"
}

# Renamed, not replaced
moved {
  from = azurerm_role_assignment.server_secrets["anthropic"]
  to   = azurerm_role_assignment.server_anthropic_key
}
