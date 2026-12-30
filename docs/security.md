# Security

## Reporting a vulnerability

Report vulnerabilities **privately**, through GitHub's private vulnerability reporting: open the **Security** tab of the affected repository and choose **Report a vulnerability**.

| Component | Report in |
|---|---|
| The application, API, collection and CLI | [belfry](https://github.com/belfry-project/belfry/security/advisories/new) |
| The Kubernetes operator | [belfry-operator](https://github.com/belfry-project/belfry-operator/security/advisories/new) |
| The execution environment image | [belfry-ee](https://github.com/belfry-project/belfry-ee/security/advisories/new) |
| The Helm chart | [helm-charts](https://github.com/belfry-project/helm-charts/security/advisories/new) |
| The web UI | [belfry-ui](https://github.com/belfry-project/belfry-ui/security/advisories/new) |

Do not report vulnerabilities in public issues, pull requests or discussions. Include the affected component and versions or image digests, steps to reproduce, the impact, and a fix if you have one.

We aim to acknowledge a report within five working days, keep you informed, and agree on a disclosure date with you. Fixes are announced in a GitHub security advisory, with a CVE where appropriate, and reporters who want to be are credited. Belfry is maintained by volunteers, so these are goals rather than guarantees.

If a vulnerability also affects AWX or Ansible, we tell you, and with your agreement coordinate disclosure with the Ansible security team.

The full policy is [SECURITY.md](https://github.com/belfry-project/.github/blob/main/SECURITY.md).

## Security settings { #settings }

`CREDENTIAL_LOOKUP_AMBIENT_AUTH_ALLOW_LIST` and `NOTIFICATION_IP_ALLOW_LIST` are in **Settings, System** (or through `/api/v2/settings/system/`). The other settings are not in the settings screen. Set them with `extra_settings` of the `AWX` resource, for example `- setting: SESSION_ABSOLUTE_AGE` and `value: 28800`. The settings that are new in 1.4.1 are marked.

| Setting | Default | What it does |
|---|---|---|
| `CREDENTIAL_LOOKUP_AMBIENT_AUTH_ALLOW_LIST` (1.4.1) | empty list | Addresses that lookups may use together with the identity of Belfry itself. See [below](#ambient-identity). |
| `TRUSTED_PROXY_HOPS` (1.4.1) | `1` | How many reverse proxies in front of Belfry append the address of their peer to `X-Forwarded-For`. The client address is the entry that many places from the right. See [below](#client-address). |
| `SESSION_ABSOLUTE_AGE` (1.4.1) | `0` (off) | Seconds after which a session ends, however often it is used. With `0`, a session that is used at least every `SESSION_COOKIE_AGE` seconds (30 minutes) never ends. A session that exists when you turn this on starts counting at its next request. |
| `NOTIFICATION_IP_ALLOW_LIST` | empty list | Hosts that webhook, Mattermost, Rocket.Chat and Grafana notifications may reach although they are not public addresses. Since 1.4.1, every address that is not a public (global) address is refused unless it is listed, including the shared address space `100.64.0.0/10`. See [Migrating](migrate.md#before-switch). |
| `CREDENTIAL_LOOKUP_TIME_LIMIT` (1.4.3) | `60` | Seconds (5 to 600) that a lookup in an external vault may take. See [Troubleshooting](troubleshooting.md#lookup-time). |
| `JOB_EVENT_DB_OUTAGE_TOLERANCE` (1.4.1) | `1800` | Seconds that the callback receiver keeps job events in memory and retries when the database is not available. After that it drops them and logs how many. |

### Lookups with the identity of Belfry { #ambient-identity }

Some external credentials do not use a secret that you stored. They use the identity of the Belfry pod itself:

- **HashiCorp Vault** (secret lookup and signed SSH lookup, also the OIDC variants) with a **Kubernetes role** and no token, user name and password or AppRole: Belfry sends the service account token of its pod to Vault.
- **Azure Key Vault** without tenant, client and secret: the managed identity of the host is used.

Since 1.4.1, such a lookup is made only for an address that is in `CREDENTIAL_LOOKUP_AMBIENT_AUTH_ALLOW_LIST`. This holds for the credential test and for lookups while a job runs. The list is empty by default, so these lookups are refused after the upgrade until you fill it. Enter the full origin of each server, for example `https://vault.example.com:8200`, one per entry. A credential that uses a token, user name and password or AppRole needs no entry.

To find the credentials that are affected, run this in the web or task pod:

```bash
kubectl -n awx exec deployment/awx-task -c awx-task -- awx-manage list_ambient_credentials
```

It prints the id, name, type, organization, address and status of each such credential, and the addresses that you still have to allow. It reads no secret values. A job or test that is refused fails with a message that names the setting and the address.

While such a lookup runs, Belfry does not follow a redirect to another address, because the login request carries the token.

### Client address { #client-address }

Belfry uses the client address for the login log and to match the host of a provisioning callback. A client can put any text in front of the address that your ingress adds to `X-Forwarded-For`, so since 1.4.1 only the entry `TRUSTED_PROXY_HOPS` places from the right is used (with one ingress, the address that the ingress saw). If two proxies in front of Belfry each append an address, set the value to `2`. A value that is too low shows the address of a proxy instead of the client. When the header is empty, Belfry uses the address of the connection.

## Supported versions

The latest Belfry release receives security fixes. See [Releases and support](releases.md).

## Staying informed

- **Watch** the repositories you use on GitHub, with *Custom > Security alerts* and *Releases*, to be notified of advisories and fixes.
- The [comparison page](https://belfry-project.github.io/#vulnerabilities) shows the known vulnerabilities in the current images, rescanned daily.
- [Verify the images](verify-images.md) you deploy, and scan their SBOMs with your own tools.

## Hardening notes

Do these for every installation:

- Change the generated admin password, or set your own with `admin_password_secret`. Users who log in through [single sign-on](sso.md) (Belfry 1.4.0 and newer) have no password in Belfry. Every other user needs a local account with a strong password. Keep one local superuser as backup access.
- Expose Belfry only over TLS (see [Installing](install.md#4-expose-the-service)), and set `csrf_cookie_secure` and `session_cookie_secure` in the `AWX` resource. Both default to `false` in the operator, also in 1.4.1.
- Give the rights to edit `AWX`, `AWXBackup`, `AWXRestore` and `AWXMeshIngress` resources only to people who may administer the namespace. See the page "Security notes" in the [operator reference](https://belfry-project.github.io/docs/operator/).
- Do not give people the `use` role on external credentials (Vault, Key Vault and others) or the right to start jobs with their own credentials unless you trust them. A credential with a Kubernetes role uses the identity of the pod: list the addresses you trust in `CREDENTIAL_LOOKUP_AMBIENT_AUTH_ALLOW_LIST`.
- A custom role definition that holds a `change_*` permission lets its holder assign every role of that object. Treat it as an administrator role.
- Run Belfry on a cluster whose API server is not open to the internet, or limit it to known address ranges. The pods of Belfry hold a service account token.
- Keep the `<name>-secret-key` secret and your backups safe: with them, anyone can decrypt every credential.
- Run jobs in container groups or on execution nodes with only the network access they need.
