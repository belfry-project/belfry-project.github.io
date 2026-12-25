# Going back to AWX

!!! warning "Status: side by side tested, the other ways not yet"
    **Tested:** going back after a side by side cut-over (same cluster, external database, Argo CD, Belfry 1.4.0-rc.2 and 1.3.1, small synthetic database): the old AWX was usable again 287 s after the decision (1.3.1: 299 s). The old database was the same as at the freeze before the old AWX started (dump hash and write counters compared), its data equalled the state before the cut-over, tokens and credentials worked again, and the schedules fired exactly once again. **Not yet tested:** going back after an in place migration with an external database, and from a managed database with the awx-operator backup (that follows the restore that the upgrade test runs with belfry-operator, but not with awx-operator).

**The migrated database cannot be migrated back.** The migrations change the schema (they add tables, drop columns, and before 1.4.0 they also deleted login settings and tokens), and AWX {{ awx.version }} cannot use the result. So you can **never** reinstall the old operator over a migrated instance. Going back always means: **the state before the switch**, from something you saved before. Everything done in Belfry after the switch is lost, unless you export it.

Find your route:

| You migrated | Go to |
|---|---|
| side by side, and have not switched DNS yet | [Before the DNS switch](#before-the-dns-switch) |
| side by side, DNS already switched | [After the DNS switch](#after-the-dns-switch) |
| in place, managed database | [Managed database](#managed-database) |
| in place, external database | [External database](#external-database) |

Set the names as in [Prepare](prepare.md#1-set-your-names). **Never delete the namespace of the old AWX** while you think about going back: the backup volume and the secrets are in it.

## Before the DNS switch { #before-the-dns-switch }

Nothing changed for your users, the old AWX is only stopped. If the old operator and AWX were stopped (step 17 of [side by side](side-by-side.md)), start them again:

1. Stop the new Belfry task pod, so that nothing runs (do this first when you already started it):

    ```bash
    new scale deployment/awx-task --replicas=0
    ```

2. If you removed the old ingress (same cluster), the operator creates it again when it starts. Start the old operator and the old pods:

    ```bash
    old scale deployment/awx-operator-controller-manager --replicas=1
    ```

    The operator scales the web and task deployments up as part of its reconcile. If it does not within two minutes, scale them yourself:

    ```bash
    old scale deployment/"$OLD_NAME-web" deployment/"$OLD_NAME-task" --replicas=1
    ```

3. If a GitOps tool manages the old installation, switch its sync policy back on **after** this works. **With Argo CD (tested):** unfreeze in Git, the reverse of the freeze. Set the replicas of the old operator back to 1, then `web_replicas` and `task_replicas` of the `AWX` spec, and refresh Argo CD (remove the `argocd.argoproj.io/refresh` annotation, then set it to `hard`). The old operator recreated the Ingress by itself.

**Check:** `curl -s https://awx.example.com/api/v2/ping/ | jq .version` shows `{{ awx.version }}`, you can log in, and a job runs. The old database was not touched. **If the old ingress is missing:** `old get ingress`; the operator recreates it at the next reconcile, or restart the operator.

Then delete the rehearsal or the new instance when you have time.

## After the DNS switch { #after-the-dns-switch }

Belfry has been in use, and may have run jobs. Decide first what you want to keep from Belfry (job results, new templates): they are **not** in the old database. Then:

1. Switch Belfry off: scale its operator and its web and task deployments to 0 (and for GitOps, switch off sync).
2. **Schedules.** Belfry's schedules must not run any more, and the old ones must start. Starting the old AWX does that, as the old database has its own schedules, with the state of the day you stopped it.
3. Do the steps of [Before the DNS switch](#before-the-dns-switch).
4. Point the DNS name back to the old address, and the Git webhooks and callbacks back if you changed them.

**Check:** as above, and look at the **Jobs** list of the old AWX for ten minutes: the schedules that were due during the downtime may run once.

## Managed database { #managed-database }

**In place, managed database.** You restore the backup of step 2 of [in place with kustomize](in-place-kustomize.md#2-take-a-backup) with awx-operator {{ awx.operator_version }}. Everything done in Belfry after the switch is lost.

1. Delete the Belfry instance, its secrets and its database volumes. The operator keeps the secrets when the resource is deleted, and the restore must recreate them from the backup. **Do not delete the namespace**: the backup PVC is in it.

    ```bash
    old delete awx awx --wait --timeout=10m
    old delete secret --ignore-not-found awx-admin-password awx-secret-key \
      awx-broadcast-websocket awx-postgres-configuration awx-receptor-ca awx-receptor-work-signing
    old delete pvc --ignore-not-found postgres-15-awx-postgres-15-0 postgres-18-awx-postgres-18-0
    ```

    Replace `awx` by the name of your resource where it is the resource name. **Check:** `old get awx,pvc,secret` shows the backup PVC (`awx-before-belfry-claim`) and no `awx` resource.

2. Reinstall awx-operator {{ awx.operator_version }}, with the [workaround for the missing kube-rbac-proxy image](in-place-kustomize.md#old-operator-image):

    ```bash
    old delete deployment awx-operator-controller-manager
    kubectl apply -k path/to/awx-operator-kustomization/
    kubectl -n awx rollout status deployment/awx-operator-controller-manager --timeout=10m
    ```

    If you installed with Helm, install the old chart again with the old values instead: `helm upgrade <release> awx-operator/awx-operator --version <old chart version> -f values-before.yaml`. The CRDs stay the Belfry ones; the effect on the old operator is not tested.

3. Restore the backup:

    ```bash
    old apply -f - <<'EOF'
    apiVersion: awx.ansible.com/v1beta1
    kind: AWXRestore
    metadata:
      name: awx-rollback
    spec:
      deployment_name: awx
      backup_name: awx-before-belfry
    EOF
    old wait awxrestore/awx-rollback --for=jsonpath='{.status.restoreComplete}'=true --timeout=60m
    ```

**Check:** `old get awx -o custom-columns=NAME:.metadata.name,VERSION:.status.version` shows `{{ awx.version }}`, and you can log in. **If the restore does not finish:** `old logs deployment/awx-operator-controller-manager -c awx-manager --tail=100`.

## External database { #external-database }

**In place, external database.** Deleting the `AWX` resource does not touch an external database, so it still has the Belfry schema, which AWX {{ awx.version }} cannot use. Going back means putting back the **snapshot** that you took before the switch.

!!! danger "Do not restore the AWXBackup over the migrated database"
    An `AWXRestore` runs `pg_restore --clean` into the database named in the backup. On the Belfry schema it fails, unless `force_drop_db: true` is set, which **drops and recreates that database**. It also writes into the database named in the backup, wherever you run it. Use your snapshot instead.

1. Stop Belfry: scale the operator and the web and task deployments to 0.
2. Restore the snapshot into an **empty new database** (a new database on the same server, or a new server from your provider's snapshot or point-in-time restore). Do not overwrite the migrated database; keep it until you are sure you do not need it.

    ```bash
    createdb -h DBHOST -U DBUSER awx_restored
    pg_restore --no-owner --no-acl -h DBHOST -U DBUSER -d awx_restored awx-before-belfry.dump
    ```

    **Check:** the number of job templates is as expected.
3. Point the database secret of the old AWX at the restored database (`database`, and `host` for a new server):

    ```bash
    old patch secret awx-postgres-configuration --type merge \
      -p "{\"stringData\":{\"database\":\"awx_restored\"}}"
    ```

4. Reinstall awx-operator {{ awx.operator_version }} as in step 2 above, and apply your saved resource `awx-before-belfry.yaml` (without the `status` and the generated metadata). The operator starts AWX {{ awx.version }} on the restored database, with the secret key you saved.

**Check:** you can log in, the version is `{{ awx.version }}`, and credentials decrypt (run a job that uses one).

## What stays after going back

- The migrated database of Belfry (managed: the new PVC) can be deleted when you do not need it for analysis.
- Tell us why: [open an issue](https://github.com/belfry-project/belfry-operator/issues) with the log of the migration Job.
