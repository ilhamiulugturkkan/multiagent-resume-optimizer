variable "location" {
  description = "Azure region. The student subscription allows only a few."
  type        = string
  default     = "germanywestcentral"
}

variable "name" {
  description = "Prefix for every resource name."
  type        = string
  default     = "resumeopt"
}

variable "db_admin_password_version" {
  description = "Raise by one to replace the database admin password."
  type        = number
  default     = 1
}
