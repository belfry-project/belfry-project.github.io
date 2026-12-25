# Security check 1.4.1

Before Belfry 1.4.1, we checked our own project for security problems. This page says what we checked, how we made sure the findings are real, what we found, and what we did not check. It does not explain how to attack anything.

## What was checked

All of this was done by reading the code and by tests on a development machine. No live system of anyone was touched. No test tried to stop a service.

| Area | What we looked at |
|---|---|
| API and permissions | access checks, the websocket, bulk, copy and launch endpoints, fact cache and fact filters, notification URL checks, direct playbook launch, the debug pages |
| External credentials | the test functions of credentials, lookups during jobs, what the lookup plugins read from the pod |
| Login | login methods, maps, sessions, cookies, tokens, client address, secret key rotation |
| Web UI and web server | the login page, job output views, the web server configuration, headers |
| Operator and Helm chart | the scripts of backup, restore, migration and mesh ingress, Kubernetes rights, defaults, network policies |
| Build and release | workflows, pinned actions, tags, attestations, the documented way to verify images, secrets in the git history of six repositories, GitHub settings |

## How findings were checked

1. A first reviewer wrote down each finding with the code path, who can use it and what they need.
2. Each reviewer tried to **disprove** the finding: a check somewhere else (middleware, serializer, access class, operator, web UI)?
3. A second, independent reviewer repeated the important findings. Where the two disagreed, the second result counts. Many severities were lowered (the operator findings from high to medium or low, for example), two were raised, and two findings were rejected.
4. "Proven" means that we ran the real code locally with dummy values: the Django test suite and test client, a local PostgreSQL 18, a real web browser (Chromium) for the login page, and a real nginx for the static files location. "Code path" means that we followed the code from the entry to the effect, without running it. The table says which.
5. The fixes have tests. For most of them we also checked that the test fails without the fix. A pre-release build of 1.4.1 was also tested on a small cluster. The results are in the next section.

## Results

Severity is our own judgement, after the second check: critical, high, medium, low, info. "Check" is P for proven locally, C for code path only, and 2 when a second reviewer repeated it. "Affected" names Belfry versions.

