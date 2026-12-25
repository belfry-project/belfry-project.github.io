# Checklist: before, during and after

Print this page and tick the boxes. Each item is explained in the page of your route. Items marked **side by side** or **in place** apply only to that route.

!!! note "Status"
    Not yet tested as a whole. Tell us about items that are missing.

## Before (days before)

- [ ] I chose my route: [side by side](side-by-side.md), [in place with kustomize](in-place-kustomize.md), [in place with Helm](in-place-helm.md), [a new cluster](new-cluster.md), [older AWX](older-versions.md), or [without Kubernetes](without-kubernetes.md).
- [ ] I use Belfry **1.4.0 or newer** (1.3.3 is the minimum, and deletes login settings and tokens).
- [ ] **Belfry gets its own Helm release name**, never the one of the old operator in the same cluster.
- [ ] **Belfry works on a copy of the database.** The old AWX and its database stay untouched.
- [ ] I ran the query for duplicate names, and listed teams that contain teams ([Prepare](prepare.md#5b-data-that-the-migration-changes)).
- [ ] Job templates that must stay on the old ansible-core have `AWX EE ({{ awx.version }})` selected.
- [ ] My AWX is {{ awx.version }} with awx-operator {{ awx.operator_version }} (or I upgraded first).
- [ ] Namespace, resource name, Helm release name and chart version are written down.
- [ ] **The secret key is saved** in a safe place (not only in the cluster).
- [ ] I know if the database is managed or external. If external: it is PostgreSQL **14 or newer**, no PgBouncer in transaction mode.
- [ ] I saved my `AWX` resource (`awx-before-belfry.yaml`) and my Helm values.
- [ ] The fields of the resource are checked: AWX images, `ldap_*`, `auto_upgrade`, `postgres_image`.
- [ ] I know which Helm and GitOps objects own which resources, and who owns the **CRDs**. Nothing prunes or deletes them.
- [ ] I will **not** run `helm uninstall`, `kubectl delete -k` or delete an Argo CD application with cascade.
- [ ] I saved the login settings (`GET /api/v2/settings/all/`) and I know who logs in with LDAP or single sign-on. With 1.4.0 they are kept but not used: I set up OIDC or SAML, or give a local password. LDAP, RADIUS and TACACS+ do not exist in Belfry.
- [ ] I listed the scripts and CI jobs that use **API tokens**. Personal tokens are imported by 1.4.0; I will test one of each kind.
- [ ] I listed the destinations of webhook, Mattermost, Rocket.Chat and Grafana notifications, and checked my company CA certificates ([Before you switch](../migrate.md#before-switch)).
- [ ] A local superuser with a known password exists.
- [ ] My playbooks were tested with `belfry-ee` (ansible-core {{ release.ansible_core }}).
- [ ] Custom execution environments are rebuilt, and I know where `bundle_cacert_secret` is used.
- [ ] Ingress class, annotations, TLS secret and the host name are written down. Webhook URLs and callback URLs are written down.
- [ ] The nodes can pull the Belfry images.
- [ ] **Side by side / new cluster:** the new cluster can reach the database, Git servers and the hosts to manage. The DNS TTL is 60 seconds.
- [ ] **In place, managed database:** there is room for a second database volume of the same size.
- [ ] I took an `AWXBackup` with awx-operator, and copied it off the cluster.
- [ ] I rehearsed (side by side), or I accept that I cannot.
- [ ] The maintenance window is announced. I know how I go back ([Going back](going-back.md)).

## During (the day)

- [ ] No job is running. The old operator is stopped first, then the web and task pods. GitOps auto-sync of the old application is off.
- [ ] **External database:** a snapshot or copy was taken **after** stopping AWX, and I checked that it restores.
- [ ] The copy or the migrated database is **not** the one that production still needs (the check of step 9 printed `ok`).
- [ ] **Side by side:** schedules are off in the copy, unfinished jobs are canceled, there is no task pod until I check. The old AWX is frozen before Belfry's schedules are turned on.
- [ ] CRDs applied (same cluster, Helm), or `helm upgrade` / `kubectl apply -k` run.
- [ ] The migration Job finished without errors. I did not delete the namespace.
- [ ] `status.version` is `{{ release.version }}` and `upgradedFrom` is `{{ awx.version }}`.
- [ ] **Side by side:** DNS switched, then schedules turned on.
- [ ] Two instances never ran on one database.

## After (the same day, then the next days)

- [ ] I can log in as `admin`, and as an ordinary local user.
- [ ] Counts of objects equal those before. Old jobs and their output are there.
- [ ] A project sync works. A job runs and decrypts a credential. Live output works through the ingress.
- [ ] Schedules are on, run once, and their next run is in the future.
- [ ] A test webhook starts one job. Callbacks work. `TOWER_URL_BASE` is right.
- [ ] A test notification arrives.
- [ ] Inventory sources sync.
- [ ] Execution and hop nodes are healthy. Old instances were removed with `deprovision_instance`.
- [ ] Jobs use `AWX EE (latest)`, not the old AWX EE. Templates that selected the old one were changed.
- [ ] Scripts with a token still work (one of each kind tested). `NOTIFICATION_IP_ALLOW_LIST` is set, and a test notification arrived.
- [ ] People who logged in with single sign-on can log in through a new login method (`TOWER_URL_BASE` set first), or have a local password.
- [ ] A backup of Belfry exists.
- [ ] The old AWX, its database, its secrets and the snapshot are **kept** until: ______ (date). Then they are removed by me, with care for the CRDs.
