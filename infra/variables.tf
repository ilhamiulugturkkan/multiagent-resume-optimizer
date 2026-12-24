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
