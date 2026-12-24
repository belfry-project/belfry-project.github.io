# Planning a production installation

[Installing](install.md) gets Belfry running in a few minutes. This page lists what to decide before you rely on it: size, database, storage, high availability, TLS, images, what to save, and upgrades. Every statement is checked against Belfry {{ release.version }}.

## Size

The operator sets resource **requests** and no limits. These are the defaults for one instance (`replicas: 1`):

| Pod | Containers (CPU / memory requests) | Total |
|---|---|---|
| `awx-web` | web 100m / 128Mi, rsyslog 100m / 128Mi, redis 50m / 64Mi | 250m / 320Mi |
| `awx-task` | task 100m / 128Mi, `ee` 100m / 64Mi, rsyslog 100m / 128Mi, redis 50m / 64Mi | 350m / 384Mi |
| `awx-postgres-18` (managed database) | postgres 10m / 64Mi | 10m / 64Mi |
| Operator | 50m / 32Mi (limits 2 CPU and 4000Mi in the release manifest) | 50m / 32Mi |

That is about 0.66 CPU and 0.8 GiB of memory in requests. The init containers (100m / 128Mi each) only run at pod start. Set your own values with `web_resource_requirements`, `task_resource_requirements`, `ee_resource_requirements`, `rsyslog_resource_requirements`, `redis_resource_requirements` and `postgres_resource_requirements`, see [containers resource requirements](https://belfry-project.github.io/docs/operator/user-guide/advanced-configuration/containers-resource-requirements.html) in the operator reference. Belfry has no sizing table of its own: measure your own workload and adjust.

### What jobs add

- **Every job runs in its own pod.** By default, jobs use the instance group `default`, which is a container group. Its pods are created in the namespace of Belfry, with one container `worker` that requests **250m CPU and 100Mi memory**, from the image of the job's execution environment. Pods that run jobs have the label `ansible_job`. A job that does not fit on any node stays pending.
- **Project updates and inventory syncs run in the `ee` container of the task pod** (the control plane execution environment), not in a job pod. Size `ee_resource_requirements` for them.
- **Each task pod is an instance** with a capacity in forks, derived from the CPU and memory it sees. More task pods add capacity, see [Replicas and high availability](#replicas-and-high-availability).
- **The database grows with every job**, because job events are stored in it. A default schedule, *Cleanup Job Schedule*, runs the management job *Cleanup Job Details* every Sunday and removes jobs older than 120 days. Change the schedule or the number of days in the web UI to match your storage. The managed database gets 8Gi by default (`postgres_storage_requirements`).

## Database: managed or external

|  | Managed (default) | External |
|---|---|---|
| Who runs PostgreSQL | The operator: one StatefulSet pod `awx-postgres-18` with one volume | You |
| PostgreSQL version | 18 (`quay.io/sclorg/postgresql-18-c10s`) | Belfry needs 14 or newer: Django 5.2 refuses older servers (Belfry's own check only tests for 12) |
| Network | Only the pods of the instance, the operator and its backup, restore and migration pods can connect (NetworkPolicy) | The Belfry pods need to reach it; the operator does not limit their traffic out |
| Upgrades | The operator moves it to a new PostgreSQL version when needed, see [PostgreSQL 18](upgrade.md#postgresql-18) | You |
| Backups | You create `AWXBackup` resources | Yours, and `AWXBackup` resources |

**Connections.** One measurement with two web and two task pods: 26 idle connections, up to 79 while jobs run. Set `max_connections` of an external database well above this, and more for more pods or many parallel jobs. Check `awx_database_connections_total` ([Monitoring](monitoring.md)).

Belfry's own tests run against the managed PostgreSQL 18. The project does not test other PostgreSQL versions, or external databases, in its continuous tests.

### Using an external database

Create the database and the user first: the operator does not create them. Then create a secret and name it in the `AWX` resource:

```yaml title="external-database.yaml"
apiVersion: v1
kind: Secret
metadata:
  name: awx-external-database
  namespace: awx
type: Opaque
stringData:
  host: db.example.com
  port: "5432"
  database: awx
  username: awx
  password: choose-a-strong-password
  sslmode: prefer
  type: unmanaged
```

```yaml
spec:
  postgres_configuration_secret: awx-external-database
```

| Key | Meaning |
|---|---|
| `host`, `port` | Where PostgreSQL listens. The name must resolve in the cluster. |
| `database`, `username`, `password` | The database and the user to connect as. The password must not contain `'`, `"` or `\`: they break the settings file and the backup commands. |
| `sslmode` | Optional, default `prefer`. One of `disable`, `allow`, `prefer`, `require`, `verify-ca`, `verify-full`. |
| `target_session_attrs` | Optional. For a cluster of servers: `read-write` or `primary` connect only to a server that accepts writes. |
| `type` | `unmanaged` for an external database. Only `managed`, the value the operator writes in the secret of its own database, makes the operator run PostgreSQL. |

With `verify-ca` and `verify-full`, the application checks the server certificate against the CA bundle of its pods. The operator's backup job runs `pg_dump` with the host, port, user and database of the secret, but does not pass `sslmode`. See [database configuration](https://belfry-project.github.io/docs/operator/user-guide/database-configuration.html) in the operator reference for the other fields.

### Who makes the backups

Nobody does it for you. The operator makes a backup when you create an `AWXBackup` resource, and has no schedule of its own: [create the resources from a CronJob or your GitOps tool](backup-restore.md). The backup is a `pg_dump` of the managed or external database, plus the secrets and the `AWX` spec. The managed database has no continuous archiving, so you lose everything since the last backup if its volume is lost. With an external database, your database tooling can do better, and `AWXBackup` is still useful for the secrets.

## Project storage

By default the project files live in an `emptyDir` of the pods and are lost when a pod restarts or moves to another node. Projects from source control come back with the next project update. Set `projects_persistence: true` to keep them in a PVC `<name>-projects-claim`:

| Field | Default |
|---|---|
| `projects_persistence` | `false` |
| `projects_storage_size` | `8Gi` |
| `projects_storage_access_mode` | `ReadWriteMany` |
| `projects_storage_class` | the default storage class |
| `projects_existing_claim` | none: use your own PVC instead of a new one |

The access mode is `ReadWriteMany` because the web and task pods mount the same volume. If your storage class cannot do that, a `ReadWriteOnce` volume only works while all pods of the instance run on the same node. See [persisting projects](https://belfry-project.github.io/docs/operator/user-guide/advanced-configuration/persisting-projects-directory.html).

## Replicas and high availability

Set `replicas` for the web and task deployments together, or `web_replicas` and `task_replicas` for each. See [scaling the web and task pods](https://belfry-project.github.io/docs/operator/user-guide/advanced-configuration/scaling-the-web-and-task-pods-independently.html).

| Part | Default | What it means |
|---|---|---|
| Web pods | 1 | Several pods can run. The service sends requests to all of them. |
| Task pods | 1 | Several pods can run. Each registers itself as an instance and adds capacity. |
| Redis | one container in each web and task pod | Not shared, and not a service to keep: it has no persistent data. |
| Managed PostgreSQL | 1 pod, 1 volume | **A single point of failure.** When the pod or its node is down, Belfry is down. |
| External PostgreSQL | yours | As available as you build it. |
| Operator | 1 pod | A stopped operator does not stop a running instance. Nothing is reconciled, upgraded or backed up meanwhile. |

More replicas of web and task pods protect against the loss of a pod or a node, and the operator does not create PodDisruptionBudgets. Spread the pods over nodes with the topology spread and affinity fields of the resource (`topology_spread_constraints`, `web_affinity`, `task_affinity`, and the others in the [operator reference](https://belfry-project.github.io/docs/operator/)).

The liveness and readiness probes of the web and task containers are **off** by default, so a pod counts as ready as soon as its containers run. Turn them on with `web_readiness_period` and the other `*_period` fields, see [container probes](https://belfry-project.github.io/docs/operator/user-guide/advanced-configuration/container-probes.html). The task readiness probe asks if the instance is ready (`awx-manage check_instance_ready`).

For a database that survives the loss of a node, use an external, highly available PostgreSQL. How Belfry behaves when the database or a pod fails over is not described here yet.

## Ingress and TLS

TLS ends at the ingress, the route or the load balancer. Inside the cluster the service `<name>-service` speaks plain HTTP on port 80. See [Expose the service](install.md#4-expose-the-service) for an ingress example.

- Set `csrf_cookie_secure: true` and `session_cookie_secure: true` when users reach Belfry over HTTPS only. Both default to `false`.
- The live job output uses WebSocket connections on `/websocket/`. The ingress controller must pass them. For Contour, `ingress_controller: contour` adds the route.
- With several hostnames, give each its own `tls_secret` in `ingress_hosts`. The TLS secrets are part of a backup.
- The operator creates NetworkPolicies for its pods. The web pods accept connections on port 8052 from anywhere, and the service maps port 80 to it.

## Private registry and disconnected clusters

A cluster that cannot reach the internet needs every image below in a registry it can reach. Copy them with all architectures, for example with `skopeo`, and keep the tags. The defaults of release {{ release.version }} are in [`roles/installer/defaults/main.yml`](https://github.com/belfry-project/belfry-operator/blob/{{ release.version }}/roles/installer/defaults/main.yml); check them for your release.

| Image | Default in {{ release.version }} | Set with |
|---|---|---|
| Operator | `ghcr.io/belfry-project/belfry-operator:{{ release.version }}` | `images` in your `kustomization.yaml` |
| Application (web, task, rsyslog, migration Job) | `ghcr.io/belfry-project/belfry:{{ release.version }}` | `image` and `image_version` |
| Redis | `docker.io/redis:8.10.3` | `redis_image` and `redis_image_version` |
| PostgreSQL (database, backup and restore pods) | `quay.io/sclorg/postgresql-18-c10s:latest` | `postgres_image` and `postgres_image_version` |
| Execution environment | `ghcr.io/belfry-project/belfry-ee:{{ release.version }}` | `ee_images` (the two registered EEs), `control_plane_ee_image` (the `ee` container of the task pod) and `init_container_image` with `init_container_image_version` (init containers) |
| Init projects (only with `projects_persistence`) | `quay.io/almalinuxorg/10-minimal:10` | `init_projects_container_image` |

`image` and `image_version` must be set together, and so must the Redis and PostgreSQL pairs. Do not point `postgres_image` to another PostgreSQL than the default image mirrored: the operator relies on its layout, see [PostgreSQL 18](upgrade.md#postgresql-18).

```bash
REGISTRY=registry.example.com/belfry
for image in \
  ghcr.io/belfry-project/belfry-operator:{{ release.version }} \
  ghcr.io/belfry-project/belfry:{{ release.version }} \
  ghcr.io/belfry-project/belfry-ee:{{ release.version }} \
  docker.io/redis:8.10.3 \
  quay.io/sclorg/postgresql-18-c10s:latest \
  quay.io/almalinuxorg/10-minimal:10; do
  skopeo copy --all "docker://$image" "docker://$REGISTRY/${image##*/}"
done
```

The `AWX` resource then points to the copies, with a pull secret if the registry needs one (`kubectl -n awx create secret docker-registry registry-credentials --docker-server=registry.example.com --docker-username=<user> --docker-password=<password>`):

```yaml
spec:
  image: registry.example.com/belfry/belfry
  image_version: "{{ release.version }}"
  redis_image: registry.example.com/belfry/redis
  redis_image_version: "8.10.3"
  postgres_image: registry.example.com/belfry/postgresql-18-c10s
  postgres_image_version: latest
  init_container_image: registry.example.com/belfry/belfry-ee
  init_container_image_version: "{{ release.version }}"
  init_projects_container_image: registry.example.com/belfry/10-minimal:10
  control_plane_ee_image: registry.example.com/belfry/belfry-ee:{{ release.version }}
  ee_images:
    - name: AWX EE (latest)
      image: registry.example.com/belfry/belfry-ee:{{ release.version }}
    - name: AWX EE ({{ release.version }})
      image: registry.example.com/belfry/belfry-ee:{{ release.version }}
  image_pull_secrets:
    - registry-credentials
```

`image_pull_secrets` applies to the pods of the instance. Job pods pull the execution environment with the credential of the execution environment, see [Private registries](execution-environments.md#private-registries).

For the operator, point the image to your copy in the `kustomization.yaml` of [the install](install.md#1-install-the-operator). The release manifest and the operator's Deployment list a pull secret `redhat-operators-pull-secret` that a new install does not have, so replace the list when your registry needs a login:

```yaml title="kustomization.yaml"
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - https://github.com/belfry-project/belfry-operator/config/default?ref={{ release.version }}
images:
  - name: ghcr.io/belfry-project/belfry-operator
    newName: registry.example.com/belfry/belfry-operator
    newTag: "{{ release.version }}"
patches:
  - target:
      kind: Deployment
      name: awx-operator-controller-manager
    patch: |-
      - op: replace
        path: /spec/template/spec/imagePullSecrets
        value:
          - name: registry-credentials
namespace: awx
```

Create the pull secret in the namespace `awx` before you apply it. The Kustomize files still download `config/default` from GitHub: build them on a machine with access, or copy the repository at the release tag.

## What to save

A backup holds all of this. Keep your own copy of the secrets anyway, outside the cluster:

| Secret | Holds |
|---|---|
| `<name>-secret-key` (key `secret_key`) | The key that encrypts credentials in the database. **Without it, a database dump is worthless: every credential is lost.** |
| `<name>-admin-password` (key `password`) | The password the admin user gets when it is created. It is used only then: changing the secret later changes nothing, and changing the password in Belfry does not update it. |
| `<name>-postgres-configuration` | The connection data of the database. For the managed database, the generated password. |
| `<name>-broadcast-websocket`, `<name>-receptor-ca`, `<name>-receptor-work-signing` | Keys that the pods of the instance use among themselves. |
| Your TLS and pull secrets | Named in `ingress_hosts`, `ee_pull_credentials_secret`, `image_pull_secrets` and `bundle_cacert_secret`. |

Also save the `AWX` resource itself, which a backup contains as well:

```bash
kubectl -n awx get secret awx-secret-key -o yaml > awx-secret-key.yaml
kubectl -n awx get awx awx -o yaml > awx-resource.yaml
```

Treat `awx-secret-key.yaml` like a password. Deleting the `AWX` resource keeps these secrets unless `garbage_collect_secrets` is `true`, see [Uninstalling](uninstall.md).

## Upgrades

Read [Upgrading Belfry](upgrade.md) before the first upgrade. In short:

- Take a [backup](backup-restore.md) first. There is no rollback: the operator only moves forward, and the way back is to restore that backup.
- Upgrade the operator, and it upgrades every `AWX` resource in its namespace, unless `auto_upgrade: false`. The database migrations run in a Job before the new pods start.
- An upgrade from belfry-operator 1.0.0 stops Belfry while the managed database moves to PostgreSQL 18, and needs a second volume.
- Only the latest release gets fixes, see [Releases and support](releases.md). Pin `image_version` only if you plan to upgrade it yourself.
- Try an upgrade on a copy first: [restore a backup into a new instance name](backup-restore.md#restoring) in a test namespace.

Next: [Monitoring](monitoring.md), [Troubleshooting](troubleshooting.md).
