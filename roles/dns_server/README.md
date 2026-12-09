# DNS Server Role

Deploys [Technitium DNS Server](https://technitium.com/dns/) as a Docker Compose service on standalone hosts. Designed for primary/secondary pairs managed by Keepalived for VIP failover.

Binds port 53 to `0.0.0.0` so the Keepalived VIP (secondary address) is also reachable. Disables the `systemd-resolved` stub listener and configures fallback DNS so the host resolves normally if Technitium is down.

## Requirements

- `docker_host` role (compose mode, `docker_host_swarm_enabled: false`)
- `traefik` role for the management UI
- `keepalived` role for VIP failover between the two DNS nodes

## Role Variables

### Core

| Variable | Default | Description |
|----------|---------|-------------|
| `dns_server_image` | `technitium/dns-server:15.6.2` | Image tag |
| `dns_server_install_dir` | `{{ docker_host_services_root }}/technitium` | Install directory |
| `dns_server_bind_ip` | `0.0.0.0` | IP to bind ports 53, 853, and 53443 on |
| `dns_server_ui_port` | `5380` | Internal HTTP port for the management UI |
| `dns_server_tls_port` | `53443` | HTTPS port for Technitium clustering inter-node communication |
| `dns_server_web_service_local_addresses` | `["[::]"]` | Web service bind addresses inside the container (ensures `0.0.0.0`/`[::]` reachable from Traefik and cluster peers) |
| `dns_server_domain` | `{{ inventory_hostname }}.{{ server_domain }}` | Traefik hostname (per-node dashboard) |
| `dns_server_ui_domain` | `technitium.{{ inventory_hostname }}.{{ server_domain }}` | Alt hostname for UI |
| `dns_server_vip_domain` | `""` | Optional shared VIP domain exposed on both nodes |
| `dns_server_timezone` | `{{ timezone \| default('Europe/Luxembourg') }}` | Container timezone |
| `dns_server_network` | `{{ traefik_network_name }}` | External Traefik network |
| `dns_server_admin_password` | (required) | Technitium admin password (from vault) |
| `dns_server_real_ip_header` | `""` | HTTP header for real client IP when behind a reverse proxy |

### Upstream forwarders

| Variable | Default | Description |
|----------|---------|-------------|
| `dns_server_fallback_dns` | `["9.9.9.9", "149.112.112.112"]` | Upstream resolvers (also written to systemd-resolved fallback) |
| `dns_server_fallback_dns_protocol` | `Udp` | Protocol for upstream: `Udp` \| `Tcp` \| `Tls` \| `Https` \| `Quic` |

### DNS-over-TLS (DoT)

| Variable | Default | Description |
|----------|---------|-------------|
| `dns_server_dot_enabled` | `false` | Enable DoT listener on port 853 |
| `dns_server_tls_cert_dir` | `""` | Path to directory with `cert.pem` + `key.pem`; a `dot.pfx` is generated from them |

### Clustering (Technitium v14+)

| Variable | Default | Description |
|----------|---------|-------------|
| `dns_server_cluster_enabled` | `false` | Initialize primary cluster and join secondary nodes using Cluster Catalog |
| `dns_server_cluster_domain` | `""` | Dedicated subdomain for cluster management (e.g. `cluster.lan.example.com`) |
| `dns_server_cluster_ignore_cert_errors` | `true` | Ignore self-signed TLS certificate errors when joining over private LAN |

When clustering is enabled, port `dns_server_tls_port` (`53443/tcp`) is published directly on the host because Technitium nodes validate each other via DANE-EE over direct HTTPS (no TLS-terminating reverse proxy in between). Primary zones and auto-created PTR zones are automatically enrolled in `cluster-catalog.<dns_server_cluster_domain>`.

### Single Sign-On / OIDC (Technitium v15+)

| Variable | Default | Description |
|----------|---------|-------------|
| `dns_server_sso_enabled` | `false` | Opt-in declarative OIDC SSO configuration (no-op when `false`) |
| `dns_server_sso_authority` | `""` | OIDC issuer URL (e.g. `https://auth.example.com/application/o/technitium/`) |
| `dns_server_sso_client_id` | `""` | OIDC Client ID |
| `dns_server_sso_client_secret` | `""` | OIDC Client Secret (from vault) |
| `dns_server_sso_metadata_address` | `""` | Optional custom OIDC discovery URL |
| `dns_server_sso_scopes` | `["openid", "profile", "email"]` | OIDC scopes requested from the provider |
| `dns_server_sso_allow_signup` | `true` | Auto-provision local SSO user accounts on first login |
| `dns_server_sso_allow_signup_only_for_mapped_users` | `true` | Restrict SSO signup to users belonging to a mapped remote group |
| `dns_server_sso_group_map` | `[]` | List of `{ remote: "...", local: "..." }` group mappings |

### Zone management

| Variable | Default | Description |
|----------|---------|-------------|
| `dns_server_group_name` | `dns_servers` | Inventory group name; `[0]` is the primary node |
| `dns_server_zones` | `[]` | List of zone definitions (see below) |
| `dns_server_apps` | `[]` | List of Technitium apps (`name`, `url` from the app store) to install. Nothing is installed when empty. With clustering, apps are installed on the primary only and the cluster propagates them to the secondaries |

Each zone entry:

```yaml
dns_server_zones:
  - name: "ops.ana.lu"
    primary_type: Primary          # zone type applied to groups[dns_server_group_name][0]
    secondary_type: Secondary      # zone type applied to remaining nodes
    # Optional: auto-generate A records from inventory groups (no duplication with hosts.yaml)
    auto_a_records_from_groups:
      - swarm_infra
      - dns_servers
    # Optional: exclude specific inventory hostnames from auto-generation
    auto_a_records_exclude:
      - pikvm
    # For Forwarder zones:
    forwarder: "9.9.9.9"
    dnssec_validation: true        # optional
    records:
      - { name: swarm, type: A, value: "10.219.206.36" }
      - { name: traefik, type: CNAME, value: "swarm.ops.ana.lu." }
```

Supported zone types: `Primary`, `Secondary`, `Stub`, `Forwarder`, `SecondaryForwarder`.

**`auto_a_records_from_groups`**: for each group listed, an A record `hostname.zone` -> `ansible_host` is created for every inventory host in that group (deduplicated across overlapping groups). Keeps DNS in sync with `hosts.yaml` without duplicating IPs. Hosts without `ansible_host`, with `localhost`, listed in `auto_a_records_exclude`, or already defined as an explicit `A` or `CNAME` record in `records` are skipped.

**PTR auto-creation**: every A record (static or from `auto_a_records_from_groups`) automatically creates its reverse PTR record and the corresponding reverse zone if it doesn't exist (`ptr: true`, `createPtrZone: true`). No need to define reverse zones manually.

**Secondary zone sync**: when clustering is disabled, the secondary node authenticates to the primary's API and `files/reconcile_zones.py` creates and resyncs any missing Secondary zones (including auto-created PTR zones). Zone, record, and catalog reconciliation is batched in a single Python execution on each node (`files/reconcile_zones.py`) for fast, idempotent runs.

### Security / hardening

| Variable | Default | Description |
|----------|---------|-------------|
| `dns_server_recursion` | `AllowOnlyForPrivateNetworks` | Recursion policy: `Deny` \| `Allow` \| `AllowOnlyForPrivateNetworks` \| `UseSpecifiedNetworkACL` |
| `dns_server_dnssec_validation` | `true` | Validate DNSSEC for all upstream/forwarder responses |
| `dns_server_qname_minimization` | `true` | Send minimal labels to upstream resolvers (privacy) |
| `dns_server_randomize_name` | `true` | 0x20 QNAME randomization against cache poisoning |
| `dns_server_enable_blocking` | `false` | Enable DNS blocking via block lists |
| `dns_server_blocking_type` | `NxDomain` | Blocking response type: `NxDomain` \| `AnyAddress` \| `CustomAddress` |
| `dns_server_block_list_urls` | `[]` | Block list URLs (standard hosts file or plain domain list format) |
| `dns_server_qpm_limits_ipv4` | `""` | Per-subnet QPM rate limits: pipe-separated `prefix\|udpLimit\|tcpLimit` rows |
| `dns_server_qpm_limits_ipv6` | `""` | Same for IPv6 |

## Example

```yaml
# site.yaml
- name: DNS servers
  hosts: dns_servers
  roles:
    - role: docker_host
      tags: [docker]
    - role: traefik
      tags: [traefik]
    - role: keepalived
      tags: [keepalived]
    - role: dns_server
      tags: [dns]
```

```yaml
# group_vars/dns_servers/vars.yaml
dns_server_vip_domain: "dns.ops.ana.lu"
dns_server_ui_domain: "{{ 'dns01' if inventory_hostname == groups['dns_servers'][0] else 'dns02' }}.ops.ana.lu"
dns_server_admin_password: "{{ vault_dns_server_admin_password }}"
dns_server_dot_enabled: true
dns_server_tls_cert_dir: "{{ traefik_tls_cert_dir }}"
dns_server_fallback_dns:
  - "9.9.9.9"
  - "149.112.112.112"
dns_server_fallback_dns_protocol: "Tls"

dns_server_enable_blocking: true
dns_server_block_list_urls:
  - "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts"
dns_server_qpm_limits_ipv4: "32|500|100"

dns_server_zones:
  - name: "ops.ana.lu"
    primary_type: Primary
    secondary_type: Secondary
    records:
      - { name: swarm, type: A, value: "10.219.206.36" }

keepalived_interface: ens192
keepalived_vrrp_instances:
  - name: VI_DNS_HA
    state: "{{ 'MASTER' if inventory_hostname == groups['dns_servers'][0] else 'BACKUP' }}"
    interface: "{{ keepalived_interface }}"
    virtual_router_id: 53
    priority: "{{ 110 if inventory_hostname == groups['dns_servers'][0] else 100 }}"
    virtual_ipaddress:
      - "10.219.206.253/24 dev {{ keepalived_interface }}"
```

## Dependencies

- `docker_host` role (compose mode)
