# What changes compared with AWX {{ awx.version }}

This page is for a company that runs AWX {{ awx.version }} today. It is written for two readers: the administrators who run it, and the person who decides whether to move to Belfry.

It answers five questions:

1. What do we **gain**? ([section 4](#4-what-is-new-or-better))
2. What works **differently**? ([section 5](#5-what-works-differently))
3. What is **missing**? ([section 6](#6-what-is-missing))
4. What do we have to **do**? ([section 7](#7-what-you-have-to-do))
5. Why were some things **rebuilt**? ([section 2](#2-why-belfry-exists-and-why-login-and-tokens-were-rebuilt))

!!! abstract "For the decision maker"
    **What you gain**

    - Current, supported software: AlmaLinux 10, Python 3.14, Django 5.2, PostgreSQL 18 and ansible-core {{ release.ansible_core }} in the execution environment. AWX {{ awx.version }} runs on versions that have reached end of life.
    - Two years of fixes that the AWX project never released.
    - Single sign-on (OIDC, Okta, Microsoft Entra ID, SAML) and API tokens with stricter rules, signed and scanned images, an API explorer, direct playbook launch, fact search, a host overview and policy as code. See [section 4](#4-what-is-new-or-better).
    - Your playbooks, API paths, the `awx.awx` collection, the `awx` command line tool and the `AWX` resource in Kubernetes stay the same.

    **What can stop you (check these first)**

    - **LDAP, RADIUS, TACACS+ and GitHub login are not in Belfry** and are not planned. Move those users to OIDC or SAML first. OAuth applications and the `awx.awx.token` and `awx.awx.application` modules are missing too ([section 6](#6-what-is-missing)).
    - **Notifications to internal addresses are refused** until you list the destinations in `NOTIFICATION_IP_ALLOW_LIST`.
    - **A newer ansible-core and newer collections** ({{ awx.ansible_core }} becomes {{ release.ansible_core }}, 8 collections with a new major version) can change how playbooks behave. Test them ([section 5.1](#51-execution-environment-and-playbooks)).
    - **An internal certificate authority** that Python 3.13 or newer refuses breaks notifications and login providers ([section 5.7](#57-outgoing-connections-and-certificates)).
    - **The managed database is copied to PostgreSQL 18, with downtime.** An external database is not touched.
    - **The web UI is organised differently** and a few AWX screens are missing ([section 5.4](#54-the-web-ui)).

    **What to do**

    - Use **1.4.2 or newer**. Move **side by side** on a copy of the database and leave the old AWX untouched: going back is then switching back to it.
    - Work through the checklist in [section 7](#7-what-you-have-to-do) and the [migration guide](migrate.md).

!!! info "Version status"
    The latest release is **{{ release.version }}**. Every item on this page has a status label:

    - **Available since X**: you can use it in release X or newer.
    - **Coming in X**: finished or nearly finished, not released yet.
    - **Not planned yet**: we have no date and make no promise.
    - **Not planned**: left out on purpose.

    The labels are set in one place in the site configuration, so they are easy to update when a release ships. Items without a label come from the upstream development branch that Belfry started from, or were not tied to one release. The minimum version for a migration is 1.3.3. We recommend {{ release.version }}: it has single sign-on, API tokens, the keeping of your old login settings and tokens, and the fixes of the checks in [section 5.9](#security-rules). Problems of older Belfry versions are in [section 5.10](#510-problems-of-older-belfry-versions).

    Words in *italics* are explained the first time they appear.

## 1. In short

- **Same interfaces.** The API paths for jobs, projects, inventories and the like, the `awx.awx` collection, the `awx` command line tool and the `AWX` resource in Kubernetes stay the same. Most playbooks and scripts keep working. About 20 API URLs for tokens, OAuth applications, the old login view and role lists are removed ([section 5.3](#53-api-command-line-and-commands)).
- **Two ways to move.** In place: you replace awx-operator with belfry-operator on the same `AWX` resource. Side by side: you start Belfry on a copy of the database and leave AWX untouched. **For production we recommend side by side**, because the old AWX stays as your way back. Both are tested against AWX {{ awx.version }}, and your data stays. Test results with a small database: on a test cluster, about 10 minutes from stopping AWX to a working Belfry, and 5 minutes to go back. On Azure Kubernetes Service 1.36 with Azure Database for PostgreSQL 15, copying the database took about 6 minutes and going back just over 2 minutes. Larger databases take longer.
- **Current software.** AlmaLinux 10, Python 3.14, Django 5.2, PostgreSQL 18, Redis 8.10, ansible-core {{ release.ansible_core }} in the execution environment.
- **Two years of fixes.** Belfry includes the changes made to AWX's development branch after July 2024, which were never released. Many small differences come from this and are listed in section 5.
- **New features.** Run a playbook directly from a project, search hosts by facts, a host overview, an API explorer, policy as code.
- **Login and API tokens come back, stricter.** OIDC, Okta, Microsoft Entra ID and SAML login and API tokens: {{ status.oidc }}. See [Single sign-on](sso.md) and [API tokens](api-tokens.md). Belfry 1.0.0 to 1.3.3 have only local username and password login.
- **Some things are missing.** LDAP, RADIUS, TACACS+ and GitHub login and OAuth applications: {{ status.ldap }}.
- **Some things work differently.** A newer ansible-core, unique template names, nested teams flattened, a new menu in the web UI, other names of the managed database. Test before you move.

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
| Entra ID **without a client secret** | No (the "Azure AD" login needs a key and a secret) | Yes | {{ status.entra_nosecret }}: the web pod proves its identity with a Kubernetes service account token (*workload identity federation*). No secret to store or renew. |
| SAML | Yes | Yes | {{ status.saml }}: the identity provider's signature is always required |
| Google | Own Google login | Only through the generic OIDC login. There is no separate Google type. | {{ status.google }} |
| GitHub (and GitHub organization or team login) | Yes | No | {{ status.github }}. GitHub login uses OAuth2, not OIDC, so the generic OIDC login does not cover it. |
| LDAP | Yes | No | {{ status.ldap }} |
| RADIUS | Yes | No | {{ status.radius }} |
| TACACS+ | Yes | No | {{ status.tacacs }} |
| Settings pages of the login methods (`/api/v2/settings/ldap/`, `saml/`, `radius/`, `tacacsplus/`, `oidc/`, `github*/`, `google-oauth2/`) | Yes | No. Login methods are objects under `/api/v2/authenticators/`. | {{ status.oidc }} |
| Personal API tokens | Yes (`/api/v2/tokens/`) | Yes, see [API tokens](api-tokens.md) | {{ status.tokens }} |
| `awx login` and the `--conf.token` option of the CLI | Yes | Yes. The options `--conf.client_id` and `--conf.client_secret` are gone. | {{ status.awx_login }} |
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
| **Tokens expire after one year by default.** | The setting is `API_TOKEN_EXPIRE_SECONDS` and you can change it. It replaces the setting `OAUTH2_PROVIDER` of AWX {{ awx.version }}, where the default lifetime of a token was about 1000 years. Tokens carried over from AWX keep their own expiry. | A token that nobody remembers should stop working one day. |
| **Scopes are enforced.** | A `read` token can only read: any request that could change something is refused. | A read-only token should stay read-only. |
| **No tokens for single sign-on users by default.** | The setting `ALLOW_OAUTH2_FOR_EXTERNAL_USERS` is off. This is checked every time a token is used. So the token of a user who **later** starts to log in through single sign-on is refused too, unless you turn the setting on. Use a local service account with a token for automation. | A token keeps working after the person is disabled at the provider. |
| **Only administrators manage login methods.** | The login method endpoints are for superusers only. Secrets are never returned by the API. | The shared library lets any signed-in user read them. |

### 3.3 What happens to old settings and tokens when you migrate

The upgrade changes the database. What happens to your login data depends on the Belfry version you migrate to.

| Data | In Belfry 1.0.0 to 1.3.3 | {{ status.keep_old_data }} |
|---|---|---|
| LDAP, SAML, OIDC, RADIUS, TACACS+ and social login settings | **Deleted** by the migration. It cannot be reversed. | Kept under a hidden name (`LEGACY_AUTH__...`). The settings API does not show them. Encrypted values stay readable. |
| Stored LDAP distinguished name of each user, RADIUS, TACACS+ and SAML user links | Deleted | Copied to archive tables first |
| API tokens | Deleted | Copied to an archive table as a hash only, then imported as working tokens. Holders keep using the same token. Expired tokens and tokens of users that no longer exist are skipped. |
| OAuth applications and the tokens that belong to them | Deleted | Copied to an archive table. They are not usable, and tokens of an application are not imported. |
| OAuth refresh tokens, authorization grants and ID tokens | Deleted | Not kept. The tables are dropped by `awx-manage migrate`. |
| The general social login settings (`SOCIAL_AUTH_ORGANIZATION_MAP`, `SOCIAL_AUTH_TEAM_MAP`, `SOCIAL_AUTH_USER_FIELDS`, `SOCIAL_AUTH_USERNAME_IS_FULL_EMAIL`) | Deleted or ignored | Stay in the database as rows that nothing reads. Write them down before you migrate if you need them. |
| User accounts, teams, roles, job history | Kept | Kept |

If you migrate to a version older than 1.4.0, save your login settings first (`GET /api/v2/settings/all/` as an administrator). Secrets show as `$encrypted$`, so get them from your password store. The [migration guide](migrate.md) lists the steps.

Users who logged in with LDAP, RADIUS, TACACS+ or SAML in AWX have no usable password. If they now log in through OIDC or SAML, turn on "Link existing users" for that login method so that they keep their old user ([how](sso.md#linking)). Users of LDAP, RADIUS or TACACS+ need a login through OIDC or SAML, or a local password from an administrator. Without one of these they cannot log in.

**Local login switched off in AWX.** If `DISABLE_LOCAL_AUTH` is on in your AWX, it stays on in Belfry. Belfry then refuses every password login, and the old login settings are archived, so no login method exists yet. Switch it off before the migration, or run `awx-manage enable_local_authentication --enable` in the task pod. Turning the setting on in Belfry needs one enabled login method, and it does not end the tokens of local users.

A login method also needs a correct site address (the Base URL). Belfry refuses to create or enable one while the address is empty, a placeholder, not https or without a host.

## 4. What is new or better

### 4.1 API and web UI

| What | Status |
|---|---|
| **Run a playbook directly** from a project, without creating a job template first (`POST /api/v2/projects/<id>/launch_playbook/`, module `awx.awx.playbook_launch`, CLI `awx projects launch_playbook`, a "Run playbook" action in the UI). It is a normal job and needs the same permissions as creating a job template. **It is on by default.** Set `ALLOW_DIRECT_PLAYBOOK_LAUNCH` to `false` to turn it off. | {{ status.now_120 }} |
| **Save a direct run as a job template**, for example to schedule it (`POST /api/v2/jobs/<id>/create_job_template/`, module `job_create_template`, CLI `awx jobs create_job_template`, an action on the job page). | {{ status.now_130 }} |
| **Search hosts by facts** with operators in `host_filter` and smart inventories: partial text, lists, missing or present facts, number and version comparisons. The filter also works on the hosts of an inventory or group. An invalid filter answers `400` instead of `500`. | {{ status.now_120 }} |
| **Host overview**: one call (`GET /api/v2/hosts/<id>/overview/`, module `host_overview`, CLI `awx hosts overview`) and one tab in the UI with variables, groups, facts, last job per template and recent jobs. | {{ status.now_120 }} |
| **API explorer** at `/api/v2/docs/` (Swagger UI) and `/api/v2/docs/redoc/`, served by your own instance, for every installation. The OpenAPI 3 schema is at `/api/v2/docs/schema/`. AWX {{ awx.version }} has an explorer only in a development checkout, not in its release images. | {{ status.now_120 }} |
| **Redesigned browsable API** at `/api/`, with dark mode and collapsible JSON. Responses are unchanged. | {{ status.now_120 }} |
| **Deprecated endpoints and fields** are marked in the API schema and in response headers (the old role lists, `object_roles/` and `access_list/` endpoints, the dashboard, the `credential` field of inventory sources). | {{ status.now_131 }} |
| **Fact caching works with newer ansible-core** (2.19 and later), which kept AWX on old versions. | {{ status.now_100 }} |
| **Policy as code** with Open Policy Agent: the field `opa_query_path` on organizations, inventories and job templates and the settings `OPA_*` (category `policyascode`). There is no field for it in the web UI yet. It comes from the upstream development branch. | Code read, not tested by us |
| **Smaller API additions:** `?exclude=artifacts,extra_vars` on job lists, relaunch with `job_type`, the webhook service `bitbucket_dc`, the managed credential type `hcp_terraform`, the lookup `github_app_lookup`, two Vault OIDC lookups (off until `FEATURE_OIDC_WORKLOAD_IDENTITY_ENABLED` is on), a feature flags API, the activity stream records role assignments. Job lists and the host list are faster on large installations. | From the upstream development branch, read in code |
| **Careful retries in the `awx.awx` collection.** The collection of AWX {{ awx.version }} never sends a request again (it has no `max_retries` and `retry_backoff_factor`; `awx_collection/plugins/module_utils/controller_api.py`). Belfry sends a request again after an answer with status 500, 502, 503 or 504, with a growing pause, but only for reads and for changes that give the same result when sent twice. A request that creates or starts something (a launch, a project update, a copy) is **never** sent again: the module stops with a message that says what to check. Before 1.4.3, Belfry also sent those again, which could start work twice. With `max_retries: 0` nothing is sent again, as in AWX. The module `inventory` reports no change, and sends no request, when nothing changes, also in check mode. | {{ status.now_143 }} |

### 4.2 Supply chain and security

| What | AWX {{ awx.version }} | Belfry |
|---|---|---|
| Signed build provenance and an SBOM (software bill of materials) for every image | No | Yes, {{ status.now_100 }}. See [verifying images](verify-images.md). |
| Vulnerability scans | Not published | Every release lists its scan result. The comparison page scans the AWX and Belfry images every day. Every week the released images are scanned, and a tracking issue is opened when a critical or high vulnerability has a fix. The `:main` images are rebuilt every week to pick up operating system fixes. Released images are rebuilt only by a new release. A build fails when the image gets new vulnerabilities. |
| Known vulnerabilities in the main image at release 1.0.0 | 110, of which 6 critical | 0 critical, 0 high |
| Images and sources | `quay.io` and Ansible Galaxy | `ghcr.io/belfry-project` for amd64 and arm64, GitHub Releases for the `awx.awx` collection and `awxkit`. Allow-list this registry in air-gapped setups. |
| Network policies | None | The operator creates them ([section 5.5](#55-kubernetes-operator-and-helm-chart)). |

### 4.3 Supported software

| Part | AWX {{ awx.version }} | Belfry | Status |
|---|---|---|---|
| Base operating system | CentOS Stream 9 | AlmaLinux 10 | {{ status.now_110 }} |
| Application Python | 3.11 | 3.14 | {{ status.now_110 }} |
| Django and Django REST framework | Django 4.2, Django REST framework 3.15.1 | Django 5.2 (long-term support) and Django REST framework 3.18 | {{ status.now_100 }} |
| Background task service | The AWX dispatcher (`run_dispatcher`) | The `dispatcherd` library (`awx-manage dispatcherd`) | From the upstream development branch |
| Managed database | PostgreSQL 15 (operator 2.19.1) | PostgreSQL 18 | {{ status.now_110 }} |
| Execution environment ansible-core | {{ awx.ansible_core }} | {{ release.ansible_core }} | {{ status.now_100 }} |
| Redis | 7 | 8.10 | {{ status.now_100 }} |
| Web UI build | Node.js 16 | Node.js 24 | {{ status.now_100 }} |

The reasons are on the [comparison page](https://belfry-project.github.io/) and in the [FAQ](faq.md#why-almalinux).

## 5. What works differently

Most of these items show up only in some setups. Read the table and mark the rows that apply to you. "Effect" says how much it can matter. Where a row says "from the code", we read both sides in the source and did not run it.

### 5.1 Execution environment and playbooks

| What changes | Effect | What to do |
|---|---|---|
| **ansible-core {{ awx.ansible_core }} becomes {{ release.ansible_core }}.** Templating was reworked and old, deprecated features were removed. Newer ansible-core also drops support for very old Python versions on the managed hosts. | High | Test your playbooks on belfry-ee before you migrate. A job template can keep using the old AWX execution environment if it must. |
| **Python 3.9 becomes 3.14** in the execution environment. Some Python libraries may not have a version for 3.14. The build is green, but each library has not been tested at run time. The system `python3` of the image is still 3.12 (from the image layers). | Medium | Test jobs that use Kerberos, WinRM or network device libraries. |
| **Base image: CentOS Stream 9 becomes AlmaLinux 10.** Custom environments built `FROM` the AWX image and using packages that exist only for EL9 break. | Medium | Rebuild custom environments on `belfry-ee` and test. |
| **Collections have new major versions.** Belfry installs the 12 collections of AWX plus `awx.awx`, and `vmware.vmware` comes with `community.vmware` 7 (14 in total). Eight collections have a new major version, so modules and parameters were renamed or removed: `amazon.aws` 8.0.1 to 12.1.0, `ansible.posix` 1.5.4 to 2.2.2, `ansible.windows` 2.4.0 to 3.9.2, `azure.azcollection` 2.6.0 to 4.2.0, `community.vmware` 4.4.0 to 7.0.0, `kubernetes.core` 4.0.0 to 6.6.0, `kubevirt.core` 1.4.0 to 2.3.0 and `theforeman.foreman` 4.0.0 to 6.0.0. The other four (`google.cloud`, `openstack.cloud`, `ovirt.ovirt`, `redhatinsights.insights`) have minor updates. Versions are pinned. | High for users of these collections | Read the changelogs of the collections you use. Test the playbooks. Or keep the old execution environment for those templates. |
| **Python libraries in the execution environment moved up.** The VMware SDK `vsphere-automation-sdk` is replaced by `vcf-sdk`, `pyVmomi` goes from 8 to 9, `urllib3` from 1.26 to 2.8, `paramiko` from 3.4 to 5.1, the `kubernetes` library from 30 to 37 and `openstacksdk` from 3 to 4. `uamqp`, `adal` and `pendulum` are gone, `pandas` and `numpy` are new. | Medium for custom modules and scripts that import these libraries | Test scripts that import them. Install what you need in your own execution environment. |
| **`awx.awx` collection comes from the Belfry release**, not from Ansible Galaxy. Galaxy only has the 24.6.1 version. It needs ansible-core 2.15 or newer on the control node. The execution environment 1.4.1 contains `awx.awx` and `awxkit` 1.3.1: they are pinned when it is built. The `awx` CLI of Belfry needs Python 3.11 or newer (AWX {{ awx.version }}: 3.8 or newer). | Medium | Install the collection from the release tarball in your `requirements.yml`. Install `awxkit` from the release, not from PyPI. |
| **The default execution environment is a different image.** `quay.io/ansible/awx-ee` becomes `ghcr.io/belfry-project/belfry-ee`. The managed `AWX EE (latest)` points to the Belfry image of the same release and no longer floats to a newer one by itself. An execution environment that you registered with a Quay image keeps that image. The image is larger (about 760 MB compressed against about 450 MB, counted from the layers). | Medium for air-gapped sites, Low otherwise | Allow-list `ghcr.io/belfry-project`. Check which execution environment each template uses. |
| **Credential variables:** the `AAP_*` names (`AAP_HOSTNAME`, `AAP_USERNAME`, `AAP_PASSWORD`, `AAP_TOKEN`, `AAP_VALIDATE_CERTS`, `AAP_REQUEST_TIMEOUT`) are added to the Red Hat Ansible Automation Platform credential type. The old `CONTROLLER_*` and `TOWER_*` names stay. | None | Nothing. The collection accepts both. |
| **Jobs with podman (not Kubernetes):** the default job network is now `pasta`. | Low | Install the `passt` package on those hosts. |
| **Survey questions that are not required, have an empty default and are not answered** are no longer passed to the job as a variable with an empty value (from the code). | Medium for playbooks that test `var is defined` | Check playbooks that rely on an empty survey variable. |
| **A project update installs collections and roles again only when `requirements.yml` changed, or when something else that decides what is installed changed** (from the code). AWX {{ awx.version }} installs them at every update (`awx/playbooks/project_update.yml`). A collection that changes upstream while the file stays the same is not fetched again by a normal update. Since 1.4.3 the update also installs again when collections or roles are turned on later (`AWX_COLLECTIONS_ENABLED`, `AWX_ROLES_ENABLED`) or when the Galaxy credentials of the organization change. Before, nothing was installed until the file changed. | Medium | Pin versions in `requirements.yml`, or change the file to force an update. {{ status.now_143 }} |
| **The default of a multiselect survey question is used** when a schedule, a workflow step or the API starts the job. AWX {{ awx.version }} drops it as an invalid list (`awx/main/models/mixins.py`, the check of a list answer), so the variable is not set. | Medium for playbooks that need that variable | Check schedules and workflows of templates with a multiselect question: jobs now get the variable. {{ status.now_143 }} |
| **A project update fails when the branch, tag or commit is gone** at the remote, with a message. AWX {{ awx.version }} used the old copy and showed `successful` (`awx/playbooks/project_update.yml`: no check after the git step). | Medium | Check projects that point at a deleted branch or tag. {{ status.now_143 }} |
| **Links in notifications and in the API field `url` of jobs** have no `#` any more: `/jobs/playbook/N` instead of `/#/jobs/playbook/N`, and system jobs are at `/jobs/management/N`. | Low | Change bookmarks, and scripts that build links. |

### 5.2 Data and permissions

| What changes | Effect | What to do |
|---|---|---|
| **Names must be unique.** AWX {{ awx.version }} allowed two job templates, projects or workflow job templates with the same name in one organization. Belfry does not. The migration keeps the oldest and renames the others `name_dup1`, `name_dup2`, and so on. | Medium | Find duplicates before you migrate (the migration guide has a query). Fix them by hand if the names matter to scripts. |
| **Nested teams are flattened once.** AWX allowed a team inside another team. Belfry has no teams of teams. The migration gives the members of the inner team direct membership of the outer team, **one time**. Later changes to the inner team do not follow. | Medium | List teams that contain teams. Check the memberships afterwards. |
| **Organization administrators are visible to members.** Everyone who may view an organization, for example its members, can see its administrators. In AWX they could see only its members. Our migration tests show this difference each time. | Low | Tell your teams if this matters. |
| **The System Auditor role is called Platform Auditor.** The migration converts it (since 1.3.3, also for installations that already migrated). Before 1.3.3 the migration did not convert it, so system auditors could not see everything. | **High** for sites with auditors on an old version | Use 1.4.1 or newer. Afterwards check who is an auditor. |
| **Roles use role definitions** in the UI and the API. The endpoints `roles/<id>/children/` and `roles/<id>/parents/` are removed. New managed role definitions exist, for example Organization Execute and Organization Approval. | Medium | If you script role changes, test them. |
| **The old role lists** such as `object_roles/` and `access_list/` still work, but are marked deprecated. | Low | Plan to move to role definitions. |
| **Copying a credential** is allowed for users who administer the credential and its organization. In AWX {{ awx.version }} only superusers could copy one (from the code). A credential without an organization can still be copied only by superusers. | Low | Nothing. |
| **Inventory sources keep a history of group variables.** A variable that a source removed stays removed, and an old source does not bring it back (from the code). | Medium for several sources that write the same variable | Check group variables after the first sync. |
| **A hosts list filter on `last_job_host_summary__failed`** accepts only the value `True` (and `not__` with `True`). Other values answer `400`. | Low | Check scripts that filter hosts by their last job result. |
| **Small fixes in inventories and facts** (AWX {{ awx.version }} has the same problems, read in the code). An inventory import no longer fails when hosts with an instance ID swap names, has an empty description, or has groups in a circle (`inventory_import.py`: hosts are renamed one by one, so the second host fails and every next import fails too). An inventory that feeds a constructed inventory cannot be deleted (409) while a job on the constructed inventory waits or runs. Older facts of a long job no longer replace newer facts of a job that ended earlier (`awx/main/tasks/facts.py`: the last job to end wins). The clean-up of old jobs (`cleanup_jobs`) no longer drops the output of newer jobs in the hour of the cut-off. | Low | Nothing. {{ status.now_143 }} |
| **The password rules** (`LOCAL_PASSWORD_MIN_LENGTH`, `_DIGITS`, `_UPPER`, `_SPECIAL`) apply when a local password is set. | Low | Set them if you need them. |

### 5.3 API, command line and commands

| What changes | Effect | What to do |
|---|---|---|
| **About 20 API URLs are removed** (counted with Django's URL resolver, without the routes of the shared library, which we read by hand): `/api/o/*`, `/api/v2/applications/` and its sub-paths, `/api/v2/organizations/<id>/applications/`, `/api/v2/users/<id>/applications/`, `/api/v2/users/<id>/authorized_tokens/`, `/api/v2/tokens/<id>/activity_stream/`, `/api/v2/auth/`, `/api/v2/roles/<id>/parents/` and `children/`, and the old `/sso/` login routes. The shape of job, project, inventory, schedule, workflow and notification objects is the same. New URLs: the three of section 4.1, `/api/v2/authenticators/` and its maps, the API explorer, feature flags, and role access endpoints. | Medium for token users | Search your scripts for `/tokens/`, `/applications/`, `/api/o/` and `/api/v2/auth/`. |
| **Settings in the API:** the setting categories `ldap`, `saml`, `radius`, `tacacsplus`, `oidc`, `github*`, `azuread-oauth2` and `google-oauth2` are gone, `policyascode` is new. `OAUTH2_PROVIDER` is replaced by `API_TOKEN_EXPIRE_SECONDS`. About 25 settings are new (for example `ALLOW_DIRECT_PLAYBOOK_LAUNCH`, `NOTIFICATION_IP_ALLOW_LIST`, `CREDENTIAL_LOOKUP_AMBIENT_AUTH_ALLOW_LIST`, `OPA_*`, `RECEPTOR_KEEP_WORK_ON_ERROR`, `INCLUDE_DEPRECATED_AWX_VAR_PREFIX`, the Candlepin and subscription client settings). `GET /api/v2/config/` no longer has the keys `ui_next` and `user_ldap_fields`. Text that you write into a setting is checked and may be refused with `400`. The `LOG_AGGREGATOR_LOGGERS` default includes `job_lifecycle`. | Low to Medium | Check scripts that read or write settings. Compare the default of `LOG_AGGREGATOR_LOGGERS` if you send logs to a collector. |
| **The API explorer pages `/api/swagger/` and `/api/redoc/`** exist in AWX {{ awx.version }} only in a development checkout, not in the release images. Belfry has `/api/v2/docs/` in every installation. | None | Nothing. |
| **Clearer error messages.** Copying an object to a name that exists answers with a message under `name` ("This name is already in use by another ..."), not with the text of the database. The test of an external credential names a required field that has no value (AWX {{ awx.version }}: only `KeyError`). The status code stays `400`. | Low | Check scripts that read the text of these errors. {{ status.now_142 }} |
| **Job output in the text formats and downloads shows backslashes and tabs as they are** (`?format=txt`, `txt_download`, `ansi`). AWX {{ awx.version }} shows `C:\temp` as `C:\\temp` and a tab as the two characters `\t`, because it reads the output with a text copy and only undoes the line ends (`awx/main/models/unified_jobs.py`; reasoned from the code, not run). | Medium for scripts that read this output | Stop removing the extra backslashes in scripts and log parsers. {{ status.now_143 }} |
| **Copying an inventory, workflow or credential answers `503` ("try again in a moment")** when no task pod answers, for example right after a restart. Nothing is created then. AWX {{ awx.version }} answers 201 and the copy can stay empty (`awx/api/generics.py`: the copy of the related objects goes in a message that nobody may receive). | Low | Repeat the copy after a 503. {{ status.now_143 }} |
| **Downloading the output of a large job** no longer needs memory for the whole file in the web pod. The output is sent in parts. In AWX {{ awx.version }} the web process holds all of it in memory (from the code). The setting `LOCAL_STDOUT_EXPIRE_TIME` is gone, because no files stay behind. | Medium if you download large outputs | Remove `LOCAL_STDOUT_EXPIRE_TIME` from your extra settings. {{ status.now_142 }} |
| **The subscription API changed.** `POST /api/v2/config/attach/` takes `subscription_id` instead of `pool_id`. The module `awx.awx.license` has `subscription_id` too. | Medium for scripts that attach subscriptions | Change those scripts. |
| **The `awx` CLI** logs in with a token again ({{ status.tokens }}): `awx login`, `--conf.token`, `CONTROLLER_OAUTH_TOKEN`. The commands for `applications`, `tokens` and `settings ldap`, `saml`, `github` and the like are gone. A canceled job ends `--monitor` and `--wait` with exit code 2. In 1.4.3: `--monitor` prints all output in order (AWX {{ awx.version }} loses output when a job makes more than one page of events between two polls); when `--action-timeout` ends the wait, the command says so and exits with code **3** (AWX: 0); an option that does not exist is an error in `list` commands (exit code 2) and a warning in other commands (AWX ignores it without a word, so `--name__startswith` gives an unfiltered list in AWX); filters such as `--name__startswith` work. | Low | See [API tokens](api-tokens.md). Username and password still work. Test scripts that read the exit code. {{ status.now_143 }} |
| **Management commands.** Removed: `cleanup_tokens` (now `cleanup_expired_tokens`), `dump_auth_config`, `graph_jobs`. Changed: `create_oauth2_token` has `--scope` and `--description` and makes a token for a service account (see [API tokens](api-tokens.md#service-accounts)), `revoke_oauth2_tokens` has no `--all`, `run_dispatcher` has no `--reload` and `--schedule` and is a wrapper of the new `dispatcherd`, `regenerate_secret_key` also covers login methods (and in 1.4.3 it has the options `--dry-run` and `--repair-only`, see the next row). New: `dispatcherd`, `dispatcherctl`, `list_ambient_credentials`, `candlepin_cert`, `create_host_summary_index`, `set_indirect_node_counting`, and `migrate`, which repairs the migration history of databases from AWX. The default schedule and job "Cleanup Expired OAuth 2 Tokens" are not created, and a new task removes expired tokens every 6 hours. | Low | Check your runbooks and cron jobs. |
| **Removed options and modules:** the `awx.awx` modules `application` and `token`, the option `applications` of `awx export` (`awx import` silently ignores an `applications` key in an AWX export). | Low | Remove them from playbooks. |
| **Changing the secret key covers all saved values** (`awx-manage regenerate_secret_key`). The command of AWX {{ awx.version }} re-encrypts credentials, notification templates, start arguments, settings and the password answers in templates and jobs, but **not** the password answers saved in schedules, in workflow steps and in saved launch settings (`awx/main/management/commands/regenerate_secret_key.py`). It also encrypts the text `ASK` of "Prompt on launch" like a password, so credentials lose that setting. Afterwards such a schedule starts no jobs, and one workflow step with such an answer can stop the workflow manager for all workflows (read in the code and tested on a copy). Belfry 1.4.3 covers these values and keeps "Prompt on launch". It checks first (`--dry-run`), stops without any change and names the objects when a value cannot be read, and can repair damage of an older run (`--repair-only` with `TOWER_OLD_SECRET_KEY`). These options do not exist in AWX. | **High** if you change the key and have saved password answers | See [Change the secret key](secret-key.md). {{ status.now_143 }} |
| **`awx export` and `awx import`.** The export of AWX {{ awx.version }} leaves out the roles of users and teams (the endpoints are marked deprecated, and awxkit treats such endpoints as absent). Belfry 1.4.3 includes them; roles that come from a custom role definition cannot be exported, and the command says how many there are. The import goes on after an error in one object (AWX stops at the first error that it does not catch), names the object, and ends with an exit code that says that something failed. A survey with a password question is imported without the default of that question, with a warning. New users are created with a random password that is not shown, with a warning (AWX does not create users that are not there yet, so their roles are missing too). Shared labels, credentials of teams and schedules of inventory sources are imported, and a manual project does not wait 5 minutes. | Medium for scripts that move objects | Set passwords or use single sign-on for imported users. {{ status.now_143 }} |
| **Metrics:** `/api/v2/metrics/` has new dispatcher metrics from `dispatcherd` and drops the old dispatcher pool metrics (`dispatcher_availability`, `dispatcher_pool_*`). `awx_license_expiry` is new. | Medium for dashboards and alerts | Update dashboards that use the old names. |
| **Where settings show in the UI:** see [section 5.4](#54-the-web-ui). | Low | Use the API for the settings that the UI hides. |

### 5.4 The web UI

Belfry's UI is not a port of the AWX {{ awx.version }} UI. AWX {{ awx.version }} ships the older React 17 and PatternFly 4 UI. Belfry uses the newer UI of the AWX development branch (React 18, PatternFly 5). Almost every AWX screen has a counterpart, but the menu is organised differently and these differ:

| What changes | Effect | Status |
|---|---|---|
| **New menu.** AWX has five groups (Views, Resources, Access, Administration, Settings). Belfry has ten entries: Overview, Jobs, Templates, Schedules, Projects, Infrastructure, Analytics, Administration, Access Management and Settings. Every item moved. The home page is an **Overview** with cards and charts, not the old dashboard. | Medium for training | - |
| **Menu entries for Notifiers, Management Jobs and Login methods** are shown to superusers only. Organization administrators and notification administrators do not see the Notifiers entry (from the code; the API rights are unchanged). | Medium | - |
| **Analytics menu.** Host Metrics and Subscription Usage are always in it for superusers and system auditors. In AWX {{ awx.version }} they are shown only when `SUBSCRIPTION_USAGE_MODEL` is `unique_managed_hosts`. The Automation Calculator report of the newer UI needs Red Hat Automation Analytics, so Belfry does not show it. | Low | {{ status.now_141 }} |
| **Custom login banner and logo** (`CUSTOM_LOGIN_INFO`, `CUSTOM_LOGO`) are no longer shown on the login screen, and the UI hides both settings. The settings still exist in the API. | Medium for sites that show a legal notice at login | - |
| **Hidden settings in the UI:** `MAX_UI_JOB_EVENTS`, `UI_LIVE_UPDATES_ENABLED`, `BULK_JOB_MAX_LAUNCH`, `BULK_HOST_MAX_CREATE`, `BULK_HOST_MAX_DELETE`, `CUSTOM_LOGIN_INFO` and `CUSTOM_LOGO`. The UI builds its settings forms from the API. | Low | Use the API for them. |
| **Missing screens and functions:** the Applications screen, the `/metrics` page, the subscription wizard and page, the "Recent Templates" list on the home page, the "Advanced" search of the job output (free filter on event fields), the warning dialog before a session expires, and the field `max_hosts` of an organization. | Low to Medium | Use the API where one exists. |
| **Lists** show 10 rows per page by default (AWX: 20, and 5 in sub-lists). The choice is saved in the browser. There are user preferences for theme, table layout, date format and refresh interval. The help links open the AWX documentation. | None | - |
| **Editing a workflow step saves only what you changed.** The editor of AWX {{ awx.version }} writes all values of the form into the step at every edit, so a later change of the template does not reach the step any more (`awx/ui/src/screens/Template/WorkflowJobTemplateVisualizer`, read in the code). In Belfry a value that you do not change keeps following the template. When you **add** a step, both copy the values of the template that the form shows (only for prompts that the template asks for). A limit, branch or tag list that you empty is saved as empty: the job then runs without it, also when the template has one. | Medium if you change templates that workflows use | Steps that come from AWX keep the values that are saved in them, so they run as before. {{ status.now_143 }} |
| **Inventory file of an inventory source from a project.** The list also has YAML inventories (`.yml` and `.yaml` files that look like an inventory) and at most 200 files. AWX {{ awx.version }} lists no YAML files unless they are executable, and about 50 files (`awx/main/utils/ansible.py`, `awx/main/models/projects.py`). In both you can type a path that is not in the list. In Belfry, write the path from the root of the project, without a `/` at the start (`/` alone means the root). | **Medium** if a source has an absolute path | Change absolute paths to the path from the root of the project. {{ status.now_143 }} |
| The organization tab **Teams Access** shows role assignments (in AWX the tab is called Access). The tab **Teams** shows the teams of the organization. | None | {{ status.now_141 }} |

Gaps of Belfry 1.4.0 that 1.4.1 closes, so that the UI does what the AWX {{ awx.version }} UI does: **Galaxy credentials** can be set and ordered in the organization form ({{ status.ui_galaxy }}), the notifier form has the **AWS SNS** type ({{ status.ui_sns }}), the form of an inventory source from a project has the **branch, tag or commit** field ({{ status.ui_branch }}), and organizations have a **Teams** tab ({{ status.ui_teams }}). The field `opa_query_path` (policy as code) has no form field.

### 5.5 Kubernetes operator and Helm chart

| What changes | Effect | What to do |
|---|---|---|
| **Managed PostgreSQL moves from 15 to 18.** The operator copies the data to a new volume. The size of the new volume is `postgres_storage_requirements` (the size of the old volume is not taken over). Belfry is **unavailable** during the copy. The old volume stays until you delete it. External databases are not touched. | High | Plan downtime and disk space. See [upgrading](upgrade.md#postgresql-18). |
| **Names of the managed database change with its version.** The StatefulSet and Service `<instance>-postgres-15` become `<instance>-postgres-18`, with the pod, the volume claim and the instance label. The migration Job is named `<instance>-migration-<hash>` instead of by version. | Medium for monitoring, backup scripts and dashboards | Search your scripts and alerts for `postgres-15`. |
| **Images come from another place.** The operator, application and execution environment come from `ghcr.io/belfry-project` instead of `quay.io/ansible`. The `init-projects` container uses `quay.io/almalinuxorg/10-minimal` instead of `quay.io/centos/centos:stream9`. Belfry images are built for amd64 and arm64. | Medium for air-gapped sites and allow-listed registries | Mirror or allow the new images. |
| **Helm chart name:** `awx-operator` becomes `belfry-operator`. The chart comes from `https://belfry-project.github.io/helm-charts` and its version is the Belfry version (1.4.1; the AWX chart is at 3.2.1). Resource names such as `awx-operator-*` stay. The default of `AWX.postgres.port` is 5432 (AWX chart: 5678). The operator asks for a higher memory limit (4000Mi, AWX chart: 960Mi, from the chart). | Medium | Follow the migration guide for your route. Update quotas. |
| **New fields in the CRDs** (no field is removed, no default changed). `AWX`: for example `idle_deployment`, `public_base_url` and `postgres_extra_settings`. `AWXBackup`: `create_backup_pvc`. `AWXRestore`: `confirm_overwrite_external_database` and `postgres_skip_data`. Status fields `restorePostgres`, `restoreDatabase` and `conditions[].message` are new, and since 1.4.3 `waitingForRestore` (`AWX`), `backupWarnings` (`AWXBackup`) and `instanceIdle` (`AWXRestore`). The option `web_automount_service_account_token` is new in 1.4.2. About 50 role defaults are new or changed. | Low | Read the CRD of your release. |
| **Image fields must come in pairs.** `image` and `image_version` (and the same for Redis, PostgreSQL and metrics-utility images) must be set together. The API server of Kubernetes refuses the resource otherwise (a validation rule in the CRD). `AWXBackup` and `AWXRestore` have the rule for the PostgreSQL image. | Low | Check your `AWX` resource. |
| **Network policies are always created.** There is no switch. The task pod accepts no incoming traffic, the managed database accepts only the operator's own pods, and the web pod accepts port 8052 (and 8053 with a passthrough route). With a CNI that enforces them, extra sidecars on other ports, exporters or other namespaces can be blocked. | Medium | Test monitoring and sidecars. |
| **Proxy settings of the operator are passed on.** The variables `HTTP_PROXY`, `HTTPS_PROXY` and `NO_PROXY` of the operator pod are put in a ConfigMap `<instance>-proxy-env` for the pods when the `AWX` resource sets none (from the code). | Medium for clusters with a proxy on the operator | Check the effect on traffic of the pods. |
| **Web requests:** nginx answers a 502 or 504 of the application with a JSON `503`, and uWSGI stops a request after 115 seconds (nginx: 120). The default database connection has a connect timeout of 10 seconds and TCP keepalives. Redis closes idle clients after 300 seconds. | Low | Check clients that depend on the old error pages. |
| **Operator metrics** are served by the operator itself over HTTPS with authentication. The `kube-rbac-proxy` sidecar is gone. The operator asks for more memory. Known problem in 1.4.1 and older: the metrics Service has a selector that matches no pod, so a ServiceMonitor finds nothing. Until 1.4.2, use a PodMonitor or a Service of your own with the selector `control-plane: controller-manager`. Fixed: {{ status.now_142 }}. | Medium if you monitor the operator | Update your ServiceMonitors and quotas. |
| **CRDs are not upgraded by Helm.** As in AWX, they sit in `crds/`. | Medium | Apply the new CRDs by hand. |
| **`ldap_*` fields** of the `AWX` resource do nothing, because Belfry has no LDAP login. In 1.4.1 and older, `ldap_cacert_secret` keeps the pods from starting. In 1.4.2 the pods start, and the status of the resource says that the field is ignored ({{ status.now_142 }}). | High on 1.4.1 and older if you use `ldap_cacert_secret` | Remove these fields before you migrate. |
| **Values in a custom resource are used as text.** In Belfry 1.4.0 and newer a value in an `AWX`, `AWXBackup`, `AWXRestore` or `AWXMeshIngress` resource is not evaluated as a template: double curly braces stay as they are. | Low, high if you wrote templates there | Replace templates in these resources with the real values. |
| **Secrets are created with server-side apply** (1.4.0 and newer). Belfry removes the `last-applied-configuration` annotation from the Secrets it created. | Low | Nothing. |
| **A restore does not overwrite an external database that already has AWX data** (1.4.0 and newer). The AWX operator replaced the data without a question. Belfry stops with a message on the `AWXRestore` and changes nothing. | Medium if you script restores | To replace the data on purpose, set `confirm_overwrite_external_database: true`. See [Backup and restore](backup-restore.md). |
| **Restore into the managed database drops and creates it first**, and a restore into an external database checks the rights for `force_drop_db` before it drops anything. A failed restore shows the exit code and the last error lines. The AWX operator drops first and hides the error output. In 1.4.3 a failed backup does the same: it removes its unfinished directory and shows the last lines of the error, without the password (AWX operator: the half written directory stays and the error is hidden). A restore into a new name does not leave empty Secrets behind. | Medium | See [Backup and restore](backup-restore.md). |
| **Backups between the operators.** The backup layout is the same. Belfry uses `pg_dump` 18, so a Belfry backup is probably not readable by the AWX operator (reasoned, not tested). A backup of the AWX operator 2.19.1 restores in Belfry. | Medium if you want a way back with backups | Keep your AWX backups. Going back is done with the untouched old database. |
| **An upgrade with an external database stops the old pods before the database migration** (1.4.0 and newer). The AWX operator let them run on a database that was being changed. | Medium: Belfry is unavailable during the migration | Plan a maintenance window. See [upgrading](upgrade.md#upgrade-140). |
| **Your data is harder to delete by accident** (1.4.0 and newer). `helm uninstall` keeps the `AWX` resource and three Secrets, a plain reinstall is refused, and Argo CD does not prune the CRDs. | Low | To remove everything on purpose, see [Uninstall](uninstall.md). |
| **Backups work on Azure Disk and other block storage** (1.4.1 and newer). An `AWXBackup` of the AWX operator fails there with "Permission denied", because the backup pod may not write to a volume that belongs to root. Azure Disk is the default storage class of AKS. | **High if you rely on `AWXBackup`** | Check on your AWX that each `AWXBackup` has a `backupDirectory` in its status. If not, you have no backup of the Secrets: save at least the [secret key](secret-key.md) yourself. A dump of the database alone is not enough, because the credentials in it cannot be read without that key. |
| **Every backup has its own directory.** The name of the directory has the unique id of the `AWXBackup` in it. With the AWX operator, two backups that start in the same second write into the same directory (from the code). | Low | Check scripts that build the name of the directory from the time. Restores of older backups work as before. {{ status.now_142 }} |
| **Deleting a namespace with an `AWXBackup`** no longer waits for the operator, unless `clean_backup_on_delete` is on. With the AWX operator the namespace can stay in `Terminating` when the operator is deleted at the same time (from the code). | Low | Nothing. {{ status.now_142 }} |
| **The operator decides whether cookies need https** (`session_cookie_secure` and `csrf_cookie_secure` have the new value `auto`, which is the default). Cookies are sent over https only when the resource shows that every way in uses https: a route, or an ingress with a TLS secret for every host. The status of the `AWX` resource shows the result and the reason. A value that you set yourself always wins. | Medium if users open the same address over plain http | Use https. Set `false` if some users must log in over http. If TLS ends in front of the ingress, set `true` yourself. {{ status.now_142 }} |
| **Database, LDAP and websocket secrets can hold any character** (1.4.1 and newer). With the AWX operator, a double quote or a backslash in the password keeps the pods from starting. | Low | Nothing. |
| **Backups and restores are more complete and clearer** (1.4.3; the AWX operator 2.19.1 behaves the other way, read in the code). (1) An `AWX` resource does not start while an `AWXRestore` of its instance is not complete, also when it failed, and `status.waitingForRestore` says which one (deleting the failed `AWXRestore` ends the wait); the AWX operator waits up to 24 hours without a message. (2) When a restore fails before it changed the database, the instance runs again; when the database may be half restored it stays idle and `status.instanceIdle` says what to do. (3) A backup works when no task pod runs (the AWX operator fails at `precreate_partitions`; workaround `precreate_partition_hours: 0`) and contains the image pull secrets that the `AWX` resource names (the AWX operator looks at a variable of the backup role, not at the resource; a missing Secret makes its backup fail, here it is a warning in `status.backupWarnings`). (4) Secrets are restored byte for byte, also with a line break at the end or leading spaces. (5) After a restore into an existing instance the migration runs again (the AWX operator keeps the finished migration Job, named by version, so it does not). (6) Backups and restores end when the database does not answer. | Low to Medium | See [Backup and restore](backup-restore.md). {{ status.now_143 }} |
| **The chart keeps every value of a Secret as typed** (1.4.3). The chart of AWX writes a user name or password into a Secret without quotes, so a value with `#`, `: ` or `{` can be cut off or changed without an error, and a pull credential with a quote or backslash gives invalid JSON. Belfry quotes the values. A value in your values file that is a number or `true`/`false` without quotes (`0123`, `12345678`) is changed by Helm, so the chart **stops with a message** that names the value. | Medium if a password has special characters | Put such values in quotes, or use `--set-string`. {{ status.now_143 }} |
| **Smaller operator fixes** (from the code; the AWX operator 2.19.1 behaves the other way): with zero web replicas the first reconcile does not wait 5 minutes for a web pod; deleting an `AWXMeshIngress` whose instance is gone does not hang; the migration Job is tied to the database, so a new database behind the same instance gets a migration. | Low | Nothing. |
| **No OperatorHub (OLM) bundle** is published. | Low | Use kustomize or Helm. |

### 5.6 High availability and long database outages

Belfry runs like AWX on several nodes, and we tested it on three nodes (Belfry 1.3.2, k3s, two web and two task pods).

| What we saw | What to do |
|---|---|
| **No downtime when a node fails, if the ingress runs on several nodes.** Clients that used the other nodes saw no failed request. Jobs that ran on the lost node ended as `error` or `failed` after 2 to 8 minutes. None stayed running. Single-node ingress (the k3s default is one Traefik pod) caused 6 minutes of downtime. | Run your ingress controller and cluster DNS with replicas on several nodes. Spread the web and task pods over nodes. |
| **The built-in (managed) database is a single point of failure.** If its node is lost, the whole UI and API are down until the node returns. | For production use an external, highly available PostgreSQL (see [planning](planning.md)). Back up regularly. |
| **After a long database outage** AWX {{ awx.version }} keeps database events for about 3 minutes, retries the update of a job on the same connection for about 40 seconds, and only reaps running jobs as failed later (from the code). Belfry {{ status.stuck_jobs }}: a job that ends while the database is away keeps the status that the worker reported, and its explanation says that the database was not available. It never becomes `successful` by mistake, and the last lines of the output and the host summary are kept. Job events are kept for up to 30 minutes (`JOB_EVENT_DB_OUTAGE_TOLERANCE`) and saved when the database is back. The operator also sets connection timeouts and keepalives, so a dead connection is dropped quickly. | Test with a planned database restart. |

### Workflows, schedules and jobs (1.4.3) { #workflows-schedules-jobs }

| What changes | Effect | What to do |
|---|---|---|
| **A step that waits for all parents counts a parent that ended in `error` or `canceled`, or whose template was deleted, as failed.** AWX {{ awx.version }} looks only at `successful` and `failed` parents (`awx/main/scheduler/dag_workflow.py`), so such a parent is skipped and the step behind it can run although a parent did not succeed. This is what the AWX documentation of workflows says should happen. | Medium for workflows with convergence "all" | Check these workflows. {{ status.now_143 }} |
| **One step that cannot be made does not stop other workflows.** In AWX {{ awx.version }} a step whose job cannot be created raises an error in the workflow manager (no `try` around it, `awx/main/scheduler/task_manager.py`), and this repeats for all running workflows. In Belfry the step ends as failed with a reason. | Low | Nothing. {{ status.now_143 }} |
| **Schedules:** a rule that can never match a date (30 February) is refused with a message, rule checks (`COUNT` up to 999 and others) also hold in lower case, and a very frequent rule with a far end date no longer slows saves and other schedules. AWX {{ awx.version }} accepts all of them (`awx/api/serializers.py`; `get_end_date` walks every occurrence). A schedule that is already saved is not touched. | Low | Fix such rules when you edit them. {{ status.now_143 }} |
| **An hourly schedule skips one hour at the end of summer time.** Same in AWX {{ awx.version }}. A schedule in UTC does not have it. | Low | Use UTC for hourly schedules. |
| **A NUL character in job data no longer keeps a job from its final status.** AWX {{ awx.version }} retries the update for about 30 seconds and then fails (`awx/main/utils/update_model.py`), so the job stays `running` until the next restart. | Low | Nothing. {{ status.now_143 }} |
| **Work that is lost in a restart is done after all:** an inventory that stays marked for deletion is deleted by a check every 5 minutes (AWX: it stays marked for ever), and the folder of a deleted project is removed later when the first try was lost (only folders whose deletion Belfry recorded; AWX leaves it, `awx/main/tasks/system.py`). | Low | Folders that AWX left before the move stay: remove them by hand. {{ status.now_143 }} |
| **The status that a webhook template sends to the git server cannot hold up job starts.** AWX {{ awx.version }} posts it inside the task manager or the webhook request and waits up to 30 seconds for each post (`awx/main/models/mixins.py`). Belfry posts it in its own task with a limit of 10 seconds. | Medium for webhook templates with a status back to GitHub or GitLab | Nothing. {{ status.now_143 }} |
| **Webhooks:** the same delivery that arrives twice at once starts one job (AWX: two jobs are possible, there is no lock), a signature header in a wrong form gives 403 (AWX: 500), a missing delivery header gives 400 (AWX: probably 500, not run), and a GitHub `ping` gets an answer and starts no job (AWX starts a job). GitLab events are not filtered, as in AWX: turn on only push, tag push and merge request events in GitLab. | Low | Nothing. {{ status.now_143 }} |

### 5.7 Outgoing connections and certificates

| What changes | Effect | What to do |
|---|---|---|
| **Notifications to internal addresses are refused** (Belfry 1.0.0 and newer). Webhook, Mattermost, Rocket.Chat and Grafana notifications are not sent to a host that resolves to a private, loopback or reserved address, or that does not resolve. Link-local addresses (169.254.0.0/16, fe80::/10) are always refused. AWX {{ awx.version }} sent to any address. Since 1.4.1, every address that is not public is refused, including the shared address space `100.64.0.0/10`. The other notification types, the status callbacks of webhook templates and AWS SNS are not checked. IRC and e-mail servers are not checked either. | **High** if you notify internal services | Before you switch, list the destinations, and right after it set the setting `NOTIFICATION_IP_ALLOW_LIST` (Settings, System, Notification Connections Allowed List). Send a test notification. See [Migrating](migrate.md#before-switch). |
| **Mattermost, Rocket.Chat and Grafana notifications do not follow redirects and count only an HTTP 2xx answer as sent.** A webhook follows 301, 302, 303, 307 and 308 (AWX: only 301 and 307), checks each target against the list, and drops credentials and custom headers when the host changes. | Low | If a destination answers with a redirect, use its final address. |
| **A notification cannot hold up your jobs.** AWX {{ awx.version }} waits without a limit when a webhook, Mattermost, Rocket.Chat, Grafana, Twilio or IRC destination accepts the connection and never answers. The background worker stays blocked, and with several of them other work stalls (from the code). Belfry 1.0.0 to 1.4.1 stops the task after 30 minutes. In 1.4.2 a send ends as `failed` after `NOTIFICATION_SEND_TIMEOUT` (default 30 seconds), with the reason. | **High if AWX became slow or stopped working when you used notifications** | Nothing. Raise the setting for a slow destination. {{ status.now_142 }} |
| **An error in a custom notification message does not affect the job.** In AWX {{ awx.version }}, and in Belfry up to 1.4.1, a message template that passes the check when you save it but fails with real job data can end the job with an error. In a message for approvals it keeps all workflows of the instance waiting (tested on Belfry before the fix; AWX has the same code). In 1.4.2 the error is logged and the default message is sent. | Medium if you use custom messages | On 1.4.1 and older, test custom messages with a job that starts, one that succeeds and one that fails. {{ status.now_142 }} |
| **No wait of 5 seconds** for each notification of a job without host results, as AWX {{ awx.version }} has. | Low | Nothing. {{ status.now_142 }} |
| **A notification that got lost is sent after all.** In the first seconds after a restart, a test notification could stay `pending` for ever. In AWX {{ awx.version }} the test then fails with an error 500, or the message is lost (from the code). In 1.4.2 a notification that is still pending after 2 minutes is sent, up to one hour after it was made. | Low | Nothing. {{ status.now_142 }} |
| **An IRC notification that the server does not accept in time** ends as `failed`. In AWX {{ awx.version }} it ended as `successful` with 0 sent. Since 1.4.3 the whole send, also the connect, keeps to `NOTIFICATION_SEND_TIMEOUT` (AWX waits a fixed 60 seconds after it connected, `awx/main/notifications/irc_backend.py`). | Low | Nothing. {{ status.now_142 }} |
| **Notifications that did not arrive are shown as failed** (1.4.3). A webhook message whose body is not valid JSON fails, with the place of the error (AWX {{ awx.version }} sends `{}` and shows `successful`, `awx/main/notifications/webhook_backend.py`); an answer outside 200 to 299 is a failure (AWX shows 302, 303 and 308 answers as `successful` with 0 sent); a notification without recipients is failed (AWX: `successful`, 0 sent, `awx/main/tasks/system.py`). A message lists at most 500 hosts, those that failed first (AWX lists every host, `awx/main/models/jobs.py`); `hosts_left_out` says how many were left out and `host_status_counts` still counts all. | Medium if you use custom webhook messages | Write values from the job with the filter `tojson` and without quotes, see the example in [Troubleshooting](troubleshooting.md#notifications). Set `NOTIFICATION_MAX_HOSTS` (0 lists all) if a script reads the host list. {{ status.now_143 }} |
| **A lookup in an external vault ends after 60 seconds** (`CREDENTIAL_LOOKUP_TIME_LIMIT`, 5 to 600), and a failing lookup names the credential and the field. AWX {{ awx.version }} has no overall limit (`awx/main/credential_plugins/azure_kv.py` sets no timeout); a job waited about 20 minutes for Azure Key Vault (tested on a copy of the code). The field **Cloud Environment** of an Azure Key Vault credential decides where Belfry logs in (AWX always uses the public cloud, `azure_kv.py`). | Low to Medium | Check Azure Key Vault credentials with another cloud: they now log in there. {{ status.now_143 }} |
| **Credentials:** a machine credential with an SSH key from a vault can be edited, and its template opened, while the vault is down (AWX: the save fails, because the key is looked up). A NUL character in a request gives 400 with the field name (AWX: a database error). A credential type with a template that fails or uses too much is refused with the reason. The test of an external credential names missing fields and gives readable reasons. | Low | Nothing. {{ status.now_143 }} |
| **Company certificate authorities are checked strictly.** Python 3.13 and newer refuse a CA certificate without the `keyUsage` extension, or without a subject key identifier. AWX {{ awx.version }} accepted them. | **Medium to high** if you use an internal CA | Check the CA with `openssl x509 -in ca.crt -noout -ext keyUsage,basicConstraints,subjectKeyIdentifier`, and issue it again if needed. See [Migrating](migrate.md#before-switch). Tested: notifications and login providers fail; project syncs over https still work; credential lookups probably fail like notifications (not tested); the PostgreSQL connection (libpq) was not tested. |
| **The client address in production** comes from the header `X-Forwarded-For` (`REMOTE_HOST_HEADERS` is `HTTP_X_FORWARDED_FOR`), not from the socket address. See `TRUSTED_PROXY_HOPS` in [section 5.9](#security-rules). | Medium if the instance is not behind a proxy | Check the address in the activity stream and in the logs after the move. |

### 5.8 Stricter checks and limits

| What changes | Effect | What to do |
|---|---|---|
| **Inventory source paths may not contain `..`.** Creating or changing one fails with `Enter a path that does not include '..' path segments.` An unchanged value on an existing source stays. | Low | Use paths relative to the project root. Since 1.0.0. |
| **Schedules need a positive `INTERVAL`.** A rule with `INTERVAL=0` fails with `INTERVAL must be a positive integer`. | Low | Fix the rule. Since 1.0.0. |
| **Container group pod specs cannot turn on the service account token.** `automountServiceAccountToken: true` fails with `automountServiceAccountToken is not allowed for security reasons`. The pod spec must be valid YAML or JSON. | Low | Remove it. Since 1.0.0. |
| **Setting a webhook credential or an instance group credential needs the use role** on that credential (1.4.0 and newer). Changing the webhook of a job template also needs the use role on its inventory and project, as in AWX. Existing assignments are not removed: review them. | Low | Expect `403` when the use role is missing. |

### 5.9 Checks that Belfry makes { #security-rules }

Belfry 1.4.1 has stricter checks of permissions, credentials and backups. They can change what people see and may do, and which values a backup or restore accepts. The full list is in [Upgrading to 1.4.1](upgrade.md#upgrade-141). Read it also when you come from AWX.

**Do you use HashiCorp Vault with Kubernetes authentication, or Azure Key Vault with a managed identity?** After the move, add the address of the server to the setting `CREDENTIAL_LOOKUP_AMBIENT_AUTH_ALLOW_LIST`. Until then these lookups are refused. See [Security settings](security.md#ambient-identity).

| What changes | Effect | What to do |
|---|---|---|
| **Single sign-on: an `allow` map refuses users who match none, and `is_superuser` maps take the flag away.** Also with `revoke: false`. | Medium | See [maps](sso.md#maps). {{ status.now_141 }} |
| **The client address is the entry that the nearest proxy appended** to `X-Forwarded-For` (`TRUSTED_PROXY_HOPS`, default `1`). Belfry 1.0.0 to 1.4.0 used the first entry, which a client can forge. | Low | With two proxies in a row, set `2`. {{ status.now_141 }} |
| **The `/api/debug/` pages need development mode.** They were open to everybody in 1.0.0 to 1.4.0. | Low | Nothing. {{ status.now_141 }} |

The known limits of 1.4.1, with advice, are on the page [Security](security.md#hardening-notes).

### 5.10 Problems of older Belfry versions

These only matter if you already run Belfry, or test a version that is listed here. Except where a row says otherwise, AWX {{ awx.version }} does not have them (we checked the source), so there is nothing to do when you move from AWX to a version that has the fix.

| Problem | Versions | Fixed in |
|---|---|---|
| Most cloud credential types and external secret lookups did not work (AWS, Azure, Google, VMware, OpenStack, vault and key manager lookups and others). | 1.0.0 to 1.3.2 | {{ status.credtypes }} |
| Password rules `LOCAL_PASSWORD_MIN_*` were not active. | 1.0.0 to 1.3.2 | {{ status.pwrules }} |
| System auditors lost their role when migrating from AWX. | 1.0.0 to 1.3.2 | {{ status.auditor }} |
| Web requests were cut after 10 seconds (AWX {{ awx.version }}: 120 seconds), so slow API calls failed with `503`. Now 120 seconds again. With the annotation `aap.ansible.io/client-request-timeout` on the `AWX` resource you can change the limit. The ingress controller has a limit of its own, often 60 seconds. | 1.0.0 to 1.3.3 | 1.4.0 |
| After a long database outage, jobs could stay "running" for up to an hour and could not be canceled. In 1.4.0 a job that ended while the database was away could show `error` although it succeeded. | 1.0.0 to 1.3.3, and 1.4.0 | {{ status.stuck_jobs }}, and 1.4.1 |
| **Grafana notifications fail** when the template was made through the API or a playbook without `dashboardId` and `panelId`. Until 1.4.2, send both as an empty string. | 1.0.0 to 1.4.1 | 1.4.2 |
| **One job whose saved launch passwords cannot be read stops every job start on that node.** One workflow step that cannot be made stops all workflows. Canceling a workflow could make the task manager run without pause. (AWX {{ awx.version }} reads the saved passwords inside a `try`, so it has the first problem only as "Missing needed fields" for that job.) | 1.4.2 and older | {{ status.now_143 }} |
| An edited schedule showed its old start, and a second edit in the web UI put the old start back. | 1.4.2 and older | {{ status.now_143 }} |
| **Editing in the web UI changed values that you did not touch.** Editing a workflow step could turn a step of a "Check" template into "Run", and could lose its template, tags or variables. Editing a schedule could replace saved answers and prompts with the defaults of the template. Forms with a variables editor lost comments and rewrote values, and a form could fill in the only inventory a user sees. After you chose another template, a step or a new schedule could keep the credentials, labels and survey answers of the old one. A limit saved as empty was shown as the limit of the template, while the job ran on all hosts. | 1.4.2 and older | {{ status.now_143 }}. Check schedules and workflow steps that were edited in the web UI. |
| An inventory source from a project saved the choice "/ (project root)" as that text, so its update failed. A path could not be typed. | 1.4.2 and older | {{ status.now_143 }}. Open and save the source once to correct it. |
| The collection sent a request again that had already started something (a launch or a project update after a 500 or 504). | 1.4.2 and older (in the collection) | {{ status.now_143 }} |
| A job whose start message was lost stayed `running` until the next restart. (AWX {{ awx.version }} fails such a job after about 6 minutes.) A task pod that stopped for a newer version still looked ready. | 1.4.2 and older | {{ status.now_143 }} |
| The requirements cache did not install collections that were turned on later. A lost notification was sent only up to one hour after it was made, and one destination that does not answer held up the others. | 1.4.2 and older | {{ status.now_143 }} |
| The login page and the other login methods failed when one login method had a secret that cannot be read. Linking of migrated users was case sensitive, a groups claim that is one text was not a group, and OIDC logins allowed no clock difference. | 1.4.0 to 1.4.2 | {{ status.now_143 }}. Login methods are not in AWX in this form. |
| IRC notifications with "SSL Connection" failed. The certificate of the IRC server is not checked, as before. | 1.0.0 to 1.4.0 | 1.4.1 |
| A restore into an external PostgreSQL older than 17 never finished, and `force_drop_db` dropped the database before it checked the right to create it. A restore directly after you delete an instance could hang for up to 24 hours (wait, or restart the operator). A restore into an external database failed in a namespace that only had instances with a managed database. | 1.0.0 to 1.3.3, and 1.4.0 | 1.4.0 and 1.4.1 |
| The login page could stay empty until a reload (about 1 in 10 first visits in our test of 1.4.0). | 1.4.0 | 1.4.1 |
| No error 500 right after an installation or restart when no task instance is ready yet. AWX {{ awx.version }} answers `No task instances are READY and Enabled.` there (from the code). | all before 1.4.1 | 1.4.1 |

## 6. What is missing

We prefer to say this plainly. "Not planned yet" means: no date and no promise. "Not planned" means: left out on purpose.

| Missing | Effect | Status and plan |
|---|---|---|
| **LDAP, RADIUS, TACACS+ and GitHub login, a separate Google login, and OAuth applications.** The other login methods are back. | See the rows below | OIDC, Okta, Entra ID, SAML, tokens and login screens: {{ status.oidc }}. Set-up: [Single sign-on](sso.md), [API tokens](api-tokens.md). |
| **LDAP, RADIUS and TACACS+ login** | Blocker for users of these | {{ status.ldap }}. A way to import the old settings: {{ status.import_settings }}. Belfry leaves these out in favour of OIDC (Okta, Entra ID and others) and SAML. Most identity providers can offer OIDC or SAML for the users of an LDAP directory. |
| **GitHub login** and a **separate Google login** | Blocker for users of GitHub login | GitHub: {{ status.github }}. Google through generic OIDC: {{ status.google }}. |
| **OAuth applications** (screen, API and module) | Blocker if other programs use your Belfry as a login provider | {{ status.oauth_apps }}. The data is kept at migration ({{ status.keep_old_data }}). |
| **`awx.awx.token` and `awx.awx.application` modules** | Medium | {{ status.token_module }}. For service accounts, an administrator with shell access creates the token with `awx-manage create_oauth2_token --user <name>` (see [API tokens](api-tokens.md#service-accounts)). |
| **Terraform state inventory source** | Medium for users of it | It needs the `cloud.terraform` collection and a `terraform` program, which are in **neither** AWX {{ awx.version }} nor Belfry. {{ status.terraform }}. Build your own execution environment. |
| **Other collections**, such as `community.general`, are not in the default execution environment. | Low | As in AWX. Use your own execution environment. |
| **Red Hat subscription and analytics features** (subscription modules, the analytics report) | Low | The code and settings are still there, and analytics upload is off by default, as in AWX. We do not support or test this use. |
| **Some web UI screens and functions** (Applications, metrics page, subscription wizard, "Advanced" search of job output, session-expiry dialog, login banner and logo, `max_hosts` of an organization) | Low to Medium | See [section 5.4](#54-the-web-ui). The API still offers the data where it exists. |
| **UI for newer API features** | Low | Some settings (for example the policy-as-code settings) and the field `opa_query_path` have no form in the UI. Use the API. |
| **Packages for s390x and ppc64le** | Unknown | Belfry images are amd64 and arm64 only. The AWX operator Makefile also names s390x and ppc64le. We did not check whether AWX published them. |

## 7. What you have to do

A short list. The [migration guide](migrate.md) has the detail, the commands and the way back.

### Before

- [ ] Decide with your teams whether you need external login, API tokens, LDAP, RADIUS, TACACS+ or OAuth applications. Check the status labels in section 3.
- [ ] Use Belfry **1.4.2 or newer**. 1.3.3 is the minimum version for migrating, and 1.4.0 is the first one with single sign-on and tokens.
- [ ] Save your login settings and the secret key. Take an `AWXBackup` and check that its status has a `backupDirectory`. See the [migration guide](migrate.md).
- [ ] If `DISABLE_LOCAL_AUTH` is on, switch it off (section 3.3).
- [ ] List scripts, CI jobs and playbooks that use API tokens, the `token` module, `/api/v2/applications/`, `/api/v2/auth/` or the `license` option `pool_id`.
- [ ] List the destinations of your notifications, and check your internal certificate authority (section 5.7).
- [ ] Make sure a local superuser with a known password exists.
- [ ] Find duplicate template names and teams that contain teams.
- [ ] Test your playbooks on belfry-ee (ansible-core {{ release.ansible_core }}, new major versions of 8 collections). Rebuild custom execution environments.
- [ ] Remove `ldap_*` fields from the `AWX` resource.
- [ ] Search monitoring and scripts for `postgres-15` and for old dispatcher metric names.
- [ ] Allow the registry `ghcr.io/belfry-project` where registries are restricted.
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
- [ ] Create a login method, test it with one person, and only then tell everyone. Keep one local administrator.
- [ ] Check the address in the activity stream, and `TRUSTED_PROXY_HOPS`, if you run more than one proxy.
- [ ] Check the [troubleshooting page](troubleshooting.md) if something fails.

## Sources

- [AWX project page](https://github.com/ansible/awx): last release and paused releases.
- [Moving authentication and authorization to a shared library](https://forum.ansible.com/t/transitioning-authentication-and-authorization-rbac-to-the-new-awx-architecture/8602) (Ansible forum).
- [Red Hat Ansible Automation Platform 2.5: access management and authentication](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html/access_management_and_authentication/gw-configure-authentication).
- [Belfry vs AWX](https://belfry-project.github.io/): the full technical list of changes, with links to the pull requests.
- [Belfry release notes](https://github.com/belfry-project/belfry/releases).

AWX and Ansible are trademarks of Red Hat, Inc. Belfry is an independent project.
