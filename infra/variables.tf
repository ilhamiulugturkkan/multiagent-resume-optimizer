variable "location" {
  description = "Azure region. The student subscription allows only a few."
  type        = string
  default     = "belgiumcentral"
}

variable "name" {
  description = "Prefix for every resource name."
  type        = string
  default     = "resumeopt"
}

variable "server_size" {
  description = "Standard_B2als_v2: 2 cores, 4 GB. Standard_B2ats_v2: 1 GB, in the free offer."
  type        = string
  default     = "Standard_B2als_v2"
}
