# Prepare: what to check on any route

Do these checks before you start any route. Each one has a command, what you should see, and what to do if you do not. Run the commands in one terminal, so that the variables stay set.

!!! note "Status"
    Not yet tested as written. The commands only read, they change nothing in your cluster.

## 0. Use Belfry 1.4.0 or newer

Use **Belfry 1.4.0 or newer**. It is the first version that keeps your login settings and API tokens when it migrates, and it has single sign-on (OIDC and SAML). 1.3.3 is the minimum for any migration: before it, most cloud credential types (AWS, Azure, VMware, GCE, OpenStack, Satellite, RHV, Insights, GitHub, GitLab) did not inject their environment variables into jobs, and the lookups of some credential types did not work. The commands in this guide use the release set for this site (`{{ release.version }}`). If that version is older than 1.4.0, use a newer one in every command (the operator manifest, the CRDs, the chart version).

The real-server tests of the side by side route ran on **1.4.0-rc.2**, the release candidate of 1.4.0. The final 1.4.0 images were not run through those steps.

## 1. Set your names

The commands use shell variables and two small functions, so that you only edit this block. `old` runs `kubectl` against your AWX, `new` against Belfry. On one cluster, both use the same context.

```bash
OLD_CTX=$(kubectl config current-context)
OLD_NS=awx          # namespace of your AWX
OLD_NAME=awx        # name of your AWX resource
old() { kubectl --context "$OLD_CTX" -n "$OLD_NS" "$@"; }
```

If you do not know the namespace and the name:

```bash
kubectl get awx --all-namespaces
```

**Check:** it lists your `AWX` resource. **If not:** you may be in the wrong cluster, `kubectl config get-contexts` lists them.

## 2. Check the versions

```bash
old get awx "$OLD_NAME" -o custom-columns=NAME:.metadata.name,VERSION:.status.version
old get deployment awx-operator-controller-manager \
  -o jsonpath='{.spec.template.spec.containers[?(@.name=="awx-manager")].image}{"\n"}'
```

**Check:** the first command prints `{{ awx.version }}`, the second `quay.io/ansible/awx-operator:{{ awx.operator_version }}`. **If not:** you have an older version, see [older AWX versions](older-versions.md). If your deployment has another name, `old get deployment` lists it.

## 3. Save the secret key

The secret key encrypts every credential and notification password in the database. A database copy without the secret key is useless. Save it now, and store the file like a password:

```bash
old get awx "$OLD_NAME" -o jsonpath='{.spec.secret_key_secret}{"\n"}'
```

If this prints nothing, the secret is called `<name>-secret-key`.

```bash
old get secret "$OLD_NAME-secret-key" -o yaml > awx-secret-key.yaml
```

**Check:** `awx-secret-key.yaml` has a `secret_key:` entry under `data:`. **If not:** use the name that the first command printed.

**Keep it.** Belfry must get exactly this key. On the routes that start a new instance, you copy the Secret (side by side, step 7). If your old installation renders the Secrets from chart values (`customSecrets.secretKey.key` and `customSecrets.admin.password` in the values of the old stack), give Belfry the same two values. Check the key in the cluster before you start, without printing it into a log (the length must be what you expect):

```bash
old get secret awx-secret-key -o jsonpath='{.data.secret_key}' | base64 -d | wc -c
```

## 4. Find out which database you use

```bash
DB_SECRET=$(old get awx "$OLD_NAME" -o jsonpath='{.spec.postgres_configuration_secret}')
DB_SECRET=${DB_SECRET:-$OLD_NAME-postgres-configuration}
old get secret "$DB_SECRET" -o jsonpath='{.data.type}' | base64 -d; echo
```

**Check:** it prints `managed` (the operator runs PostgreSQL for you) or `unmanaged` (**external**: a server you run, or a service of your provider). Remember which one: the routes differ.

For an external database, also check the version. It must be **14 or newer**:

```bash
PGPASSWORD=$(old get secret "$DB_SECRET" -o jsonpath='{.data.password}' | base64 -d) \
psql -h "$(old get secret "$DB_SECRET" -o jsonpath='{.data.host}' | base64 -d)" \
     -U "$(old get secret "$DB_SECRET" -o jsonpath='{.data.username}' | base64 -d)" \
     -d "$(old get secret "$DB_SECRET" -o jsonpath='{.data.database}' | base64 -d)" \
     -Atc 'show server_version'
```

**Check:** the version is 14 or higher. PostgreSQL 15 should work; PostgreSQL 18 is the tested one. **If it is 12 or 13:** upgrade the database first, while AWX {{ awx.version }} still runs, check that AWX works, and take a snapshot between the two changes. **If the command cannot connect:** run it from a pod in the cluster, or from a machine that may reach the database.

Two more database facts:

