# AWX without Kubernetes

!!! warning "Status: not yet tested"
    The mechanism is documented in the operator reference, but nobody has run it with a real installation yet.

AWX installed with the old Docker Compose installer (AWX 17 and older), or any AWX that runs outside Kubernetes, cannot be switched in place. You create a **new Belfry instance** on Kubernetes and bring the database and the secret key with you. The old installation is not changed.

## What you need

- The **secret key** of the old installation. In AWX 17 and older it is in the inventory file you used to install, as `secret_key`; on a running system it is in `/etc/tower/SECRET_KEY`. Without it, stored credentials cannot be decrypted.
- Access to the old **PostgreSQL** database (host, port, user, password, database name), from a machine where you work, and from the new cluster if you stream the data.
- A Kubernetes cluster for Belfry, see [Installing on Kubernetes](../install.md).
- PostgreSQL **14 or newer** for the database that Belfry uses. If the old database is older than that, do not point Belfry at it: use a dump into a new, newer server.
- A version of AWX that Belfry can migrate from: see [older AWX versions](older-versions.md). For anything older than AWX 21, expect to go to AWX 21.14 or {{ awx.version }} with the old tooling first, on a copy of the database.

## Route A: dump into a new database, and use it as an external database

This is the clearest route, and the same as [side by side](side-by-side.md) with an external database.

1. Save the secret key. Copy it into a file `secret-key.txt` and create the secrets in the new namespace:

    ```bash
    kubectl create namespace awx
    kubectl -n awx create secret generic awx-secret-key --from-literal=secret_key="$(cat secret-key.txt)"
    ```

    **Check:** `kubectl -n awx get secret awx-secret-key` shows the secret. The command above strips the trailing newline of the file; the key must be exactly the one of the old installation.

2. Dump the old database and restore it into a new database on a PostgreSQL 14+ server. The user must own the new database:

    ```bash
    pg_dump -Fc -h OLDHOST -U OLDUSER -d OLDDB -f awx.dump
    createdb -h NEWHOST -U NEWUSER awx_belfry
    pg_restore --no-owner --no-acl -h NEWHOST -U NEWUSER -d awx_belfry awx.dump
    ```

    **Check:** `psql -h NEWHOST -U NEWUSER -d awx_belfry -Atc 'select count(*) from main_unifiedjobtemplate'` prints your number of templates.

3. Make the copy harmless (schedules off, unfinished jobs canceled): step 6 of [side by side](side-by-side.md#6-make-the-copy-harmless). The old installation may still run.

4. Create the database secret and the `AWX` resource, and install the operator: steps 2, 7, 8, 9 and 10 of [side by side](side-by-side.md), with `secret_key_secret: awx-secret-key` and a database secret that points to the new database. There is no old `AWX` resource: write a minimal one as in [Installing on Kubernetes](../install.md#2-create-the-awx-resource) and add `secret_key_secret`, `postgres_configuration_secret`, `task_replicas: 0` and `auto_upgrade: true`.

5. Continue with steps 11 to 14 of side by side, then the cut-over.

Execution nodes, receptor certificates, instance groups and host names of the old installation do not carry over: create instances and instance groups again in Belfry. See [After the migration](after.md#execution-and-hop-nodes).

## Route B: let the operator stream the old database (documented, untested)

The operator reference describes this for old installations: create the secrets `<name>-secret-key` and `<name>-old-postgres-configuration` (the host of the old database, reachable from the cluster), then create the `AWX` resource. The operator then copies the data with `pg_dump` into the **new managed** PostgreSQL. See [migrating data from an old AWX instance](https://belfry-project.github.io/docs/operator/migration/migration.html). With this route the operator starts AWX at once: the schedules of the copy run. Prefer route A, where you switch the schedules off first.

## Docker Compose development environments

The development environment of AWX (`tools/docker-compose`) is not a production source. If you need the data: `pg_dump -Fc` and the secret key from the development files (check `tools/docker-compose/_sources/`), then route A.
