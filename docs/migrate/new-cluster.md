# A new cluster

You want Belfry in another Kubernetes cluster, for example a newer one, with other nodes or in another place. This is the [side by side route](side-by-side.md) with `NEW_CTX` set to the context of the new cluster. The steps are the same. This page lists what is different, and what you must arrange.

!!! warning "Status: not yet tested"
    The steps of side by side are not tested yet, in a second cluster too.

## What is easier in a new cluster

- The CRDs are not shared. Helm installs Belfry's CRDs on the first install, and the old operator and its `AWX` resource are not touched.
- No two ingresses fight for a host name.
- The old cluster stays as it is, so going back is only a DNS change and starting the old AWX.

## What you must arrange first

Work through this list before step 2 of [side by side](side-by-side.md#2-install-belfry-operator-in-the-new-place):

1. **A `kubectl` context for each cluster.** `kubectl config get-contexts`. Set `OLD_CTX` and `NEW_CTX` as in step 1 of side by side. Never rely on "current context" for these two.
2. **The database must be reachable from the new cluster.** For an external database, open the firewall, route or private link from the new cluster to the database server (also to the new server of a [provider restore](side-by-side.md#5-copy-the-database)), and check it from a pod in the new cluster:

    ```bash
    kubectl --context "$NEW_CTX" run pgcheck --rm -it --restart=Never --image=docker.io/library/postgres:18 -- \
      pg_isready -h DBHOST -p 5432
    ```

    **Check:** it prints `accepting connections`. **If not:** network, firewall or DNS.
3. **Images.** The nodes of the new cluster must pull the Belfry images, see "Image access" in [Prepare](prepare.md).
4. **Storage classes.** The names of `storage_class`, `projects_storage_class` and the like in your `AWX` resource must exist in the new cluster. For projects on a shared volume (`projects_persistence`), you need an access mode that your storage supports. A new, empty volume means projects are fetched again from Git; **manual projects** (files on the volume without a Git URL) must be copied by you.
5. **Ingress controller, class and annotations.** The `ingress_class_name` and `ingress_annotations` must match the controller of the new cluster. They are copied as they are, not translated. A certificate: copy the TLS secret, or let your certificate manager issue one.
6. **Custom CA, extra settings, extra volumes, pull secrets.** Everything the old resource references must exist in the new namespace, see [Prepare](prepare.md#5-look-at-your-awx-resource).
7. **Reaching the outside.** The new cluster has other IP addresses. Hosts that you manage may allow only the old cluster in their firewall, and Git servers, notification targets and inventory sources may do the same. Allow the new addresses before the cut-over.
8. **Execution and hop nodes** connect to the control plane. See [After the migration](after.md#execution-and-hop-nodes).
9. **DNS.** The final switch moves your AWX host name to the ingress address of the new cluster.

## Then

Follow [side by side](side-by-side.md) and use the **Other cluster** tabs. Copying secrets works between clusters, because the `copy_secret` function reads from `OLD_CTX` and writes to `NEW_CTX`. For a managed database, you must copy the backup volume between clusters, as in [Backup and restore](../backup-restore.md#copying-a-backup-off-the-cluster).
