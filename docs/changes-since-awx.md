# What changes compared with AWX {{ awx.version }}

This page is for a company that runs AWX {{ awx.version }} today. It is written for two readers: the administrators who run it, and the person who decides whether to move to Belfry.

It answers five questions:

1. What do we **gain**? ([section 4](#4-what-is-new-or-better))
2. What works **differently**? ([section 5](#5-what-works-differently))
3. What is **missing**? ([section 6](#6-what-is-missing))
4. What do we have to **do**? ([section 7](#7-what-you-have-to-do))
5. Why were some things **rebuilt**? ([section 2](#2-why-belfry-exists-and-why-login-and-tokens-were-rebuilt))

!!! abstract "For the decision maker"
    - **What it brings:** current, supported software, two years of fixes, signed and scanned images, new API and UI features. Your playbooks, API paths and `AWX` resource stay the same.
    - **Main risks:** a newer ansible-core ({{ release.ansible_core }}) can change playbook behaviour, the managed database is copied to PostgreSQL 18 with downtime, and some login methods are missing.
    - **When to move:** use 1.4.1 or newer (1.3.3 is the minimum, 1.4.0 is the first one with single sign-on). It has single sign-on (OIDC, Okta, Entra ID, SAML) and API tokens, and it keeps your old login settings and tokens when you migrate. LDAP, RADIUS and TACACS+ login are not planned: move those users to OIDC or SAML first.
    - **How to go back:** for production, move side by side on a copy of the database and leave the old AWX untouched. Going back is then switching back to it.

!!! info "Version status"
    The latest release is **{{ release.version }}**. Every item on this page has a status label:

    - **Available since X**: you can use it in release X or newer.
    - **Coming in X**: finished or nearly finished, not released yet.
    - **Not planned yet**: we have no date and make no promise.

    The labels are set in one place in the site configuration, so they are easy to update when a release ships. Version 1.3.3 brought back credential types, password rules and the auditor role. Version 1.4.0 brings the login methods, API tokens and login screens, keeps your old login settings and tokens when you migrate, and ends jobs that were left running after a database outage. Version 1.4.1 fixes security problems (see [section 5.9](#security-rules)), closes the gaps of the web UI and fixes the known problems of 1.4.0.

    Words in *italics* are explained the first time they appear.

## 1. In short

- **Same interfaces.** The API paths, the `awx.awx` collection, the `awx` command line tool and the `AWX` resource in Kubernetes stay the same. Most playbooks and scripts keep working.
- **Two ways to move.** In place: you replace awx-operator with belfry-operator on the same `AWX` resource. Side by side: you start Belfry on a copy of the database and leave AWX untouched. **For production we recommend side by side**, because the old AWX stays as your way back. Both are tested against AWX {{ awx.version }}, and your data stays. Test results with a small database: on a test cluster, about 10 minutes from stopping AWX to a working Belfry, and 5 minutes to go back. On Azure Kubernetes Service 1.36 with Azure Database for PostgreSQL 15, copying the database took about 6 minutes and going back just over 2 minutes. Larger databases take longer.
- **Current software.** AlmaLinux 10, Python 3.14, Django 5.2, PostgreSQL 18, ansible-core {{ release.ansible_core }} in the execution environment. AWX {{ awx.version }} runs on versions that have reached end of life.
- **Two years of fixes.** Belfry includes the changes made to AWX's development branch after July 2024, which were never released.
- **New features.** Run a playbook directly from a project, search hosts by facts, a host overview, an API explorer.
- **Login and API tokens come back, stricter.** OIDC, Okta, Microsoft Entra ID and SAML login and API tokens: {{ status.oidc }}. See [Single sign-on](sso.md) and [API tokens](api-tokens.md). Belfry 1.0.0 to 1.3.3 have only local username and password login.
- **Some things are missing.** LDAP, RADIUS, TACACS+ and GitHub login and OAuth applications: {{ status.ldap }}.
- **Some things work differently.** A newer ansible-core, unique template names, nested teams flattened. Test your playbooks before you move.

## 2. Why Belfry exists, and why login and tokens were rebuilt

This section only states facts that you can check in public sources. It does not blame anyone.

**What happened to AWX.**

- AWX {{ awx.version }} was released in July 2024. It is the last AWX release. The AWX project says that releases are paused during a large refactoring ([AWX project page](https://github.com/ansible/awx)).
- Development went on without releases. The AWX development branch has many fixes and changes that no release contains. Belfry's first release included 973 such changes.
- The project announced that it would split AWX into separate parts. Login code and most permission code would move to a shared open source library called *django-ansible-base* ([announcement: moving authentication and authorization](https://forum.ansible.com/t/transitioning-authentication-and-authorization-rbac-to-the-new-awx-architecture/8602), [django-ansible-base](https://github.com/ansible/django-ansible-base)).
- The same announcement says that the source code for most login methods would be removed from AWX: LDAP, OAuth2, RADIUS, single sign-on (Azure, GitHub, Google, OIDC, SAML) and TACACS+. The AWX single sign-on app and the old OAuth provider (the code behind API tokens) would be removed too.
- In Red Hat's commercial product, Ansible Automation Platform 2.5, login, users and API tokens are handled by a separate component, the *platform gateway* ([Red Hat documentation: access management and authentication](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html/access_management_and_authentication/gw-configure-authentication), [token-based authentication](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html/access_management_and_authentication/gw-token-based-authentication)).

**What this means for Belfry.** Belfry continues from the AWX development branch. That is why it gets more than two years of fixes. It is also why it got the removals: the development branch no longer has the old login code or the token code. The shared library still has the building blocks for login.

**What Belfry does about it.** Belfry brings back OIDC (with Okta and Entra ID), SAML and API tokens ({{ status.oidc }}). They are built on the shared library, with their own stricter rules (section 3). They are not a copy of the old AWX code. LDAP, RADIUS and TACACS+ are not part of this work ({{ status.ldap }}).

## 3. Login and API tokens

### 3.1 Old and new

| What | AWX {{ awx.version }} | Belfry now ({{ release.version }}) | Belfry status |
|---|---|---|---|
| Local username and password | Yes | Yes | {{ status.now_100 }} |
| OpenID Connect (OIDC), generic provider | Yes | Yes | {{ status.oidc }} |
| Okta | Through generic OIDC or SAML | Yes | {{ status.okta }}: its own login type, checks the issuer |
| Microsoft Entra ID | "Azure AD" login, one shared tenant endpoint | Yes | {{ status.entra }}: its own login type for **one tenant** ([setup](sso.md#microsoft-entra-id)) |
| Entra ID **without a client secret** | Yes | No | {{ status.entra_nosecret }}: the web pod proves its identity with a Kubernetes service account token (*workload identity federation*). No secret to store or renew. |
| SAML | Yes | Yes | {{ status.saml }}: the identity provider's signature is always required |
| Google | Own Google login | Yes | {{ status.google }} |
| GitHub (and GitHub organization or team login) | Yes | No | {{ status.github }}. GitHub login uses OAuth2, not OIDC, so the generic OIDC login does not cover it. |
| LDAP | Yes | No | {{ status.ldap }} |
| RADIUS | Yes | No | {{ status.radius }} |
| TACACS+ | Yes | No | {{ status.tacacs }} |
| Personal API tokens | Yes (`/api/v2/tokens/`) | Yes, see [API tokens](api-tokens.md) | {{ status.tokens }} |
| `awx login` and the `--conf.token` option of the CLI | Yes | Yes | {{ status.awx_login }} |
| Token in the `awx.awx` collection (`aap_token`, `controller_oauthtoken`) | Yes | Yes | {{ status.tokens }} |
| Module `awx.awx.token` (create a token in a playbook) | Yes | No | {{ status.token_module }} |
| OAuth applications (Authorization code flow for other programs) | Yes | No | {{ status.oauth_apps }} |
| Login screens: buttons for single sign-on, screens for login methods and API tokens | Yes | Yes | {{ status.login_screens }} |
| Import the old login settings into the new login methods | - | No | {{ status.import_settings }} |

In Belfry {{ release.version }} you can log in with a local account or through a login method that an administrator sets up ([Single sign-on](sso.md)). Local accounts also stay as a backup way in when a provider is down. This is tested: with the provider stopped, a local administrator can still log in.

### 3.2 What is stricter, and why

Single sign-on and tokens are the doors to your automation. We made the rules stricter than in AWX {{ awx.version }}. Each rule closes a known way to get in by mistake.

| Rule | What it means | Why |
|---|---|---|
| **A login never takes over a local account with a password.** | The first single sign-on login always creates a **new** user. It does not attach to an existing user with the same name or e-mail address. | If it did, a person who controls an e-mail address at the provider could become your local administrator. |
| **Linking is opt-in.** | An administrator can allow linking for one login method, for sites that migrate. Even then it links only an active user who has no password, is not a superuser or system auditor, has no other login link, and matches exactly one name or e-mail. | Migrated users who used single sign-on in AWX have no usable password, so they can be linked safely. Nobody else can. |
| **Tenant restriction (Entra ID).** | A login method is for one tenant. Belfry checks the tenant in the issuer and in the token, and uses the stable `oid` identifier of the user. | Without it, a user from any Microsoft tenant could sign in. |
| **Groups that are too many (Entra ID).** | If Entra ID does not send the group list because it is too long, the login is refused with a clear message. | Treating it as "no groups" would silently remove the user's roles. |
| **Signed SAML, always.** | Belfry refuses a SAML response without a valid signature. There is no setting to turn this off. Old, weak signature algorithms are refused. Replayed responses are refused. Login started by the identity provider (IdP-initiated) is not supported; users start the login in Belfry. | An unsigned response can be forged by anyone. |
| **Tokens are stored only as a fingerprint.** | Belfry keeps a SHA-256 hash of each token, not the token. The token is shown once, when you create it. | A copy of the database does not give out working tokens. |
| **Tokens expire after one year by default.** | The setting is `API_TOKEN_EXPIRE_SECONDS` and you can change it. Tokens carried over from AWX keep their own expiry. | A token that nobody remembers should stop working one day. |
| **Scopes are enforced.** | A `read` token can only read: any request that could change something is refused. | As in AWX {{ awx.version }}, but now checked for every endpoint. |
| **No tokens for single sign-on users by default.** | The setting `ALLOW_OAUTH2_FOR_EXTERNAL_USERS` is off. This is checked every time a token is used. So the token of a user who **later** starts to log in through single sign-on is refused too, unless you turn the setting on. Use a local service account with a token for automation. | A token keeps working after the person is disabled at the provider. As in AWX, the setting is now visible. |
| **Only administrators manage login methods.** | The login method endpoints are for superusers only. Secrets are never returned by the API. | The shared library lets any signed-in user read them. |

### 3.3 What happens to old settings and tokens when you migrate

The upgrade changes the database. What happens to your login data depends on the Belfry version you migrate to.

| Data | In Belfry 1.0.0 to 1.3.3 | {{ status.keep_old_data }} |
|---|---|---|
| LDAP, SAML, OIDC, RADIUS, TACACS+ and social login settings | **Deleted** by the migration. It cannot be reversed. | Kept under a hidden name (`LEGACY_AUTH__...`). The settings API does not show them. Encrypted values stay readable. |
| Stored LDAP distinguished name of each user, RADIUS, TACACS+ and SAML user links | Deleted | Copied to archive tables first |
| API tokens | Deleted | Copied to an archive table as a hash only, then imported as working tokens. Holders keep using the same token. Expired tokens and tokens of users that no longer exist are skipped. |
| OAuth applications | Deleted | Copied to an archive table. They are not usable. |
| OAuth refresh tokens | Deleted | Not kept |
| User accounts, teams, roles, job history | Kept | Kept |

If you migrate to a version older than 1.4.0, save your login settings first (`GET /api/v2/settings/all/` as an administrator). Secrets show as `$encrypted$`, so get them from your password store. The [migration guide](migrate.md) lists the steps.

Users who logged in with LDAP, RADIUS, TACACS+ or SAML in AWX have no usable password. If they now log in through OIDC or SAML, turn on "Link existing users" for that login method so that they keep their old user ([how](sso.md#linking)). Users of LDAP, RADIUS or TACACS+ need a login through OIDC or SAML, or a local password from an administrator. Without one of these they cannot log in.

## 4. What is new or better

### 4.1 API and web UI

| What | Status |
|---|---|
| **Run a playbook directly** from a project, without creating a job template first (`POST /api/v2/projects/<id>/launch_playbook/`, module `awx.awx.playbook_launch`, CLI `awx projects launch_playbook`, a "Run playbook" action in the UI). It is a normal job and needs the same permissions as creating a job template. **It is on by default.** Set `ALLOW_DIRECT_PLAYBOOK_LAUNCH` to `false` to turn it off. | {{ status.now_120 }} |
| **Save a direct run as a job template**, for example to schedule it. | {{ status.now_130 }} |
| **Search hosts by facts** with operators in `host_filter` and smart inventories: partial text, lists, missing or present facts, number and version comparisons. | {{ status.now_120 }} |
| **Host overview**: one call (`GET /api/v2/hosts/<id>/overview/`) and one tab in the UI with variables, groups, facts, last job per template and recent jobs. | {{ status.now_120 }} |
| **API explorer** at `/api/v2/docs/` (Swagger UI) and `/api/v2/docs/redoc/`, served by your own instance. | {{ status.now_120 }} |
| **Redesigned browsable API** at `/api/`, with dark mode and collapsible JSON. Responses are unchanged. | {{ status.now_120 }} |
| **Deprecated endpoints and fields** are marked in the API schema. | {{ status.now_131 }} |
| **Fact caching works with newer ansible-core** (2.19 and later), which kept AWX on old versions. | {{ status.now_100 }} |

### 4.2 Supply chain and security

| What | AWX {{ awx.version }} | Belfry |
|---|---|---|
| Signed build provenance and an SBOM (software bill of materials) for every image | No | Yes, {{ status.now_100 }}. See [verifying images](verify-images.md). |
| Vulnerability scans | Not published | Every release lists its scan result. The comparison page scans the AWX and Belfry images every day. Every week the released images are scanned, and a tracking issue is opened when a critical or high vulnerability has a fix. The `:main` images are rebuilt every week to pick up operating system fixes. Released images are rebuilt only by a new release. A build fails when the image gets new vulnerabilities. |
| Known vulnerabilities in the main image at release 1.0.0 | 110, of which 6 critical | 0 critical, 0 high |

### 4.3 Supported software

| Part | AWX {{ awx.version }} | Belfry | Status |
|---|---|---|---|
| Base operating system | CentOS Stream 9 | AlmaLinux 10 | {{ status.now_110 }} |
| Application Python | 3.11 | 3.14 | {{ status.now_110 }} |
| Django and Django REST framework | Django REST framework 3.15.1 | Django 5.2 (long-term support) and Django REST framework 3.18 | {{ status.now_100 }} |
| Managed database | PostgreSQL 15 (operator 2.19.1) | PostgreSQL 18 | {{ status.now_110 }} |
| Execution environment ansible-core | {{ awx.ansible_core }} | {{ release.ansible_core }} | {{ status.now_100 }} |
| Redis | 7 | 8.10 | {{ status.now_100 }} |
| Web UI build | Node.js 16 | Node.js 24 | {{ status.now_100 }} |

The reasons are on the [comparison page](https://belfry-project.github.io/) and in the [FAQ](faq.md#why-almalinux).

## 5. What works differently

Most of these items show up only in some setups. Read the table and mark the rows that apply to you. "Effect" says how much it can matter.

### 5.1 Execution environment and playbooks

| What changes | Effect | What to do |
|---|---|---|
| **ansible-core {{ awx.ansible_core }} becomes {{ release.ansible_core }}.** Templating was reworked and old, deprecated features were removed. Newer ansible-core also drops support for very old Python versions on the managed hosts. | High | Test your playbooks on belfry-ee before you migrate. A job template can keep using the old AWX execution environment if it must. |
| **Python 3.9 becomes 3.14** in the execution environment. Some Python libraries may not have a version for 3.14. The build is green, but each library has not been tested at run time. | Medium | Test jobs that use Kerberos, WinRM or network device libraries. |
| **Base image: CentOS Stream 9 becomes AlmaLinux 10.** Custom environments built `FROM` the AWX image and using packages that exist only for EL9 break. | Medium | Rebuild custom environments on `belfry-ee` and test. |
| **Collections are pinned** to exact versions. The same 13 collections are in the image. | Low | Check versions if you rely on a collection's behaviour. |
| **`awx.awx` collection comes from the Belfry release**, not from Ansible Galaxy. Galaxy only has the 24.6.1 version. It also needs ansible-core 2.15 or newer on the control node. | Medium | Install the collection from the release tarball in your `requirements.yml`. |
| **Credential variables:** the `AAP_*` names (`AAP_HOSTNAME`, `AAP_USERNAME`, `AAP_PASSWORD`, `AAP_TOKEN`, `AAP_VALIDATE_CERTS`, `AAP_REQUEST_TIMEOUT`) are added to the Red Hat Ansible Automation Platform credential type. The old `CONTROLLER_*` and `TOWER_*` names stay. | None | Nothing. The collection accepts both. |
| **Registered execution environments keep their image.** An execution environment you registered with a Quay image keeps that image. The managed `AWX EE (latest)` now points to the Belfry image of the same release and no longer floats to a newer one by itself. | Low | Check which execution environment each template uses. |
| **Jobs with podman (not Kubernetes):** the default job network is now `pasta`. | Low | Install the `passt` package on those hosts. |

### 5.2 Data and permissions

| What changes | Effect | What to do |
|---|---|---|
| **Names must be unique.** AWX {{ awx.version }} allowed two job templates, projects or workflow job templates with the same name in one organization. Belfry does not. The migration keeps the oldest and renames the others `name_dup1`, `name_dup2`, and so on. | Medium | Find duplicates before you migrate (the migration guide has a query). Fix them by hand if the names matter to scripts. |
| **Nested teams are flattened once.** AWX allowed a team inside another team. Belfry has no teams of teams. The migration gives the members of the inner team direct membership of the outer team, **one time**. Later changes to the inner team do not follow. | Medium | List teams that contain teams. Check the memberships afterwards. |
| **Organization administrators are visible to members.** Everyone who may view an organization, for example its members, can see its administrators. In AWX they could see only its members. | Low | Tell your teams if this matters. |
| **System auditors lost their role** in 1.0.0 to 1.3.2. Belfry stores the auditor role in a new way (*Platform Auditor*). The migration did not convert the AWX {{ awx.version }} System Auditor role, so after migrating, system auditors could not see everything. Release 1.3.3 fixes this, also for installations that **already migrated**. Status: {{ status.auditor }}. | **High** for sites with auditors | Use 1.3.3 or newer. Afterwards check who is an auditor. |
| **Roles use role definitions** in the UI. The endpoints `roles/<id>/children/` and `roles/<id>/parents/` are removed. | Medium | If you script role changes, test them. |
| **Password rules** (`LOCAL_PASSWORD_MIN_*`) are not active in 1.0.0 to 1.3.2. | Medium | Use 1.3.3 or newer. Status: {{ status.pwrules }}. |
| **Most cloud credential types and external secret lookups do not work** in 1.0.0 to 1.3.2 (AWS, Azure, Google, VMware, OpenStack, vault and key manager lookups and others). | High | Use 1.3.3 or newer. Status: {{ status.credtypes }}. |

### 5.3 API, command line and commands

| What changes | Effect | What to do |
|---|---|---|
| **34 of 415 API URL patterns are removed**, almost all for tokens, OAuth applications, the old login view and the old role lists. The old `/api/swagger/` and `/api/redoc/` pages are replaced by `/api/v2/docs/`. Everything else (job, project, inventory, schedule, workflow and notification types, surveys, role fields) is identical. | Medium for token users | Search your scripts for `/tokens/`, `/applications/` and `/api/o/`. |
| **The `awx` CLI** logs in with a token again ({{ status.tokens }}): `awx login`, `--conf.token`, `CONTROLLER_OAUTH_TOKEN`. | Low | See [API tokens](api-tokens.md). Username and password still work. |
| **Management commands:** `cleanup_tokens`, `create_oauth2_token`, `revoke_oauth2_tokens` and `dump_auth_config` are gone. The two token commands are back as new versions in 1.4.0 (`create_oauth2_token` makes a token for a service account, see [API tokens](api-tokens.md#service-accounts)), and `cleanup_expired_tokens` is new. `run_dispatcher` has no `--reload` and `--schedule` options. | Low | Check your runbooks. |
| **Removed options and modules:** the `application` module and the `applications` list in `awx export`. `awx import` silently ignores an `applications` key in an AWX export. | Low | Remove them from playbooks. |
| **Settings screens:** a few settings are hidden in the UI but still work through the API (job event limits, bulk limits, custom login banner and logo). | Low | Use the API for those. |

### 5.4 The web UI

Belfry's UI is not a port of the AWX {{ awx.version }} UI. It is the newer PatternFly UI that AWX switched to in 2024. Every screen, form, survey, workflow editor and job output view of AWX exists. These differ:

| What changes | Effect | Status |
|---|---|---|
| **Automation Calculator** is not in the Analytics menu. In AWX it opens a report of Red Hat Automation Analytics, which needs a Red Hat subscription and does nothing without it. Host Metrics and Subscription Usage stay. | Low | {{ status.now_141 }} |
| Home page is an **Overview** with cards and charts, not the old dashboard. | None | - |
| The organization tab **Teams Access** shows role assignments, as the old tab did. The tab **Teams** shows the teams of the organization. | None | {{ status.now_141 }} |

Gaps of Belfry 1.4.0 that 1.4.1 closes, so that the UI does what the AWX {{ awx.version }} UI does: **Galaxy credentials** can be set and ordered in the organization form ({{ status.ui_galaxy }}), the notifier form has the **AWS SNS** type ({{ status.ui_sns }}), the form of an inventory source from a project has the **branch, tag or commit** field ({{ status.ui_branch }}), and organizations have a **Teams** tab ({{ status.ui_teams }}). In 1.4.0 and older, use the API for the first and third.

### 5.5 Kubernetes operator and Helm chart

| What changes | Effect | What to do |
|---|---|---|
| **Managed PostgreSQL moves from 15 to 18.** The operator copies the data to a new volume of the same size. Belfry is **unavailable** during the copy. The old volume stays until you delete it. External databases are not touched. | High | Plan downtime and disk space. See [upgrading](upgrade.md#postgresql-18). |
| **Helm chart name:** `awx-operator` becomes `belfry-operator`. Resource names such as `awx-operator-*` stay. | Medium | Follow the migration guide for your route. |
| **Image fields must come in pairs.** `image` and `image_version` (and the same for Redis, PostgreSQL and metrics-utility images) must be set together. | Low | Check your `AWX` resource. |
| **Network policies are always created.** They only allow the traffic Belfry needs. With a CNI that enforces them, extra sidecars on other ports, exporters or other namespaces can be blocked. | Medium | Test monitoring and sidecars. |
| **Operator metrics** are served by the operator itself over HTTPS with authentication. The `kube-rbac-proxy` sidecar is gone. The operator asks for more memory. | Low | Update your ServiceMonitors and quotas. |
| **CRDs are not upgraded by Helm.** As in AWX, they sit in `crds/`. | Medium | Apply the new CRDs by hand. |
| **`ldap_*` fields** of the `AWX` resource write LDAP settings that Belfry cannot load. Pods may fail to start. | High if you use them | Remove them before migrating. |
| **Templates in a custom resource are not evaluated** (1.4.0 and newer, CVE-2026-92982). The AWX operator evaluated a value with double curly braces (Jinja2) in an `AWX`, `AWXBackup`, `AWXRestore` or `AWXMeshIngress` resource. Belfry uses the text as it is. | Low, high if you use templates there | Replace templates in these resources with the real values. |
| **A restore does not overwrite an external database that already has AWX data** (1.4.0 and newer). The AWX operator replaced the data without a question. Belfry stops with a message on the `AWXRestore` and changes nothing. | Medium if you script restores | To replace the data on purpose, set `confirm_overwrite_external_database: true`. See [Backup and restore](backup-restore.md). |
| **An upgrade with an external database stops the old pods before the database migration** (1.4.0 and newer). The AWX operator let them run on a database that was being changed. | Medium: Belfry is unavailable during the migration | Plan a maintenance window. See [upgrading](upgrade.md#upgrade-140). |
| **Your data is harder to delete by accident** (1.4.0 and newer). `helm uninstall` keeps the `AWX` resource and its secrets, and Argo CD does not prune the CRDs. | Low | To remove everything on purpose, see [Uninstall](uninstall.md). |
| **No passwords in the metadata of Secrets** (1.4.0 and newer). The AWX operator also wrote the admin password, the secret key and the database password into an annotation of its Secrets. | Low | If people could read that metadata in AWX, change the admin and database passwords after the move. |
| **Backups work on Azure Disk and other block storage** (1.4.1 and newer). An `AWXBackup` of the AWX operator, and of Belfry 1.4.0 and older, fails there with "Permission denied", because the backup pod may not write to a volume that belongs to root. Azure Disk is the default storage class of AKS. | **High if you rely on `AWXBackup`** | Check on your AWX that each `AWXBackup` has a `backupDirectory` in its status. If not, you have no backup of the Secrets: save at least the [secret key](secret-key.md) yourself. A dump of the database alone is not enough, because the credentials in it cannot be read without that key. |
| **Database, LDAP and websocket secrets can hold any character** (1.4.1 and newer). With the AWX operator, and with Belfry 1.4.0 and older, a double quote or a backslash in the password keeps the pods from starting. | Low | Nothing. |
| **A restore into an external database works in every namespace** (1.4.1 and newer). In Belfry 1.4.0 and older it failed when the namespace only had instances with a managed database. | Low | Nothing. |
| **A restore directly after you delete an instance** could wait about 20 minutes before it started (1.4.0 and older). Fixed in 1.4.1: the waits of the old run end when its `AWX` resource is gone. | Low | On 1.4.0 and older, wait, or restart the operator. |
| **No OperatorHub (OLM) bundle** is published. | Low | Use kustomize or Helm. |

### 5.6 High availability and long database outages

Belfry runs like AWX on several nodes, and we tested it on three nodes (Belfry 1.3.2, k3s, two web and two task pods).

| What we saw | What to do |
|---|---|
| **No downtime when a node fails, if the ingress runs on several nodes.** Clients that used the other nodes saw no failed request. Jobs that ran on the lost node ended as `error` or `failed` after 2 to 8 minutes. None stayed running. Single-node ingress (the k3s default is one Traefik pod) caused 6 minutes of downtime. | Run your ingress controller and cluster DNS with replicas on several nodes. Spread the web and task pods over nodes. |
| **The built-in (managed) database is a single point of failure.** If its node is lost, the whole UI and API are down until the node returns. | For production use an external, highly available PostgreSQL (see [planning](planning.md)). Back up regularly. |
| **After a long database outage, jobs could stay "running"** for up to an hour in Belfry 1.0.0 to 1.3.3, and could not be canceled. AWX {{ awx.version }} has part of this problem too. Fixed: {{ status.stuck_jobs }}. Jobs now finish with their real result, or end as `error` when their result cannot be recovered. They never become `successful` by mistake. In 1.4.0 a job that ended while the database was away could show `error` although it succeeded. Fixed in 1.4.1: the job keeps the status that the worker reported, and its explanation says that the database was not available. The last lines of the output and the host summary are kept too. Job events are kept for up to 30 minutes (`JOB_EVENT_DB_OUTAGE_TOLERANCE`) and saved when the database is back. | On older versions, restart the task pod that controls the job. The reaper then marks the job as failed. |


### 5.7 Outgoing connections and certificates

| What changes | Effect | What to do |
|---|---|---|
| **Notifications to internal addresses are refused** (Belfry 1.0.0 and newer). Webhook, Mattermost, Rocket.Chat and Grafana notifications are not sent to a host that resolves to a private, loopback or reserved address, or that does not resolve. Link-local addresses (169.254.0.0/16, fe80::/10) are always refused. AWX {{ awx.version }} sent to any address. Since 1.4.1, every address that is not public is refused, including the shared address space `100.64.0.0/10`. The other notification types, the status callbacks of webhook templates and AWS SNS are not checked. IRC and e-mail servers are not checked either. | **High** if you notify internal services | Before you switch, list the destinations, and right after it set the setting `NOTIFICATION_IP_ALLOW_LIST` (Settings, System, Notification Connections Allowed List). Send a test notification. See [Migrating](migrate.md#before-switch). |
| **Mattermost, Rocket.Chat and Grafana notifications do not follow redirects.** A webhook still follows 301 and 307, and checks each target against the list. | Low | If a destination answers with a redirect, use its final address. |
| **Company certificate authorities are checked strictly.** Python 3.13 and newer refuse a CA certificate without the `keyUsage` extension, or without a subject key identifier. AWX {{ awx.version }} accepted them. | **Medium to high** if you use an internal CA | Check the CA with `openssl x509 -in ca.crt -noout -ext keyUsage,basicConstraints,subjectKeyIdentifier`, and issue it again if needed. See [Migrating](migrate.md#before-switch). Tested: notifications and login providers fail; project syncs over https still work; credential lookups probably fail like notifications (not tested); the PostgreSQL connection (libpq) was not tested. |

### 5.8 Stricter checks and limits

| What changes | Effect | What to do |
|---|---|---|
| **Web requests were cut after 10 seconds in Belfry 1.0.0 to 1.3.3** (AWX {{ awx.version }} allowed 120 seconds). Slow API calls (very large lists, imports, bulk actions) failed with `503 Service Unavailable`. Fixed in 1.4.0: a request may take 120 seconds again. | **High** for slow API clients on 1.0.0 to 1.3.3 | Upgrade to 1.4.0. With the annotation `aap.ansible.io/client-request-timeout` on the `AWX` resource you can change the limit (it is the limit itself). The ingress controller has a limit of its own, often 60 seconds: raise it too if you need longer requests. |
| **IRC notifications with "SSL Connection" fail.** The code uses `ssl.wrap_socket`, which Python 3.12 and newer no longer have. A bug, not a rule. Fixed in 1.4.1. The certificate of the IRC server is not checked, as before. | Low | On 1.0.0 to 1.4.0, use a notification type other than IRC with SSL. |
| **Inventory source paths may not contain `..`.** Creating or changing one fails with `Enter a path that does not include '..' path segments.` An unchanged value on an existing source stays. | Low | Use paths relative to the project root. Since 1.0.0. |
| **Schedules need a positive `INTERVAL`.** A rule with `INTERVAL=0` fails with `INTERVAL must be a positive integer`. | Low | Fix the rule. Since 1.0.0. |
| **Container group pod specs cannot turn on the service account token.** `automountServiceAccountToken: true` fails with `automountServiceAccountToken is not allowed for security reasons`. | Low | Remove it. Since 1.0.0. |
| **Setting a webhook credential needs the use role** on that credential (1.4.0 and newer). Changing the webhook of a job template also needs the use role on its inventory and project, as in AWX. Copying a credential needs it to belong to an organization (only superusers copy one without). | Low | Expect `403` where an organization administrator without use rights was allowed. |
| **Removed:** the `awx.awx` modules `token` and `application`, the `awx-manage` commands `cleanup_tokens` (now `cleanup_expired_tokens`), `graph_jobs` and `dump_auth_config`, the API paths `/api/v2/applications/` and `/api/v2/users/ID/authorized_tokens/`, and `/api/v2/auth/`. | Medium for scripts | Search your playbooks and cron jobs for them. Since 1.0.0 (tokens return, personal only, in 1.4.0). |

### 5.9 Checks that Belfry makes { #security-rules }

Belfry 1.4.1 has stricter checks of permissions, credentials and backups. They can change what people see. Read [Upgrading to 1.4.1](upgrade.md#upgrade-141) also when you come from AWX.

**Do you use HashiCorp Vault with Kubernetes authentication, or Azure Key Vault with a managed identity?** After the move, add the address of the server to the setting `CREDENTIAL_LOOKUP_AMBIENT_AUTH_ALLOW_LIST`. Until then these lookups are refused. See [Security settings](security.md#ambient-identity).

| What changes | Effect | What to do |
|---|---|---|
| **Single sign-on: an `allow` map refuses users who match none, and `is_superuser` maps take the flag away.** Also with `revoke: false`. | Medium | See [maps](sso.md#maps). {{ status.now_141 }} |
| **The client address is the entry that the nearest proxy appended** to `X-Forwarded-For` (`TRUSTED_PROXY_HOPS`, default `1`). Belfry 1.0.0 to 1.4.0 used the first entry, which a client can forge. | Low | With two proxies in a row, set `2`. {{ status.now_141 }} |
| **Sessions can have a maximum age** (`SESSION_ABSOLUTE_AGE`, off by default). | Low | Set it if your rules ask for it. {{ status.now_141 }} |
| **The `/api/debug/` pages need development mode.** They were open to everybody in 1.0.0 to 1.4.0. | Low | Nothing. {{ status.now_141 }} |

Known limits of 1.4.1, with advice: the service account of the instance can read Secrets by name and create pods and is mounted in the web and task pods; the cookies are not `Secure` by default in the operator; the editing rights of the `AWX`, `AWXBackup`, `AWXRestore` and `AWXMeshIngress` resources are administrator rights of the namespace; there is no lock-out after failed logins. See [Security](security.md#hardening-notes).

## 6. What is missing

We prefer to say this plainly. "Not planned yet" means: no date and no promise. "Not planned" means: left out on purpose.

| Missing | Effect | Status and plan |
|---|---|---|
| **LDAP, RADIUS, TACACS+, GitHub and Google-specific login, and OAuth applications.** The other login methods are back. | See the rows below | OIDC, Okta, Entra ID, SAML, tokens and login screens: {{ status.oidc }}. Set-up: [Single sign-on](sso.md), [API tokens](api-tokens.md). |
| **LDAP, RADIUS and TACACS+ login** | Blocker for users of these | {{ status.ldap }}. A way to import the old settings: {{ status.import_settings }}. Belfry leaves these out in favour of OIDC (Okta, Entra ID and others) and SAML. Most identity providers can offer OIDC or SAML for the users of an LDAP directory. |
| **GitHub login** and **Google login** | Blocker for users of these | GitHub: {{ status.github }}. Google: {{ status.google }}. |
| **OAuth applications** | Blocker if other programs use your Belfry as a login provider | {{ status.oauth_apps }}. The data is kept at migration ({{ status.keep_old_data }}). |
| **`awx.awx.token` module** | Medium | {{ status.token_module }}. For service accounts, an administrator with shell access creates the token with `awx-manage create_oauth2_token --user <name>` (see [API tokens](api-tokens.md#service-accounts)). |
| **Terraform state inventory source** | Medium for users of it | It needs the `cloud.terraform` collection and a `terraform` program, which are in **neither** AWX {{ awx.version }} nor Belfry. {{ status.terraform }}. Build your own execution environment. |
| **Other collections**, such as `community.general`, are not in the default execution environment. | Low | As in AWX. Use your own execution environment. |
| **Red Hat subscription and analytics features** (subscription modules, the analytics report) | Low | Not applicable to Belfry. |
| **UI for newer API features** | Low | Some settings (for example the policy-as-code settings) only show under "Other". |

## 7. What you have to do

A short list. The [migration guide](migrate.md) has the detail, the commands and the way back.

### Before

- [ ] Decide with your teams whether you need external login, API tokens, LDAP, RADIUS, TACACS+ or OAuth applications. Check the status labels in section 3.
- [ ] Use Belfry **1.4.0 or newer** if you need single sign-on or tokens, otherwise 1.3.3 or newer. 1.3.3 is the minimum version for migrating.
- [ ] Save your login settings and the secret key. Take an `AWXBackup`. See the [migration guide](migrate.md).
- [ ] List scripts, CI jobs and playbooks that use API tokens or the `token` module.
- [ ] Make sure a local superuser with a known password exists.
- [ ] Find duplicate template names and teams that contain teams.
- [ ] Test your playbooks on belfry-ee (ansible-core {{ release.ansible_core }}). Rebuild custom execution environments.
- [ ] Remove `ldap_*` fields from the `AWX` resource.
- [ ] Plan downtime and disk space for the PostgreSQL copy (managed database).

### During

- [ ] Stop running jobs. Follow the steps of your route in the [migration guide](migrate.md).
- [ ] Do not delete the old volumes, CRDs or the backup.

### After

- [ ] Log in as `admin` and as an ordinary local user. Compare the object counts.
- [ ] Run a project sync and a job that uses a credential. Send a test notification.
- [ ] If you use Vault with a Kubernetes role or Azure Key Vault without client credentials: run `awx-manage list_ambient_credentials` and fill `CREDENTIAL_LOOKUP_AMBIENT_AUTH_ALLOW_LIST` ([Security settings](security.md#ambient-identity)).
- [ ] Set up single sign-on ([Single sign-on](sso.md)) and link the migrated users, or give a local password to users who used LDAP, RADIUS or TACACS+, because these login methods do not come back.
- [ ] Check that scripts with AWX tokens still work after the migration (personal tokens are imported), and move automation to tokens of a local service account ([API tokens](api-tokens.md#service-accounts)).
- [ ] After single sign-on is available: create a login method, test it with one person, and only then tell everyone. Keep one local administrator.
- [ ] Check the [troubleshooting page](troubleshooting.md) if something fails.

## Sources

- [AWX project page](https://github.com/ansible/awx): last release and paused releases.
- [Moving authentication and authorization to a shared library](https://forum.ansible.com/t/transitioning-authentication-and-authorization-rbac-to-the-new-awx-architecture/8602) (Ansible forum).
- [Red Hat Ansible Automation Platform 2.5: access management and authentication](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html/access_management_and_authentication/gw-configure-authentication).
- [Belfry vs AWX](https://belfry-project.github.io/): the full technical list of changes, with links to the pull requests.
- [Belfry release notes](https://github.com/belfry-project/belfry/releases).

AWX and Ansible are trademarks of Red Hat, Inc. Belfry is an independent project.
