# Migrating from AWX to Belfry

!!! tip "What changes?"
    To see what you gain, what works differently and what is missing before you plan, read [What changes compared with AWX {{ awx.version }}](changes-since-awx.md).

This guide moves an existing AWX installation on Kubernetes to Belfry **in place**: you replace awx-operator with belfry-operator, and it upgrades the same `AWX` resource, database and secrets to Belfry. Your organizations, inventories, credentials, projects, templates, job history and cached facts stay.

It takes about as long as an AWX upgrade: the web and task pods are replaced and the database is migrated, so plan a short maintenance window. Running jobs are interrupted.

!!! warning "Login: what works after the migration, and what does not"
    Use **Belfry 1.4.0 or newer** (1.3.3 is the minimum for any migration). It supports login through **OIDC (Okta, Microsoft Entra ID and other providers) and SAML**, see [Single sign-on](sso.md). LDAP, RADIUS, TACACS+ and GitHub login, and social login of AWX (Google, Azure AD) as their own types, were removed from AWX's development branch after AWX {{ awx.version }} and are **not** in Belfry. People who logged in this way **cannot log in** after the migration until you set up a login method for them or give them a local password. See [step 1](#login-methods).

    **What the migration keeps.** From Belfry 1.4.0, the migration does not delete your login settings and tokens any more. The LDAP, OIDC, RADIUS, SAML, social login (OAuth) and TACACS+ settings stay in the database under a hidden name (`LEGACY_AUTH__...`), with their encrypted values. The settings API does not show them, and Belfry does not use them: **there is no import yet** into the new login methods, so you configure single sign-on again by hand. The stored LDAP distinguished names and the RADIUS, TACACS+ and SAML user links are copied to archive tables. Your **personal API tokens** are imported: scripts keep working with the same token, the same access and the same expiry. Expired tokens, tokens of users that no longer exist, tokens of OAuth applications and refresh tokens are not imported. OAuth applications are kept in an archive table but cannot be used. See [API tokens](api-tokens.md#from-awx).

    **A version before 1.4.0 deletes all of this for good.** The migration of Belfry 1.0.0 to 1.3.3 removes the login settings, the LDAP distinguished names, the user links, the API tokens and the OAuth applications, and cannot be reversed. A database that was already migrated with such a version cannot be repaired. If you must migrate with an older version, save the settings first: in AWX {{ awx.version }} an administrator can read the values with `GET /api/v2/settings/all/`. Secrets (the LDAP bind password, client secrets, the SAML private key) are shown as `$encrypted$`, so get those from your own password store. Keep the AWX backup from [step 2](#2-take-a-backup): it holds the database and the secret key. Do not delete the old PostgreSQL volume until you are sure you do not need it.

!!! danger "Read this before you start: five ways to lose data"
    1. **Never run `helm uninstall` on the awx-operator release as part of the migration.** If the release renders the `AWX` resource (`AWX.enabled: true` in its values), the uninstall deletes that resource and every secret the chart created (secret key, admin password, database configuration, TLS). Without the **secret key**, the credentials stored in the database cannot be read any more, even with a perfect database backup. Switch the same release with `helm upgrade`, see [step 4](#4-switch-the-operator).
    2. **With an external (unmanaged) database, the migration changes your only copy.** The database is migrated in place and the migration cannot be reversed. Stop AWX and take a database snapshot first: [External database: stop AWX and take a snapshot](#external-database).
    3. **An `AWXRestore` of a backup of an installation with an external database writes into that same external database**, with `pg_restore --clean`, because the backup holds the database secret with the host. It does so also when you restore into another namespace or another cluster that can reach the database. Do not use `AWXRestore` to try Belfry on a copy when the database is external. From Belfry 1.4.0 the operator refuses to restore over an external database that has AWX data, unless you set `confirm_overwrite_external_database: true`; older operators do not check.
    4. **External PostgreSQL must be version 14 or newer.** Belfry's Django 5.2 refuses to connect to PostgreSQL 13 or older. Upgrade the database first, while you still run AWX {{ awx.version }}, and take a snapshot between the two changes.
    5. **Deleting the CRDs deletes every `AWX` resource in the cluster.** The four CRDs (`awxs.awx.ansible.com` and three more) are shared by all instances. If your installation renders the operator chart with kustomize (`helmCharts:` with `includeCRDs: true`) or a GitOps tool (Argo CD, Flux), the CRDs belong to that kustomization. Then `kubectl delete -k`, removing the old kustomization or application, or GitOps pruning deletes the CRDs, and with them the old **and** the new `AWX` resource, and what they own, such as the projects volume. Check what your kustomization renders before you change it: `kustomize build --enable-helm . | grep -c '^kind: CustomResourceDefinition'`. If the number is not 0, back up the resources (`kubectl get awx,awxbackup,awxrestore,awxmeshingress -A -o yaml > awx-resources.yaml`) and make sure that nothing prunes the CRDs: set `includeCRDs: false` in the new kustomization, and apply the CRDs on their own.

!!! success "Tested every week"
    The steps below follow the automated [upgrade test](#what-the-upgrade-test-covers), which installs AWX {{ awx.version }} with awx-operator {{ awx.operator_version }} (kustomize, with a managed database), creates data, switches to belfry-operator and checks the result. Steps the test does not cover are marked **Not covered by the upgrade test**. The test does not cover an external database, and not the Helm way of switching.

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

## Overview

0. [Before you switch](#before-switch): notifications to internal addresses, and company certificate authorities
1. [Check the prerequisites](#1-check-the-prerequisites)
2. [Take a backup](#2-take-a-backup) with awx-operator, and keep it. With an external database, then [stop AWX and take a snapshot](#external-database)
3. [Check your `AWX` resource](#3-check-your-awx-resource) for pinned images
4. [Switch the operator](#4-switch-the-operator) to belfry-operator
5. [Watch the upgrade](#5-watch-the-upgrade)
6. [Verify](#6-verify) the result
7. [Update execution environments](#7-update-execution-environments-and-playbooks) and playbooks for ansible-core {{ release.ansible_core }}

If something goes wrong: [Roll back](#rolling-back).

## 1. Check the prerequisites

**Versions.** The tested starting point is the last AWX release: **AWX {{ awx.version }} with awx-operator {{ awx.operator_version }}**. Check what you run:

```bash
kubectl -n awx get deployment awx-operator-controller-manager \
  -o jsonpath='{.spec.template.spec.containers[?(@.name=="awx-manager")].image}{"\n"}'
kubectl -n awx get awx -o custom-columns=NAME:.metadata.name,VERSION:.status.version
```

The first command should print `quay.io/ansible/awx-operator:{{ awx.operator_version }}`, the second `{{ awx.version }}`.

!!! warning "Older AWX versions"
    Upgrade to AWX {{ awx.version }} with awx-operator {{ awx.operator_version }} first, following the [awx-operator upgrade notes](https://belfry-project.github.io/docs/operator/upgrade/upgrading.html), and check that it works. Then migrate to Belfry. Going directly from older versions is **not covered by the upgrade test**. The database migrations themselves run from any AWX version that awx-operator {{ awx.operator_version }} could upgrade, but older operators had other resource layouts (for example PostgreSQL 13 before awx-operator 2.0, which the operator migrates to PostgreSQL 15).

<a id="login-methods"></a>**Login methods.**

Before you migrate, check how your users log in. In AWX {{ awx.version }}, open Settings, then Authentication (or `GET /api/v2/settings/authentication/`). If LDAP, SAML, OIDC, GitHub, Google, Azure AD, RADIUS or TACACS+ is configured, you are affected. Write the settings down: you enter them again in the new login methods. Also check which scripts, CI jobs and other API clients use tokens (Users, then Tokens, or `GET /api/v2/tokens/`).

- Make sure at least one **local superuser with a known password** exists. The `admin` user of the `AWX` resource is local, and its password stays in the `awx-admin-password` secret, so it keeps working. Check that you can log in with it before you migrate.
- Users that were created by LDAP, SAML, OIDC or another external login stay as user records in the database, with their teams, roles and job history. AWX sets an unusable password for users created through RADIUS, TACACS+ and SAML (we checked this in the AWX {{ awx.version }} source), so they cannot log in with a password. If you use OIDC or SAML, set up the login method and switch on [Link existing users](sso.md#linking): the person then keeps the old user, with teams, roles and job history. Otherwise (and for LDAP, RADIUS and TACACS+) an administrator must set a password for each user who needs access, with a command in the task pod, or as a superuser in the web UI or API:

    ```bash
    kubectl -n awx exec -ti deployment/awx-task -c awx-task -- \
      awx-manage update_password --username alice --password 'a-new-password'
    ```

    To create a new local superuser: `awx-manage createsuperuser`. We did not check how LDAP and social login users are stored, so assume the same.
- With Belfry 1.4.0 or newer, the old login settings are kept (not used), as described above. With an older version they are deleted: save them first.
- **If your organization depends on LDAP, RADIUS or TACACS+, wait** until Belfry supports it, or move to OIDC or SAML at your identity provider first. Your AWX installation keeps working.

**Namespace and names.** These commands use the namespace `awx` and an `AWX` resource named `awx`, as in the awx-operator documentation. Replace them with yours. List them with:

```bash
kubectl get awx --all-namespaces
```

**kube-rbac-proxy.** The awx-operator {{ awx.operator_version }} manifests use the sidecar image `gcr.io/kubebuilder/kube-rbac-proxy:v0.15.0`, which **no longer exists**. If your operator pod is running, the image is cached on the node, but a reschedule fails with `ImagePullBackOff`. You need a working awx-operator for the backup (and for a rollback), so if it does not run, replace the image with the same version from quay.io, as the upgrade test does:

```yaml title="kustomization.yaml (awx-operator {{ awx.operator_version }})"
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - https://github.com/ansible/awx-operator/config/default?ref={{ awx.operator_version }}
images:
  - name: quay.io/ansible/awx-operator
    newTag: {{ awx.operator_version }}
  - name: gcr.io/kubebuilder/kube-rbac-proxy
    newName: quay.io/brancz/kube-rbac-proxy
    newTag: v0.15.0
namespace: awx
```

Belfry's operator no longer uses kube-rbac-proxy: the metrics endpoint does its own authentication.

**Image access.** The nodes must be able to pull `ghcr.io/belfry-project/belfry`, `belfry-ee` and `belfry-operator`, `docker.io/redis:8` and `quay.io/sclorg/postgresql-18-c10s`. For a mirror, see [Execution environments](execution-environments.md#private-registries) and the image fields in the [operator reference](https://belfry-project.github.io/docs/operator/user-guide/advanced-configuration/deploying-a-specific-version-of-awx.html).

**PostgreSQL version.** The database of Belfry must be **PostgreSQL 14 or newer**. A managed database is moved to PostgreSQL 18 by the operator. An external database is not touched: if it is older than 14, upgrade it first, with AWX {{ awx.version }} still running, and check that AWX works before you go on. PostgreSQL 15 should work, but only PostgreSQL 18 is tested.

**Storage and downtime (managed database).** During the switch, the operator also moves the managed database from PostgreSQL 15 to [PostgreSQL 18](upgrade.md#postgresql-18). The cluster must be able to provision **a second database volume of the same size** as the current one; the old PVC `postgres-15-awx-postgres-15-0` is kept until you delete it. Belfry is unavailable while the data is copied and migrated. This paragraph is about the managed database only: with an external (unmanaged) database no volume is copied and nothing is kept, the operator migrates your database in place, see [External database](#external-database).

## 2. Take a backup

Back up with **awx-operator, before switching**. An `AWXBackup` contains the database dump and the secrets (secret key, admin password, PostgreSQL configuration and the others) that you need to restore it. A database dump alone is not enough.

```yaml title="awxbackup.yaml"
apiVersion: awx.ansible.com/v1beta1
kind: AWXBackup
metadata:
  name: awx-before-belfry
  namespace: awx
spec:
  deployment_name: awx
```

```bash
kubectl apply -f awxbackup.yaml
# Wait until the backup is done (kubectl 1.31 or newer; else repeat the last command)
kubectl -n awx wait awxbackup/awx-before-belfry --for=jsonpath='{.status.backupDirectory}' --timeout=30m
kubectl -n awx get awxbackup awx-before-belfry -o jsonpath='{.status}{"\n"}'
```

The operator creates the PVC `awx-before-belfry-claim` for it, unless you set `backup_pvc`. Keep the `AWXBackup` resource and its PVC until you are sure you do not need to roll back: deleting the namespace deletes them too. Many users also copy the backup off the cluster, see [Backup and restore](backup-restore.md#copying-a-backup-off-the-cluster).

## External database: stop AWX and take a snapshot { #external-database }

**Only if your `AWX` resource uses an external database** (a `postgres_configuration_secret` of type `unmanaged`). **Not covered by the upgrade test.** With a managed database the old data stays in the old volume until you delete it. With an external database, belfry-operator migrates the database you already have, in place. The migration cannot be reversed, and an AWX {{ awx.version }} pod cannot use a half-migrated database. The snapshot is your only way back.

Stop AWX yourself before you take the snapshot, so that nothing is written after it. From 1.4.0 the operator also stops the web and task pods itself and waits until they have ended before it runs the migration Job. Older versions did not do that for an external database.

!!! warning "Rehearsing on a copy more than once"
    The operator remembers a finished migration by the image and by the host, port and name of the database. If you replace the copy by a newer one under the **same** host and name, the operator believes it is migrated already, and Belfry does not start properly. Use a new database name for every copy, or delete the `AWX` resource of the rehearsal and its migration Jobs before you load the new copy.

Do this after the [backup](#2-take-a-backup) has finished, and before you change anything else.

1. Stop the old operator, so that it does not start the pods again, and then AWX itself. Wait until no job runs; running jobs are killed.

    ```bash
    kubectl -n awx scale deployment/awx-operator-controller-manager --replicas=0
    kubectl -n awx scale deployment/awx-web deployment/awx-task --replicas=0
    kubectl -n awx get pods
    ```

    Check that no `awx-web` and `awx-task` pods are left. If you installed with Helm, Helm does not undo this until your next `helm upgrade`.

2. Take a snapshot of the database now, with your database provider, or with `pg_dump`. Use the same host and database as in the secret named in `postgres_configuration_secret`:

    ```bash
    pg_dump -Fc -h DBHOST -U DBUSER -d DBNAME -f awx-before-belfry.dump
    ```

    Keep the snapshot together with a copy of the secret key secret and of your `AWX` resource. A database snapshot without the secret key cannot be used. These files contain secrets, so store them like passwords:

    ```bash
    kubectl -n awx get secret awx-secret-key -o yaml > awx-secret-key.yaml
    kubectl -n awx get awx awx -o yaml > awx-before-belfry.yaml
    ```

3. Go on with step 3. The new operator starts AWX again.

If you cannot stop AWX, or want to keep it running, do not migrate in place: Belfry on a copy of the database is not covered by this guide yet.

## 3. Check your `AWX` resource

belfry-operator keeps the spec of your `AWX` resource. Fields that pin AWX images would keep AWX running instead of Belfry, so look for them:

```bash
kubectl -n awx get awx awx -o yaml | grep -nE 'image|ee_images|auto_upgrade'
```

- **`image` / `image_version`**: if they point to `quay.io/ansible/awx`, remove both (the operator then deploys the Belfry version it was released with), or set them to `ghcr.io/belfry-project/belfry` and `{{ release.version }}`. Both must be set together, or neither; belfry-operator validates this.
- **`ee_images`, `control_plane_ee_image`, `init_container_image`**: if they point to `quay.io/ansible/awx-ee`, remove them or point them to `ghcr.io/belfry-project/belfry-ee:{{ release.version }}` (or your own EE built on it, see [Execution environments](execution-environments.md)).
- **`redis_image` / `redis_image_version`**: remove them to get Redis 8, or keep your own.
- **`postgres_image` / `postgres_image_version`**: remove them (or point them to a PostgreSQL 18 image). Otherwise the operator migrates into your PostgreSQL 15 image.
- **`auto_upgrade: false`**: the operator then does not touch a running instance. Set it to `true` for the migration.

To remove a field:

```bash
kubectl -n awx patch awx awx --type=json -p '[{"op":"remove","path":"/spec/image"},{"op":"remove","path":"/spec/image_version"}]'
```

If you manage the resource with Helm or GitOps, change it there instead.

## 4. Switch the operator

!!! warning "All instances in the namespace are upgraded"
    The operator manages every `AWX` resource in its namespace, so switching it upgrades all of them to Belfry at once. To keep an AWX instance on {{ awx.version }} while you try Belfry, move it to another namespace or cluster first, or, with a managed database, try Belfry on a copy: [restore your backup](#rolling-back) into another namespace or cluster that runs belfry-operator. **Do not do this with an external database**: the restore writes into your real database.

Install belfry-operator **over** awx-operator, in the same namespace. It uses the same deployment name (`awx-operator-controller-manager`), CRDs and RBAC names, so the old operator is replaced, not run next to it. Your `AWX`, `AWXBackup` and `AWXRestore` resources stay.

=== "Kustomize (tested)"

    If you installed awx-operator with a `kustomization.yaml` as in its documentation, change the resource URL and the image, and apply it again:

    ```yaml title="kustomization.yaml"
    apiVersion: kustomize.config.k8s.io/v1beta1
    kind: Kustomization
    resources:
      - https://github.com/belfry-project/belfry-operator/config/default?ref={{ release.version }}
    images:
      - name: ghcr.io/belfry-project/belfry-operator
        newTag: "{{ release.version }}"
    namespace: awx
    ```

    ```bash
    kubectl apply -k .
    kubectl -n awx rollout status deployment/awx-operator-controller-manager --timeout=10m
    ```

    This is what the upgrade test does (with `make deploy`, which applies the same `config/default`). `kubectl apply` also removes the kube-rbac-proxy container from the operator deployment. Two cluster objects of awx-operator are left over and can be deleted:

    ```bash
    kubectl delete clusterrolebinding awx-operator-proxy-rolebinding --ignore-not-found
    kubectl delete clusterrole awx-operator-proxy-role --ignore-not-found
    ```

=== "Release manifest"

    **Not covered by the upgrade test.** Delete the old operator deployment first (this does not touch your AWX instance, it only stops the operator), then apply the belfry-operator manifest:

    ```bash
    kubectl -n awx delete deployment awx-operator-controller-manager
    kubectl apply --server-side --force-conflicts -f {{ release.operator_manifest }}
    kubectl -n awx rollout status deployment/awx-operator-controller-manager --timeout=10m
    ```

    The manifest installs into the namespace `awx`. For another namespace, use the Kustomize way with your `namespace:`.

=== "Helm"

    **Not covered by the upgrade test.** The helm-charts repository tests only a small part: it installs awx-operator-helm 2.19.1 without an `AWX` resource (`AWX.enabled` is false) and checks that the operator deployment is updated. It does not test an instance, its database or its secrets. If you installed awx-operator with the [awx-operator-helm](https://github.com/ansible-community/awx-operator-helm) chart, switch the same release to the Belfry chart. The chart uses the same values (`AWX.enabled`, `AWX.name`, `AWX.spec`, ...), so keep your values file, after [checking it](#3-check-your-awx-resource) for pinned images.

    **Never run `helm uninstall` to switch.** Switch the same release with `helm upgrade`, as below. Before you start, save what Helm knows and check what it owns:

    ```bash
    helm list -n awx
    helm get values my-awx-operator -n awx -o yaml > values-before.yaml
    helm get manifest my-awx-operator -n awx > manifest-before.yaml
    grep -nE '^kind: (AWX|Secret)' manifest-before.yaml
    ```

    The first command shows the chart name and version. `kind: AWX` in the manifest means that Helm owns your `AWX` resource: it deletes it when a release no longer renders it, that is on `helm uninstall`, and on `helm upgrade` with values that do not contain `AWX.enabled: true`. `kind: Secret` shows the secrets that Helm owns (secret key, admin password, database configuration, TLS): Helm deletes these too. Keep `values-before.yaml` safe, and use it (changed as in [step 3](#3-check-your-awx-resource)) as `myvalues.yaml` below. Never upgrade with `--reuse-values` or without `-f`.

    Helm does not update CRDs, so apply the Belfry CRDs first:

    ```bash
    kubectl apply --server-side --force-conflicts \
      -k "https://github.com/belfry-project/belfry-operator/config/crd?ref={{ release.version }}"
    ```

    Then upgrade the release to the Belfry chart. The chart keeps the label selector of awx-operator-helm, so the operator deployment is updated in place:

    ```bash
    helm repo add {{ release.helm_repo_name }} {{ release.helm_repo }}
    helm repo update
    helm upgrade my-awx-operator {{ release.helm_repo_name }}/{{ release.helm_chart }} \
      --namespace awx --version {{ release.chart_version }} -f myvalues.yaml
    kubectl -n awx rollout status deployment/awx-operator-controller-manager --timeout=10m
    ```

    Use your release name instead of `my-awx-operator` (`helm list -n awx`). If your values file sets `AWX.enabled: true`, Helm keeps managing the same `AWX` resource. The CRDs are cluster-wide: applying the Belfry CRDs changes them for every `AWX` resource in the cluster, also for one you keep in another namespace. The Belfry CRDs only add fields, and they check that `image` and `image_version` are set together or not at all. After the upgrade, check that it is still there with the same name (`kubectl -n awx get awx`) and that `helm get manifest my-awx-operator -n awx` still contains `kind: AWX`.

The new operator image deploys `ghcr.io/belfry-project/belfry:{{ release.version }}` by default. Check that the right operator runs:

```bash
kubectl -n awx get deployment awx-operator-controller-manager \
  -o jsonpath='{range .spec.template.spec.containers[*]}{.name}: {.image}{"\n"}{end}'
```

It should show one container, `awx-manager: ghcr.io/belfry-project/belfry-operator:{{ release.version }}`.

## 5. Watch the upgrade

The operator reconciles your `AWX` resource within a minute. What happens:

1. The web and task deployments get the Belfry image `ghcr.io/belfry-project/belfry:{{ release.version }}`, the Redis 8 sidecar (`docker.io/redis:8.x`, instead of Redis 7) and init containers from `belfry-ee`. Redis only holds transient data (the websocket and dispatcher queues), so nothing needs to be migrated there.
2. **Managed database only:** the operator moves the managed database from PostgreSQL 15 to [PostgreSQL 18](upgrade.md#postgresql-18): with the web and task deployments scaled down, it copies the data with `pg_dump` and `pg_restore` into the new StatefulSet `awx-postgres-18`, on a **second PVC of the same size** (`postgres-18-awx-postgres-18-0`), and removes the PostgreSQL 15 StatefulSet. The old PVC `postgres-15-awx-postgres-15-0` is kept; delete it once Belfry works. External databases are not touched.
3. A Job `awx-migration-<hash>` runs the database migrations from AWX {{ awx.version }} to Belfry on the PostgreSQL 18 database.
4. The task pod registers the managed execution environments: `AWX EE (latest)` now points to `{{ release.latest_ee_image }}`, the EE of this release, `AWX EE ({{ release.version }})` (the same image) is added, and the Control Plane Execution Environment uses `belfry-ee:{{ release.version }}`. See [step 7](#7-update-execution-environments-and-playbooks) for `AWX EE ({{ awx.version }})`.
5. The `AWX` resource status gets the new `version`, `upgradedFrom: {{ awx.version }}` and `upgradedPostgresVersion: 18`.

Follow it:

```bash
kubectl -n awx get pods,jobs -w
kubectl -n awx logs -f deployment/awx-operator-controller-manager -c awx-manager
```

and wait until both deployments run the Belfry image:

```bash
kubectl -n awx rollout status deployment/awx-web --timeout=20m
kubectl -n awx rollout status deployment/awx-task --timeout=20m
kubectl -n awx get deployment awx-web awx-task \
  -o custom-columns='NAME:.metadata.name,IMAGE:.spec.template.spec.containers[0].image'
```

The operator log shows a summary at the end of every reconcile (`failed=0` means success). If the migration Job fails, see its log with `kubectl -n awx logs job/<name>`, and [open an issue](https://github.com/belfry-project/belfry-operator/issues) with it.

## 6. Verify

```bash
kubectl -n awx get awx awx -o jsonpath='version={.status.version} upgradedFrom={.status.upgradedFrom} postgres={.status.upgradedPostgresVersion}{"\n"}'
curl -s https://awx.example.com/api/v2/ping/ | python3 -m json.tool
```

Then log in with the same admin password as before (`awx-admin-password` is unchanged) and check, as the upgrade test does:

- [ ] your organizations, inventories, credentials, projects and templates are there;
- [ ] finished jobs and their output are still there;
- [ ] cached facts of your hosts are still there;
- [ ] a project sync works;
- [ ] a job runs, can use a credential created before the upgrade (the secret key is unchanged, so encrypted fields can still be decrypted), and updates the facts;
- [ ] the job ran in `ghcr.io/belfry-project/belfry-ee` (shown in the job details).

Check what is beyond the test too: your schedules, notifications, that the local users and the admin user can log in (external login is not supported, see [step 1](#login-methods)), container groups and the instances of your execution nodes or hop nodes.

## 7. Update execution environments and playbooks

**ansible-core {{ awx.ansible_core }} to {{ release.ansible_core }}.** The AWX {{ awx.version }} execution environment has ansible-core {{ awx.ansible_core }} on Python 3.9. `belfry-ee` has ansible-core {{ release.ansible_core }} on Python 3.14. This is the largest change for your playbooks: seven ansible-core versions. Read the porting guides:

- [ansible-core 2.16](https://docs.ansible.com/ansible/latest/porting_guides/porting_guide_core_2.16.html)
- [ansible-core 2.17](https://docs.ansible.com/ansible/latest/porting_guides/porting_guide_core_2.17.html): drops Python 2.7 and 3.6 on managed nodes
- [ansible-core 2.18](https://docs.ansible.com/ansible/latest/porting_guides/porting_guide_core_2.18.html)
- [ansible-core 2.19](https://docs.ansible.com/ansible/latest/porting_guides/porting_guide_core_2.19.html): **data tagging and templating changes**. Templates in conditionals must be expressions, not `{{ '{{ ... }}' }}`; broken or untrusted templates fail instead of being passed through; implicit conversion of strings to booleans in conditionals is deprecated. Most playbook breakage comes from here.
- [ansible-core 2.20](https://docs.ansible.com/ansible/latest/porting_guides/porting_guide_core_2.20.html)
- [ansible-core 2.21](https://docs.ansible.com/ansible/latest/porting_guides/porting_guide_core_2.21.html)
- [ansible-core 2.22](https://docs.ansible.com/projects/ansible/devel/porting_guides/porting_guide_core_2.22.html)

To test your playbooks before the migration, run them against `ghcr.io/belfry-project/belfry-ee:{{ release.version }}` in AWX {{ awx.version }}: add it as an execution environment and select it in a copy of a job template. It works with AWX {{ awx.version }} too.

**`AWX EE ({{ awx.version }})`** stays registered with its old image `quay.io/ansible/awx-ee:{{ awx.version }}`, and job templates, projects, organizations or inventory sources that select it keep using it. Find them, and switch them to `AWX EE (latest)` or `AWX EE ({{ release.version }})`:

```bash
BELFRY=https://awx.example.com
curl -s -u admin "$BELFRY/api/v2/execution_environments/?image__startswith=quay.io/ansible" | python3 -m json.tool
# for each id found:
curl -s -u admin "$BELFRY/api/v2/unified_job_templates/?execution_environment=<id>" | python3 -m json.tool
curl -s -u admin "$BELFRY/api/v2/organizations/?default_environment=<id>" | python3 -m json.tool
```

Then delete the old execution environment if nothing uses it.

**Custom execution environments.** If you built your own EE on `quay.io/ansible/awx-ee`, rebuild it on `ghcr.io/belfry-project/belfry-ee:{{ release.version }}`, see [Execution environments](execution-environments.md#building-your-own). Your old images keep working in Belfry as long as they have a compatible ansible-runner, but they keep their old ansible-core.

**Collection and CLI.** Install `awx.awx` and `awxkit` from the [belfry releases](https://github.com/belfry-project/belfry/releases). The 24.6.1 versions from Galaxy and PyPI generally keep working against the Belfry API, since the API is the same, but they warn about the version difference and miss newer fields.

## Rolling back

**Not covered by the upgrade test.** The steps below work **only for a managed database**. For an external database, go to [External database](#rolling-back-external). A rollback restores the backup from [step 2](#2-take-a-backup) with awx-operator {{ awx.operator_version }}. Everything done in Belfry after the switch is lost. The database cannot be migrated back, so you cannot just reinstall the old operator over the upgraded instance.

1. Delete the Belfry instance, its secrets and its database volume. The operator keeps the secrets when the resource is deleted, and the restore must recreate them from the backup. **Do not delete the namespace**: the backup PVC is in it.

    ```bash
    kubectl -n awx delete awx awx --wait --timeout=10m
    kubectl -n awx delete secret --ignore-not-found awx-admin-password awx-secret-key \
      awx-broadcast-websocket awx-postgres-configuration awx-receptor-ca awx-receptor-work-signing
    kubectl -n awx delete pvc --ignore-not-found postgres-15-awx-postgres-15-0 postgres-18-awx-postgres-18-0
    ```

2. Reinstall awx-operator {{ awx.operator_version }}, with the [kube-rbac-proxy workaround](#1-check-the-prerequisites):

    ```bash
    kubectl -n awx delete deployment awx-operator-controller-manager
    kubectl apply -k path/to/awx-operator-kustomization/
    ```

3. Restore the backup:

    ```yaml title="awxrestore.yaml"
    apiVersion: awx.ansible.com/v1beta1
    kind: AWXRestore
    metadata:
      name: awx-rollback
      namespace: awx
    spec:
      deployment_name: awx
      backup_name: awx-before-belfry
    ```

    ```bash
    kubectl apply -f awxrestore.yaml
    kubectl -n awx wait awxrestore/awx-rollback --for=jsonpath='{.status.restoreComplete}'=true --timeout=60m
    ```

The restored `AWX` resource gets the spec from the backup, so it runs AWX {{ awx.version }} again.

### Rolling back with an external database { #rolling-back-external }

**Not covered by the upgrade test.** Deleting the `AWX` resource does not touch an external database, so it still has the Belfry schema, which AWX {{ awx.version }} cannot use. Going back means putting back the snapshot that you took [before the switch](#external-database).

1. Stop Belfry: scale the operator deployment and the web and task deployments to 0, as in the [snapshot step](#external-database).
2. Restore the snapshot into an **empty new database** (a new database on the same server, or a new server from your provider's snapshot) and point the `host` or `database` of your database configuration secret to it. Keep the migrated database until you are sure you do not need it.
3. Reinstall awx-operator {{ awx.operator_version }} as in step 2 of the managed rollback above, and apply your saved `awx-before-belfry.yaml` (without the `status` and the generated metadata) so that it starts AWX {{ awx.version }} again with the old database secret.

Do not restore the `AWXBackup` over the migrated database with an `AWXRestore` unless you know what you do: it runs `pg_restore --clean` into the database named in the backup, which fails on the Belfry schema, unless the restore has `force_drop_db: true`, which drops and recreates that database.

!!! note "Restoring the AWX backup with belfry-operator"
    You can also restore the AWX {{ awx.version }} backup with **belfry-operator**: the restored instance then runs Belfry, and the operator migrates the restored database with a migration Job. This is how to start over if the in-place switch failed halfway, or how to migrate into a new instance (or another cluster) while the AWX instance keeps running. **With an external database, do not do this**: the restore uses the database host stored in the backup and runs `pg_restore --clean` there, also from another namespace or cluster, so it overwrites your real database. The restored instance gets the admin password of the AWX instance; read it from the secret named in `status.adminPasswordSecret` of the new `AWX` resource. The upgrade test covers this path.

## What the upgrade test covers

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

**Not covered:** the Helm and release-manifest ways of switching, an external database (also the version of PostgreSQL it needs), AWX versions before {{ awx.version }}, rolling back with awx-operator, OpenShift, ingress and routes, LDAP/SAML/OIDC, execution and hop nodes, mesh ingress, custom EEs, multiple instances per namespace, and large databases (the migration of a large job event table takes longer). Please [report](https://github.com/belfry-project/belfry-operator/issues) how your migration went, especially for these.
