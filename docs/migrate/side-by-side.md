# Side by side on a copy of the database

**Recommended for production.** You build Belfry next to your AWX, on a **copy** of the database. The old AWX is not changed and keeps running until the day you switch. You rehearse on the copy, then you repeat it with a fresh copy on the day. Going back means starting the old AWX again.

!!! danger "Four rules for this route"
    1. **Never use the old Helm release name for Belfry in the same cluster.** The cluster roles are named after the release (`awx-operator-metrics-reader-<release>` in both charts). With the same release name, the second stack silently takes over the roles of the first one when you apply it with kustomize or Argo CD, because there is no Helm ownership check without a release. Use another name, for example `belfry-operator` next to `awx-operator`.
    2. **Belfry works on a COPY of the database. The old AWX stays untouched** and keeps its own database. Step 9 checks that the copy is not the production database.
    3. **Keep the secret key.** Belfry needs the key of the old AWX (step 7), or the credentials in the copy cannot be read. Save it first ([Prepare](prepare.md#3-save-the-secret-key)).
    4. **Stop the schedules on the old side.** In the copy they are switched off before Belfry starts (step 6). At the cut-over the old AWX is frozen (step 17) before Belfry's schedules are turned on (step 21). Two instances must never run the same schedules.

    **The way back** is to start the old AWX again on its own database: [Going back to AWX](going-back.md). It was tested (see below).

!!! warning "Status: tested on small synthetic databases, in part"
    **What was run.** The route was run on test clusters, three times in total, always with a **small, synthetic** database (generated test data, no real data; the first run: 3000 hosts, 80 jobs of 1500 lines of output each; the size on disk was not measured). **Large event tables were not tested**, so your times will be longer.

    - **Belfry 1.4.0-rc.2** (the release candidate of 1.4.0; the final 1.4.0 images were not run through these steps): same cluster (k3s, another namespace), AWX {{ awx.version }} installed by the awx-operator chart through kustomize and Argo CD, an external PostgreSQL 15, the old and the new database on separate servers (a physical copy to a new server, `sslmode: require`), the F5 NGINX Ingress Controller (one host per Ingress). Rehearsal, cut-over and way back. This is the main test.
    - **Belfry 1.3.1**, the same kind of setup (Kubernetes 1.36 on k3s). Its results are marked as such. Some things differ from 1.4.0 (login settings and tokens were deleted).
    - **AKS with Azure Database for PostgreSQL 15 and Belfry 1.3.3-rc.1**, see [Provider notes, Azure](azure.md).

    What a run showed is marked **tested** below. Everything else, the managed database copy, a second cluster, and other providers, is **not yet tested**. Read the [five ways to lose data](../migrate.md) first.

    **Use Belfry 1.4.0 or newer.** 1.3.3 is the minimum. The commands below use the release of this site ({{ release.version }}); if that is older than 1.4.0, use 1.4.0 or newer instead.

    **Measured on the small test database (Belfry 1.4.0-rc.2, Argo CD freeze through Git).** Your times grow with the size of the event tables.

    | | 1.4.0-rc.2 | 1.3.1 (earlier run) |
    |---|---|---|
    | Copy of the database to a new server | 16 s | 16 s |
    | Rehearsal: Belfry apply to ready, migration included | 115 s | 282 s (migration job 36 s) |
    | Cut-over: decision to old AWX fully stopped | 383 s | 443 s |
    | Cut-over: final copy | 16 s | 16 s |
    | Cut-over: Belfry apply to ready | 115 s | 107 s |
    | Decision to Belfry usable | 541 s | 594 s |
    | Decision to schedules turned on | 558 s | |
    | Outage for users (client-visible) | 264 s | 331 s |
    | Way back: decision to old AWX usable | 287 s | 299 s |

    Most of the freeze is the Argo CD sync of the freeze commit. The old AWX keeps answering during the first minutes of the freeze, so the outage that users see is shorter than the time to Belfry usable. In both runs no schedule ran twice. In the 1.4.0-rc.2 run the old database did not change after the freeze (dump hash and write counters of the database compared), and the old AWX had the same data as before the cut-over after the way back.

## How it works

1. **Prepare** (steps 1 to 4): names, operator in the new place, DNS.
2. **Rehearsal** (steps 5 to 15): copy the database, make the copy harmless, start Belfry on it, check everything, run a test job. Repeat as often as you like. Delete the rehearsal when you are done.
3. **Cut-over** (steps 16 to 22): stop the old AWX, take a fresh copy, start Belfry on it, switch the DNS name, turn the schedules on.
4. **Way back**: start the old AWX again, see [Going back to AWX](going-back.md).

You can do this **in the same cluster** (another namespace) or **in another cluster**. The steps are the same, with a few marked differences:

| | Same cluster, other namespace | Other cluster |
|---|---|---|
| Belfry's CRDs | already exist (AWX's); you apply Belfry's, they are shared | installed by Helm, nothing is shared |
| Old AWX affected by the install | its CRDs change (only fields are added) and its operator keeps running on them (**untested**) | no |
| Ingress | two ingresses must not use the same host name at the same time | independent |
| Network | pods can reach everything the old AWX could | check that the new cluster can reach the database, Git servers, hosts to manage |
| Secrets and files | `kubectl` copies between namespaces | copied through your workstation |

If you cannot accept that the old operator runs on new CRDs, use another cluster.

## Before you start

- You read [Prepare](prepare.md) and did its checks. You have the secret key saved.
- The database is PostgreSQL 14 or newer (external database), or you use the managed database.
- `kubectl`, `helm` 3, `jq`, `curl` and, for an external database, the PostgreSQL client tools (`psql`, `pg_dump`, `pg_restore`, version **18 or the version of your server, whichever is newer**) on the machine where you work.
- Permission to create a database on the server (external database), and room for a copy of the data.
- A maintenance window for the cut-over. The rehearsal needs none, but it puts the load of one database dump on the old database.

## If Argo CD manages your AWX

!!! warning "Status: partly tested"
    **Tested** (Argo CD 3.6, same cluster, Belfry 1.3.1 and 1.4.0-rc.2): protecting the CRDs with the annotation, one separate Application that owns them, the old Application without CRDs, Belfry with `includeCRDs: false`, and the freeze through Git (way 1). **Not yet tested:** two Applications that render the same CRDs, way 2 (pausing the sync), and the non-cascading delete. These parts follow the official [Argo CD documentation](https://argo-cd.readthedocs.io/en/stable/) (sync options, automated sync, application deletion, Helm). Read the warning, then do the steps in order: they come **before** step 1 of Part 1, and the numbers in brackets say where they fit.

    Belfry 1.4.0 CRDs carry `argocd.argoproj.io/sync-options: Prune=false,Delete=false` themselves. The CRDs of the old AWX do not, so step 2 still protects them.

!!! danger "Deleting the CRDs deletes every AWX resource in the cluster"
    The four CRDs of the operator are shared by every instance in the cluster. If an Argo CD application owns them, then **deleting that application with cascade, pruning, or removing the CRDs from its source** deletes the CRDs, and Kubernetes then deletes **all `AWX`, `AWXBackup`, `AWXRestore` and `AWXMeshIngress` resources, the old and the new**. Argo CD installs the `crds/` folder of a Helm chart by default (`skipCrds` is off), so an application that renders the operator chart owns the CRDs unless you changed that.

Do this, and nothing in this section is optional:

1. **Find out who owns the CRDs.** For every Argo CD application of the old installation:

    ```bash
    kubectl -n argocd get applications.argoproj.io
    kubectl get crd awxs.awx.ansible.com -o jsonpath='{.metadata.annotations}{"\n"}{.metadata.labels}{"\n"}'
    ```

    **Check:** the labels or annotations name the application (by default `app.kubernetes.io/instance`, or the tracking annotation `argocd.argoproj.io/tracking-id`). That application is the **owner** of the CRDs. **If there is none:** nobody owns them, which is the safe state; go to step 3.

2. **Protect the live CRDs from Argo CD.** Annotate all four so that neither a prune nor an application delete removes them:

    ```bash
    for c in awxs awxbackups awxrestores awxmeshingresses; do
      kubectl annotate crd "$c.awx.ansible.com" --overwrite \
        'argocd.argoproj.io/sync-options=Prune=false,Delete=false'
    done
    kubectl get crd | grep awx.ansible.com
    ```

    **Check:** four CRDs are listed. `Prune=false` stops pruning, `Delete=false` stops the delete of the application from deleting them (documented in the sync options of Argo CD). The annotation lives on the live object. If the owner application syncs the CRD from Git, the manifest in Git replaces the annotation: put the same annotation in Git too, or set `skipCrds: true` in the application (see step 3) and then sync, and look again at the annotations.

3. **Give the CRDs one owner, and keep them out of the new application.** What worked (**tested**): protect the CRDs with the annotation, the old application stops rendering them, **one** application `belfry-crds` (server-side apply, source `config/crd` of belfry-operator) owns them, and the Belfry application uses `includeCRDs: false`. After the CRDs of Belfry were applied, the old `AWX` resource was unchanged and the old operator kept reconciling (Belfry's CRDs add six fields and remove none). Two applications that render the same CRDs were **not** tested. The simplest owner is nobody: apply Belfry's CRDs by hand (the `kubectl apply --server-side` command in step 2 of Part 1), and set `helm.skipCrds: true` in **both** the old application (after step 2 above) and the new one:

    ```yaml
    spec:
      source:
        helm:
          skipCrds: true
    ```

    **Check:** after the sync, the four CRDs still exist (`kubectl get crd | grep awx.ansible.com`) and `kubectl get awx -A` still lists your old instance. **If you prefer that Argo CD owns the CRDs:** put them in a **third** application of their own, with `Prune=false` and `Delete=false` as application-level `syncOptions`, and never delete it. CRDs of Belfry are large: use `ServerSideApply=true` for that application (`syncOptions`), otherwise a sync can fail with `Too long: must have at most 262144 bytes` on the last-applied annotation. Use `Replace=true` only if you accept recreating them (it can be destructive).

4. **Create a second application for Belfry**, with its own name, destination namespace (`$NEW_NS`) and `releaseName` (the default is the application name; it must differ from the release name of the old one, because the names of cluster roles contain it). Do **not** let the new application share a path or a CRD with the old one. Put the `AWX` resource of step 8 and the other manifests of Belfry in the repository of the new application. Create the secrets of step 7 outside Git (sealed or external secrets), or Argo CD will show them out of sync. Use `CreateNamespace=true` in `syncOptions` if the namespace does not exist.

5. **Freeze the old AWX at the cut-over (step 17).** With automated sync and self-heal on, Argo CD undoes every `kubectl scale` within seconds, so the old operator and pods would come back and run next to Belfry.

    **Way 1, through Git, two commits (tested).** Change the values in Git, and refresh Argo CD after each commit:

    1. **AWX first:** `web_replicas: 0` and `task_replicas: 0` in the AWX spec (the chart values `AWX.spec`). The old operator scales the pods down. Wait until no old pod runs:

        ```bash
        kubectl -n awx get pods -l app.kubernetes.io/managed-by=awx-operator --field-selector status.phase!=Succeeded,status.phase!=Failed
        ```

    2. **Then the operator:** a kustomize patch that replaces `/spec/replicas` with `0` on the `Deployment` `awx-operator-controller-manager`.
    3. **Refresh**, so that Argo CD does not wait for its poll. Setting the same annotation value again does nothing: remove it first.

        ```bash
        kubectl -n argocd annotate application awx-old argocd.argoproj.io/refresh-
        kubectl -n argocd annotate application awx-old argocd.argoproj.io/refresh=hard
        ```

    Measured: with Belfry 1.3.1, step 1 took about 4.5 minutes and step 2 about 3 minutes, 443 seconds from the commit to everything stopped, when the refresh worked. With 1.4.0-rc.2 the same freeze took 383 seconds, and the old AWX answered during the first minutes. A first attempt, where the same annotation value did nothing, waited for the poll (120 s). Not tested, and maybe faster: both changes in one commit (the operator then does not scale the pods down: delete the deployments by hand), a webhook from the Git server to Argo CD, a shorter `terminationGracePeriodSeconds` on web and task. To unfreeze, reverse the commits (replicas 1, operator 1).

    **Way 2, pause the sync (not yet tested).** Switch the automated sync of the **old application** off:

    ```bash
    kubectl -n argocd patch application OLD-APPLICATION --type merge -p '{"spec":{"syncPolicy":null}}'
    kubectl -n argocd get application OLD-APPLICATION -o jsonpath='{.spec.syncPolicy}{"\n"}'
    ```

    **Check:** the second command prints nothing (no automated sync). Only then do step 17 (scaling the operator and the deployments to 0). Do not click **Sync** on the old application until you want it back; a sync resets the replicas. To go back, scale up by hand, and switch the sync policy back on last.

6. **Clean up safely, later** (after the fallback period, not before). The old application manages the old operator, the old `AWX` resource and its secrets. **Never** run `argocd app delete OLD-APPLICATION` with its default cascade, and never `kubectl delete application` while it has the finalizer `resources-finalizer.argocd.argoproj.io`: that deletes the old resources, and the CRDs if the application still owns them. Use a **non-cascading delete**, which removes the application and leaves the resources:

    ```bash
    argocd app delete OLD-APPLICATION --cascade=false
    ```

    Without the CLI, remove the finalizer first, then delete, as in the Argo CD documentation:

    ```bash
    kubectl -n argocd patch application OLD-APPLICATION -p '{"metadata": {"finalizers": null}}' --type merge
    kubectl -n argocd delete application OLD-APPLICATION
    ```

    **Check:** `kubectl get crd | grep awx.ansible.com` still shows four, and `kubectl get awx -A` still lists the new instance. Delete the old operator and the old instance yourself, with `kubectl`, once you do not want the way back any more. The CRDs stay: Belfry needs them.

7. **Large resources.** If a sync of another Belfry manifest fails because it is too big for the annotation, set `ServerSideApply=true` on that application, as above.

## Part 1: Prepare

### 1. Set the names

Run in one terminal. Edit the values in the first block. `old` and `new` run `kubectl` in the old and new place.

```bash
# the old AWX (as in Prepare)
OLD_CTX=$(kubectl config current-context)
OLD_NS=awx
OLD_NAME=awx
# Belfry: the same context for the same cluster, or the context of the other cluster
NEW_CTX=$OLD_CTX
NEW_NS=belfry-rehearsal         # must differ from OLD_NS when the context is the same
NEW_NAME=awx
COPY_DB=awx_rehearsal           # name of the database copy
old() { kubectl --context "$OLD_CTX" -n "$OLD_NS" "$@"; }
new() { kubectl --context "$NEW_CTX" -n "$NEW_NS" "$@"; }
copy_secret() { old get secret "$1" -o json \
  | jq '{apiVersion:"v1",kind:"Secret",metadata:{name:.metadata.name},type:.type,data:.data}' | new apply -f -; }
```

**Check:** this must print `ok`:

```bash
[ "$OLD_CTX/$OLD_NS" != "$NEW_CTX/$NEW_NS" ] && echo ok || echo "STOP: old and new are the same place"
```

**If not:** change `NEW_NS`. Never go on while this prints `STOP`.

### 2. Install belfry-operator in the new place

=== "Same cluster"

    The CRDs of AWX already exist, and Helm does not update CRDs that exist. Apply Belfry's CRDs yourself first. They are shared with the old AWX: they add fields, and they require `image` and `image_version` to be set together or not at all. The release name of this Helm release must differ from the one of your old release, because the names of cluster roles contain it.

    ```bash
    helm list -A | grep -i operator
    kubectl --context "$NEW_CTX" apply --server-side --force-conflicts \
      -k "https://github.com/belfry-project/belfry-operator/config/crd?ref={{ release.version }}"
    ```

    Look at the Helm list. **Do not give Belfry the release name of the old operator** (see the rules at the top of this page). Your old release must also not be called `belfry-rehearsal` or `belfry-cutover`, the names used below. If it is, pick other names in the next command.

    ```bash
    helm repo add {{ release.helm_repo_name }} {{ release.helm_repo }}
    helm repo update
    helm install belfry-rehearsal {{ release.helm_repo_name }}/{{ release.helm_chart }} \
      --kube-context "$NEW_CTX" --namespace "$NEW_NS" --create-namespace --version {{ release.chart_version }}
    ```

=== "Other cluster"

    Helm installs the CRDs on the first install.

    ```bash
    helm repo add {{ release.helm_repo_name }} {{ release.helm_repo }}
    helm repo update
    helm install belfry-rehearsal {{ release.helm_repo_name }}/{{ release.helm_chart }} \
      --kube-context "$NEW_CTX" --namespace "$NEW_NS" --create-namespace --version {{ release.chart_version }}
    ```

??? note "Your old installation is a kustomization that renders the Helm chart (`helmCharts:`, also through GitOps)"
    Then build the new place as a **second kustomization or application**, in its own directory and namespace, and read this first. All of it is **untested**.

    - **Different release name (tested).** `releaseName:` must differ from the old one: in the test, `awx-operator` for the old stack and `belfry-operator` for Belfry. The cluster roles are named `awx-operator-metrics-reader-<release>` in both charts. With the same release name, the second stack silently takes over the roles of the first when you apply it with kustomize or Argo CD, because there is no Helm ownership check without a release.
    - **Secrets that the chart renders (tested).** If the old values set `customSecrets.secretKey.key` and `customSecrets.admin.password`, give Belfry the same two values. Check the key in the cluster first, without printing it into a log: `kubectl -n awx get secret awx-secret-key -o jsonpath='{.data.secret_key}' | base64 -d | wc -c` (the length must match what you expect).
    - **A missing `kube-rbac-proxy` image (tested).** If the old operator still uses `gcr.io/kubebuilder/kube-rbac-proxy`, replace it in the old values: `operator-controller-containers: {kube-rbac-proxy: {image: quay.io/brancz/kube-rbac-proxy:v0.15.0}}`.
    - **Who owns the CRDs.** `kustomize build --enable-helm` renders the CRDs of the chart only with `includeCRDs: true`. Check your old kustomization: `kustomize build --enable-helm . | grep -c '^kind: CustomResourceDefinition'`. If this is not `0`, the **old kustomization owns the CRDs**. Deleting it (`kubectl delete -k`), removing the old application, or GitOps pruning then deletes the CRDs, and with them **every `AWX` resource in the cluster, the new one included**. Protect them before you touch the old one: annotate the live CRDs so that your tool does not prune them (Argo CD: `argocd.argoproj.io/sync-options: Prune=false`; Flux: `kustomize.toolkit.fluxcd.io/prune: disabled`; check the documentation of your version), then set `includeCRDs: false` in the old kustomization, and check that the four CRDs still exist (`kubectl get crd | grep awx.ansible.com`).
    - **The new kustomization has `includeCRDs: false`.** Apply Belfry's CRDs on their own, once, with the `kubectl apply --server-side` command above, or from a separate application with pruning switched off. Then nobody deletes them by removing an application.
    - **No second owner.** Do not give the same CRDs to two kustomizations.
    - **The `AWX` resource.** In GitOps, put `belfry-awx.yaml` of step 8 in the new directory instead of `new apply`, and create the secrets of step 7 outside Git (sealed or external secrets).
    - **The old application stays, and stops.** At the cut-over, a GitOps tool with automatic sync or self-heal **starts the old operator and pods again** when you scale them to 0. Switch off automatic sync of the old application first (step 17). For Argo CD, read [the section above](#if-argo-cd-manages-your-awx).

**Check:**

```bash
new rollout status deployment/awx-operator-controller-manager --timeout=5m
new get deployment awx-operator-controller-manager \
  -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
```

It prints `ghcr.io/belfry-project/belfry-operator:{{ release.version }}`. **If not:** `new describe pod`, look for image pull errors; see "Image access" in [Prepare](prepare.md). The old AWX must still work: open it and log in.

### 3. Lower the DNS TTL

At least a day before the cut-over, lower the TTL of the DNS name of your AWX to 60 seconds. The switch is then quick, and going back is quick.

**Check:** `dig +noall +answer awx.example.com` shows the new TTL (use your name). **If not:** the old TTL runs until it expires, plan the cut-over after that.

### 4. Write down what you have

You need these values in later steps:

```bash
KEY_SECRET=$(old get awx "$OLD_NAME" -o jsonpath='{.spec.secret_key_secret}'); KEY_SECRET=${KEY_SECRET:-$OLD_NAME-secret-key}
ADMIN_SECRET=$(old get awx "$OLD_NAME" -o jsonpath='{.spec.admin_password_secret}'); ADMIN_SECRET=${ADMIN_SECRET:-$OLD_NAME-admin-password}
DB_SECRET=$(old get awx "$OLD_NAME" -o jsonpath='{.spec.postgres_configuration_secret}'); DB_SECRET=${DB_SECRET:-$OLD_NAME-postgres-configuration}
echo "$KEY_SECRET $ADMIN_SECRET $DB_SECRET"
old get secret "$KEY_SECRET" "$ADMIN_SECRET" "$DB_SECRET" -o name
```

**Check:** the last command lists three secrets. **If not:** a secret is missing or has another name; look at `old get awx "$OLD_NAME" -o yaml`.

Also record how many objects your old AWX has. You compare them later. `OLD_URL` is the address of your old AWX:

```bash
OLD_URL=https://awx.example.com
ADMIN_PW=$(old get secret "$ADMIN_SECRET" -o jsonpath='{.data.password}' | base64 -d)
counts() { for p in organizations users teams inventories hosts projects job_templates workflow_job_templates credentials schedules notification_templates jobs; do
  printf '%s=%s\n' "$p" "$(curl -sk -u "admin:$ADMIN_PW" "$1/api/v2/$p/?page_size=1" | jq .count)"; done; }
counts "$OLD_URL" | tee counts-old.txt
```

**Check:** twelve lines with numbers. **If you see `null`:** the URL or the password is wrong.

## Part 2: Rehearsal

### 5. Copy the database

=== "External database"

    Make a copy of the database, with `pg_dump` into a new database (option A), or with your provider's restore to a new server (option B). The old database is only read. Take the connection data from the old secret:

    ```bash
    export PGHOST=$(old get secret "$DB_SECRET" -o jsonpath='{.data.host}' | base64 -d)
    export PGPORT=$(old get secret "$DB_SECRET" -o jsonpath='{.data.port}' | base64 -d)
    export PGUSER=$(old get secret "$DB_SECRET" -o jsonpath='{.data.username}' | base64 -d)
    export PGPASSWORD=$(old get secret "$DB_SECRET" -o jsonpath='{.data.password}' | base64 -d)
    OLD_DBNAME=$(old get secret "$DB_SECRET" -o jsonpath='{.data.database}' | base64 -d)
    echo "$PGUSER@$PGHOST:$PGPORT/$OLD_DBNAME"
    ```

    The database user must **own** the new database: PostgreSQL 15 and newer do not let ordinary users create tables in the `public` schema of a database that they do not own. If your user may not create databases, ask your database administrator for an empty database `awx_rehearsal` owned by that user, and skip the first command.

    **Option A: `pg_dump` into a new database on the same server.**

    ```bash
    COPY_HOST=$PGHOST
    psql -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE \"$COPY_DB\" OWNER \"$PGUSER\""
    pg_dump -Fc -d "$OLD_DBNAME" -f awx-copy.dump
    pg_restore --no-owner --no-acl -d "$COPY_DB" awx-copy.dump
    ```

    **Check:** the tables are there, and the number of job templates equals the old AWX:

    ```bash
    psql -h "$COPY_HOST" -d "$COPY_DB" -Atc 'select count(*) from main_unifiedjobtemplate'
    psql -d "$OLD_DBNAME" -Atc 'select count(*) from main_unifiedjobtemplate'
    ```

    The two numbers are equal (the old AWX may have changed one meanwhile). **If `pg_restore` reports errors:** read the first one. Errors about roles or extensions are usually harmless with `--no-owner --no-acl`, errors about tables are not: drop the copy (`DROP DATABASE`) and start again.

    The copy lives next to your production data, on the same server and disk. **Never let the rehearsal point at `$OLD_DBNAME` on the old host.** Step 9 checks that. Note that the database user of the rehearsal is the same user as in production and can open the production database too: with option A the isolation is only as good as your care. **Prefer option B**, where the copy is a new server that the production database user is not on.

    **Option B: a point-in-time restore to a new server (managed PostgreSQL services).** Most providers (cloud PostgreSQL services) can restore a server to a point in time, or from a snapshot, **as a new server**. This leaves the old server alone, handles large databases better than `pg_dump`, and gives you a copy on separate hardware. A physical copy to a new server was **tested** (16 s on the small database): the database, the role and the password are the same, the host name is new, and the server has its own certificate.

    1. In the console or CLI of your provider, restore the old server to a new server, to the latest point in time. For the cut-over, do it **after** AWX is stopped (step 17), so that nothing is missing. Give the new server its own name.
    2. Check what the new server has and has not. Providers usually do not copy firewall rules, private endpoints, server parameters or some logins. The new server must accept connections from the cluster where Belfry runs, with TLS as you use it today. The restored data holds the same database and the same database user and password as the old server.
    3. Set the host of the copy, and keep the database name:

        ```bash
        COPY_HOST=awx-copy.postgres.example.com    # the host name of the NEW server
        COPY_DB=$OLD_DBNAME
        psql -h "$COPY_HOST" -d "$COPY_DB" -Atc 'select count(*) from main_unifiedjobtemplate'
        ```

        **Check:** it prints a number, the same as on the old server. **If it cannot connect:** firewall, network, or the new server is not ready.
    4. If you use `sslmode: verify-full`, the host name changed, so the certificate must be valid for the new name, and the CA that signed it must be in the `bundle_cacert_secret` of the new instance. Providers publish the root certificates of their servers; take the bundle from the provider's documentation and put it in the secret (see [Prepare](prepare.md#7-custom-ca-certificates)). A different CA worked with `sslmode: require` (**tested**); `verify-full` needs the new CA in `bundle_cacert_secret`. The old server must stay out of reach of the rehearsal: firewall it, or revoke `CONNECT` on it for the rehearsal's network.
    5. **Keep the old server running, untouched**, until the end of your fallback period. Do not delete it, and do not lower its backup retention. The old AWX needs it for the way back.

    **Azure Database for PostgreSQL flexible server:** tested, with its own page of notes: [Provider notes, Azure](azure.md).

=== "Managed database"

    With a managed database you copy with a backup and a restore into the new place. This is the path that the upgrade test uses (there in the same namespace). **Untested** in another namespace or cluster. A restore starts the restored `AWX` resource at once, with the spec of the backup, so the safe settings go into `spec_overrides`: no task pod, so nothing can run, and no ingress.

    Take a backup in the old namespace:

    ```bash
    old apply -f - <<EOF
    apiVersion: awx.ansible.com/v1beta1
    kind: AWXBackup
    metadata:
      name: belfry-copy-1
    spec:
      deployment_name: $OLD_NAME
    EOF
    old wait awxbackup/belfry-copy-1 --for=jsonpath='{.status.backupDirectory}' --timeout=30m
    ```

    **Check:** the wait ends without a timeout. Then restore it into the new place.

    === "Same cluster"

        ```bash
        new apply -f - <<EOF
        apiVersion: awx.ansible.com/v1beta1
        kind: AWXRestore
        metadata:
          name: belfry-copy-1
        spec:
          deployment_name: $NEW_NAME
          backup_pvc: belfry-copy-1-claim
          backup_pvc_namespace: $OLD_NS
          backup_dir: $(old get awxbackup belfry-copy-1 -o jsonpath='{.status.backupDirectory}')
          spec_overrides:
            task_replicas: 0
            ingress_type: none
            service_type: ClusterIP
        EOF
        ```

    === "Other cluster"

        Copy the backup volume to the new cluster first, as in [Backup and restore](../backup-restore.md#copying-a-backup-off-the-cluster), into a PVC in `$NEW_NS` named `belfry-copy-1-claim`. Then:

        ```bash
        new apply -f - <<EOF
        apiVersion: awx.ansible.com/v1beta1
        kind: AWXRestore
        metadata:
          name: belfry-copy-1
        spec:
          deployment_name: $NEW_NAME
          backup_pvc: belfry-copy-1-claim
          backup_dir: /backups/<the directory you copied>
          spec_overrides:
            task_replicas: 0
            ingress_type: none
            service_type: ClusterIP
        EOF
        ```

    ```bash
    new wait awxrestore/belfry-copy-1 --for=jsonpath='{.status.restoreComplete}'=true --timeout=60m
    ```

    **Check:** the wait ends. The restored instance has the secret key, the admin password and the database of the backup. **If it stays pending:** `new logs deployment/awx-operator-controller-manager -c awx-manager`. If the restore waits forever for the `AWX` resource to run, remove `task_replicas: 0` from the overrides (then act quickly at step 6).

    **Now go to step 6, and skip steps 7 to 10.**

### 6. Make the copy harmless

**This is the most important step of the rehearsal.** The copy contains your schedules, your waiting and running jobs, and your notification templates. A Belfry that starts on the copy would run your playbooks against your real servers, at the same time as the old AWX. Before Belfry starts, in the copy only:

- all schedules are switched off (this covers the automatic inventory syncs, project updates and the built-in cleanup jobs), and the ids of the ones that were on are saved, so that you can switch exactly those on again;
- all jobs that were new, pending, waiting or running (workflow jobs and waiting approvals too) are marked canceled, so nothing is left to start;
- the instance rows of the old pods are disabled. The new task pod registers its own row.

The three updates were **tested** on the real schema (the statements run without error, and no schedule ran from the copy). Run them as the **administrator of the database server**, not as the AWX user, and on the copy only. Saving the ids of the schedules is **not yet tested**.

=== "External database"

    ```bash
    psql -h "$COPY_HOST" -d "$COPY_DB" -v ON_ERROR_STOP=1 <<'SQL'
    BEGIN;
    CREATE TABLE belfry_enabled_schedules AS SELECT id FROM main_schedule WHERE enabled;
    UPDATE main_schedule SET enabled = false;
    UPDATE main_unifiedjob SET status = 'canceled', cancel_flag = true, finished = COALESCE(finished, now()),
           job_explanation = 'canceled in the copy before the first start of the new instance'
     WHERE status IN ('new', 'pending', 'waiting', 'running');
    UPDATE main_instance SET enabled = false;
    COMMIT;
    SELECT 'schedules on' AS what, count(*) FROM main_schedule WHERE enabled
    UNION ALL SELECT 'jobs not finished', count(*) FROM main_unifiedjob WHERE status IN ('new', 'pending', 'waiting', 'running')
    UNION ALL SELECT 'schedules saved', count(*) FROM belfry_enabled_schedules;
    SQL
    ```

=== "Managed database"

    **Not yet tested.**

    ```bash
    new exec "$NEW_NAME-postgres-18-0" -c postgres -- psql -d awx -v ON_ERROR_STOP=1 <<'SQL'
    BEGIN;
    CREATE TABLE belfry_enabled_schedules AS SELECT id FROM main_schedule WHERE enabled;
    UPDATE main_schedule SET enabled = false;
    UPDATE main_unifiedjob SET status = 'canceled', cancel_flag = true, finished = COALESCE(finished, now()),
           job_explanation = 'canceled in the copy before the first start of the new instance'
     WHERE status IN ('new', 'pending', 'waiting', 'running');
    UPDATE main_instance SET enabled = false;
    COMMIT;
    SELECT 'schedules on' AS what, count(*) FROM main_schedule WHERE enabled
    UNION ALL SELECT 'jobs not finished', count(*) FROM main_unifiedjob WHERE status IN ('new', 'pending', 'waiting', 'running')
    UNION ALL SELECT 'schedules saved', count(*) FROM belfry_enabled_schedules;
    SQL
    ```

**Check:** `schedules on` and `jobs not finished` are **0**, and `schedules saved` equals the number of schedules that were on. **If you get an error:** do not start Belfry. Read it; do not go on until both numbers are 0.

**Rehearsal only: also stop what the data itself would send out.** The copy is thrown away, so you may remove things from it. This makes `update on launch` off, removes the links between notification templates and jobs, organizations and approvals, sets `TOWER_URL_BASE` to the rehearsal address (so every message that does leave names its origin), and switches external logging and analytics off. **Tested.** Do **not** run this on the copy of the cut-over.

```bash
psql -h "$COPY_HOST" -d "$COPY_DB" -v ON_ERROR_STOP=1 -v url_base='http://localhost:8080' <<'SQL'
BEGIN;
UPDATE main_project SET scm_update_on_launch = false;
UPDATE main_inventorysource SET update_on_launch = false;
DO $$
DECLARE t text;
BEGIN
  FOR t IN SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name LIKE 'main\_%notification\_templates\_%'
  LOOP EXECUTE format('DELETE FROM %I', t); END LOOP;
END $$;
UPDATE conf_setting SET value = to_jsonb(:'url_base'::text) WHERE key = 'TOWER_URL_BASE';
UPDATE conf_setting SET value = 'false'::jsonb WHERE key IN ('LOG_AGGREGATOR_ENABLED', 'INSIGHTS_TRACKING_STATE');
COMMIT;
SQL
```

In addition, when you start the rehearsal in step 10, the resource has `task_replicas: 0`: there is **no task pod**, so even a mistake here cannot run anything. You start the task pod yourself in step 12.

#### Keep the rehearsal away from real systems

SQL is the first layer. A second layer must stop the pods from reaching your real servers, notification targets and Git servers, because someone may launch a job by hand. **A Kubernetes NetworkPolicy cannot do this.** The operator creates its own policy that allows all egress for the web and task pods, and policies only add up, so a "deny all egress" policy of yours changes nothing (**tested**: the pods still reached the target). Use the network layer instead:

- On a cluster where you control the nodes (**tested** on k3s): drop traffic from the pod addresses of the rehearsal namespace to the protected addresses in the `raw` table of `iptables`, which is evaluated before the cluster's own rules. Job pods get new addresses all the time, so rebuild the rule set every second from the pod addresses of the namespace, in one atomic `iptables-restore`. Let read-only Git (port 9418) through if project syncs must work. With this, the pod could not open the ports of the protected targets, a test notification failed, a job against a real SSH target failed, and no message naming the rehearsal host arrived at the sink.
- On a managed cloud cluster (**not yet tested**): use a firewall or network security group on the node subnet for the protected addresses, or a global network policy with an explicit deny (Calico, Cilium), which sits before the operator's allow rule.

**Check:** from a rehearsal pod, `kubectl exec` and try to connect to one protected address and port; it must fail. **If it connects:** do not start the task pod.

### 7. Create the secrets in the new place

```bash
new create namespace "$NEW_NS" 2>/dev/null; true
copy_secret "$KEY_SECRET"
copy_secret "$ADMIN_SECRET"
```

The database secret is **not** copied as it is: it must point at the copy, with its host and its database name. User, password, port and `sslmode` stay as they are. If the server of the copy needs another `sslmode` or another user, change the secret afterwards.

```bash
old get secret "$DB_SECRET" -o json | jq --arg db "$COPY_DB" --arg host "$COPY_HOST" \
  '{apiVersion:"v1",kind:"Secret",metadata:{name:"belfry-postgres-configuration"},type:.type,data:(.data + {database:($db|@base64), host:($host|@base64)})}' \
  | new apply -f -
```

If your old AWX uses a custom CA (`bundle_cacert_secret`; for a copy on a new server, with the CA of that server added), a pull secret, `extra_settings_files`, an existing projects claim or any other secret from the list of [Prepare, step 5](prepare.md#5-look-at-your-awx-resource), copy them too with `copy_secret <name>`. Config maps and volume claims need their own copy.

**Check:** this prints three secrets, the key secret with the same name as before:

```bash
new get secrets -o name
```

**If not:** read the error of the command that failed. `jq: command not found` means jq is missing.

### 8. Write the new AWX resource

The next command turns the spec of the old resource into the spec of the new one. It points to the copied secrets, switches `auto_upgrade` on, and starts with **no task pod** (`task_replicas: 0`). It removes fields that name AWX images (Belfry then uses its own images), the unused `ldap_*` secrets and the PostgreSQL image fields. For the rehearsal it also removes the ingress, you reach Belfry with a port-forward (`REHEARSAL=true`).

```bash
REHEARSAL=true
old get awx "$OLD_NAME" -o json | jq --arg name "$NEW_NAME" --arg key "$KEY_SECRET" --arg admin "$ADMIN_SECRET" \
  --argjson rehearsal "$REHEARSAL" '
  def drop_awx_images: with_entries(select((.value | tojson | test("quay.io/ansible/awx")) | not));
  {apiVersion: "awx.ansible.com/v1beta1", kind: "AWX", metadata: {name: $name},
   spec: (.spec
     | del(.ldap_cacert_secret, .ldap_password_secret, .postgres_image, .postgres_image_version)
     | drop_awx_images
     | if has("image") then . else del(.image_version) end
     | . + {secret_key_secret: $key, admin_password_secret: $admin,
            postgres_configuration_secret: "belfry-postgres-configuration", auto_upgrade: true, task_replicas: 0}
     | if $rehearsal
       then del(.ingress_type, .ingress_hosts, .ingress_class_name, .ingress_annotations, .ingress_tls_secret,
                .ingress_path, .ingress_path_type, .hostname, .route_host, .route_tls_secret)
            + {service_type: "ClusterIP", ingress_type: "none"}
       else . end)}' > belfry-awx.yaml
cat belfry-awx.yaml
```

For a **managed** database, skip this step (the restore made the resource).

**Check:** read the file. It must contain `postgres_configuration_secret: belfry-postgres-configuration`, `task_replicas: 0`, and no `quay.io/ansible/awx` image. If your old resource sets custom images (your own execution environments, for example), add them back by hand. The result is YAML in JSON form, which `kubectl` accepts.

**If the file is empty:** the first command failed, check `OLD_NAME`.

### 9. Check that the rehearsal points to the copy

```bash
NEW_TARGET=$(new get secret belfry-postgres-configuration -o json | jq -r '.data | (.host|@base64d) + "/" + (.database|@base64d)')
OLD_TARGET=$(old get secret "$DB_SECRET" -o json | jq -r '.data | (.host|@base64d) + "/" + (.database|@base64d)')
echo "belfry: $NEW_TARGET   old: $OLD_TARGET"
[ "$NEW_TARGET" != "$OLD_TARGET" ] && echo ok || echo "STOP: this is the production database"
```

**Check:** the two targets differ (host, database name, or both), and the last line is `ok`. **If it prints `STOP`:** delete the secret (`new delete secret belfry-postgres-configuration`) and redo step 7. **Do not apply the resource.**

### 10. Start Belfry on the copy

```bash
new apply -f belfry-awx.yaml
new wait --for=create deployment/awx-web --timeout=10m
new get awx,pods,jobs
```

The operator replaces nothing, because this is a new instance. It creates the web deployment and runs a **migration Job** that migrates the copy to Belfry's schema. The new web pod waits for it.

**Check:** wait until the web deployment is rolled out. This can take many minutes on a big database:

```bash
new rollout status deployment/awx-web --timeout=60m
new get jobs
```

The migration job (`<name>-migration-<hash>`) shows `1/1` completions. There is **no** `awx-task` pod, on purpose. In the 1.4.0-rc.2 test the apply of Belfry to ready took 115 s for the migration of the AWX {{ awx.version }} database (small database). **If the job fails:** `new logs job/<job name>` and read the last lines. Do not repair the copy by hand; report the error. You can drop the copy and start again at step 5.

### 11. Look at Belfry: data

```bash
new port-forward svc/$NEW_NAME-service 8080:80 >/dev/null 2>&1 &
sleep 3
NEW_URL=http://localhost:8080
counts "$NEW_URL" | tee counts-new.txt
diff counts-old.txt counts-new.txt && echo same
```

**Check:** the counts equal the old ones (`same`). Some differences are normal: jobs that you canceled in step 6 are still counted; the old AWX may have created jobs since. **If a count differs a lot:** stop and look.

Some differences to the old AWX are intended, and the 1.4.0-rc.2 test accepted exactly these and nothing else: see [After the migration](after.md#differences-seen-in-the-test). The count of users that each user can see is one of them.

Log in at <http://localhost:8080> as `admin` with the password of the old AWX (the secret `$ADMIN_SECRET`). Look at organizations, inventories, templates, credentials, and at the output of an old job.

**If you cannot log in:** the operator sets the admin password to the value of the secret on every reconcile; read it with `new get secret $ADMIN_SECRET -o jsonpath='{.data.password}' | base64 -d`.

### 12. Start the task pod

Now the instance may run jobs. Since step 6 there are no schedules and no waiting jobs, but anything you or a colleague launches runs for real.

```bash
new patch awx "$NEW_NAME" --type merge -p '{"spec":{"task_replicas":1}}'
new wait --for=create deployment/awx-task --timeout=10m
new rollout status deployment/awx-task --timeout=20m
```

**Check:** the task pod runs, and the instance has capacity:

```bash
until curl -s "$NEW_URL/api/v2/ping/" | jq -e '[.instances[] | select(.capacity > 0)] | length > 0' >/dev/null; do sleep 5; done; echo ready
```

**If it never says `ready`:** `new logs deployment/awx-task -c awx-task --tail=50`. Old instances in the list (pods of the old AWX with old host names) have capacity 0, that is expected. Clean them up in step 14.

For a managed database that you restored with `task_replicas: 0` in the overrides: patch it the same way.

### 13. Run a safe test job

A test must not touch real systems or send real mail. Notification templates can be attached to a whole organization, and then every job of that organization sends mail. So **test in a new organization**, with a new project and inventory that only have `localhost`:

```bash
NEW_PW=$(new get secret "$ADMIN_SECRET" -o jsonpath='{.data.password}' | base64 -d)
api() { curl -s -u "admin:$NEW_PW" -H 'Content-Type: application/json' "$@"; }
ORG=$(api -X POST "$NEW_URL/api/v2/organizations/" -d '{"name":"rehearsal-test"}' | jq .id)
INV=$(api -X POST "$NEW_URL/api/v2/inventories/" -d "{\"name\":\"rehearsal-localhost\",\"organization\":$ORG}" | jq .id)
api -X POST "$NEW_URL/api/v2/inventories/$INV/hosts/" -d '{"name":"localhost","variables":"ansible_connection: local"}' | jq .id
```

Create a project in that organization (UI: Resources, Projects) that points to a Git repository with a playbook that only runs `ansible.builtin.debug`. Then a job template with that project, inventory `rehearsal-localhost` and the execution environment `AWX EE (latest)`, and launch it.

**Check:** the job is `successful`, and its output shows the message of your playbook. Then run one of your real job templates **only** if it is safe: it uses real credentials and real hosts. The credentials decrypting is the check that the secret key is right: open a credential and see that a job using it can log in. **If a job fails to decrypt:** the secret key is not the one of the old AWX.

### 14. Check the rest

Work through this list on the rehearsal. Details are in [After the migration](after.md).

- [ ] Local users and the `admin` user can log in. People who logged in with LDAP or SSO cannot, until you set a password or a login method (see [After the migration](after.md#login-and-tokens)). Set `TOWER_URL_BASE` **before** you create login methods: 1.4.0-rc.2 refused with HTTP 400 while it was not set (the rehearsal copy has the rehearsal address, step 6).
- [ ] Notifications to a host inside the cluster or your network: set `NOTIFICATION_IP_ALLOW_LIST` first, see [Before you switch](../migrate.md#before-switch). In the test with the network guard on, a notification with the list set stayed `pending` (not delivered), and without the list it failed at once with "resolves to blocked address". Both mean: not delivered.
- [ ] Your execution environments exist and the playbooks you care about pass on `AWX EE (latest)` ([ansible-core porting](after.md#execution-environments-and-playbooks)).
- [ ] A project sync (in your test organization, or from the UI) works, also with a private CA.
- [ ] The instance list shows the old pod names with capacity 0. Remove them:

    ```bash
    new exec deployment/awx-task -c awx-task -- awx-manage list_instances
    new exec deployment/awx-task -c awx-task -- awx-manage deprovision_instance --hostname=<old hostname>
    ```

- [ ] Schedules: the list is there, all are switched off (UI: Schedules).
- [ ] Notification templates exist. Do **not** press Test, unless the target is a safe one.
- [ ] If you want to test the ingress and the TLS with a temporary host name, do it now: edit `belfry-awx.yaml` with `REHEARSAL=false` and an `ingress_hosts` entry with a temporary name, copy the TLS secret for it, and `new apply -f belfry-awx.yaml`. Look at the live job output, it needs the `/websocket/` path.

Write down what you found and how long step 10 took. That is the length of your migration window, plus the time of the copy.

### 15. Remove the rehearsal

Only when you are done. The rehearsal namespace holds only the copy. **Check that you are in the right place first**:

```bash
echo "$NEW_CTX / $NEW_NS (not $OLD_CTX / $OLD_NS)"
[ "$NEW_NS" != "$OLD_NS" ] || [ "$NEW_CTX" != "$OLD_CTX" ] && echo ok
```

**Never remove the rehearsal with `kubectl delete -k`, or by deleting an Argo CD application that renders the CRDs**: that deletes every `AWX` resource in the cluster. Safe order: delete the application of the rehearsal (it renders no CRDs; with cascade), then the namespace, then the cluster roles named after the Helm release.

```bash
kill %1 2>/dev/null
kubectl --context "$NEW_CTX" delete namespace "$NEW_NS" --wait=false
kubectl --context "$NEW_CTX" get clusterrole,clusterrolebinding | grep belfry-rehearsal
```

Delete the cluster roles and bindings that the last command lists, and only those whose name ends in the release name of the rehearsal (`belfry-rehearsal`).

For an external database also drop the copy (`psql -h "$COPY_HOST" -d postgres -c "DROP DATABASE \"$COPY_DB\""`), after you checked that `$COPY_HOST/$COPY_DB` is not the production database. A server created by a provider restore is deleted in the console of the provider, after you checked that it is the copy and not the old server.

**Check:** `kubectl --context "$NEW_CTX" get namespace "$NEW_NS"` ends with `NotFound` after a while. **Keep the old AWX as it is.** The operator of the rehearsal can stay installed in the cluster.

## Part 3: Cut-over

Plan the window. Tell your users. During steps 17 to 21 nothing runs.

### 16. Decide the names for the cut-over

Belfry now gets its own namespace and the **real host name**. Set the variables again. `NEW_NS` is a new namespace, never the rehearsal one, and the rehearsal must be removed completely first (step 15: the `AWX` resource, its migration Jobs and the namespace).

!!! warning "A finished migration Job of an earlier rehearsal counts as done"
    The name of the migration Job comes from the image and from the host, port and name of the database. If a finished Job of an earlier rehearsal still exists and you load a fresh copy of AWX {{ awx.version }} under the **same** names, the operator takes the Job as done. Belfry then starts on a database that was never migrated. In the test the install took 4.8 s instead of 115 s and Belfry did not answer. If the timing looks too good, this is the cause. Remove the old rehearsal completely before you load a new copy, and use a new database name for every copy.

```bash
NEW_NS=belfry
COPY_DB=awx_belfry            # with a provider restore (option B): COPY_DB=$OLD_DBNAME and a NEW COPY_HOST
PROD_HOST=awx.example.com
```

Install the operator there as in step 2 (the `helm install` with release name `belfry-cutover`, `--namespace "$NEW_NS"`; the CRDs are already in place). **Check** as in step 2.

### 17. Stop the old AWX

Look at the running jobs first, and wait until they are done, or accept that they are killed.

```bash
curl -sk -u "admin:$ADMIN_PW" "$OLD_URL/api/v2/jobs/?status__in=pending,waiting,running&page_size=1" | jq .count
```

**Check:** `0`. Then stop the operator first (it would start the pods again), then the pods, and take the old ingress away, so that the new one may use the host name (same cluster only). Do the last command only on the same cluster:

```bash
old scale deployment awx-operator-controller-manager --replicas=0
old scale deployment "$OLD_NAME-web" "$OLD_NAME-task" --replicas=0
old get pods
old delete ingress "$OLD_NAME-ingress"
```

**With Argo CD and self-heal on, freeze through Git** (see [the Argo CD section](#if-argo-cd-manages-your-awx), step 5): a `kubectl scale` is undone within seconds, and the commands above do not stick.

**Check:** no web or task pod is left. If you installed with Helm, Helm does not change the replicas until your next `helm upgrade`: do not run it. If a GitOps tool manages the old installation, **switch off its automatic sync and self-heal for the old application first** (for Argo CD, see [the section above](#if-argo-cd-manages-your-awx)), or it scales everything up again, and two instances run. Never delete the old application or `kubectl delete -k` its kustomization: see the warning about the CRDs in step 2. **If you must go back:** [Going back](going-back.md) starts all this again.

With the F5 NGINX Ingress Controller, one host can be in only one Ingress (**tested**). The old Ingress was made by the old operator, not by Argo CD, so deleting it by hand is not undone by Argo CD. Belfry then installs with the production host name directly, and the old operator creates its Ingress again when you go back (**tested**, the old AWX was usable again 299 s after the decision).

### 18. Take a fresh copy and make it harmless

Repeat **step 5** with `COPY_DB=awx_belfry` (option A), or with a new restore to a **second** new server (option B, a new `COPY_HOST`; the rehearsal server stays as it is until you delete it), then **step 6**. For a managed database repeat step 5 with a new backup name `belfry-copy-2`, then step 6. The old AWX is stopped now, so the copy has everything.

**Check:** `schedules on` and `jobs not finished` are 0 in the new copy.

### 19. Start Belfry on the fresh copy

Repeat **step 7** (secrets), **step 8** with `REHEARSAL=false` (the real ingress and TLS fields stay, so copy the TLS secret and every secret named in the resource), **step 9** (check that it is the copy) and **step 10**. Make sure the ingress host in `belfry-awx.yaml` is `$PROD_HOST`.

For another cluster, the old ingress is not in the way. Copy the TLS secret or let your certificate manager issue one.

**Check:** like step 10, the web deployment is rolled out, there is no task pod yet. Then check the data with step 11, but through the ingress, for example `https://$PROD_HOST` if DNS points to it already, or with the port-forward.

### 20. Start the task pod and switch the DNS name

```bash
new patch awx "$NEW_NAME" --type merge -p '{"spec":{"task_replicas":1}}'
new rollout status deployment/awx-task --timeout=20m
```

Then switch the DNS name of your AWX. On the same cluster the address does not change: the new ingress now serves the host name. On another cluster, point the DNS record to the address of the ingress of the new cluster.

**Check:**

```bash
curl -s "https://$PROD_HOST/api/v2/ping/" | jq '.version, .instances'
```

It shows the Belfry version. **If it still shows the old AWX:** DNS has not changed yet, or your client caches it; wait for the TTL.

### 21. Turn the schedules on

Only now, when Belfry works, switch on exactly the schedules that were on:

```bash
psql -h "$COPY_HOST" -d "$COPY_DB" -v ON_ERROR_STOP=1 -c "UPDATE main_schedule SET enabled = true WHERE id IN (SELECT id FROM belfry_enabled_schedules)"
```

(For a managed database run it with `new exec "$NEW_NAME-postgres-18-0" -c postgres -- psql -d awx -c ...`.)

**Check:** in the UI the schedules are on, and **their next run time is in the future**. After a long stop, a schedule whose time has passed may run once at once. **Untested:** look at the Jobs list for a few minutes. **If too much starts:** switch the schedules off again with the UPDATE of step 6.

Then remove the table: `DROP TABLE belfry_enabled_schedules`.

### 22. Webhooks, callbacks, nodes

- If the host name is the same, Git servers and scripts need no change. Otherwise change the webhook URLs and callback URLs, and the setting `TOWER_URL_BASE`, see [After the migration](after.md#webhooks-callbacks-and-urls).
- Execution nodes: see [After the migration](after.md#execution-and-hop-nodes).
- Write down the time. Keep the old AWX (stopped, with its database and secrets) for the period you decided, for example two weeks. **Do not delete** its namespace, its secrets or its database before that.

Then follow [After the migration](after.md) and the [checklist](checklist.md).

## Part 4: If something goes wrong

- **Before step 20:** nothing has changed for your users. Delete the new namespace and start the old AWX again: [Going back to AWX](going-back.md#before-the-dns-switch).
- **After step 20:** [Going back to AWX](going-back.md#after-the-dns-switch). What ran in Belfry after the switch is not in the old database.
