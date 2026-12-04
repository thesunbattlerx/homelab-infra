# homelab-infra

*[Version française](README.fr.md)*

Excerpts from the Infrastructure as Code of a daily-operated homelab. It runs two Proxmox VE hypervisors, around forty LXC containers, and highly available critical services. Backups are automatically restored every week into a disposable container.

> [!NOTE]
> This repository is a **showcase**, generated from a private repository via an allowlist export and then anonymized.
> Addresses follow a fictional addressing plan (`10.10.0.0/16`, `homelab.example`). Secrets are never included, not even
> encrypted. By design, the detailed network topology, firewall rules, and service inventory are also omitted.

## Repository Contents

| Path | Contents |
|---|---|
| [`ansible/roles/keepalived`](ansible/roles/keepalived) | Generic HA pair role: VRRP, service health check, isolation check, notification on every state transition. |
| [`ansible/roles/common`](ansible/roles/common) | Baseline configuration for every container: SSH hardening, APT cache with direct fallback, log shipping to the central collector, bounded journald size. |
| [`ansible/connection_plugins/pct_lxc.py`](ansible/connection_plugins/pct_lxc.py) | Ansible connection plugin for LXC containers. Replaces `pct exec` with `lxc-attach`, reducing CPU time per call from ≈ 1.9 s to ≈ 0.05 s. Pipelining reduces 5 calls per task to 1. Benchmarks are detailed in the file header. |
| [`prometheus/`](prometheus) | Alerting rules: container disks, storage, backups (including a 14-day capacity exhaustion forecast), HA pairs, resilience. |
| [`n8n/alertmanager.yml`](n8n/alertmanager.yml) | Alertmanager routing to a notification hub, with direct fallback delivery if the hub goes down, and inhibition rules to prevent duplicate alerts. |

## Architecture

```mermaid
flowchart TB
  INET((Internet)) --> FW["Edge firewall<br/>default-deny ingress"]
  FW -->|WireGuard tunnel| VPN["Mesh VPN<br/>sole admin access"]
  VPN --> SSO["TLS reverse proxy + SSO<br/>OIDC · SAML · forward auth · passkeys"]
  SSO --> SOCLE

  subgraph SOCLE["2 standalone Proxmox VE nodes · ~40 LXC"]
    HA["Critical services in HA<br/>one instance per node + VRRP virtual IP"]
  end

  subgraph OPS["Operations"]
    PROM["Prometheus · Loki"] --> AM["Alertmanager<br/>notification hub + direct fallback"]
    PBS[("Backups<br/>nightly + mirror")]
    TEST["Restore test<br/>weekly"]
  end

  subgraph AUTO["Automation"]
    CI["Git → CI<br/>lint · secret scan · role test"] --> ANS["Ansible<br/>check then apply"]
    AGENT["AI agent<br/>restricted permissions + human approval"] --> LLM["Local LLM on GPU"]
  end

  PROM -.->|collects| SOCLE
  SOCLE -.->|backs up| PBS
  TEST -.->|restores & verifies| PBS
  ANS -.->|key-based SSH| SOCLE
  AGENT -.->|MCP| SOCLE
```

### Architectural Decisions

| Decision | Rationale |
|---|---|
| **2 standalone nodes, no Proxmox cluster** | Reliable quorum requires 3 nodes. High availability is therefore handled at the **service** layer rather than the hypervisor layer. |
| **Per-service HA with keepalived (VRRP)** | Each critical service runs on both nodes. A virtual IP tracks the **healthy** instance, verified via a real application-level health check rather than a simple ping. Failover takes 1 to 3 s. |
| **`nopreempt` for stateful services** | After a failover, the virtual IP does not automatically fail back to a node whose replicated data is lagging behind. |
| **Isolation check** | A node cut off from the network relinquishes the virtual IP on its own, preventing dual-master split-brain scenarios. |
| **Administration exclusively over VPN and SSO** | No admin interface is exposed to the Internet. Web apps without native SSO sit behind forward auth. |
| **"Outage" and "redundancy lost" alerts** | A service that is still running without a standby failover peer is flagged before it goes down. |

## Security

| Domain | Control |
|---|---|
| **Perimeter** | Default-deny ingress. Administrative access goes strictly through the VPN, then through SSO. |
| **Identity** | Centralized SSO (OIDC, SAML, forward auth) with passkeys. The default administrator account is disabled. |
| **SSH** | Key-based authentication only, no password authentication for root ([`sshd-homelab.conf`](ansible/roles/common/files/sshd-homelab.conf)). |
| **Secrets** | Self-hosted secrets manager and Ansible Vault. Secret files are set to mode 600. Secrets are never passed as CLI arguments or committed to Git. |
| **Detection** | SIEM with an agent on every host. Automated banning of malicious IP addresses. |
| **Least privilege** | Read-only accounts for monitoring, read-only backup token for the mirror. The AI agent operates with restricted permissions and every action requires human approval. |
| **Supply chain** | Secret scanning and misconfiguration checks on every push. Versions pinned by digest, with updates proposed by Renovate. |
| **This public repository** | Allowlist export, deterministic anonymization, followed by blocking pre-publish checks: real-environment markers, IPv4 addresses, MAC addresses, email addresses, keys, URLs, and gitleaks. |

## Local AI

- **GPU inference**: a llama.cpp server exposes an OpenAI-compatible API on the internal network. Logs, metrics, and
  inventory are analyzed locally.
- **Cost-tiered routing**: deterministic checks first, local model second. Remote models only receive code or text
  without operational data.
- **Guardrails**: the operations agent goes through a restricted-permission MCP server: read, plus start and stop.
  Those actions require human approval. A second local model from a different model family cross-reviews diagnostics.
- **Monitoring**: inference servers are monitored by Prometheus like any other service.

## Local Verification

The published excerpts can be verified without any infrastructure:

```bash
yamllint -c .yamllint .
python3 -m py_compile ansible/connection_plugins/pct_lxc.py
promtool check rules prometheus/*_rules.yml
gitleaks dir .
```

## Stack

`Proxmox VE` · `LXC` · `Ansible` · `keepalived / VRRP` · `Prometheus` · `Alertmanager` · `Loki` · `Grafana` ·
`n8n` · `Proxmox Backup Server` · `WireGuard` · `OIDC / SAML` · `CI/CD` · `Renovate` · `llama.cpp`

## Roadmap

- Kubernetes (k3s) cluster with Ceph/Rook distributed storage on a dedicated disk.
