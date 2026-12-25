# Upgrading Belfry

A Belfry upgrade works like an awx-operator upgrade: you install the new belfry-operator release, and it upgrades every `AWX` resource in its namespace to the Belfry version it was released with.

## Before you upgrade

1. Read the [release notes](https://github.com/belfry-project/belfry/releases) of every release between yours and the new one. Breaking changes are only made in a new major version, see [Releases and support](releases.md).
2. [Take a backup](backup-restore.md#taking-a-backup).
3. Check that your `AWX` resource does not pin `image` and `image_version`, unless you want to upgrade them yourself.

Each release of belfry, belfry-ee and belfry-operator has the same version number, and the operator of a release deploys the application and EE images of that release.

## Upgrade the operator

=== "Release manifest"

    ```bash
    kubectl apply --server-side -f https://github.com/belfry-project/belfry-operator/releases/download/<version>/belfry-operator.yaml
    ```

=== "Kustomize"

    Change the `ref` and `newTag` in your `kustomization.yaml` to the new version, then:

    ```bash
    kubectl apply -k .
    ```

=== "Helm"

    Apply the CRDs first ([why](#helm)), then upgrade the chart:

    ```bash
    kubectl apply --server-side --force-conflicts \
      -k "https://github.com/belfry-project/belfry-operator/config/crd?ref=<version>"
    helm repo update
    helm upgrade belfry-operator {{ release.helm_repo_name }}/{{ release.helm_chart }} -n awx --version <chart version> -f values.yaml
    ```

### Helm and CRDs { #helm }

Helm installs the CRDs from the chart's `crds/` directory on `helm install`, but never updates them on `helm upgrade`. Apply them from the operator release before every chart upgrade, as above. `--force-conflicts` takes over the fields that Helm set.

## Watch the upgrade

Then watch the upgrade:

```bash
kubectl -n awx rollout status deployment/awx-operator-controller-manager
kubectl -n awx get pods,jobs -w
kubectl -n awx get awx -o custom-columns=NAME:.metadata.name,VERSION:.status.version,FROM:.status.upgradedFrom
```

The operator runs the database migrations in a Job (`<name>-migration-<hash>`) before it rolls out the new web and task pods.

## PostgreSQL 18 { #postgresql-18 }

belfry-operator 1.0.0, like awx-operator {{ awx.operator_version }}, ran the managed database on PostgreSQL 15 (`quay.io/sclorg/postgresql-15-c9s`). From 1.1.0, belfry-operator runs it on **PostgreSQL 18** (`quay.io/sclorg/postgresql-18-c10s`). PostgreSQL 15 gets fixes until November 2027, PostgreSQL 18 until November 2030, so the move gives Belfry three more years on a supported database, and the newer planner and I/O improvements.

The operator migrates each instance once, during its first reconciliation after the upgrade from belfry-operator 1.0.0 or the [switch from awx-operator](migrate.md#5-watch-the-upgrade), the same way awx-operator moved from PostgreSQL 13 to 15:

1. It scales down the web and task deployments. **Belfry is unavailable until the migration is done**, which takes about as long as a dump and restore of your database.
2. It creates the StatefulSet `<name>-postgres-18` with a **new PVC** `postgres-18-<name>-postgres-18-0`, of the size and storage class in your `AWX` resource (`postgres_storage_requirements`, `postgres_storage_class`).
3. It copies the data from the old database with `pg_dump` and `pg_restore`, and points `<name>-postgres-configuration` to the new database.
4. It removes the old StatefulSet, Service and NetworkPolicy (`<name>-postgres-15`), sets `status.upgradedPostgresVersion` to `18`, and starts Belfry again.

What you need to do:

- [Take a backup](backup-restore.md#taking-a-backup) first, as for every upgrade.
- Make sure the cluster can provision **a second database volume of the same size**. The old PVC `postgres-15-<name>-postgres-15-0` is kept, so you can go back to it; delete it when the new version works:

    ```bash
    kubectl -n awx delete pvc postgres-15-awx-postgres-15-0
    ```

- If your `AWX` resource sets `postgres_image` or `postgres_image_version`, remove them (or point them to a PostgreSQL 18 image) before upgrading. Otherwise the operator migrates into your PostgreSQL 15 image.
- **External databases** (a `postgres_configuration_secret` of type `unmanaged`) are not touched. Upgrade them when it suits you; Belfry needs PostgreSQL 14 or newer (Django 5.2 requires it), and is tested with PostgreSQL 18.

Check the result:

```bash
kubectl -n awx get awx awx -o jsonpath='{.status.upgradedPostgresVersion}{"\n"}'
kubectl -n awx exec awx-postgres-18-0 -- psql -tAc 'SHOW server_version'
```

Backups made from PostgreSQL 15, by belfry-operator 1.0.0 or by awx-operator, restore into a PostgreSQL 18 database. The [upgrade test](migrate.md#what-the-upgrade-test-covers) checks the migration from AWX {{ awx.version }} and from belfry-operator 1.0.0, and backups and restores on both versions.

If something goes wrong, see [Troubleshooting](troubleshooting.md#the-migration-job). There is no rollback: the way back is the backup you took.

## Upgrading instances one at a time

With `auto_upgrade: false` in an `AWX` resource, the operator leaves a running instance alone. To upgrade it later, set `auto_upgrade: true`, wait for the upgrade, and set it back. See [auto upgrade](https://belfry-project.github.io/docs/operator/user-guide/advanced-configuration/auto-upgrade.html) in the operator reference.

## Upgrading to 1.4.0 { #upgrade-140 }

Any 1.x release can be upgraded straight to 1.4.0. Your `AWX` resource needs no changes, and nothing needs to be done by hand afterwards. Read this list first, because some things change on upgrade.

**Measured upgrade times** (small database, test cluster): 1.3.3 to 1.4.0 took 196 seconds, of which 70 seconds without service. 1.0.0 to 1.4.0 took 231 seconds, of which 109 seconds without service, including the move of the managed database from PostgreSQL 15 to 18. Larger databases take longer.

**Databases that came from AWX** get their migration history repaired automatically by `awx-manage migrate` before it migrates (1.4.0 and newer); there is nothing to do.

**Good to know if you come from AWX.** Belfry refuses notifications (webhook, Mattermost, Rocket.Chat, Grafana) to hosts that resolve to private, loopback or reserved addresses, until you list them in the setting `NOTIFICATION_IP_ALLOW_LIST` (Settings, System). This applies since 1.0.0, so a 1.x installation that already runs is not changed by 1.4.0. A CA certificate without the `keyUsage` extension is refused by Python 3.13 and newer. Details and the check: [Migrating](migrate.md#before-switch).

**Security fixes first (all 1.x).** What you have to do is in bold.

- **Use role on webhook and instance group credentials.** Before 1.4.0, a user who could edit one job template, workflow job template or instance group could attach a token credential (GitHub, GitLab, Bitbucket) or a Kubernetes credential of another organization to it. Belfry 1.4.0 requires the use role. Existing assignments are not removed: **review the webhook credentials of your templates and the credentials of your instance groups, and rotate tokens that were attached across organizations.**
- **Values in the custom resources are not evaluated** (CVE-2026-92982). A value with double curly braces (a Jinja2 template) in an `AWX`, `AWXBackup`, `AWXRestore` or `AWXMeshIngress` resource is used literally now. **Check your resources only if you used templates in them.**
- **No passwords in the metadata of Secrets.** Before, the operator wrote the admin password, the secret key and the database password into an annotation of its Secrets. 1.4.0 removes the annotation. **If people who may not read Secrets could read their metadata, change the admin password and the database password after the upgrade.** For the secret key, wait for the documented procedure.
- **OIDC login is bound to the browser that started it**, and PKCE is always on. Nothing to do. It matters only if you built your own links to the identity provider.

**From 1.3.3.**

- The operator runs the database migrations in the migration Job, as always. Without a login method, nothing changes for your users: local login works as before.
- **Single sign-on is off until you set it up.** See [Single sign-on](sso.md). Before you do, set the setting **Base URL of the service** (`TOWER_URL_BASE`, Settings, System) to your https address, and keep a local superuser as backup.
- **API tokens are available again** ([API tokens](api-tokens.md)). New tokens last one year by default (`API_TOKEN_EXPIRE_SECONDS`). Users of single sign-on cannot use tokens unless you set `ALLOW_OAUTH2_FOR_EXTERNAL_USERS`.
- **Tokens and login settings of an AWX migration.** If you migrated from AWX with a version before 1.4.0, they were deleted at that time and cannot be recovered. Only a migration with 1.4.0 or newer keeps them.
- **External database (not managed by the operator).** When the new image needs a database migration, the operator now **stops the old web and task pods** (scales them to 0) before it migrates, then starts the new pods. Expect downtime from that moment until the new pods are ready. The operator waits until the old pods have ended, so long-running jobs can lengthen it, up to `termination_grace_period_seconds`. Before, the old pods kept running while the schema changed. If the migration fails, the Deployments stay at 0 replicas until you fix the cause, and the next reconcile continues. The operator remembers the replica counts in the annotation `awx.ansible.com/replicas-before-migration`. With `auto_upgrade: false` nothing changes.
- **Database connections.** The operator now sets `connect_timeout` 10 seconds, TCP keepalives (`postgres_keepalives`, `postgres_keepalives_idle`, `postgres_keepalives_interval`, `postgres_keepalives_count`) and `tcp_user_timeout` 30000 milliseconds (new field `postgres_tcp_user_timeout` of the `AWX` resource) in the default database settings. A dead connection after a database outage or a failover is dropped after about 30 seconds instead of hanging. Queries that the database is still computing are not cut. Unix sockets are not affected. `extra_settings` can still override `DATABASES`.
- **Jobs after a database outage.** The task pod now waits up to 30 minutes (`DISPATCHER_DB_FINAL_UPDATE_TOLERANCE`, in seconds) to save the final status of a job, and keeps the job's receptor work unit until it is saved. Jobs whose work unit is gone end as `canceled` or `error` (never `successful`) after 5 minutes without events (`JOB_ORPHAN_GRACE_SECONDS`).
- **Before you use `force_drop_db` on 1.3.x or older:** do not use it with a database user that does not have the CREATEDB right. Those versions drop the database first and only then find out that they cannot create it again, and the data is gone. 1.4.0 checks the rights before it drops anything. Nothing to do after the upgrade.
- **Restore into an external PostgreSQL older than 17 now completes.** In 1.0.0 to 1.3.3 such a restore never finished (the `AWXRestore` stayed incomplete although the data was restored). Nothing to do. The failure message now holds the exit code and the last lines of the error output, with passwords replaced.
- **Migration Job.** The name of the migration Job now includes the database. After the upgrade the Job of an existing installation gets a new name once and runs again. It changes nothing when no migration is pending, and the pods keep running. Nothing to do.
- **Restoring an external database.** An `AWXRestore` of a backup of an installation with an external database now **refuses** to write into a database that already has AWX data. The restore stops with a message on the `AWXRestore` and changes nothing. To replace the data on purpose, set `confirm_overwrite_external_database: true` in the `AWXRestore`. `force_drop_db` is not consent: if you set it routinely, add the new field when you really want to overwrite. To restore into another database, use `spec_overrides.postgres_configuration_secret` (the Secret must exist). See [Backup and restore](backup-restore.md).
- **Custom resource definitions.** The four CRDs now carry `helm.sh/resource-policy: keep` and `argocd.argoproj.io/sync-options: Prune=false,Delete=false`, so Argo CD and kustomize no longer prune them. Deleting a CRD deletes every `AWX` resource in the cluster.
- **Helm: `helm uninstall` keeps your instance.** With `AWX.enabled: true`, the chart now keeps the `AWX` resource and the secret key, database and admin password secrets when you run `helm uninstall` (value `keepOnUninstall`, default `true`). Before, the uninstall deleted them, and without the secret key every credential in the database is lost. Scripts that relied on the old behaviour need extra steps: set `keepOnUninstall: false` and run `helm upgrade` before `helm uninstall`. To install again over the kept objects, see the README of the chart ("Uninstalling"). Apply the CRDs first, as for every chart upgrade ([why](#helm)).

**From 1.0.0 to 1.3.2.** All of the above, and the changes of 1.3.3:

- Credential types and external secret lookups that were missing (AWS, Azure, Google, VMware, OpenStack, HashiCorp Vault, CyberArk and others) are loaded again. Test a credential of a cloud type or a lookup after the upgrade.
- The `LOCAL_PASSWORD_MIN_*` settings apply again when a local password is set.
- System auditors from AWX {{ awx.version }} get their role back. Check who is a system auditor.
- 1.3.2 fixes `projects_persistence: true` (pods did not start in 1.1.0 to 1.3.1).

**Installations that run jobs with podman (not Kubernetes)** and upgrade from 1.3.0 or older: see the release notes of 1.3.1 (`DEFAULT_CONTAINER_RUN_OPTIONS` uses `--network pasta`). Installations with the operator are not affected.

**Migrating from AWX.** 1.3.3 is the minimum version, and 1.4.0 is the first one that keeps your old login settings and API tokens: see [Migrating](migrate.md#login-methods).

## Following `main`

The `:main` images are built from every commit on `main`. They are for testing and development, not for production: they can contain unreleased database migrations, and there is no supported way back to a release from them. To try them, deploy an operator built from `main` (`?ref=main` and `newTag: main` in Kustomize), which deploys `ghcr.io/belfry-project/belfry:main`.
