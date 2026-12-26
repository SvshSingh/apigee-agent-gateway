variable "image" {
  description = "Image that holds the backend services."
  type        = string
  default     = "gateway-backends:local"
}

variable "gateway_jwt_key" {
  description = "Key the gateway signs its identity tokens with. Must equal jwt_key in Apigee's gateway-config map."
  type        = string
  sensitive   = true

  validation {
    condition     = length(var.gateway_jwt_key) >= 32
    error_message = "HS256 needs a key of at least 32 characters."
  }
}

variable "kubeconfig" {
  description = "Path to the kubeconfig file."
  type        = string
  default     = "~/.kube/config"
}

variable "context" {
  description = "Cluster to deploy to. Named explicitly so that it never uses whichever cluster happens to be current."
  type        = string
  default     = "kind-gateway"
}
