# nut_server

Network UPS Tools server: installs `nut`, `nut-server` and `nut-client`, then renders `nut.conf` (netserver), `ups.conf`, `upsd.conf`, `upsd.users`, `upsmon.conf` (local master), `upssched.conf` and the scheduled-tasks script.

## Credentials (important)

This repository is public, so the role **ships no credentials**. `nut_server_monitor_users` and `nut_server_admin_users` default to empty lists and the role fails an assertion until the inventory defines them. Reference the vault from `group_vars`:

```yaml
nut_server_monitor_users:
  - name: server_mon          # first entry must be role "master" (local upsmon)
    password: "{{ vault_nut_server_mon_password }}"
    role: master
  - name: vm_docker_mon       # one slave user per client, easier to rotate and revoke
    password: "{{ vault_nut_vm_docker_mon_password }}"
    role: slave
nut_server_admin_users: []    # only add users allowed to SET / fsd when really needed
```

Task output and diffs hide passwords (`nut_server_no_log: true`).

## Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `nut_server_ups_list` | one example UPS | UPS definitions rendered in `ups.conf` |
| `nut_server_monitor_users` | `[]` | `upsmon` accounts (`name`, `password`, `role: master/slave`) |
| `nut_server_admin_users` | `[]` | accounts with `actions` and `instcmds` |
| `nut_server_no_log` | `true` | hide credentials from output |
| `nut_server_shutdown_command` | `/bin/systemctl halt` | local shutdown command |
| `nut_server_satellite_device` | `[]` | devices warned over SSH (no `nut-monitor`) |

`upsd` listens on `0.0.0.0:3493`: restrict access at the network level (firewall, Tailscale ACLs), the protocol is not encrypted.

For hosts that only watch the UPS, use [`nut_client`](../nut_client/).
