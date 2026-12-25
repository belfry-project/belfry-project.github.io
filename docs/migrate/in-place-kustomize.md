# In place with kustomize

You replace awx-operator with belfry-operator in the same namespace. The operator upgrades the same `AWX` resource, database and secrets to Belfry. It takes about as long as an AWX upgrade: the web and task pods are replaced and the database is migrated. Running jobs are interrupted.

!!! success "Status: tested every week, with a managed database"
    The automated [upgrade test](../migrate.md#what-the-upgrade-test-covers) installs AWX {{ awx.version }} with awx-operator {{ awx.operator_version }}, switches to belfry-operator with `make deploy` (the same objects as `kubectl apply -k`) and checks the result. Steps that the test does not cover are marked **Not yet tested**: the release manifest, and everything with an **external database**.

!!! danger "In place changes your database, and you cannot undo it"
    With a managed database, the old data stays in the old volume. With an **external database**, the migration changes your only copy: take a snapshot first, step 3 below. If you want to keep the old AWX untouched, use [side by side](side-by-side.md).

All instances in the namespace are upgraded at once, because the operator manages every `AWX` resource in its namespace.

Run the commands in one terminal. Set the names as in [Prepare](prepare.md#1-set-your-names) (`old` is your `kubectl` for the namespace of AWX).

## 1. Prepare

Do the checks of [Prepare](prepare.md): versions, the secret key saved, database kind and version (14 or newer for an external database), the fields of your `AWX` resource, logins and tokens, and your playbooks on `belfry-ee`.

**Check:** `old get awx` shows your instance with version `{{ awx.version }}`. **If not:** see [older AWX versions](older-versions.md).

**Storage (managed database).** During the switch, the operator also moves the managed database from PostgreSQL 15 to [PostgreSQL 18](../upgrade.md#postgresql-18). The cluster must be able to provision **a second database volume of the same size**; the old PVC `postgres-15-awx-postgres-15-0` is kept until you delete it. Belfry is unavailable while the data is copied and migrated.

## 2. Take a backup { #2-take-a-backup }

Back up with **awx-operator, before switching**. An `AWXBackup` contains the database dump and the secrets (secret key, admin password, PostgreSQL configuration and the others) that you need to restore it.

```bash
old apply -f - <<'EOF'
apiVersion: awx.ansible.com/v1beta1
kind: AWXBackup
metadata:
  name: awx-before-belfry
spec:
  deployment_name: awx
EOF
```

Replace `deployment_name` by the name of your `AWX` resource. Then wait:

```bash
old wait awxbackup/awx-before-belfry --for=jsonpath='{.status.backupDirectory}' --timeout=30m
old get awxbackup awx-before-belfry -o jsonpath='{.status}{"\n"}'
```

**Check:** the status shows `backupDirectory` and `backupClaim`. **If the wait times out:** `old logs deployment/awx-operator-controller-manager -c awx-manager --tail=50`. If the operator pod is not running (see [the old operator image](#old-operator-image)), fix that first.

The backup is on the PVC `awx-backup-claim` (`<name of your AWX resource>-backup-claim`; the status shows it as `backupClaim`). Keep the `AWXBackup` and its PVC until you are sure you do not need to go back: deleting the namespace deletes them too. Copy the backup off the cluster too, see [Backup and restore](../backup-restore.md#copying-a-backup-off-the-cluster).

## 3. External database: stop AWX and take a snapshot { #external-database }

**Only for an external database** (type `unmanaged`). **Not yet tested.** Skip this step with a managed database.

The migration changes your database in place, and an AWX {{ awx.version }} pod cannot use a half-migrated database. The snapshot is your only way back. Stop AWX yourself before you take the snapshot, so that nothing is written after it. From Belfry 1.4.0 the operator also stops the web and task pods itself and waits until they have ended before it runs the migration Job. Older versions did not do that for an external database: old pods that still ran kept writing to the database while the migration changed it.

!!! warning "Rehearsing on a copy more than once"
    The operator remembers a finished migration by the image and by the host, port and name of the database. If you replace the copy by a newer one under the **same** host and name, the operator believes it is migrated already, and Belfry does not start properly. Use a new database name for every copy, or delete the `AWX` resource of the rehearsal and its migration Jobs before you load the new copy.

1. Stop the old operator, so that it does not start the pods again, then AWX. Wait until no job runs; running jobs are killed.

    ```bash
    old scale deployment/awx-operator-controller-manager --replicas=0
    old scale deployment/awx-web deployment/awx-task --replicas=0
    old get pods
    ```

    **Check:** no `awx-web` and `awx-task` pods are left. Replace the deployment names with `<name>-web` and `<name>-task` if your resource is not called `awx`.

2. Take a snapshot of the database **now**, with your provider's snapshot, or with `pg_dump`:

    ```bash
    pg_dump -Fc -h DBHOST -U DBUSER -d DBNAME -f awx-before-belfry.dump
    ```

    **Check:** the file is not empty (`ls -l awx-before-belfry.dump`). Keep it together with the secret key and your resource:

    ```bash
    old get secret awx-secret-key -o yaml > awx-secret-key.yaml
    old get awx awx -o yaml > awx-before-belfry.yaml
    ```

    These files contain secrets: store them like passwords.

3. Go on with step 4. The new operator starts AWX again.

## 4. Check your `AWX` resource

belfry-operator keeps the spec of your `AWX` resource. Fields that pin AWX images would keep AWX running instead of Belfry. Go through the list in [Prepare, step 5](prepare.md#5-look-at-your-awx-resource), and remove fields that point to `quay.io/ansible/awx`, as in this example:

```bash
old get awx awx -o yaml | grep -nE 'image|ee_images|auto_upgrade|ldap_'
old patch awx awx --type=json -p '[{"op":"remove","path":"/spec/image"},{"op":"remove","path":"/spec/image_version"}]'
```

**Check:** the `grep` shows no `quay.io/ansible/awx` image, `auto_upgrade` is not `false`, and `image` and `image_version` are both set or both gone. With a managed database, `postgres_image` is not set. **If you manage the resource with Helm or GitOps:** change it there, not here.

## 5. Switch the operator { #4-switch-the-operator }

Install belfry-operator **over** awx-operator, in the same namespace. It uses the same deployment name (`awx-operator-controller-manager`), CRDs and RBAC names, so the old operator is replaced. Your `AWX`, `AWXBackup` and `AWXRestore` resources stay.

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

    `kubectl apply` also removes the kube-rbac-proxy container from the operator deployment. Two cluster objects of awx-operator are left over; delete them after the migration works:

    ```bash
    kubectl delete clusterrolebinding awx-operator-proxy-rolebinding --ignore-not-found
    kubectl delete clusterrole awx-operator-proxy-role --ignore-not-found
    ```

=== "Release manifest"

    **Not yet tested.** awx-operator 2.x has no release manifest, so use this only if you installed awx-operator some other way and want to replace its deployment. Delete the old operator deployment first (this does not touch your AWX instance, it only stops the operator), then apply the manifest:

    ```bash
    kubectl -n awx delete deployment awx-operator-controller-manager
    kubectl apply --server-side --force-conflicts -f {{ release.operator_manifest }}
    kubectl -n awx rollout status deployment/awx-operator-controller-manager --timeout=10m
    ```

    The manifest installs into the namespace `awx`. For another namespace, use the kustomize way with your `namespace:`.

**Check** that the right operator runs:

```bash
kubectl -n awx get deployment awx-operator-controller-manager \
  -o jsonpath='{range .spec.template.spec.containers[*]}{.name}: {.image}{"\n"}{end}'
```

It shows one container, `awx-manager: ghcr.io/belfry-project/belfry-operator:{{ release.version }}`. **If it still shows `quay.io/ansible/awx-operator`:** the apply did not change the deployment, read its output. If you installed with Helm, use [in place with Helm](in-place-helm.md) instead. If the CRDs of this cluster are owned by a kustomization or a GitOps tool, read the warning about deleting CRDs in [side by side](side-by-side.md#if-argo-cd-manages-your-awx) first.

## 6. Watch the upgrade { #5-watch-the-upgrade }

The operator reconciles your `AWX` resource within a minute. What happens:

1. The web and task deployments get the Belfry image `ghcr.io/belfry-project/belfry:{{ release.version }}`, the Redis 8 sidecar (instead of Redis 7) and init containers from `belfry-ee`. Redis only holds transient data.
2. **Managed database only:** with the web and task deployments scaled down, the operator copies the data with `pg_dump` and `pg_restore` into a new StatefulSet `awx-postgres-18`, on a **second PVC of the same size** (`postgres-18-awx-postgres-18-0`), and removes the PostgreSQL 15 StatefulSet. The old PVC `postgres-15-awx-postgres-15-0` is kept; delete it once Belfry works. The old database pod must be **running** at this moment, or no data is moved. **External databases** are not moved.
3. A Job `awx-migration-<hash>` runs the database migrations from AWX {{ awx.version }} to Belfry.
4. The task pod registers the managed execution environments: `AWX EE (latest)` now points to `{{ release.latest_ee_image }}`, and `AWX EE ({{ release.version }})` is added. The old `AWX EE ({{ awx.version }})` stays.
5. The `AWX` resource status gets the new `version`, `upgradedFrom: {{ awx.version }}`, and for a managed database `upgradedPostgresVersion: 18`.

Follow it:

```bash
kubectl -n awx get pods,jobs -w
```

In a second terminal:

```bash
kubectl -n awx logs -f deployment/awx-operator-controller-manager -c awx-manager
```

Then wait until both deployments run the Belfry image:

```bash
kubectl -n awx wait --for=create deployment/awx-web deployment/awx-task --timeout=10m
kubectl -n awx rollout status deployment/awx-web --timeout=20m
kubectl -n awx rollout status deployment/awx-task --timeout=20m
kubectl -n awx get deployment awx-web awx-task \
  -o custom-columns='NAME:.metadata.name,IMAGE:.spec.template.spec.containers[0].image'
```

**Check:** both deployments show `ghcr.io/belfry-project/belfry:{{ release.version }}`, and the migration job has completed. `kubectl wait --for=create` needs kubectl 1.31 or newer. The operator log shows a summary at the end of every reconcile (`failed=0` means success).

**If the migration Job fails:** read its log (`kubectl -n awx logs job/<name>`) and [open an issue](https://github.com/belfry-project/belfry-operator/issues) with it. **Do not delete the namespace or the database.** With a managed database go back with [the backup](going-back.md#managed-database); with an external database restore your snapshot, [going back](going-back.md#external-database).

## 7. Verify

```bash
kubectl -n awx get awx awx -o jsonpath='version={.status.version} upgradedFrom={.status.upgradedFrom} postgres={.status.upgradedPostgresVersion}{"\n"}'
curl -s https://awx.example.com/api/v2/ping/ | python3 -m json.tool
```

**Check:** `version` is `{{ release.version }}`, `upgradedFrom` is `{{ awx.version }}`. Then work through [After the migration](after.md) and the [checklist](checklist.md).

## The old operator image { #old-operator-image }

The awx-operator {{ awx.operator_version }} manifests use the sidecar image `gcr.io/kubebuilder/kube-rbac-proxy:v0.15.0`, which **no longer exists**. If your old operator pod is running, you do not need this. If it does not run (`ImagePullBackOff`), you cannot take a backup, or go back. Replace the image with the same version from quay.io:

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

```bash
kubectl apply -k .
```

**Check:** `kubectl -n awx rollout status deployment/awx-operator-controller-manager` succeeds.
