terraform {
  required_version = "~> 1.17"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.16"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.9"
    }
  }
}

# The subscription comes from ARM_SUBSCRIPTION_ID, so its ID stays out of this public repo
provider "azurerm" {
  features {}
  resource_provider_registrations = "none" # we register only the services we use, by hand
}
