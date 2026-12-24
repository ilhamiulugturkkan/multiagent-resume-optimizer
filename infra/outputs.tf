output "server_ip" {
  value = azurerm_public_ip.server.ip_address
}

output "database_host" {
  value = azurerm_postgresql_flexible_server.main.fqdn
}
