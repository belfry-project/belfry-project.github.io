# In place with Helm

You switch the Helm release of awx-operator to the Belfry chart with `helm upgrade`. Helm keeps the same release, the same `AWX` resource and the same secrets, and the operator migrates them.

!!! warning "Status: not yet tested for an instance"
    The helm-charts repository tests only a small part: it installs awx-operator-helm 2.19.1 **without** an `AWX` resource (`AWX.enabled` is false) and checks that the operator deployment is updated. It does not test an instance, its database or its secrets. Only chart version 2.19.1 of awx-operator-helm is tested; other versions with the same app version (3.0.0 to 3.2.1) are expected to work.

!!! danger "Three things that delete your installation"
    1. **Never `helm uninstall` the old release.** If it renders the `AWX` resource (`AWX.enabled: true`), it deletes the resource and the secrets the chart created (secret key, admin password, database configuration, TLS). Without the secret key, stored credentials are lost.
    2. **Never upgrade with `--reuse-values` or without `-f`**, and never with values that lack `AWX.enabled: true`: the `AWX` resource then leaves the release, and Helm deletes it.
    3. **With an external database you migrate your only copy.** Stop AWX and take a snapshot first, step 4. Or use [side by side](side-by-side.md).

If kustomize or a GitOps tool renders the chart, read the warning about CRDs in [side by side](side-by-side.md#if-argo-cd-manages-your-awx) first: this page assumes you run `helm upgrade` yourself.

Set the names as in [Prepare](prepare.md#1-set-your-names), and your release:

```bash
RELEASE=my-awx-operator   # helm list -n awx
```

## 1. Look at what Helm owns

```bash
helm list -n "$OLD_NS"
helm get values "$RELEASE" -n "$OLD_NS" -o yaml > values-before.yaml
helm get manifest "$RELEASE" -n "$OLD_NS" > manifest-before.yaml
grep -nE '^kind: (AWX|Secret)' manifest-before.yaml
```

**Check:** `helm list` shows the chart (for example `awx-operator-3.2.1`) and app version `{{ awx.operator_version }}`. `kind: AWX` in the manifest means that Helm owns your `AWX` resource. `kind: Secret` lists the secrets Helm owns: Helm deletes them when the release no longer renders them. Keep `values-before.yaml` safe: it may hold passwords.

**If `helm get values` prints nothing (`null`):** the release was installed with defaults; Helm does not own an `AWX` resource, and the `AWX` resource was created by hand. That is the easier case.

## 2. Do the prepare checks and take a backup

Do [Prepare](prepare.md) and a backup as in [in place with kustomize, step 2](in-place-kustomize.md#2-take-a-backup).

## 3. Change your values

Copy `values-before.yaml` to `myvalues.yaml`. In the `AWX.spec` part, remove image fields that point to `quay.io/ansible/awx` (`image` and `image_version` together), the `ldap_*` secrets and `postgres_image` fields, as in [Prepare, step 5](prepare.md#5-look-at-your-awx-resource). Keep `AWX.enabled: true`, `AWX.name`, and `AWX.postgres.*` and `customSecrets.*` exactly as before.

**Check:** `diff values-before.yaml myvalues.yaml` shows only the fields you meant to remove.

## 4. External database: stop AWX and take a snapshot { #external-database }

**Only for an external database. Not yet tested.** From Belfry 1.4.0 the operator stops the old web and task pods and waits for them before it runs the migration Job; older versions did not scale old pods down. Follow [in place with kustomize, step 3](in-place-kustomize.md#external-database), with one change: stop the old operator with the commands there, but do **not** run `helm upgrade` until you finished the snapshot.

## 5. Apply the Belfry CRDs

Helm does not update CRDs that exist. Apply the Belfry CRDs first:

```bash
kubectl apply --server-side --force-conflicts \
  -k "https://github.com/belfry-project/belfry-operator/config/crd?ref={{ release.version }}"
```

**Check:** `kubectl explain awx.spec.public_base_url` prints a description (a field that only the Belfry CRD has). The CRDs are cluster-wide: they change for every `AWX` resource in the cluster, but they only add fields, and they require `image` and `image_version` to be set together.

## 6. Try the upgrade without changing anything

```bash
helm repo add {{ release.helm_repo_name }} {{ release.helm_repo }}
helm repo update
helm upgrade "$RELEASE" {{ release.helm_repo_name }}/{{ release.helm_chart }} \
  --namespace "$OLD_NS" --version {{ release.chart_version }} -f myvalues.yaml --dry-run=server
```

**Check:** it ends without an error and the output still contains `kind: AWX`. **If the `AWX` resource is rejected:** read the message; usually an `image` field without `image_version`.

## 7. Upgrade

```bash
helm upgrade "$RELEASE" {{ release.helm_repo_name }}/{{ release.helm_chart }} \
  --namespace "$OLD_NS" --version {{ release.chart_version }} -f myvalues.yaml
kubectl -n "$OLD_NS" rollout status deployment/awx-operator-controller-manager --timeout=10m
```

The chart keeps the label selector of awx-operator-helm, so the operator deployment is updated in place.

**Check:**

```bash
kubectl -n "$OLD_NS" get deployment awx-operator-controller-manager \
  -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
kubectl -n "$OLD_NS" get awx
helm get manifest "$RELEASE" -n "$OLD_NS" | grep -c '^kind: AWX'
```

The image is `ghcr.io/belfry-project/belfry-operator:{{ release.version }}`, your `AWX` resource is still there with the same name, and the count is `1`. **If the `AWX` resource is gone:** stop. Do not run anything else; restore it from `awx-before-belfry.yaml` (`kubectl apply -f`) before the operator cleans up, and report it.

## 8. Watch the upgrade and verify

Continue with [in place with kustomize, step 6](in-place-kustomize.md#5-watch-the-upgrade) (watch the migration Job and the rollout) and then [After the migration](after.md).

## Going back

`helm rollback` restores the old chart's deployment, but not the CRDs, and not the database. How to go back is in [Going back to AWX](going-back.md).
