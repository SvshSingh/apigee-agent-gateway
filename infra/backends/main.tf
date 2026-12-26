terraform {
  required_version = ">= 1.5"
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.30"
    }
  }
}

provider "kubernetes" {
  config_path    = pathexpand(var.kubeconfig)
  config_context = var.context
}

locals {
  # The fleet and LLM services keep their state in memory, so a second copy would give different answers.
  services = {
    fleet  = { module = "services.fleet:app", node_port = 30001, replicas = 1 }
    orders = { module = "services.orders:app", node_port = 30002, replicas = 2 }
    llm    = { module = "services.llm_stub:app", node_port = 30003, replicas = 1 }
  }
}

resource "kubernetes_namespace" "backends" {
  metadata {
    name = "backends"
    labels = {
      "pod-security.kubernetes.io/enforce" = "restricted"
    }
  }
}

resource "kubernetes_secret" "gateway_key" {
  metadata {
    name      = "gateway-key"
    namespace = kubernetes_namespace.backends.metadata[0].name
  }
  data = {
    GATEWAY_JWT_KEY = var.gateway_jwt_key
  }
}

resource "kubernetes_deployment" "service" {
  for_each = local.services

  timeouts {
    create = "2m"
    update = "2m"
  }

  metadata {
    name      = each.key
    namespace = kubernetes_namespace.backends.metadata[0].name
  }

  spec {
    replicas = each.value.replicas
    selector {
      match_labels = { app = each.key }
    }
    template {
      metadata {
        labels = { app = each.key }
      }
      spec {
        automount_service_account_token = false
        security_context {
          run_as_non_root = true
          run_as_user     = 10001
          seccomp_profile {
            type = "RuntimeDefault"
          }
        }
        container {
          name              = each.key
          image             = var.image
          image_pull_policy = "IfNotPresent"
          args              = ["uvicorn", each.value.module, "--host", "0.0.0.0", "--port", "8000"]
          port {
            container_port = 8000
          }
          env_from {
            secret_ref {
              name = kubernetes_secret.gateway_key.metadata[0].name
            }
          }
          security_context {
            run_as_non_root            = true
            allow_privilege_escalation = false
            read_only_root_filesystem  = true
            capabilities {
              drop = ["ALL"]
            }
          }
          resources {
            requests = { cpu = "50m", memory = "96Mi" }
            limits   = { memory = "256Mi" }
          }
          readiness_probe {
            http_get {
              path = "/healthz"
              port = 8000
            }
            period_seconds = 3
          }
          liveness_probe {
            http_get {
              path = "/healthz"
              port = 8000
            }
            initial_delay_seconds = 10
          }
        }
      }
    }
  }
}

resource "kubernetes_service" "service" {
  for_each = local.services

  metadata {
    name      = each.key
    namespace = kubernetes_namespace.backends.metadata[0].name
  }
  spec {
    type     = "NodePort"
    selector = { app = each.key }
    port {
      port        = 80
      target_port = 8000
      node_port   = each.value.node_port
    }
  }
}