| ID | Problem | Severity | Affected | Fixed in | What users must do | Check |
|---|---|---|---|---|---|---|
| API2-02 | The identity of the pod could be sent to another address (external credentials) | High | 1.0.0 to 1.4.0 | 1.4.1 | Fill `CREDENTIAL_LOOKUP_AMBIENT_AUTH_ALLOW_LIST`. Roll the pods when untrusted users had accounts | P, 2 |
| API2-01 | The stored secret of an external credential could reach a user who may only use it | Medium (High for broad, long-lived secrets) | 1.0.0 to 1.4.0 | 1.4.1 | Rotate stored secrets when untrusted users had the use role | P, 2 |
| AUTH-01 | `allow` map does not refuse when `revoke` is off (API default) | Medium | 1.4.0 | 1.4.1 | Review maps. Use one `allow` map with `has_or` | P, 2 |
| AUTH-03 | Superuser flag of an `is_superuser` map never taken back without `revoke` | Medium | 1.4.0 | 1.4.1 | Check superusers | P, 2 |
| WEB-1 | `?next=` on the login page runs a `javascript:` address or opens a foreign site after a local login | Medium | 1.0.0 to 1.4.0 | 1.4.1 (web UI) | None | P (browser), 2 |
| API-02 | Live output of updates was visible to users of other organizations | Medium | 1.0.0 to 1.4.0 | 1.4.1 | None | P, 2 |
| API2-03 | Files and links that a job sends back were not checked strictly enough | Medium | 1.0.0 to 1.4.0 | 1.4.1 | None | P for the function. That a playbook can inject such a stream: not proven |
| API2-04 | Fact cache: host names and times from a file the job rewrites; content of a JSON file read into host facts | Medium | 1.0.0 to 1.4.0 | 1.4.1 | Delete hosts with `/` or `..` in the name | P (first review only) |
| API2-05 | Copies of job templates and inventories kept instance groups without the use role | Medium | 1.0.0 to 1.4.0 | 1.4.1 | Review copied templates | C (first review only) |
| API-04 | Host overview of a constructed inventory shows facts of the input host | Medium (borderline) | 1.2.0 to 1.4.0 | 1.4.1 | None | P, 2 |
| API-06 | A fact with a huge number breaks numeric fact filters and stops smart inventory updates of other organizations | Medium on several organizations, Low on one | 1.2.0 to 1.4.0 | 1.4.1 | None | P, 2 |
| OP-01 | Values of backup and restore resources gave more access than the rights suggest | Medium (High when these rights are given to people who may not read Secrets) | 1.0.0 to 1.4.0 | 1.4.1 (operator) | None | P (script part), 2 |
| OP-03 | The host name of a mesh ingress gave more access than the rights suggest | Medium | 1.0.0 to 1.4.0 | 1.4.1 (operator) | None. Rotate the mesh CA if abuse is suspected | C, 2 |
| OP-08 | Ingress annotations pass through (snippets on a shared ingress controller) | Medium, only where snippets are allowed | 1.0.0 to 1.4.0 | Not fixed | Switch snippet annotations off in the controller | C, 2 |
| SC-04 | Third-party actions by mutable tag in the release job; Trivy without checksum | Medium | 1.0.0 to 1.4.0 | 1.4.1 (workflows) | None | C |
| API-01 | `/api/debug/` pages without login run a scheduler pass | Low | 1.0.0 to 1.4.0 | 1.4.1 | None | P, 2 |
| API-07 | Notification address check: shared range `100.64.0.0/10` allowed | Low | 1.0.0 to 1.4.0 | 1.4.1 | Add what you need to `NOTIFICATION_IP_ALLOW_LIST` | C, 2 |
| API2-07 | The test of a credential returned too much of an error answer | Low | 1.0.0 to 1.4.0 | 1.4.1 | None | C |
| API2-08 | Bulk launch needs only read on instance groups | Low | 1.0.0 to 1.4.0 | 1.4.1 | None | C |
| API2-09 | Bulk host delete showed inventory names of other organizations | Low | 1.0.0 to 1.4.0 | 1.4.1 | None | C |
| API2-12 | Policy with `allowed: false` and no violations lets the job run | Low | 1.0.0 to 1.4.0 | 1.4.1 | None | C |
| API-05 | Creator of a direct run keeps access without a role | Low | 1.2.0 to 1.4.0 | 1.4.1 | None | P, 2 |
| API-08 | Direct playbook launch tells whether an object id exists | Low | 1.2.0 to 1.4.0 | 1.4.1 | None | P, 2 |
| AUTH-04 | Client address from the first, forgeable entry of `X-Forwarded-For` | Low | 1.0.0 to 1.4.0 | 1.4.1 (`TRUSTED_PROXY_HOPS`) | Set `TRUSTED_PROXY_HOPS` with more than one proxy | P for the log, 2. Ingress behaviour not run |
| WEB-2 | Terminal hyperlink sequence in job output becomes a link with any address in the HTML views | Low | 1.0.0 to 1.4.0 | 1.4.1 | None | P for the library, 2. View not run |
| WEB-3 | The location of the static files in the web server was too wide (only static files there) | Info | 1.0.0 to 1.4.0 | 1.4.1 (operator) | None | P (real nginx), 2 |
| AUTH-08 | `regenerate_secret_key` leaves archived OAuth client secrets under the old key | Low | 1.0.0 to 1.4.0 | 1.4.1 | Rotate again if you rotated for a leaked key | C, 2 |
| OP-06 | The database password was visible in the logs of the API server | Low | 1.0.0 to 1.4.0 | 1.4.1 (operator, backup and restore) | The admin password and the registry password of the installer are still given on command lines | C, 2 |
| OP-05 | The files of a backup were trusted too much in a restore | Low | 1.0.0 to 1.4.0 | 1.4.1 (operator) | None | P (templates), 2 |
| SC-02 | A branch-named image tag could overwrite a release tag and keep an attestation | Low | 1.0.0 to 1.4.0 | 1.4.1 (workflows) | None. Verify images as on the page "Verifying images" | C |
| SC-03, SC-05, SC-06 | Verification commands too weak, install manifest and chart without attestation, build inputs without hashes | Low | 1.0.0 to 1.4.0 | 1.4.1 | Verify with the new commands | P |
| SC-01, SC-07 | No branch protection or secret scanning on the repositories | Medium, Low | 1.0.0 to 1.4.0 | Fixed in the repository settings (main branch and version tags protected, secret scanning with push protection, approval of builds from outside contributors). Not part of a release | None | P |
| AUTH-06 | Sessions never end while used | Low (hardening) | 1.0.0 to 1.4.0 | Optional setting `SESSION_ABSOLUTE_AGE`, off by default | Set the setting if you need it | C, 2 |
| AUTH-09 | A write token can create more tokens | Info | 1.4.0 | Recorded in the activity stream only | Revoke all tokens of a user when you revoke one | P, 2 |
| Dependencies | Known advisories in idna, multidict, opentelemetry, PyNaCl, autobahn, filelock, i18next, dnspython | see the advisories | 1.4.0 | 1.4.1 | None | Scanner and code reading |

Two findings were **rejected** on the second check: one showed information that another endpoint of Belfry already gives to the same users, and one did not reproduce.

The SC rows were repeated by the first reviewer only. Rows that say "first review only" were not repeated by a second reviewer.

### Findings not fixed in 1.4.1, with advice

This list is not complete on purpose. A number of low and informational points are still open and are not described here, because there is nothing that users can do about them yet. We will add them when they are fixed. None of them is rated high or critical.

These are design limits. Each has something you can do.