- **Do not use PgBouncer in transaction pooling mode** between Belfry and the database. Belfry uses `LISTEN` and `NOTIFY` and session locks, which break there. A direct connection or session pooling works.
- **TLS to the database.** For `sslmode: verify-ca` or `verify-full`, the pods need the CA certificate of the database server. Pass it with `bundle_cacert_secret`, see [custom CA](#7-custom-ca-certificates).

## 5. Look at your AWX resource

```bash
old get awx "$OLD_NAME" -o yaml > awx-before-belfry.yaml
grep -nE 'image|ee_images|auto_upgrade|ldap_|ingress|hostname|annotations|bundle_cacert|extra_settings|extra_volumes|projects_|replicas|secret' awx-before-belfry.yaml
```

The file contains secret names, not secrets. Go through the output:

- **`image`, `image_version`, `ee_images`, `control_plane_ee_image`, `init_container_image`**: if they point to `quay.io/ansible/awx`, remove them (the operator then deploys the Belfry version it was released with), or set them to `ghcr.io/belfry-project/belfry` and `{{ release.version }}`. `image` and `image_version` must be set **together, or not at all**; Belfry's CRD rejects only one of them. The same rule holds for the Redis, PostgreSQL and metrics-utility image fields.
- **`redis_image`, `redis_image_version`**: remove them to get Redis 8.
- **`postgres_image`, `postgres_image_version`**: for a managed database, remove them (or point to a PostgreSQL 18 image). For an external database they do nothing.
- **`auto_upgrade: false`**: the operator then does not touch a running instance. Set it to `true` for the migration.
- **`ldap_cacert_secret`, `ldap_password_secret`**: LDAP login is gone in Belfry, so these do nothing. Remove them.
- **`extra_settings` and `extra_settings_files`**: still work, but settings that only configured LDAP, SAML, OIDC, RADIUS, TACACS+ or OAuth tokens do nothing. Configure single sign-on in Belfry instead, see [Single sign-on](../sso.md).
- **`kube-rbac-proxy` in the old operator.** If the old operator still uses `gcr.io/kubebuilder/kube-rbac-proxy`, that image is gone; replace it in the values of the old stack. This worked in the side by side test: `operator-controller-containers: {kube-rbac-proxy: {image: quay.io/brancz/kube-rbac-proxy:v0.15.0}}`.
- **Everything with `secret`, `configmap` or `claim` in its name**: every one of them must exist in the place where Belfry runs. See the route page.

## 5b. Data that the migration changes

Three changes in the database that you should know before. All are **not yet tested** on a real database, except where said.

**Duplicate names are renamed.** AWX 24.6.1 allowed two job templates, two projects, or two workflow job templates with the same name in the same organization. Belfry does not. Migration 0200 renames them: the oldest keeps its name, the next ones get `_dup1`, `_dup2` and so on. Find them **before**, on the old database (a read-only query, run it on the copy or the old server):

```sql
SELECT ct.model, u.organization_id, u.name, count(*)
  FROM main_unifiedjobtemplate u
  JOIN django_content_type ct ON ct.id = u.polymorphic_ctype_id
 WHERE ct.app_label = 'main' AND ct.model IN ('jobtemplate', 'project', 'workflowjobtemplate')
 GROUP BY ct.model, u.organization_id, u.name
HAVING count(*) > 1
 ORDER BY 1, 2, 3;
```

**Check:** no rows means nothing is renamed. Otherwise rename them yourself in AWX, so that scripts and workflows that use the names keep working, or accept the `_dup` names and look at the list afterwards (`name__contains=_dup` on the API).

**Nested teams are flattened once.** AWX 24.6.1 let a team be a member of another team. Belfry has no teams of teams. Migration 0203 gives the members of a nested team direct membership in the outer team, **once**, when it runs. Later changes to the nested team do not follow. Before the migration, list the teams that have teams as members, and decide who should belong where afterwards. Check roles afterwards.

**A newer ansible-core in the execution environment.** `AWX EE (latest)` and the control plane EE point to `belfry-ee` after the migration, with ansible-core {{ release.ansible_core }} instead of {{ awx.ansible_core }} (eight of the thirteen collections have a new major version). To keep your playbooks on the old image at first, select the old execution environment `AWX EE ({{ awx.version }})` (image `quay.io/ansible/awx-ee:{{ awx.version }}`, it stays registered) **in each job template before you migrate**, so that none relies on the default. This is done on the old AWX, and the list of templates without one is:

```bash
OLD_URL=https://awx.example.com
curl -sk -u "admin:$ADMIN_PW" "$OLD_URL/api/v2/job_templates/?execution_environment__isnull=true&page_size=200" | jq '.count, [.results[].name]'
EE_ID=$(curl -sk -u "admin:$ADMIN_PW" -G "$OLD_URL/api/v2/execution_environments/" --data-urlencode "name=AWX EE ({{ awx.version }})" | jq '.results[0].id')
echo "$EE_ID"
```

Then set the environment for each template in the list (UI, or `PATCH /api/v2/job_templates/<id>/` with `{"execution_environment": <EE_ID>}`). Do the same for projects, organizations and inventory sources that you want to keep on the old image. Switch templates to the new image one by one, as you test them, see [After the migration](after.md#execution-environments-and-playbooks). **Not yet tested.**

## 6. Check how people and scripts log in

In AWX {{ awx.version }}, open Settings, then Authentication (or `GET /api/v2/settings/authentication/`). If LDAP, SAML, OIDC, GitHub, Google, Azure AD, RADIUS or TACACS+ is configured, you are affected: see [Login and API tokens](../migrate.md#login-methods). Write the settings down: you enter them again in the new login methods. Also list the clients that use tokens: in the UI, Users, then Tokens, or `GET /api/v2/tokens/`. With Belfry 1.4.0 or newer, personal tokens keep working.

- Make sure at least one **local superuser with a known password** exists. The `admin` user of the `AWX` resource is local. The operator sets its password to the value of the secret `<name>-admin-password` at every reconcile, so that password always works, and a password you changed in the UI is overwritten.
- Users that were created by LDAP, SAML, OIDC or another external login stay as user records, with their teams, roles and job history. AWX sets an unusable password for users created through RADIUS, TACACS+ and SAML, so they cannot log in with a password. If you use OIDC or SAML, set up the login method and switch on [Link existing users](../sso.md#linking). Otherwise an administrator must set a password for each user who needs access. See [After the migration](after.md#login-and-tokens).
- With Belfry 1.4.0 or newer the old login settings are kept (not used). With an older version they are deleted: save them first with `GET /api/v2/settings/all/` as an administrator.

## 6b. Notifications and company certificate authorities

Belfry refuses notifications to internal addresses until you list them, and it refuses a company CA certificate without the `keyUsage` extension. Both fail only after the switch. Check them now, on the old AWX: [Before you switch](../migrate.md#before-switch).

## 7. Custom CA certificates

If you use a private CA (for the database, for Git servers, for notification targets or for the ingress), look for `bundle_cacert_secret` in your resource. It is still supported. Copy the secret to wherever Belfry runs.

```bash
old get awx "$OLD_NAME" -o jsonpath='{.spec.bundle_cacert_secret}{"\n"}'
```

**Check:** the name of the secret, or nothing. The secret has the key `bundle-ca.crt`.

## 8. Check the ingress

The operator creates an `Ingress` from the fields `ingress_class_name`, `ingress_annotations`, `ingress_hosts` (or `hostname`) and the TLS secret. Nothing in it is specific to one controller: the annotations are copied as they are. **Copy these fields unchanged to Belfry; do not translate them.** An annotation of one ingress controller is ignored by another.

```bash
old get ingress -o wide
old get awx "$OLD_NAME" -o jsonpath='class={.spec.ingress_class_name}{"\n"}annotations={.spec.ingress_annotations}{"\n"}'
```

**Check:** the class and annotations are what your controller needs. Afterwards, check that live job output works (it uses the `/websocket/` path, which some controllers need an annotation for), and that large uploads and long requests are not cut off by the controller's own limits.

## 9. Webhooks and callback URLs

Webhooks (GitHub, GitLab) and provisioning callbacks are stored in the database and **survive**. The URLs that call them are in other systems: your Git server, your CI and your provisioning scripts. They contain the host name of your AWX. If Belfry keeps the same host name (a DNS switch), nothing changes. If the host name changes, you must change those URLs, and the setting `TOWER_URL_BASE`. Write down where they are used.

## 10. Test your playbooks on the new execution environment

Belfry's execution environment has ansible-core {{ release.ansible_core }} instead of {{ awx.ansible_core }}. Test your playbooks **before** you migrate. Add `ghcr.io/belfry-project/belfry-ee:{{ release.version }}` as an execution environment in AWX {{ awx.version }} (it works there too) and run copies of your job templates with it. See [After the migration](after.md#execution-environments-and-playbooks) for the porting guides.

## 11. Cluster checks

- **Images.** The nodes must be able to pull `ghcr.io/belfry-project/belfry`, `belfry-ee` and `belfry-operator`, `docker.io/redis:8` and `quay.io/sclorg/postgresql-18-c10s` (managed database). For a mirror, see [Execution environments](../execution-environments.md#private-registries).
- **NetworkPolicies.** belfry-operator creates default NetworkPolicies (default deny, with allow rules for web and the database). On a cluster that enforces them, this is new behaviour. Connections that come **in** from outside the cluster to the task pod, for example from execution nodes, need testing.
- **kube-rbac-proxy.** The awx-operator {{ awx.operator_version }} manifests use the image `gcr.io/kubebuilder/kube-rbac-proxy:v0.15.0`, which **no longer exists**. A running operator pod keeps working; a rescheduled pod fails with `ImagePullBackOff`. You need a working old operator for a backup and for [going back](going-back.md). If it does not run, use the workaround in [In place with kustomize](in-place-kustomize.md#old-operator-image). Belfry's operator does not use kube-rbac-proxy.
- **Storage.** A managed database that is moved to PostgreSQL 18 needs a second volume of the same size (in place route). Projects on a shared volume: see the route page.
