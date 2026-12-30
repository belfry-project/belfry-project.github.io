# Migrating from AWX to Belfry

!!! tip "What changes?"
    To see what you gain, what works differently and what is missing before you plan, read [What changes compared with AWX {{ awx.version }}](changes-since-awx.md).

Belfry reads the database of AWX {{ awx.version }}. You keep your organizations, inventories, credentials, projects, templates, job history and cached facts. This page helps you choose a route. Each route has its own page with numbered steps.

!!! danger "Four rules for every route"
    1. **Never use the old Helm release name for Belfry in the same cluster.** Both charts name cluster roles after the release (`awx-operator-metrics-reader-<release>`). With the same release name, the second stack silently takes over the roles of the first one when you apply it with kustomize or Argo CD. Give Belfry its own release name, for example `belfry-operator` (the old one: `awx-operator`).
    2. **Belfry works on a COPY of the database, and the old AWX stays untouched** (side by side route). Never point Belfry at the production database of the old AWX. Check it before you start Belfry: [step 9 of side by side](migrate/side-by-side.md#9-check-that-the-rehearsal-points-to-the-copy).
    3. **Keep the secret key.** Without the secret key of the old AWX, the credentials in the database cannot be read, even from a perfect copy. Save it first ([Prepare, step 3](migrate/prepare.md#3-save-the-secret-key)), give Belfry the same key, and keep it as long as you keep any backup.
    4. **Stop the schedules on the old side** before Belfry can run anything. Two instances must never run the same schedules. In the copy the schedules are switched off before the first start, the old AWX is frozen at the cut-over, and Belfry's schedules are turned on last.

    **The way back** is always the state before the switch, never a migration backwards: start the old AWX again on its own, untouched database. See [Going back to AWX](migrate/going-back.md).

!!! danger "Five ways to lose data. Read them first."
    1. **Never run `helm uninstall` on the awx-operator release as part of the migration.** If the release renders the `AWX` resource (`AWX.enabled: true` in its values), the uninstall deletes that resource and every secret the chart created (secret key, admin password, database configuration, TLS). Without the **secret key**, the credentials stored in the database cannot be read any more, even with a perfect database backup.
    2. **With an external database, migrating in place changes your only copy.** The migration cannot be reversed. Stop AWX and take a database snapshot first. Or use the [side by side route](migrate/side-by-side.md), which never touches the old database.
    3. **An `AWXRestore` of a backup of an installation with an external database writes into that same external database**, with `pg_restore --clean`, also from another namespace or another cluster that can reach the database. Never use `AWXRestore` to try Belfry when the database is external. From Belfry 1.4.0 the operator refuses to restore over an external database that has AWX data, unless you set `confirm_overwrite_external_database: true`; older operators do not check.
    4. **External PostgreSQL must be version 14 or newer.** Belfry's Django 5.2 refuses to connect to PostgreSQL 13 or older.
    5. **Deleting the CRDs deletes every `AWX` resource in the cluster.** If a kustomization (`helmCharts:` with `includeCRDs: true`) or a GitOps tool (Argo CD, Flux) owns the CRDs, then `kubectl delete -k`, removing the old kustomization or application, or pruning deletes them, and with them the old **and** the new `AWX` resource. Give the CRDs one owner that nothing prunes, see [side by side](migrate/side-by-side.md#if-argo-cd-manages-your-awx).

!!! warning "Use Belfry 1.4.0 or newer"
    1.3.3 is the minimum for any migration: before it, most cloud credential types (AWS, Azure, VMware, GCE, OpenStack, Satellite, RHV, Insights, GitHub, GitLab) do not inject their environment variables, so jobs that use them fail. **1.4.0 is the first version that keeps your login settings and API tokens** and that has single sign-on with OIDC and SAML.

!!! info "What the migration changes in your data"
    Duplicate names of job templates, projects and workflow templates in one organization are renamed (`_dup1`, ...). Teams that are members of teams are flattened once. The execution environment moves to a newer ansible-core. Logins and tokens: see [below](#login-methods). How to find and handle each one is in [Prepare](migrate/prepare.md#5b-data-that-the-migration-changes).

## Choose your route

Find your situation in the table. If two rows fit, take the first.

| Your AWX | Your database | Route | Status |
|---|---|---|---|
| Production, or you want the old AWX untouched until you are sure | external or managed | [Side by side on a copy of the database](migrate/side-by-side.md) (**recommended**) | **tested** with an external database and Argo CD (Belfry 1.4.0-rc.2, same cluster), also on AKS with Azure Database for PostgreSQL ([notes](migrate/azure.md), Belfry 1.3.3-rc.1). Both on small synthetic databases; the rest not yet tested |
| AWX {{ awx.version }}, awx-operator {{ awx.operator_version }}, installed with kustomize or `make deploy` | managed by the operator | [In place with kustomize](migrate/in-place-kustomize.md) | **tested every week** |
| the same, external database | external | [In place with kustomize](migrate/in-place-kustomize.md#external-database), only after a snapshot | not yet tested |
| AWX {{ awx.version }}, installed with the awx-operator Helm chart | any | [In place with Helm](migrate/in-place-helm.md) | only the operator switch is tested, not an instance |
| You want Belfry in another Kubernetes cluster | any | [A new cluster](migrate/new-cluster.md) | not yet tested |
| AWX older than {{ awx.version }} | any | [Older AWX versions](migrate/older-versions.md) | not yet tested |
| AWX without Kubernetes (Docker Compose) | PostgreSQL | [AWX without Kubernetes](migrate/without-kubernetes.md) | not yet tested |

Not sure which one? Use **side by side**. It takes longer, but it is the only route where you can try everything first and go back by switching the DNS name back.

Status words used in this guide:

- **Tested**: the [upgrade test](#what-the-upgrade-test-covers) runs these steps every week, or the steps were run on real servers as written on the page that says so. The page names the Belfry version and the setup. A release candidate is not the final release: **the tests of side by side ran on Belfry 1.4.0-rc.2, not on the final 1.4.0 images.**
- **Not yet tested**: the steps follow how the operator and Belfry work, but nobody has run them as written. They may contain mistakes. Please [report](https://github.com/belfry-project/belfry-operator/issues) how it went.

## Before you choose

- **Login.** Belfry 1.4.0 has OIDC (Okta, Microsoft Entra ID, others) and SAML, see [Single sign-on](sso.md). LDAP, RADIUS and TACACS+ are not in Belfry. See [login methods](#login-methods) below.
- **Inventory sources from a project.** The path of the inventory file must be relative to the root of the project. Change paths that start with `/` (1.4.3).
- **Outgoing connections.** Check notifications to internal addresses and company certificate authorities **before** you switch: [Before you switch](#before-switch).
- **Local login.** If `DISABLE_LOCAL_AUTH` is on in AWX (Settings, Authentication), switch it off **before** you migrate. It stays on in Belfry, where no login method exists yet, so nobody could log in with a password. The way back is `awx-manage enable_local_authentication --enable` in the task pod.
- **Time.** In place: a maintenance window of minutes to hours (the database is migrated). Side by side: the same window at the end, plus the time to prepare.
- **What you need**: `kubectl` access to the cluster, the namespace and name of your `AWX` resource, a way to restore your database, and the secret key of your installation. [Prepare](migrate/prepare.md) explains how to get them.

## Before you switch: notifications and company certificates { #before-switch }

Belfry is stricter than AWX {{ awx.version }} about two kinds of outgoing connections. Check both while you still run AWX, because they fail only after the switch.

### Notifications to internal addresses

Belfry refuses to send **webhook, Mattermost, Rocket.Chat and Grafana** notifications to a host that resolves to a private, loopback or reserved address (10.x, 172.16.x to 172.31.x, 192.168.x, 127.x, and so on). Addresses in 169.254.0.0/16 and fe80::/10 (link-local, for example cloud metadata) are always refused. AWX {{ awx.version }} sent to any address. This protects against requests to internal services that the notification author must not reach (SSRF). A notification to an internal webhook, Mattermost, Grafana or Rocket.Chat, or to a Kubernetes service, **fails until an administrator fills the list**. The other notification types (email, Slack, PagerDuty, Twilio, IRC and AWS SNS) are not checked. Applies to Belfry 1.0.0 and newer.

1. **List the destinations** of your notification templates (in AWX; `jq` needed):

    ```bash
    curl -sk -u admin:PASSWORD "https://AWX_HOST/api/v2/notification_templates/?page_size=200" | jq -r '
      .results[] | select(.notification_type | IN("webhook","mattermost","rocketchat","grafana"))
      | [.id, .name, .notification_type, (.notification_configuration | (.url // .mattermost_url // .rocketchat_url // .grafana_url))] | @tsv'
    ```

2. **Find out which are internal.** For each host name run `getent hosts HOST` from a pod or a machine in the same network as Belfry. An address in a private range means that the host must go on the list. A host name that does not resolve is refused too, unless it is on the list.
3. **Prepare the list.** Entries can be IP addresses, CIDR ranges (`10.50.0.0/24`), host names (`chat.internal.example.com`) or a name with a leading dot (`.internal.example.com`, all subdomains, not the name itself). Prefer CIDR ranges: a host name entry skips the address check for that host and trusts DNS. A name that ends in digits or contains an underscore is not accepted as a host name entry; use its address range.
4. **Set it right after the switch** (the setting does not exist in AWX): in the web UI under Settings, System, **Notification Connections Allowed List**, or with the API:

    ```bash
    curl -s -X PATCH -H "Authorization: Bearer TOKEN" -H "Content-Type: application/json" \
      -d '{"NOTIFICATION_IP_ALLOW_LIST": ["10.50.0.0/24", ".internal.example.com"]}' \
      https://BELFRY_HOST/api/v2/settings/system/
    ```

5. **Send a test notification** of each template: the **Test** button, or `POST /api/v2/notification_templates/ID/test/`, then read `status` and `error` of the new notification under `/api/v2/notifications/`. A refused destination shows the error `Notification URL 'chat.internal.example.com' resolves to blocked address 10.50.0.12`, or `Cannot resolve notification URL hostname '...'`, or for link-local `resolves to link-local address ... (always blocked)`.

Webhook notifications also check every redirect against the same list, and drop credentials when the redirect goes to another origin. Mattermost, Rocket.Chat and Grafana notifications do not follow redirects any more: a destination that answers with a redirect fails. No other outgoing connection has this rule: the status callbacks of webhook templates (GitHub, GitLab, Bitbucket), external secret lookups, project sync and AWS SNS notifications are not checked.

### Company certificate authorities

Python in the Belfry images (3.14; the application used 3.12 in 1.0.0 and 3.14 from 1.1.0, the execution environment 3.14 from 1.0.0) checks certificates strictly (`VERIFY_X509_STRICT`, the default since Python 3.13). A **CA certificate without the `keyUsage` extension is refused**, and so is a chain where the CA has no subject key identifier (the server certificate then has no authority key identifier). AWX {{ awx.version }} (Python 3.11) accepted both. Check each CA certificate that you give to Belfry (`bundle_cacert_secret`, custom certificates in execution environments and credentials):

```bash
openssl x509 -in ca.crt -noout -ext keyUsage,basicConstraints,subjectKeyIdentifier
```

A good CA shows `CA:TRUE` under Basic Constraints (critical), `Certificate Sign` (and usually `CRL Sign`) under Key Usage, and a Subject Key Identifier. If the Key Usage or the Subject Key Identifier is missing, issue the CA again with these extensions, and then the certificates that it signed (they need the matching authority key identifier). The error looks like `[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: CA cert does not include key usage extension` or `Missing Authority Key Identifier`. We reproduced both with Python 3.14, and they do not occur with Python 3.11. Tested on a real cluster (1.4.0-rc.2) with a CA without `keyUsage`: **notifications** (webhook) are refused, with the readable error `CA cert does not include key usage extension` in the notification; **login providers** are refused too (OIDC discovery and the other calls to the provider): the user only sees `auth_failed=provider_unavailable`, and the reason is in the log of the web pod. **Project syncs over https (git) still work** with such a CA. Credential lookups probably behave like notifications, because they also use Python; this was not tested. The connection to PostgreSQL uses libpq and was not tested. Plan to fix the CA before you rely on it.

## All pages

1. [Prepare: what to check on any route](migrate/prepare.md)
2. Routes: [side by side](migrate/side-by-side.md), [in place with kustomize](migrate/in-place-kustomize.md), [in place with Helm](migrate/in-place-helm.md), [a new cluster](migrate/new-cluster.md), [older AWX versions](migrate/older-versions.md), [AWX without Kubernetes](migrate/without-kubernetes.md)
3. [After the migration: what to check and change](migrate/after.md)
4. [Going back to AWX](migrate/going-back.md)
5. [Checklist for before, during and after](migrate/checklist.md) (print it)

## Login and API tokens { #login-methods }

**Login after the migration.** Belfry 1.4.0 and newer supports **OIDC (Okta, Microsoft Entra ID and other providers) and SAML**, see [Single sign-on](sso.md), next to local users. LDAP, RADIUS, TACACS+ and GitHub login, and the social login of AWX (Google, Azure AD) as their own types, were removed from AWX's development branch after AWX {{ awx.version }} and are **not** in Belfry. People who logged in this way **cannot log in** after the migration until you set up a login method for them or give them a local password. If you use OIDC or SAML, switch on [Link existing users](sso.md#linking): the person then keeps the old user, with teams, roles and job history.

**What the migration keeps (1.4.0 and newer).** The LDAP, OIDC, RADIUS, SAML, social login (OAuth) and TACACS+ settings stay in the database under a hidden name (`LEGACY_AUTH__...`), with their encrypted values. The settings API does not show them, and Belfry does not use them: **there is no import yet** into the new login methods, so you configure single sign-on again by hand. In the side by side test, these rows were kept with the same ids and the same decrypted values. Your **personal API tokens** are imported: scripts keep working with the same token, the same access and the same expiry. In the side by side test (Belfry 1.4.0-rc.2), a token of AWX {{ awx.version }} was accepted by Belfry with only the host name unchanged. Expired tokens, tokens of users that no longer exist, tokens of OAuth applications and refresh tokens are not imported. OAuth applications are kept in an archive table but cannot be used (the applications endpoint answers 404). See [API tokens](api-tokens.md#from-awx).

**A version before 1.4.0 deletes all of this for good.** The migration of Belfry 1.0.0 to 1.3.3 removes the login settings, the LDAP distinguished names, the user links, the API tokens and the OAuth applications, and cannot be reversed. A database that was already migrated with such a version cannot be repaired. If you must migrate with an older version, save the settings first: in AWX {{ awx.version }} an administrator can read the values with `GET /api/v2/settings/all/`. Secrets (the LDAP bind password, client secrets, the SAML private key) are shown as `$encrypted$`, so get those from your own password store. With the [side by side route](migrate/side-by-side.md) the old AWX keeps its settings and tokens in any case.

**If your organization depends on LDAP, RADIUS or TACACS+, move to OIDC or SAML at your identity provider first.** Belfry leaves these login methods out on purpose and does not plan them.

## What the upgrade test covers { #what-the-upgrade-test-covers }

The workflow [`upgrade-test.yml`](https://github.com/belfry-project/belfry-operator/blob/main/.github/workflows/upgrade-test.yml) in belfry-operator runs every week and on changes to the test, and release workflows can run it for the released images. Its [scripts are in `tests/upgrade/`](https://github.com/belfry-project/belfry-operator/tree/main/tests/upgrade). On a fresh kind cluster, it:

1. installs awx-operator {{ awx.operator_version }} (with the kube-rbac-proxy image from quay.io) and an `AWX` resource without image fields, which runs AWX {{ awx.version }};
2. creates an organization, an inventory with a host, a credential with a secret, a project from Git, a job template, and runs a job that uses the secret and caches facts;
3. backs it up with an `AWXBackup`;
4. applies belfry-operator's `config/default` over awx-operator (`make deploy`) and waits until the web and task deployments run the Belfry image;
5. checks that the version changed, that all objects, the old job with its output and the cached facts survived, and that a new job runs in `belfry-ee`, decrypts the old credential and updates the facts;
6. checks that the operator moved the database to PostgreSQL 18 and removed the PostgreSQL 15 StatefulSet, and backs up the upgraded instance;
7. deletes that instance and its kept secrets and PostgreSQL volumes, restores the {{ awx.version }} backup with belfry-operator into a new instance with an `AWXRestore`, checks that the operator ran a migration Job for it and that it runs on PostgreSQL 18, and verifies the same data and a new job there;
8. restores the PostgreSQL 18 backup of the upgraded instance into a third instance and verifies the data there.

A second variant of the test first upgrades to belfry-operator 1.0.0 (PostgreSQL 15, with NetworkPolicies) and checks the data there, before switching to the tested operator.

[Latest runs](https://github.com/belfry-project/belfry-operator/actions/workflows/upgrade-test.yml).

**Not covered:** the Helm and release-manifest ways of switching, an external database (also the version of PostgreSQL it needs), side by side on a copy, AWX versions before {{ awx.version }}, rolling back with awx-operator, OpenShift, ingress and routes, LDAP/SAML/OIDC, execution and hop nodes, mesh ingress, custom EEs, multiple instances per namespace, and large databases (the migration of a large job event table takes longer). Please [report](https://github.com/belfry-project/belfry-operator/issues) how your migration went, especially for these.

## Links from older versions of this guide

The guide used to be one page with numbered steps. Links to those steps still work:

- <a id="1-check-the-prerequisites"></a>Step 1, prerequisites: [Prepare](migrate/prepare.md).
- <a id="2-take-a-backup"></a>Step 2, take a backup: [in place with kustomize, step 2](migrate/in-place-kustomize.md#2-take-a-backup).
- <a id="5-watch-the-upgrade"></a>Step 5, watch the upgrade: [in place with kustomize, step 5](migrate/in-place-kustomize.md#5-watch-the-upgrade).
- <a id="7-update-execution-environments-and-playbooks"></a>Step 7, execution environments and playbooks: [After the migration](migrate/after.md#execution-environments-and-playbooks).
- <a id="rolling-back"></a>Rolling back: [Going back to AWX](migrate/going-back.md).