| ID | Problem | Severity | What to do |
|---|---|---|---|
| OP-07 | The service account of the instance can read Secrets by name and create pods. The token is mounted in the web and task pods | Medium | The task pod needs it. Do not expose the API server of the cluster to the internet, or limit it to known address ranges |
| OP-02, OP-04 | The fields of the `AWX` resource, and `postgres_image` on backups and restores, can run commands or images in the namespace | Low (design) | Give the right to edit `AWX`, `AWXBackup` and `AWXRestore` resources only to administrators of the namespace. See "Security notes" in the operator reference |
| OP-09 | External database connection defaults to `sslmode: prefer` | Low | Set `verify-full` for databases on a network you do not control |
| OP-10, AUTH-07 | `session_cookie_secure` and `csrf_cookie_secure` default to `false` in the operator | Low | Set both to `true` when users come over https |
| OP-13 | Backups are not encrypted | Low | Treat the backup volume as sensitive as the instance itself |
| API-07 (rest) | IRC and e-mail notification servers are not checked against the allow list | Low | Limit the outgoing traffic of the pods with a network policy of your cluster |
| API2-06 | The test of a credential with workload identity does not check all permissions first. The feature is experimental and off by default | Low while off, Medium when on | Leave `FEATURE_OIDC_WORKLOAD_IDENTITY_ENABLED` off |
| API2-11 | A custom role with a `change_*` permission lets its holder assign every role of that object | Low (design) | Treat such roles as administrator roles |
| AUTH-05 | No lock-out after failed logins; the password rules default to none | Low | Use single sign-on, set the `LOCAL_PASSWORD_MIN_*` rules, limit login requests at the ingress |
| AUTH-11 | Tokens imported when migrating from AWX are not recognised as tokens of single sign-on users | Info | After a migration, revoke the imported tokens of people who left the provider |

## Tests on a cluster

We ran a pre-release build and then the release candidate of 1.4.1 on small test clusters (k3s 1.36, an F5 NGINX ingress, external PostgreSQL 15 and managed databases). Everything below passed unless it says otherwise.

| What | Result |
|---|---|
| Lookups with the identity of the pod (Vault with Kubernetes authentication) | Refused with an empty allow list, in the credential test and in a job, with a message that names the setting and the address. Both worked after the address was listed. A redirect to another address was not followed, and the target got nothing. |
| Credential test | A user with only the use role could test with the stored inputs and other metadata. Another address, another secret, an input field passed as metadata and unknown fields were refused. |
| Single sign-on (OIDC and SAML with a test provider) | Logins, superuser, auditor and team maps, `allow` map without `revoke`, `has_or`, superuser flag taken back after leaving the group, two login tabs, a callback from another browser refused. |
| Websocket | A user without rights was refused the live output of a job, a project update and an inventory update. A user with rights got it. An unknown group was refused. |
| Client address behind the ingress | A forged `X-Forwarded-For` was not used for the login log or for the host match of a callback. |
| Login page addresses in a browser | A same-site `next` address opened. Another site, protocol-relative, backslash and `javascript:` addresses did not. |
| Copy and bulk launch with instance groups | Refused without the use role on the group, worked with it. |
| Debug pages, static files location, numeric fact filters | As expected. |
| Mesh ingress | After the upgrade, the running container no longer holds the private key of the mesh certificate authority. |
| Database outage of 12 minutes, and exhausted connections for 5 minutes (release candidate) | All jobs kept their real result, all their output and their host summary. |
| Upgrade from 1.4.0, restores of 1.4.0 backups, restore directly after a deletion | 0 seconds without service with an external database, 96 seconds with a managed one (small database). Equal data, credentials that decrypt. The restore after a deletion was complete after 115 seconds. |
| Login page on first visits (release candidate) | 0 of 120 first visits were empty, also with slow translations. |
| Upgrade from AWX 24.6.1, backups with special characters in passwords | Passed. Data equal, credentials decrypt, jobs run. The passwords were not in the logs of the API server. |
| Changing the secret key with single sign-on (release candidate) | Logins, maps and stored credentials worked before and after. |
| AKS with Azure Database for PostgreSQL | Move from AWX 24.6.1 and back, a restart of the database server, a backup on an Azure Disk, lookups with the identity of the pod refused without the allow list, and a login request to Microsoft Entra ID without a client secret. |

## What we did not check

- Behaviour of the service account token on a cluster: the rights of the token and what an attacker could do with it come from reading the manifests. We tested only the lookups and the allow list. 
- Other ingress controllers than F5 NGINX, and ingress snippets.
- A complete login of a person at a real identity provider such as Okta or Entra ID, and a real Azure Key Vault. Logins were tested with a test provider, and Vault with a test server, all with dummy values.
- A malicious execution node.
- Denial of service. We did not run any test that tries to stop a service. The cost of the scheduler pass on a large database is unknown.
- DNS answers that change between the check and the request.
- The receptor program and the nested container set-up for job pods.
- Task manager fairness between organizations, workflow approvals, schedules, survey passwords on relaunch, the log aggregator, error pages, and the activity stream for all models.
- The login code of the shared library beyond maps, claims and the pipeline we use, and SAML and XML signature code with fuzzing.
- The images (operating system layer) beyond the daily scans, the contents of third-party actions, and organization-level GitHub settings.
- Several lower findings were reviewed once only.

## If you find something

Report it privately, see the [Security](security.md) page.
