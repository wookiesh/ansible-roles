---
# Server Role
# 
# This role configures basic server settings including hostname management,
# automatic updates, and optional security hardening.

## Requirements
- Ansible >= 2.9
- Root or sudo privileges
- Debian/Ubuntu based systems (tested on Ubuntu 20.04+, Debian 10+)

## Role Variables

### Hostname Management
- `server_hostname_manage`: Enable hostname management (default: true)
- `server_hostname_update_hosts`: Update /etc/hosts (default: true)
- `server_hostname_fqdn`: Fully qualified domain name (auto-generated from `inventory_hostname`)

### Automatic Updates
- `server_automatic_updates_enabled`: Enable unattended upgrades (default: true)
- `server_auto_update_config_file`: Path to periodic-schedule config file (default: `/etc/apt/apt.conf.d/20auto-upgrades`)
- `server_unattended_upgrades_config_file`: Path to origins/blacklist/reboot config file (default: `/etc/apt/apt.conf.d/50unattended-upgrades`)
- `server_unattended_upgrades_include_updates`: Also auto-install from the `-updates` pocket/suite, not just security (default: true). Distro-aware template (Ubuntu `Allowed-Origins` vs Debian `Origins-Pattern`); on Debian-based hosts running Proxmox (pve/pbs), Proxmox's own packages are never matched regardless of this setting since they come from a different origin/label.
- `server_unattended_upgrades_blacklist`: List of package-name regexes to always exclude from auto-upgrade (default: `[]`)
- `server_unattended_upgrades_automatic_reboot`: Reboot automatically when an upgrade requires it (default: false)
- `server_unattended_upgrades_automatic_reboot_with_users`: Allow that automatic reboot even if users are logged in (default: false)
- `server_unattended_upgrades_automatic_reboot_time`: Time of day for the automatic reboot, local time (default: `03:00`)

### Ubuntu Pro (ESM)
- `server_ubuntu_pro_token`: Ubuntu Pro token (default: `""`, the role then does not touch Ubuntu Pro). Ubuntu only. Set it in the inventory from a vault variable, never in the role. Hosts that are not attached, or whose subscription is expired, are detached then attached again with `pro attach --attach-config` (the token never appears in the process list). Required before unattended-upgrades: an expired subscription makes `esm.ubuntu.com` answer 401 and every apt upgrade aborts.
- `server_ubuntu_pro_no_log`: Hide the token-handling tasks from the output (default: true)

### Apticron Notifications
- `server_apticron_enabled`: Enable apticron notifications (default: false). When false, the role purges apticron from the host.
- `server_apticron_email`: Email for notifications (default: root)



### Journald
- `server_journald_max_use`: Max disk space for journal logs (default: `200M`)

### Time Synchronization
- `server_timesyncd_ntp_servers`: NTP servers written to `/etc/systemd/timesyncd.conf.d/ntp.conf` (default: `[]`, meaning the role leaves timesyncd alone and the servers come from DHCP or the distro default). Use the internal time source, never a public pool. A host without `systemd-timesyncd` (chrony, for example) is skipped.
- `server_rtc_utc`: Run `timedatectl set-local-rtc 0` when the hardware clock is kept in local time (default: false). VMs cloned from an old template can carry `LOCAL` in `/etc/adjtime`, so a reboot reads the RTC an hour off. Idempotent: it only acts when `LocalRTC` is `yes`.

### Performance Tuning
- `server_performance_tuning_enabled`: Enable performance tuning (default: false)
- `server_performance_swappiness`: Swappiness value (default: 10)

## Dependencies
None

## Example Playbook

```yaml
- hosts: servers
  roles:
    - role: server
      vars:
        server_automatic_updates_enabled: true
        server_performance_tuning_enabled: true
```

## Example Inventory

```yaml
servers:
  hosts:
    web01.example.com:
      ansible_host: 192.168.1.10
      server_performance_tuning_enabled: true
```

## Tags
- `server_hostname`: Hostname management tasks
- `server_updates`: Automatic updates configuration
- `server_timesync`: timesyncd NTP drop-in and RTC in UTC
- `server_performance`: Performance tuning tasks

## Features Status
- [x] Hostname management
- [x] Unattended upgrades
- [x] Apticron notifications
- [x] Performance tuning (swappiness)
- [x] APT periodic cleanup
- [x] Journald size limit
- [ ] MOTD information
- [ ] Log rotation configuration
- [x] Time synchronization (systemd-timesyncd drop-in, RTC in UTC)
- [ ] Time synchronization with chrony

## License
BSD

## Author Information
This role was created for the homelab infrastructure project.