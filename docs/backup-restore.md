# Backup and restore

Backups work as with awx-operator, with the same `AWXBackup` and `AWXRestore` resources. A backup contains the PostgreSQL database dump **and** the secrets that go with it (the secret key that encrypts credentials, the admin password, the PostgreSQL configuration, receptor certificates), and the spec of the `AWX` resource. Both are needed to restore: a database dump without the secret key cannot decrypt your credentials.

## Taking a backup

```yaml title="awxbackup.yaml"
apiVersion: awx.ansible.com/v1beta1
kind: AWXBackup
metadata:
  name: awx-backup-2026-11-05
  namespace: awx
spec:
  deployment_name: awx
  # Optional:
  # backup_storage_class: standard
  # backup_storage_requirements: 20Gi
  # use_db_compression: true
```

```bash
kubectl apply -f awxbackup.yaml
kubectl -n awx get awxbackup awx-backup-2026-11-05 -o jsonpath='{.status}{"\n"}'
```

The backup is done when the status shows `backupDirectory` (and `backupClaim`, the PVC it is in). By default the operator uses the PVC `<instance name>-backup-claim` (for example `awx-backup-claim`). It creates it when it is missing, with 5Gi and the default storage class unless you set `backup_storage_requirements` and `backup_storage_class`, and later backups reuse it. Use `backup_pvc` for another, existing PVC.

Deleting the `AWXBackup` resource keeps the backup data, unless you set `clean_backup_on_delete: true` (default `false`). Deleting the namespace deletes the PVC too. The operator has no retention: every backup stays in its own directory (`/backups/tower-openshift-backup-<time>`) on the PVC until you delete it, so make the PVC large enough for the backups you keep, or delete old `AWXBackup` resources that have `clean_backup_on_delete: true`.

