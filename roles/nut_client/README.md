# nut_client

NUT in **netclient** mode: installs `nut-client` only, writes `nut.conf` (`MODE=netclient`) and `upsmon.conf` (one `slave` MONITOR line), and keeps `nut-monitor` running so the host shuts down when the UPS reports low battery.

`nut-server.service` is masked by default (`nut_client_mask_server`): recent Debian/Ubuntu packages enable it through `nut.target` even in netclient mode and it then fails with `at least one UPS must be defined in ups.conf`.

## Credentials (important)

This repository is public, no password lives here. Declare a `slave` user on the server (see [`nut_server`](../nut_server/)) and give the same credentials from the vault:

```yaml
nut_client_ups_name: greencell
nut_client_server_host: rpi
nut_client_user: vm_docker_mon
nut_client_password: "{{ vault_nut_vm_docker_mon_password }}"
```

The role fails an assertion until these four variables are set. Output and diffs hide the password (`nut_client_no_log: true`).

## Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `nut_client_ups_name` | _required_ | UPS name on the server |
| `nut_client_server_host` | _required_ | NUT server host |
| `nut_client_server_port` | `3493` | upsd port |
| `nut_client_user` / `nut_client_password` | _required_ | slave account |
| `nut_client_minsupplies` | `1` | supplies needed to keep running |
| `nut_client_shutdown_command` | `/bin/systemctl halt` | command run on shutdown |
| `nut_client_mask_server` | `true` | mask `nut-server.service` |
| `nut_client_no_log` | `true` | hide credentials from output |
