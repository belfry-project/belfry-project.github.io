# Uninstalling

Removing Belfry takes several steps, and some of them delete data for good: the database volume, your backups, or everything in the namespace. Do them in this order. The examples use the namespace `awx` and an instance named `awx`.

## What stays behind, and what deletes data

| You delete | What goes | What stays |
|---|---|---|
| The `AWX` resource | The deployments, the PostgreSQL StatefulSet, services, the ingress, config maps, NetworkPolicies and other objects the operator made | The **database volume** (PVC `postgres-18-awx-postgres-18-0`, with all your data). The **secrets** (admin password, secret key, database configuration, broadcast, receptor), unless `garbage_collect_secrets` is `true`. The backup PVC and every `AWXBackup` and `AWXRestore` resource. The operator and the CRDs. |
| An `AWXBackup` resource | The resource. With `clean_backup_on_delete: true` in it: the backup directory on the PVC | The backup data, unless that is set. The backup PVC (`awx-backup-claim` by default) always stays. |
| A PVC | The volume and its data, if the storage class reclaims volumes (`reclaimPolicy: Delete`, the usual default of dynamic provisioning) | |
| The namespace | **Everything in it**: the instance, all PVCs including the database and the backups, all secrets, the operator if it runs there | |
| The CRDs | **Every `AWX`, `AWXBackup`, `AWXRestore` and `AWXMeshIngress` resource in the whole cluster**. The CRDs are cluster-wide, and shared with an awx-operator, if you run one in another namespace. | PVCs and secrets |
| The operator while `AWXBackup` or `AWXMeshIngress` resources exist | The operator | Those resources, which stay in `Terminating`: they carry a finalizer that only the operator removes |

A new `AWX` resource with the same name uses the secrets and the database volume that are left over. That is what you want to recover an instance, and not what you want for a clean start. See [Restoring](backup-restore.md#restoring).

## 1. Keep what you need

- Take a [final backup](backup-restore.md#taking-a-backup) and [copy it off the cluster](backup-restore.md#copying-a-backup-off-the-cluster). Without the secret key in it, the database is of no use, see [Planning: What to save](planning.md#what-to-save).
- Note the secrets you use that are not in the backup, such as passwords of external systems.

## 2. Delete backups, restores and mesh ingresses

Do this while the operator still runs, because of the finalizers. Set `clean_backup_on_delete: true` in an `AWXBackup` first if you want its data removed from the backup PVC.

```bash
kubectl -n awx delete awxbackup,awxrestore,awxmeshingress --all
```

The command also works when there are none of a kind.

## 3. Delete the instance

`garbage_collect_secrets: true` in the `AWX` resource (default `false`) makes the operator delete the secrets together with the instance. It is meant to be set from the start: it was not tested on an instance that ran without it, so check what is left afterwards.

```bash
kubectl -n awx delete awx awx --wait
kubectl -n awx get pvc,secret
```

The second command shows what is left. If you used `projects_persistence`, check the list for the PVC `awx-projects-claim`. A PVC you named in `projects_existing_claim` is never touched by the operator.

## 4. Delete the data

This cannot be undone. Delete only what you really want gone: the volume of the managed database, the secrets (use the names from `get secret`; the names are different if you set `admin_password_secret`, `secret_key_secret`, `broadcast_websocket_secret` or `postgres_configuration_secret`), and the backup PVC.

```bash
kubectl -n awx delete pvc --ignore-not-found postgres-15-awx-postgres-15-0 postgres-18-awx-postgres-18-0
kubectl -n awx delete secret --ignore-not-found awx-admin-password awx-secret-key \
  awx-broadcast-websocket awx-postgres-configuration awx-receptor-ca awx-receptor-work-signing
kubectl -n awx delete pvc --ignore-not-found awx-backup-claim
```

The PVC `postgres-15-...` only exists on instances from belfry-operator 1.0.0 or awx-operator, see [PostgreSQL 18](upgrade.md#postgresql-18). An external database is not touched by any of this: remove it yourself.

## 5. Remove the operator

=== "Release manifest or Kustomize"

    **Deleting the manifest deletes the namespace `awx`** with everything left in it, and the CRDs (so all custom resources of the cluster). Do it only after steps 2 to 4, or when you want exactly that:

    ```bash
    kubectl delete -f {{ release.operator_manifest }}
    ```

    With Kustomize, `kubectl delete -k .` in the directory of your `kustomization.yaml` does the same. To remove only the operator and keep the namespace and the data:

    ```bash
    kubectl -n awx delete deployment awx-operator-controller-manager
    ```

=== "Helm"

    ```bash
    helm -n awx uninstall belfry-operator
    ```

    This removes the operator. The `AWX` resource and its secret key, database and admin password secrets stay when the chart created them (`AWX.enabled`), as from chart 1.4.0 (value `keepOnUninstall`, default `true`): the secret key is what makes your credentials readable. To remove the instance on purpose, set `keepOnUninstall: false`, run `helm upgrade`, and then uninstall, with the same results as step 3. Charts before 1.4.0 delete the `AWX` resource and these secrets at once. Helm keeps the CRDs and the namespace. Delete them yourself, if you want that:

    ```bash
    kubectl delete crd awxs.awx.ansible.com awxbackups.awx.ansible.com \
      awxrestores.awx.ansible.com awxmeshingresses.awx.ansible.com
    kubectl delete namespace awx
    ```

Do not delete the CRDs while another operator in the cluster, such as awx-operator, still uses them.