A backup directory has three files: `tower.db` (the database dump, in PostgreSQL's custom format), `secrets.yml` (the secrets) and `awx_object` (the `AWX` spec). An instance that works after a [restore into a new instance name](#restoring) is the only real proof that a backup is good: try that from time to time.

For the choices around backups of an external database, see [Planning](planning.md#who-makes-the-backups). For scheduled backups, create `AWXBackup` resources from a CronJob, or with your GitOps tool. All fields are in the [operator reference](https://belfry-project.github.io/docs/operator/), and in the CRD:

```bash
kubectl explain awxbackup.spec
```

### When a backup fails, and special cases (1.4.3)

- A backup that fails removes the directory it made (only that one) and says so. The `Failure` condition holds the exit code and the last lines of the error of `pg_dump`, with the password replaced.
- The backup contains the image pull secrets that the `AWX` resource names in `image_pull_secrets`. A Secret that does not exist is a warning in the log of the operator and in `status.backupWarnings`, and the backup goes on.
- **No task pod.** The setting `precreate_partition_hours` (default 3, in the `AWXBackup`) needs a running task pod, because it runs `awx-manage precreate_partitions` there. In 1.4.3 a backup of an instance without a running task pod (stopped, or crashing) goes on without precreating the partitions and says so. In 1.4.2 and older the backup fails there. Workaround for those versions: set `precreate_partition_hours: 0` in the `AWXBackup`.
- A backup or restore ends when the database does not answer, with a connect timeout and keepalives. A large backup has no time limit.
- **Encrypted connections.** Backups and restores use the `sslmode` of the database Secret. With `verify-ca` and `verify-full`, the certificate of the database is checked against the public certificate authorities and those in `bundle_cacert_secret`, as the application does.

## Copying a backup off the cluster

A backup in a PVC in the same namespace does not protect you against losing the cluster or the namespace. Copy it somewhere else, for example with a temporary pod that mounts the backup PVC (the name is in `status.backupClaim` of the backup):

```bash
BACKUP_PVC=$(kubectl -n awx get awxbackup awx-backup-2026-11-05 -o jsonpath='{.status.backupClaim}')
kubectl -n awx run backup-copy --restart=Never --image=busybox --overrides='
{"spec": {"containers": [{"name": "backup-copy", "image": "busybox", "command": ["sleep", "3600"],
  "volumeMounts": [{"name": "backup", "mountPath": "/backups"}]}],
  "volumes": [{"name": "backup", "persistentVolumeClaim": {"claimName": "'"$BACKUP_PVC"'"}}]}}'
kubectl -n awx wait pod/backup-copy --for=condition=Ready
kubectl -n awx cp backup-copy:/backups ./awx-backups
kubectl -n awx delete pod backup-copy
```

## Restoring

Restore into a **new** instance name, or delete the existing instance first. Even under a new name, the restored instance uses some of the original secret names (`<original>-admin-password`, `<original>-secret-key`, `<original>-broadcast-websocket`), and the restore overwrites them with the backed-up values, which is harmless for a backup of the same instance. The admin password is the one from the backup: read it from the secret named in `status.adminPasswordSecret` of the restored `AWX` resource. When you delete an `AWX` resource, the operator keeps its secrets, and the PostgreSQL PVC stays too; delete them if you restore under the same name, so that the restore recreates them from the backup:

```bash
kubectl -n awx delete awx awx --wait
kubectl -n awx delete secret --ignore-not-found awx-admin-password awx-secret-key \
  awx-broadcast-websocket awx-postgres-configuration awx-receptor-ca awx-receptor-work-signing
kubectl -n awx delete pvc --ignore-not-found postgres-15-awx-postgres-15-0 postgres-18-awx-postgres-18-0
```

The PVC is `postgres-18-...` since 1.1.0, which moved the managed database to [PostgreSQL 18](upgrade.md#postgresql-18). Instances from belfry-operator 1.0.0 or awx-operator used `postgres-15-...`, which the move keeps. A backup made from PostgreSQL 15 restores into PostgreSQL 18.

```yaml title="awxrestore.yaml"
apiVersion: awx.ansible.com/v1beta1
kind: AWXRestore
metadata:
  name: awx-restore
  namespace: awx
spec:
  deployment_name: awx          # the instance to create
  backup_name: awx-backup-2026-11-05
```

```bash
kubectl apply -f awxrestore.yaml
kubectl -n awx get awxrestore awx-restore -o jsonpath='{.status}{"\n"}'
```

The restore is done when the status shows `restoreComplete: true`. The operator then creates the `AWX` resource with the spec from the backup, and starts it. As after an [install](install.md#2-create-the-awx-resource), wait with `kubectl -n awx wait --for=create deployment/awx-web deployment/awx-task` before `kubectl rollout status` (kubectl 1.31 or newer). If the backup comes from an older version (also an AWX {{ awx.version }} backup), the operator migrates the restored database to its Belfry version with a migration Job, as in an upgrade.

**External database (Belfry 1.4.0 and newer).** Before it writes anything, the restore counts the AWX tables in the database it would write to. If there are any, it stops with a message on the `AWXRestore` (a `Failure` condition and an event) and changes nothing. To replace the data on purpose, set `confirm_overwrite_external_database: true` in the `AWXRestore`. This field is destructive. `force_drop_db` only says how the database is emptied (drop and recreate, needs the CREATEDB right): it is not consent. To restore into **another** database, set `spec_overrides.postgres_configuration_secret` to a Secret that exists; the backup's database secret is then not applied. An empty database needs no confirmation. `force_drop_db` checks first that the database user has the CREATEDB right (or is a superuser) and owns the database, before it drops anything; if not, the restore stops with nothing written, and without `force_drop_db` it empties the database itself. **Do not use `force_drop_db` with a user without CREATEDB on 1.3.x or older: those versions drop the database first and then fail.** A restore into an external PostgreSQL older than 17 completes in 1.4.0 (in 1.0.0 to 1.3.3 it never finished). Stop other instances that use the same database yourself. A retry of the same half-finished restore does not need the confirmation again. Older operators write to the original database without asking.

!!! note "Restoring right after you deleted the instance (1.0.0 to 1.3.3)"
    In these versions, an `AWXRestore` created a few seconds after the `AWX` resource of the same name was deleted could hang for up to 24 hours: the operator was still working on the deleted resource and the two waited for each other. **Workaround:** restart the operator pod, for example `kubectl -n NS rollout restart deployment/awx-operator-controller-manager` (check the name of your operator deployment with `kubectl -n NS get deployment`). The restore then completes by itself (about 2 minutes in our test). Belfry 1.4.0 fixes this: the run of the deleted resource ends, and the new one gets its own run.

If a restore fails, for example because the backup PVC was not reachable, fix the cause: the operator retries the `AWXRestore` on its own. You can also delete it and apply it again, or restore into the same instance with a new `AWXRestore`. Before restoring, the operator drops and recreates the database it manages, so a database that a failed restore left half-filled, or the database of an existing instance, is replaced by the backup. This is new in 1.2.0 ([belfry-operator#35](https://github.com/belfry-project/belfry-operator/pull/35)); with 1.1.0 and earlier, and with awx-operator, such a restore fails with `cannot drop inherited constraint`. An external database (`postgres_configuration_secret` with `type: unmanaged`) is not dropped unless you set `force_drop_db: true` in the `AWXRestore`.

**While a restore runs or has failed (1.4.3).** An `AWX` resource does not start, and does not change, while an `AWXRestore` for the same instance is not complete, so it never starts on a half restored database. `status.waitingForRestore` of the `AWX` resource names the `AWXRestore` that it waits for. If that restore failed, fix the cause, or delete the failed `AWXRestore` to end the wait. When a restore fails **before** it changed the database, the instance runs again with the data it had. When the database may be half restored, the instance stays idle (`idle_deployment: true`), and `status.instanceIdle` of the `AWXRestore` says what to do. When the database is good again, set `idle_deployment` to `false` in the `AWX` resource.

**Secrets and migration (1.4.3).** The Secrets of a backup are restored byte for byte, also a value with a line break at the end, leading spaces or a carriage return. After a restore into an existing instance, the finished migration Jobs of the instance are removed, so the database migration runs again for the restored data. A backup that is not complete gives a message that says so.

To restore from a backup that is not an `AWXBackup` resource any more, set `backup_pvc` and `backup_dir` instead of `backup_name`.

!!! note "Tested"
    The [upgrade test](migrate.md#what-the-upgrade-test-covers) backs up AWX {{ awx.version }} with awx-operator {{ awx.operator_version }}, restores it with belfry-operator into a new instance, and checks the data, the credential secrets and a new job there ([belfry-operator#17](https://github.com/belfry-project/belfry-operator/pull/17)).

    Use a belfry-operator release that includes [#23](https://github.com/belfry-project/belfry-operator/pull/23) and [#25](https://github.com/belfry-project/belfry-operator/pull/25), which every release does: without #23, backup and restore pods could not reach the managed PostgreSQL on clusters that enforce NetworkPolicies, and without #25 a restore left empty `<new instance>-admin-password` and similar secrets.
