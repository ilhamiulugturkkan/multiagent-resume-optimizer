# Rules are checked from the lowest priority number up; the first match wins.
# Azure adds its own rules at 65000+, which allow the whole network and all outbound
# traffic, so each group ends with its own deny at 4096.
# Replies to allowed traffic are always let through.

resource "azurerm_network_security_group" "server" {
  name                = "${var.name}-server-nsg"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  security_rule {
    name                       = "web-in"
    description                = "The website. Port 80 only redirects to HTTPS and proves domain ownership for certificates."
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_address_prefix      = "Internet"
    source_port_range          = "*"
    destination_address_prefix = "*"
    destination_port_ranges    = ["80", "443"]
  }

  # No SSH rule: the server is managed with Azure's Run Command, which needs no open port
  security_rule {
    name                       = "deny-in"
    priority                   = 4096
    direction                  = "Inbound"
    access                     = "Deny"
    protocol                   = "*"
    source_address_prefix      = "*"
    source_port_range          = "*"
    destination_address_prefix = "*"
    destination_port_range     = "*"
  }

  security_rule {
    name                       = "web-out"
    description                = "Claude, Clerk, image registry, Key Vault and Run Command on 443; system updates on 80."
    priority                   = 100
    direction                  = "Outbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_address_prefix      = "*"
    source_port_range          = "*"
    destination_address_prefix = "Internet"
    destination_port_ranges    = ["80", "443"]
  }

  security_rule {
    name                       = "postgres-out"
    priority                   = 110
    direction                  = "Outbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_address_prefix      = "*"
    source_port_range          = "*"
    destination_address_prefix = azurerm_subnet.database.address_prefixes[0]
    destination_port_range     = "5432"
  }

  security_rule {
    name                       = "deny-out"
    priority                   = 4096
    direction                  = "Outbound"
    access                     = "Deny"
    protocol                   = "*"
    source_address_prefix      = "*"
    source_port_range          = "*"
    destination_address_prefix = "*"
    destination_port_range     = "*"
  }
}

resource "azurerm_network_security_group" "database" {
  name                = "${var.name}-database-nsg"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  security_rule {
    name                       = "postgres-in"
    description                = "From the server, and within the subnet, which the managed database requires."
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_address_prefixes    = [azurerm_subnet.server.address_prefixes[0], azurerm_subnet.database.address_prefixes[0]]
    source_port_range          = "*"
    destination_address_prefix = azurerm_subnet.database.address_prefixes[0]
    destination_port_range     = "5432"
  }

  security_rule {
    name                       = "deny-network-in"
    description                = "Anything else in our network. Azure already denies the internet."
    priority                   = 4096
    direction                  = "Inbound"
    access                     = "Deny"
    protocol                   = "*"
    source_address_prefix      = "VirtualNetwork"
    source_port_range          = "*"
    destination_address_prefix = "*"
    destination_port_range     = "*"
  }

  security_rule {
    name                       = "postgres-out"
    priority                   = 100
    direction                  = "Outbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_address_prefix      = azurerm_subnet.database.address_prefixes[0]
    source_port_range          = "*"
    destination_address_prefix = azurerm_subnet.database.address_prefixes[0]
    destination_port_range     = "5432"
  }

  security_rule {
    name                       = "storage-out"
    description                = "Azure keeps the database's backups and logs in Storage."
    priority                   = 110
    direction                  = "Outbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_address_prefix      = azurerm_subnet.database.address_prefixes[0]
    source_port_range          = "*"
    destination_address_prefix = "Storage"
    destination_port_range     = "443"
  }

  security_rule {
    name                       = "deny-out"
    priority                   = 4096
    direction                  = "Outbound"
    access                     = "Deny"
    protocol                   = "*"
    source_address_prefix      = "*"
    source_port_range          = "*"
    destination_address_prefix = "*"
    destination_port_range     = "*"
  }
}

resource "azurerm_subnet_network_security_group_association" "server" {
  subnet_id                 = azurerm_subnet.server.id
  network_security_group_id = azurerm_network_security_group.server.id
}

resource "azurerm_subnet_network_security_group_association" "database" {
  subnet_id                 = azurerm_subnet.database.id
  network_security_group_id = azurerm_network_security_group.database.id
}
