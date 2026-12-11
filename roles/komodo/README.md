# Komodo Role

Deploys [Komodo](https://komo.do), GitOps orchestrator for Docker Compose/Swarm stacks (deployment, image updates, drift detection).

Mode is controlled per-host by `komodo_mode`:

- **`core`** (exactly one host, the central server): deploys MongoDB + Komodo Core + a local Periphery agent, all sharing a `keys` volume for the built-in co-located key exchange (no onboarding key needed for this host's own Periphery).
- **`core` with `komodo_core_deploy_mode: swarm`**: Core + MongoDB run as a Docker Swarm stack (see "Swarm mode"), the stack has no Periphery, so the core host also runs a standalone Periphery like every other host.
- **`periphery`** (every other host): deploys a standalone Periphery agent that connects outbound to Core over HTTPS, enrolled with a host-generated key pair (see "Periphery enrolment"): the role registers the host as a Server on Core through the API with a service-user API key, delegated to the `core` host. The legacy onboarding-key flow stays available with `komodo_periphery_enrolment: onboarding_key`.

## Requirements

- `docker_host` role
- Traefik reverse proxy on the same Docker network (core host only)
- `vault_komodo_db_password`, `vault_komodo_admin_password`, `vault_komodo_webhook_secret`, `vault_komodo_jwt_secret`, `vault_komodo_oidc_client_secret` defined in the vault, plus `vault_komodo_core_private_key` in swarm mode (PEM, `openssl genpkey -algorithm X25519`; to keep an existing Core identity, reuse the content of the former `keys/core.key`)

## Role Variables

| Variable | Default | Description |
|----------|---------|--------------|
| `komodo_mode` | `periphery` | `core` on exactly one host, `periphery` everywhere else |
| `komodo_core_host` | `vm-docker` | Inventory hostname of the `core` host, periphery hosts delegate the Core API calls here |
| `komodo_core_deploy_mode` | `compose` | `compose` (Core, Mongo and local Periphery in one compose project) or `swarm` (Core + Mongo as a swarm stack) |
| `komodo_image_tag` | `"2.3.4"` | Komodo Core/Periphery image tag, pinned (bump deliberately) |
| `komodo_mongo_image` | `mongo:7.0.50` | MongoDB image, pinned (core host only) |
| `komodo_install_dir` | `{{ docker_host_services_root }}/komodo` | Compose project directory |
| `komodo_periphery_install_dir` | `{{ komodo_install_dir }}` | Periphery compose project, secrets file and keys. Set a node-local path on swarm nodes whose services root is shared (GlusterFS), otherwise every node gets the same key and `PERIPHERY_CONNECT_AS` |
| `komodo_domain` | `komodo.{{ server_domain }}` | Traefik hostname for Core's web UI/API |
| `komodo_network` | `{{ traefik_network_name }}` | External Traefik network (core host only) |
| `komodo_periphery_root_directory` | `/etc/komodo` | Root dir Periphery uses for the stacks/repos it manages on that host, must be identical inside/outside the container ([moghtech/komodo#180](https://github.com/moghtech/komodo/discussions/180)) |
| `komodo_local_auth` | `true` | Local login, kept for one break-glass admin (`komodo_admin_username` / `komodo_admin_password`, human use only, credentials in the team password manager, never used by automation). With `false` no local admin is created |
| `komodo_disable_local_registration` | `true` | Sets `KOMODO_DISABLE_LOCAL_USER_REGISTRATION=true`: local Sign Up is blocked (the init admin is still created, the check is skipped while no user exists). Core also always gets `KOMODO_ENABLE_NEW_USERS=false` |
| `komodo_periphery_enrolment` | `pubkey` | `pubkey` (host-generated key pair, public key registered through the API with a service-user API key) or `onboarding_key` (legacy, logs in as the local admin to mint an onboarding key) |
| `komodo_api_key` / `komodo_api_secret` | `{{ vault_komodo_api_key \| default('') }}` / `{{ vault_komodo_api_secret \| default('') }}` | Service-user API key, required with `pubkey` (the role fails with an explicit message when empty) |
| `komodo_core_public_key` | `""` | Core public key pinned on Periphery (`PERIPHERY_CORE_PUBLIC_KEYS`). Empty = read from Core (`GetCoreInfo`) at enrolment |
| `komodo_periphery_keys_dir` | `{{ komodo_periphery_install_dir }}/keys` | `pubkey`: host directory (root, 0700) holding `periphery.key`, mounted at `/config/keys` |
| `komodo_oidc_enabled` | `true` | Enable generic OIDC login on Core |
| `komodo_oidc_provider` | Authentik URL (homelab) | OIDC issuer URL, no `.well-known` suffix, e.g. `https://auth.example.com/application/o/komodo` (Authentik) or `https://login.microsoftonline.com/<tenant-id>/v2.0` (Microsoft Entra ID) |
| `komodo_oidc_client_id` / `komodo_oidc_client_secret` | homelab id / vault | From the identity provider. Redirect URI to register: `https://{{ komodo_domain }}/auth/oidc/callback` |
| `komodo_oidc_use_full_email` | `true` | Use the full email as username for OIDC users instead of the bare subject id (requires the IdP to actually send an `email` claim) |
| `komodo_periphery_secrets` | `{}` | Dict rendered as the Periphery `[secrets]` section, see "Periphery secrets" |
| `komodo_periphery_include_disk_mounts` | `["/etc/hostname"]` | `PERIPHERY_INCLUDE_DISK_MOUNTS`: container paths whose disk Periphery reports. Periphery sees every bind-mounted file as a disk, so without a filter one host disk is listed (and raises a `ServerDisk` alert) once per mount. `/etc/hostname` sits on the Docker data root. `[]` reports every mount (upstream behaviour) |
| `komodo_periphery_exclude_disk_mounts` | `[]` | `PERIPHERY_EXCLUDE_DISK_MOUNTS`: container paths to drop from the disk report |
| `komodo_periphery_onboarding_key` | `""` | `onboarding_key` enrolment only: key to use when the role cannot mint one (local auth disabled) |
| `komodo_core_api_url` | `http://127.0.0.1:9120` (compose), `https://<komodo_domain>` (swarm) | Core API URL as seen from the core host (enrolment calls are delegated there) |
| `komodo_core_api_validate_certs` | `true` | Validate TLS certificates on `komodo_core_api_url` |
| `komodo_swarm_stack_name` | `komodo` | Swarm stack name |
| `komodo_swarm_mongo_placement_constraints` | `[]` | **Required in swarm mode**: placement constraints pinning MongoDB to one node (the role asserts it is not empty) |
| `komodo_swarm_core_placement_constraints` | `[]` | Optional placement constraints for Core |
| `komodo_swarm_traefik_entrypoints` | `websecure` | Traefik entrypoints for the Core router |
| `komodo_swarm_traefik_middlewares` | `[internal-only@file]` | Traefik middlewares on the Core router (`[]` for none) |
| `komodo_swarm_traefik_certresolver` | `""` | Traefik cert resolver, empty when certificates come from the file provider |
| `komodo_core_private_key` | `{{ vault_komodo_core_private_key }}` | Swarm mode: Core private key (PEM), stored as a swarm secret |
| `komodo_swarm_secret_versions_to_keep` | `2` | Swarm mode: number of old versions kept per rotated swarm secret |

## Swarm mode

Set on the core host (a swarm manager, `komodo_mode: core`):

```yaml
komodo_core_deploy_mode: swarm
komodo_core_host: <manager hostname>
komodo_swarm_mongo_placement_constraints:
  - node.hostname == <node hostname>
```

Task flow on the core host: assert the Mongo constraint, create the install directory, create the swarm secrets, render `stack.yaml` (0640, contains no secret), run `docker stack deploy -c stack.yaml komodo` (changed on Creating/Updating, same mechanism as the other swarm roles), wait for `/version` on `komodo_core_api_url`. Then the shared Periphery tasks run on every host that has the role, the core host included.

- The stack has a `core` service (internal overlay network + the external Traefik network, labels under `deploy`) and a `mongo` service (internal network only, no published port).
- MongoDB data uses a node-local named volume, never shared storage, hence the mandatory placement constraint. 
- **No secret on disk in swarm mode** (`/opt/docker/komodo` may be on GlusterFS). The DB password, JWT secret, webhook secret, OIDC client secret, initial admin password (only with `komodo_local_auth`) and Core private key are Docker Swarm secrets (`community.docker.docker_secret`, `no_log`), mounted under `/run/secrets` and consumed through Komodo's `*_FILE` variables (`KOMODO_DATABASE_PASSWORD_FILE`, `KOMODO_JWT_SECRET_FILE`, `KOMODO_WEBHOOK_SECRET_FILE`, `KOMODO_OIDC_CLIENT_SECRET_FILE`, `KOMODO_INIT_ADMIN_PASSWORD_FILE`, `KOMODO_PRIVATE_KEY_FILE`) and `MONGO_INITDB_ROOT_PASSWORD_FILE`. Mongo and Core share one `db_password` secret (the Komodo DB user is the Mongo root user). `stack.yaml` only holds the usernames and the secret names.
- **Rotation**: swarm secrets are immutable, so the role uses `rolling_versions`: when a vault value changes a new `komodo_<name>` secret `_v<N>` is created, the stack references it and the service is updated. The `komodo_swarm_secret_versions_to_keep` most recent versions are kept. MongoDB only reads its root password at first initialisation, so rotating `komodo_db_password` also requires changing the user's password in MongoDB first. The Core private key is passed inline (not as `file:`), so Core does not try to write rotation files next to it.
- Migrating from a previous swarm deployment: put the content of the old `komodo_swarm_keys_dir/core.key` in `vault_komodo_core_private_key` so Periphery agents keep trusting Core, then delete the old `keys` directory (and the old `stack.yaml` content is replaced on the next run).
- Periphery hosts reach Core through Traefik (`https://<komodo_domain>`), and the enrolment API calls are delegated to `komodo_core_host`, which therefore must reach `komodo_core_api_url`.
- **Periphery placement in a swarm**: Komodo's Swarm resource lists *manager* Servers (`server_ids`, tried in order for failover, docs `swarm.md`), and stacks, services, nodes, configs and secrets are all handled through a manager, so run a Periphery on at least one manager, ideally every manager. A worker only needs one to be seen as a Server (per-node containers, stats, logs, prune). The role simply runs on every host of the group as a normal Periphery, each host being its own Server named after `inventory_hostname`.

- Compose mode is unchanged: secrets are rendered in clear into `compose.yaml` (root:docker 0640, no diff output, no `.env` file), the file lives on the local host only.

## Periphery enrolment

Default `komodo_periphery_enrolment: pubkey`, no admin login involved:

1. The Periphery private key (X25519, PKCS#8 PEM, `openssl genpkey -algorithm X25519`) is generated on the host in `komodo_periphery_keys_dir` (root, 0700, key 0600) and never leaves it.
2. The role reads the public key back (`openssl pkey -pubout`, PEM body = SPKI base64 DER, the format Core stores).
3. With the service-user API key (`X-Api-Key` / `X-Api-Secret`, `POST /read|write/<Request>`, delegated to `komodo_core_host`): `ListServers`, then `CreateServer` (`name` = inventory hostname, `config.enabled: true`, `public_key` preset) when the Server is missing, or `GetServer` + `UpdateServerPublicKey` when the stored key differs. Re-runs make no write call when nothing changed.
4. Periphery gets `PERIPHERY_CORE_ADDRESSES`, `PERIPHERY_CONNECT_AS`, `PERIPHERY_PRIVATE_KEY=file:/config/keys/periphery.key` and the pinned `PERIPHERY_CORE_PUBLIC_KEYS` (`komodo_core_public_key`, or fetched with `GetCoreInfo`). Core accepts it directly since the key matches the stored one, no manual "accept attempted key" step.

The service user needs permission to create Servers and Write access on them (or admin). If Core rotates the Periphery keys (`RotateServerKeys`), the new key is written to the host file and the next run sees the stored key matches, nothing to do.

### Bootstrapping order

The API key cannot exist before Core is up:

1. Deploy Core only: `--tags komodo_core` on the core host (in swarm mode the core host also runs a Periphery, which is skipped by this tag).
2. Log in to Core with the break-glass admin (`komodo_admin_username`, password from the password manager), create a Service User and an API key for it (Settings), grant it the Server create permission.
3. Store them in the vault as `vault_komodo_api_key` / `vault_komodo_api_secret`.
4. Run the role without the tag (or `--tags komodo_periphery`) so every host enrols. Without the key the periphery tasks fail with an explicit message.

Then sign in through OIDC for daily use, an admin enables the new user (`KOMODO_ENABLE_NEW_USERS=false`). The local admin stays for emergencies only.

### Migration from `onboarding_key` (existing deployments)

Set `komodo_periphery_enrolment: onboarding_key` in the inventory to keep the previous behaviour unchanged (named `keys` volume, onboarding key minted through the local admin login, needs `komodo_local_auth: true`). Switching to `pubkey` later generates a new key on the host and updates the stored public key of the existing Server, Periphery is recreated with a bind-mounted keys directory.

## Periphery secrets

`komodo_periphery_secrets` is a dict, for example (values from the vault):

```yaml
komodo_periphery_secrets:
  DB_PASSWORD: "{{ vault_app_db_password }}"
```

When non-empty, the role renders `{{ komodo_periphery_install_dir }}/periphery.config.toml` (root:root, 0600) with a `[secrets]` section, mounts it read-only at `/config/periphery.config.toml` and sets `PERIPHERY_CONFIG_PATHS=/config/periphery.config.toml` (upstream reference: [config/periphery.config.toml](https://github.com/moghtech/komodo/blob/main/config/periphery.config.toml), "SECRETS" section). The container is recreated when the file changes. Komodo resources reference a secret by name with `[[DB_PASSWORD]]`, the value stays on the host and is never stored in Komodo's database. When the dict is empty, no file is written (an existing one is removed) and nothing is mounted. Applies to every Periphery, including the local one in compose core mode.

## Example

```yaml
# playbooks/site.yaml
- name: Docker hosts
  hosts: docker_hosts
  roles:
    - role: komodo
      become: true
      tags: [komodo]
```

```yaml
# host_vars/vm-docker/vars.yaml
komodo_mode: core
```

`group_vars/docker_hosts/vars.yaml` leaves `komodo_mode` at its `periphery` default, so every other host in the group only runs a Periphery agent.

## Notes

- The Komodo stack itself is **not** onboarded as a Komodo-managed "Stack" resource, Komodo cannot cleanly redeploy/restart its own stack (see [moghtech/komodo#223](https://github.com/moghtech/komodo/discussions/223)). It stays a plain Ansible-deployed compose stack, like every other app on `docker_hosts`.
- `onboarding_key` enrolment only mints a key for hosts unknown to Core. With `komodo_local_auth: false` it cannot log in, so a new host needs `komodo_periphery_onboarding_key` (created in the Komodo UI).
- Core registration: local Sign Up is disabled (`komodo_disable_local_registration`), the global `KOMODO_DISABLE_USER_REGISTRATION` is not used because it would also block first OIDC logins.

## Dependencies

- `docker_host` role
