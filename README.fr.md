# homelab-infra

*[English version](README.md)*

Extraits de l'Infrastructure as Code d'un homelab exploité au quotidien. Il compte deux hyperviseurs Proxmox VE,
une quarantaine de conteneurs LXC et des services critiques en haute disponibilité. Les sauvegardes sont
restaurées automatiquement chaque semaine dans un conteneur jetable.

> [!NOTE]
> Ce dépôt est une **vitrine**, générée depuis un dépôt privé par un export en liste blanche, puis anonymisée.
> Les adresses suivent un plan fictif (`10.10.0.0/16`, `homelab.example`). Les secrets n'y figurent jamais, même
> chiffrés. Volontairement, la topologie réseau détaillée, les règles de pare-feu et la liste des services n'y
> figurent pas non plus.

## Contenu du dépôt

| Chemin | Contenu |
|---|---|
| [`ansible/roles/keepalived`](ansible/roles/keepalived) | Rôle générique de paire HA : VRRP, contrôle de santé du service, contrôle d'isolement, notification à chaque changement d'état. |
| [`ansible/roles/common`](ansible/roles/common) | Socle de chaque conteneur : durcissement SSH, cache APT avec repli direct, journaux envoyés au collecteur central, taille de journald bornée. |
| [`ansible/connection_plugins/pct_lxc.py`](ansible/connection_plugins/pct_lxc.py) | Greffon de connexion Ansible vers les LXC. `lxc-attach` remplace `pct exec`, soit ≈ 0,05 s de CPU par appel au lieu de ≈ 1,9 s. Le pipelining réduit 5 appels par tâche à 1. Les mesures sont détaillées dans l'en-tête du fichier. |
| [`prometheus/`](prometheus) | Règles d'alerte : disques des conteneurs, stockage, sauvegardes (dont une projection du remplissage à 14 jours), paires HA, résilience. |
| [`n8n/alertmanager.yml`](n8n/alertmanager.yml) | Routage Alertmanager vers un hub de notifications, avec un envoi direct de secours si le hub tombe, et des règles d'inhibition contre les doublons. |

## Architecture

```mermaid
flowchart TB
  INET((Internet)) --> FW["Pare-feu de bordure<br/>entrée refusée par défaut"]
  FW -->|tunnel WireGuard| VPN["VPN maillé<br/>seul accès d'administration"]
  VPN --> SSO["Reverse proxy TLS + SSO<br/>OIDC · SAML · forward auth · passkeys"]
  SSO --> SOCLE

  subgraph SOCLE["2 nœuds Proxmox VE autonomes · ~40 LXC"]
    HA["Services critiques en HA<br/>une instance par nœud + IP virtuelle VRRP"]
  end

  subgraph OPS["Exploitation"]
    PROM["Prometheus · Loki"] --> AM["Alertmanager<br/>hub de notifications + secours direct"]
    PBS[("Sauvegardes<br/>chaque nuit + miroir")]
    TEST["Test de restauration<br/>hebdomadaire"]
  end

  subgraph AUTO["Automatisation"]
    CI["Git → CI<br/>lint · scan de secrets · test de rôle"] --> ANS["Ansible<br/>check puis apply"]
    AGENT["Agent IA<br/>droits restreints + validation humaine"] --> LLM["LLM local sur GPU"]
  end

  PROM -.->|collecte| SOCLE
  SOCLE -.->|sauvegarde| PBS
  TEST -.->|restaure et vérifie| PBS
  ANS -.->|SSH par clé| SOCLE
  AGENT -.->|MCP| SOCLE
```

### Choix d'architecture

| Décision | Raison |
|---|---|
| **2 nœuds autonomes, sans cluster Proxmox** | Un quorum fiable demande 3 nœuds. La haute disponibilité est donc portée par les **services**, pas par l'hyperviseur. |
| **HA par service avec keepalived (VRRP)** | Chaque service critique tourne sur les deux nœuds. Une IP virtuelle suit l'instance **saine**, vérifiée par un vrai contrôle applicatif et pas par un simple ping. La bascule prend 1 à 3 s. |
| **`nopreempt` pour les services avec état** | Après une bascule, l'IP virtuelle ne revient pas seule sur un nœud dont les données répliquées sont en retard. |
| **Contrôle d'isolement** | Un nœud coupé du réseau lâche de lui-même l'IP virtuelle. On évite ainsi deux maîtres à la fois (split-brain). |
| **Administration uniquement via VPN et SSO** | Aucune interface d'administration n'est exposée sur Internet. Les sites sans SSO natif passent derrière un forward auth. |
| **Alertes « panne » et « redondance perdue »** | Un service qui tourne encore, mais sans secours, est signalé avant de tomber. |

## Sécurité

| Domaine | Mesure |
|---|---|
| **Périmètre** | Entrée refusée par défaut. L'administration passe seulement par le VPN, puis par le SSO. |
| **Identité** | SSO central (OIDC, SAML, forward auth) avec passkeys. Le compte administrateur par défaut est désactivé. |
| **SSH** | Clés uniquement, root sans mot de passe ([`sshd-homelab.conf`](ansible/roles/common/files/sshd-homelab.conf)). |
| **Secrets** | Gestionnaire de secrets auto-hébergé et Ansible Vault. Les fichiers de secrets sont en mode 600. Un secret ne passe jamais en argument de commande, ni dans Git. |
| **Détection** | SIEM avec un agent sur chaque machine. Bannissement automatique des adresses malveillantes. |
| **Moindre privilège** | Comptes en lecture seule pour la supervision, jeton de sauvegarde en lecture seule pour le miroir. L'agent IA a des droits restreints et chaque action demande une validation humaine. |
| **Chaîne logicielle** | Scan de secrets et de mauvaises configurations à chaque push. Versions épinglées par empreinte, mises à jour proposées par Renovate. |
| **Ce dépôt public** | Export par liste blanche, anonymisation déterministe, puis contrôles bloquants avant publication : marqueurs réels, IPv4, MAC, e-mails, clés, URL et gitleaks. |

## IA locale

- **Inférence sur GPU** : un serveur llama.cpp expose une API compatible OpenAI sur le réseau interne. Les journaux,
  les métriques et l'inventaire sont analysés en local.
- **Routage par niveau de coût** : contrôles déterministes d'abord, modèle local ensuite. Un modèle distant ne reçoit
  que du code ou du texte sans données d'exploitation.
- **Garde-fous** : l'agent d'exploitation passe par un serveur MCP aux droits restreints : lecture, plus démarrage et arrêt. Ces actions
  exigent une validation humaine. Un second modèle local, d'une autre famille, contre-relit les diagnostics.
- **Supervision** : les serveurs d'inférence sont surveillés par Prometheus comme n'importe quel service.

## Vérification locale

Les extraits publiés se vérifient sans infrastructure :

```bash
yamllint -c .yamllint .
python3 -m py_compile ansible/connection_plugins/pct_lxc.py
promtool check rules prometheus/*_rules.yml
gitleaks dir .
```

## Stack

`Proxmox VE` · `LXC` · `Ansible` · `keepalived / VRRP` · `Prometheus` · `Alertmanager` · `Loki` · `Grafana` ·
`n8n` · `Proxmox Backup Server` · `WireGuard` · `OIDC / SAML` · `CI/CD` · `Renovate` · `llama.cpp`

## Feuille de route

- Cluster Kubernetes (k3s) avec stockage distribué Ceph/Rook sur un disque dédié.
