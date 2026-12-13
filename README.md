# ansible-roles

A collection of reusable Ansible roles for Linux infrastructure automation.
Designed to be consumed by multiple projects via `requirements.yml`.

## Roles

Roles have no `xxx_enabled` gate flag, they run unconditionally when assigned.
Use `hosts:` in your playbook to control which hosts a role runs on.

### Infrastructure

| Role | Description |
|------|-------------|
| [`admin_user`](roles/admin_user/) | Create and configure a single bootstrap/recovery admin user |
| [`create_admin_users`](roles/create_admin_users/) | Create named admin users (SSH keys from a git provider, or a literal key for service accounts, with optional passwordless sudo) |
| [`docker_host`](roles/docker_host/) | Install and configure Docker with security best practices and Swarm support; optional restart of containers left with a stale `docker.sock` mount after a daemon restart |
| [`dotfiles`](roles/dotfiles/) | Install and configure dotfiles using GNU Stow |
| [`glusterfs`](roles/glusterfs/) | Install and configure GlusterFS distributed storage |
| [`keepalived`](roles/keepalived/) | Keepalived high availability and virtual IP management |
| [`nut_client`](roles/nut_client/) | NUT in netclient mode: `upsmon` watching a remote UPS, `nut-server` masked |
| [`nut_server`](roles/nut_server/) | NUT server (`upsd` + driver + `upsmon` master) for a USB UPS; credentials come from the inventory |
| [`prompt_starship`](roles/prompt_starship/) | Install and configure the Starship shell prompt |
| [`server`](roles/server/) | Hostname, automatic updates, journald limit, optional systemd-timesyncd NTP drop-in and RTC in UTC |
| [`smtp`](roles/smtp/) | Configure Postfix as null client, relay host, or sender-dependent multi-relay smart-host |
| [`ssh`](roles/ssh/) | Harden SSH server configuration |
| [`ssh_config_gen`](roles/ssh_config_gen/) | Generate `~/.ssh/config` entries from Ansible inventory |
| [`tailscale`](roles/tailscale/) | Install and configure Tailscale VPN (`tailscale_enabled` flag kept, no hosts yet) |
| [`traefik`](roles/traefik/) | Traefik reverse proxy for Docker containers and Swarm |

### Observability

| Role | Description |
|------|-------------|
| [`alloy`](roles/alloy/) | Grafana Alloy observability agent for Docker Swarm |
| [`alloy_native`](roles/alloy_native/) | Grafana Alloy, native distro package (no Docker), metrics + log shipping for non-Docker hosts |
| [`node_exporter`](roles/node_exporter/) | Prometheus node_exporter, native distro package (no Docker) |

### Applications (per-app roles, replacing docker_stacks)

| Role | Description |
|------|-------------|
| [`komodo`](roles/komodo/) | Komodo Core/Periphery deployment |
| [`portainer`](roles/portainer/) | Portainer CE management UI, compose or swarm stack, auto-detected |
| [`beszel`](roles/beszel/) | Beszel monitoring hub, compose or swarm stack, auto-detected |
| [`uptimekuma`](roles/uptimekuma/) | Uptime Kuma status page, compose or swarm stack, auto-detected |
| [`mailpit`](roles/mailpit/) | ~~DEPRECATED~~, migrated to a Komodo Stack |
| [`outline`](roles/outline/) | ~~DEPRECATED~~, migrated to a Komodo Stack |
| [`dns_server`](roles/dns_server/) | Technitium DNS server, compose mode (clustering, OIDC SSO, DoT, batched zone reconciliation) |
| [`docker_stacks`](roles/docker_stacks/) | ~~DEPRECATED~~, replaced by per-app roles above |

## Usage

### Option A, `ansible.cfg` (local clone)

Clone this repo alongside your project and point `roles_path` at it:

```ini
# ansible.cfg
[defaults]
roles_path = ../ansible-roles/roles
```

Roles are available immediately with no install step. Useful for active development or monorepo-style layouts.

### Option B, `requirements.yml` (pinned version)

```yaml
roles:
  - name: admin_user
    src: https://github.com/wookiesh/ansible-roles
    version: v1.0.0
    scm: git
```

```bash
ansible-galaxy install -r requirements.yml
```

### Option C, git submodule

```bash
git submodule add https://github.com/wookiesh/ansible-roles.git ansible-roles
```

Gives a pinned, committed reference (like Option B) while keeping the roles
readable/editable in place (like Option A). This is how `homelab` consumes
this repo. `roles_path` relative paths resolve relative to `ansible.cfg`'s
own directory, not to the submodule's location, set `ANSIBLE_ROLES_PATH`
explicitly instead if the consuming project's `ansible.cfg` isn't sitting
right next to the submodule (e.g. on a CI/runner with no matching sibling
clone).

## Versioning

Releases follow [semantic versioning](https://semver.org/) via git tags (`v1.0.0`, `v1.1.0`, …).
Pin to a specific tag in `requirements.yml` to ensure reproducible deployments.

## License

MIT
