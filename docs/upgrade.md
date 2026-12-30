# Upgrading Belfry

A Belfry upgrade works like an awx-operator upgrade: you install the new belfry-operator release, and it upgrades every `AWX` resource in its namespace to the Belfry version it was released with.

## Before you upgrade

1. Read the [release notes](https://github.com/belfry-project/belfry/releases) of every release between yours and the new one. Breaking changes are only made in a new major version, see [Releases and support](releases.md).
2. [Take a backup](backup-restore.md#taking-a-backup).
3. Check that your `AWX` resource does not pin `image` and `image_version`, unless you want to upgrade them yourself.

Each release of belfry, belfry-ee and belfry-operator has the same version number, and the operator of a release deploys the application and EE images of that release.

## Upgrade the operator

=== "Release manifest"

    ```bash
    kubectl apply --server-side -f https://github.com/belfry-project/belfry-operator/releases/download/<version>/belfry-operator.yaml
    ```

=== "Kustomize"

    Change the `ref` and `newTag` in your `kustomization.yaml` to the new version, then:

    ```bash
    kubectl apply -k .
    ```

=== "Helm"

    Apply the CRDs first ([why](#helm)), then upgrade the chart:

    ```bash
    kubectl apply --server-side --force-conflicts \
      -k "https://github.com/belfry-project/belfry-operator/config/crd?ref=<version>"
    helm repo update
    helm upgrade belfry-operator {{ release.helm_repo_name }}/{{ release.helm_chart }} -n awx --version <chart version> -f values.yaml
    ```

### Helm and CRDs { #helm }

Helm installs the CRDs from the chart's `crds/` directory on `helm install`, but never updates them on `helm upgrade`. Apply them from the operator release before every chart upgrade, as above. `--force-conflicts` takes over the fields that Helm set.

## Watch the upgrade

Then watch the upgrade:

```bash
kubectl -n awx rollout status deployment/awx-operator-controller-manager
kubectl -n awx get pods,jobs -w
kubectl -n awx get awx -o custom-columns=NAME:.metadata.name,VERSION:.status.version,FROM:.status.upgradedFrom
```

The operator runs the database migrations in a Job (`<name>-migration-<hash>`) before it rolls out the new web and task pods.

## PostgreSQL 18 { #postgresql-18 }

belfry-operator 1.0.0, like awx-operator {{ awx.operator_version }}, ran the managed database on PostgreSQL 15 (`quay.io/sclorg/postgresql-15-c9s`). From 1.1.0, belfry-operator runs it on **PostgreSQL 18** (`quay.io/sclorg/postgresql-18-c10s`). PostgreSQL 15 gets fixes until November 2027, PostgreSQL 18 until November 2030, so the move gives Belfry three more years on a supported database, and the newer planner and I/O improvements.

The operator migrates each instance once, during its first reconciliation after the upgrade from belfry-operator 1.0.0 or the [switch from awx-operator](migrate.md#5-watch-the-upgrade), the same way awx-operator moved from PostgreSQL 13 to 15:

1. It scales down the web and task deployments. **Belfry is unavailable until the migration is done**, which takes about as long as a dump and restore of your database.
2. It creates the StatefulSet `<name>-postgres-18` with a **new PVC** `postgres-18-<name>-postgres-18-0`, of the size and storage class in your `AWX` resource (`postgres_storage_requirements`, `postgres_storage_class`).
3. It copies the data from the old database with `pg_dump` and `pg_restore`, and points `<name>-postgres-configuration` to the new database.
4. It removes the old StatefulSet, Service and NetworkPolicy (`<name>-postgres-15`), sets `status.upgradedPostgresVersion` to `18`, and starts Belfry again.

What you need to do:

- [Take a backup](backup-restore.md#taking-a-backup) first, as for every upgrade.
- Make sure the cluster can provision **a second database volume of the same size**. The old PVC `postgres-15-<name>-postgres-15-0` is kept, so you can go back to it; delete it when the new version works:

    ```bash
    kubectl -n awx delete pvc postgres-15-awx-postgres-15-0
    ```

- If your `AWX` resource sets `postgres_image` or `postgres_image_version`, remove them (or point them to a PostgreSQL 18 image) before upgrading. Otherwise the operator migrates into your PostgreSQL 15 image.
- **External databases** (a `postgres_configuration_secret` of type `unmanaged`) are not touched. Upgrade them when it suits you; Belfry needs PostgreSQL 14 or newer (Django 5.2 requires it), and is tested with PostgreSQL 18.

Check the result:

```bash
kubectl -n awx get awx awx -o jsonpath='{.status.upgradedPostgresVersion}{"\n"}'
kubectl -n awx exec awx-postgres-18-0 -- psql -tAc 'SHOW server_version'
```

Backups made from PostgreSQL 15, by belfry-operator 1.0.0 or by awx-operator, restore into a PostgreSQL 18 database. The [upgrade test](migrate.md#what-the-upgrade-test-covers) checks the migration from AWX {{ awx.version }} and from belfry-operator 1.0.0, and backups and restores on both versions.

If something goes wrong, see [Troubleshooting](troubleshooting.md#the-migration-job). There is no rollback: the way back is the backup you took.

## Upgrading instances one at a time

With `auto_upgrade: false` in an `AWX` resource, the operator leaves a running instance alone. To upgrade it later, set `auto_upgrade: true`, wait for the upgrade, and set it back. See [auto upgrade](https://belfry-project.github.io/docs/operator/user-guide/advanced-configuration/auto-upgrade.html) in the operator reference.

## Going back to an older version { #going-back }

Going back needs the database from before the upgrade when the newer version changed it. Between 1.4.1 and 1.4.2, and between 1.4.2 and 1.4.3, there are no database changes. After going back, the new task pod can find the record of a newer task pod that is gone. It then stops its work, although it looks healthy: no job and no notification runs. The log of the task pod says `reports version ... shutting down`.

These steps start the work again:

1. Find the name of the old task pod in that log line, and remove its record. Run this in the new task pod:

    ```bash
    awx-manage deprovision_instance --hostname=<name of the old task pod>
    ```

2. Delete the new task pod. Kubernetes starts another one.
3. Check that all programs of the task pod say `RUNNING`:

    ```bash
    supervisorctl -c /etc/supervisord_task.conf status
    ```

Work that waited in the meantime then starts by itself.

**What 1.4.3 changed.** These changes only help when the version you go back **to** is 1.4.3 or newer, because the check runs in the older pod:

- A task pod that finds another node with a newer version no longer stays idle until you restart it. Its container ends and Kubernetes starts it again, until the record of the other node is about two minutes old. After that the pod goes on without help. You can see this in the number of restarts, and the instance shows the reason. In our test the first waiting job started almost 4 minutes after the pod found the newer record. A job that runs at the moment the pod stops fails, and you launch it again. Before, the pod looked healthy and did nothing.
- The record of a node that is marked as unavailable is ignored. The record of a pod that was stopped normally gets that mark only after about two minutes without a heartbeat, so the new task pod can restart a few times in that period.

When you go back to 1.4.2 or older, the steps above still apply.

## Upgrading to 1.4.3 { #upgrade-143 }

Any 1.x release can be upgraded straight to 1.4.3. Your `AWX` resource needs no changes. If you come from 1.4.0 or older, follow [Upgrading to 1.4.1](#upgrade-141) too. There are no database migrations between 1.4.2 and 1.4.3.

**Measured upgrade times** (small database, test cluster): 1.4.2 to 1.4.3 took 0 seconds without service with an external database, and 71 and 77 seconds in two tests with a managed database.

**Before the upgrade**

1. [Take a backup](backup-restore.md#taking-a-backup).
2. **Did you change the secret key with 1.4.2 or older?** Some values may still be encrypted with the old key. Look in the log of the task pod for `InvalidToken`, and see if a credential lost "Prompt on launch". After the upgrade, run the check and the repair of [Change the secret key](secret-key.md#repair). Keep the file with the old key until then.
3. **Look at your workflows.** A step that waits for **all** its parents now counts a parent that ended with `error` or `canceled`, or whose template was deleted, as failed. The step runs only on a path for failure or "always". Before, such a step could run on a success path. Check workflows with convergence "all".
4. **Look at scripts that use the `awx` command.** `--action-timeout` now ends with exit code 3 when the time is over (before: 0). An option that does not exist is an error in `list` commands (exit code 2) and a warning in other commands. `--monitor` prints all output.
5. **Look at scripts that read the text output of jobs.** In the text formats and downloads of job output (for example `?format=txt`), backslashes and tabs are shown as they are. If a script removes the doubled backslashes, remove that step.
6. **Look at projects with a branch, tag or commit that is gone.** A project update now fails with a message when it no longer exists at the remote. Before, the update used the old copy and said successful. Jobs that start with such an update fail too.
7. **Look at playbooks that use the `awx.awx` collection.** After an answer with status 500, 502, 503 or 504, a module no longer sends a request again when that request creates or starts something (a launch, a project update, a copy). It stops with a message. Check the result in Belfry before you run it again. Reads, and changes that give the same result when sent twice, are still repeated. `max_retries: 0` repeats nothing.
8. **Look at webhook notifications.** More of them show as **failed**, which is correct: a body that is not valid JSON (the message names the place of the error; write values with the filter `tojson` and without quotes around them, see [Troubleshooting](troubleshooting.md#notifications)), an answer other than 200 to 299, and a notification without recipients. Before, they were shown as successful.
9. **GitHub webhooks.** A `ping` from GitHub gets an answer and starts no job. A signature header in a wrong form gives 403, and a missing delivery header gives 400. The same delivery that arrives twice at once starts one job.
10. **GitLab webhooks.** Belfry starts a job for every kind of event that the webhook sends, and sends the status of the job back to the commit. Turn on only the events that you need, normally push, tag push and merge request events. A **pipeline event** can start extra jobs, because the status that Belfry sends can cause a new pipeline event.
11. **Helm chart.** A user name, password, host or name in your values file that is a number or `true`/`false` without quotes now stops `helm upgrade` with a message that names the value. Helm changes such values (`0123` or `12345678`). Put the value in quotes, or use `--set-string`. Values with `#`, `:` or `{` are kept as typed now. Before, a part could be cut off without an error.
12. **Look at inventory sources from a project whose path starts with `/`.** The path must stay inside the project. An absolute path is refused when you save it, and an existing source with one fails its next update with a message. Links in the project that point outside it are refused too. Use the path from the root of the project, for example `inventories/production.yml`. An empty path and `/` alone still mean the root of the project.
13. **Look at values that start with a dash.** A branch, refspec or address of a project, a playbook name and the limit of an ad hoc command are refused when they start with `-`. A project or job with such a saved value fails with a message.
14. **Look at the settings of external logging** (Settings, Logging). The host, port, user, password, folder and limits are checked now. When a saved value is not valid, external logging stays **off** and the log of the pod names the setting. Correct the value and save it.

**New settings** (Settings, System)

| Setting | Default | What it does |
|---|---|---|
| `CREDENTIAL_LOOKUP_TIME_LIMIT` | `60` (5 to 600) | Seconds that a lookup in an external vault may take, with its login and retries. A job whose lookup takes longer fails and names the credential and the field. Before, a job could wait about 20 minutes for Azure Key Vault. AWS Secrets Manager keeps its own limits. |
| `NOTIFICATION_MAX_HOSTS` | `500` (0 lists all) | A notification message lists at most this many hosts, those that failed first. The value `hosts_left_out` tells how many were left out. `host_status_counts` still counts all hosts. |
| `NOTIFICATION_SEND_TIMEOUT` | `30` (maximum 3600) | Unchanged default. A larger value that you saved earlier keeps working. IRC keeps to it now too. |

**Checks that run by themselves now**

- A job that was handed over but never started is marked as failed after about 10 minutes. The explanation says that it can be launched again.
- An inventory that stays marked for deletion is deleted by a check every 5 minutes. The folder of a deleted project is removed later when the first try was lost (a check every 3 hours, only folders of which Belfry recorded the deletion). The receptor configuration is checked every 10 minutes.
- A copy of an inventory, workflow or credential is refused with "try again in a moment" (status 503) when no task pod answers. Before, the copy could stay empty.

**Operator and backups** (belfry-operator 1.4.3)

- A failed backup removes its unfinished directory and shows the last lines of the error, without the password.
- A backup works when no task pod runs, and contains the image pull secrets that the `AWX` resource names. A missing Secret that a restore does not need is a warning in `status.backupWarnings`.
- An `AWX` resource does not start while an `AWXRestore` for it has not completed, also when that restore failed. `status.waitingForRestore` says which one. To end the wait, delete the failed `AWXRestore`.
- When a restore fails before it changed the database, the instance runs again. When the database may be half restored, the instance stays idle (`idle_deployment: true`), and the status of the `AWXRestore` (`instanceIdle`) says what to do.
- After a restore into an existing instance, the database migration runs again.
- Backups and restores end when the database does not answer. A large backup has no time limit.
- Backups and restores use the `sslmode` of the database Secret. With `verify-ca` and `verify-full` they check the certificate of the database against the public certificate authorities and those of `bundle_cacert_secret`. When the check fails, the backup fails with the message of `pg_dump`. A `sslmode` that does not exist is refused before anything runs.

**Logins through an external login method**

- A session ends when its login method is switched off or deleted, or when the link of the user to it is removed. This takes at most about 15 seconds. API tokens are not affected.
- Sessions from before the upgrade do not say which method they came from. They stay valid as long as the user is linked to at least one login method that is on.
- While local login is off, an administrator cannot switch off the method of their own session, unless they are linked to another method that is on.

**After the upgrade**

1. If you use Vault or Azure Key Vault, run a job that uses a lookup. A lookup that needs more than 60 seconds fails now. Raise `CREDENTIAL_LOOKUP_TIME_LIMIT` if your vault is slow.
2. Send a test notification to your webhooks.
3. If you use external logging, check that new lines arrive.
4. If your database Secret has `sslmode: verify-ca` or `verify-full`, take a backup and check that it completes.
5. If you go back to an older version later, see [Going back](#going-back).

## Upgrading to 1.4.2 { #upgrade-142 }

Any 1.x release can be upgraded straight to 1.4.2. Your `AWX` resource needs no changes. If you come from 1.4.0 or older, follow [Upgrading to 1.4.1](#upgrade-141) too.

**Measured upgrade times** (small database, test cluster): 1.4.1 to 1.4.2 took 0 seconds without service with an external database, and about 64 seconds with a managed database (four instances upgraded at the same time). There are no database migrations between 1.4.1 and 1.4.2.

**Before the upgrade**

1. [Take a backup](backup-restore.md#taking-a-backup).
2. **Check if users open Belfry over plain http.** The operator sends the login cookies over https only when the `AWX` resource shows that every way in uses https: a route, or an ingress with a TLS secret for every host. People who use the same address over http can then no longer log in there. Use https, or set `session_cookie_secure: "false"` and `csrf_cookie_secure: "false"` in the `AWX` resource. A value that you set yourself always wins. If TLS ends in front of the ingress, nothing changes; set `"true"` yourself to protect the cookies.
3. Remove `LOCAL_STDOUT_EXPIRE_TIME` from your extra settings, if you have it. It does nothing any more.

**After the upgrade**

1. Look at `sessionCookieSecure` and `csrfCookieSecure` in the status of the `AWX` resource. They show the value and the reason.
2. Send a test notification to your destinations. A send fails after 30 seconds without an answer. Raise `NOTIFICATION_SEND_TIMEOUT` (Settings, System) for a slower destination.
3. If you made your own Service or PodMonitor for the metrics of the operator, you can use the Service of the operator again.

## Upgrading to 1.4.1 { #upgrade-141 }

Any 1.x release can be upgraded straight to 1.4.1. Your `AWX` resource needs no changes. 1.4.1 fixes security problems, so **we recommend it to everyone**. Read the lists below first: three things can stop a job or a login after the upgrade.

**Measured upgrade times** (small database, test cluster): 1.4.0 to 1.4.1 took 0 seconds without service with an external database, and 96 seconds with a managed database. There are no database migrations between 1.4.0 and 1.4.1. Upgrades from older versions take longer.

**On AKS, and wherever the backup volume is an Azure Disk or other block storage:** backups of 1.4.0 and older fail there with "Permission denied". Check that your `AWXBackup` has a `backupDirectory` in its status. For a backup before the upgrade, use a volume of Azure Files (class `azurefile-csi`), or a snapshot of the external database together with the Secrets of the instance.

**Before the upgrade**

1. [Take a backup](backup-restore.md#taking-a-backup).
2. **Find the credentials that use the identity of Belfry.** These are HashiCorp Vault credentials with a **Kubernetes role** and no token, user name and password or AppRole, and Azure Key Vault credentials without tenant, client and secret. In 1.4.1, they work only for the addresses that you list in the setting `CREDENTIAL_LOOKUP_AMBIENT_AUTH_ALLOW_LIST`, and the list is empty after the upgrade. Jobs that need such a credential fail until you fill the list. The setting and the command `awx-manage list_ambient_credentials` exist from 1.4.1, but you can find the credentials now with a query of the API on 1.4.0 or older, as a user who may read them (a system administrator sees all). It prints no secrets: the API shows `$encrypted$` for them, and the query only tells whether a login secret is set.

    ```bash
    curl -s -H "Authorization: Bearer $TOKEN" \
      "https://belfry.example.com/api/v2/credentials/?credential_type__kind=external&credential_type__namespace__in=hashivault_kv,hashivault_ssh,hashivault-kv-oidc,hashivault-ssh-oidc,azure_kv&order_by=id&page_size=200" |
      jq -c '.results[] | {id, name, type: .summary_fields.credential_type.name, url: .inputs.url, kubernetes_role: .inputs.kubernetes_role,
        has_login: (((.inputs.token // "") != "") or ((.inputs.password // "") != "") or ((.inputs.secret_id // "") != "") or ((.inputs.secret // "") != ""))}'
    ```

    Vault: a credential is affected when `kubernetes_role` is not empty and `has_login` is `false`. Azure Key Vault: when `has_login` is `false` (the tenant and client are not shown, check them in the credential if you are unsure). Write down the `url` of each. Fill the list right after the upgrade, and run `list_ambient_credentials` to check it. See [Security settings](security.md#ambient-identity).
3. **List your login method maps** if you use [single sign-on](sso.md#maps): which login methods have `allow` maps or `is_superuser` maps, and whether `revoke` is `false` on them. The query is in [Allow only some groups](sso.md#allow-maps). Note who is a superuser.
4. If you use external databases or the Helm chart, nothing else changes. Apply the CRDs from the release before `helm upgrade`, as always ([why](#helm)).

**Right after the upgrade**

1. Run `awx-manage list_ambient_credentials` in the task pod, then add the addresses you trust to `CREDENTIAL_LOOKUP_AMBIENT_AUTH_ALLOW_LIST` (Settings, System). Run a job that uses such a lookup, and test the credential.
2. Check who is a superuser, and test a login with a user that must be let in and one that must be refused (see below).
3. If your users sit behind more than one proxy that appends to `X-Forwarded-For`, set `TRUSTED_PROXY_HOPS` ([why](security.md#client-address)).

**When to rotate secrets.** The fixes close ways that users with an account could read secrets or reach the cluster. Whether you have to rotate depends on who had an account.

- **Everybody who could log in was trusted** with the rights they had: nothing to rotate.
- **Users with the `use` role on an external credential, or users who may start jobs with their own credentials, were not trusted** (or an account could have been taken over): **rotate the Vault tokens, AppRole secret IDs and the client secrets and keys that are stored in external credentials**, and the passwords of the other lookup types (CyberArk, Conjur, Delinea and others). Before 1.4.1, such a user could get the stored secret.
- **You use Vault with Kubernetes authentication, and any user with an account was not trusted:** the service account token of the Belfry pods could have been sent out. Delete the web and task pods after the upgrade, so the pods get a new token. Check the Vault log for logins of the Belfry role from addresses you do not know. If the API server of your cluster can be reached from outside your network, treat the Secrets of the namespace as exposed: follow [Changing the secret key](secret-key.md), and change the admin and the database password.
- **Hosts and facts:** files of the task pod could end up in the facts of a host (since 1.0.0). Look for hosts whose name contains `/` or `..`, delete them, and check their facts.
- **Instance groups:** review the instance groups of templates and inventories that were copied, and of bulk launches, and remove groups that a user should not have.

**What changes after the upgrade**

- **Single sign-on:** a login method with an enabled `allow` map refuses a user who matches none of its `allow` maps, also with `revoke: false`. A login method with an enabled `is_superuser` map takes the superuser flag away from a user for whom no such map applies, also with `revoke: false`. People who relied on the old behaviour are refused or lose the flag at their next login. Keep a local superuser as backup. Details: [Groups and rights: maps](sso.md#maps).
- **Credential test:** a user without the right to change a credential can only change the metadata in a test (for example the secret path). With that right, stored secrets are used only while the connection fields (for example the URL) are unchanged. After you change a URL, enter the secrets again. The error message of a test shows the status code and no longer the answer of the server.
- **Notifications:** every address that is not a public address is refused unless it is in `NOTIFICATION_IP_ALLOW_LIST`. This now includes `100.64.0.0/10`. If your cluster uses that range, add what you need.
- **Copy and bulk launch** need the use role on every instance group.
- **Websocket:** a user sees live output of project updates, inventory updates and system jobs only with read access to them, as in the REST views. Group names that Belfry does not know are refused.
- **Direct playbook runs** stay visible to their creator only while the creator can read the project. Requests with ids that a user cannot read are answered like missing ids.
- **Policy as code:** a policy that answers `allowed: false` without a list of violations now stops the job.
- **Debug pages:** the pages under `/api/debug/` are only available in development mode.
- **Job output page:** terminal hyperlink sequences are no longer turned into links in the HTML view of job output.
- **Fact cache:** host names and the reference time are taken from the control node. Host names that are not plain file names are skipped.
- **Login page:** after the login, the browser opens only addresses on the same site (`next` with another address is ignored).
- **Operator:** values of `pg_dump_suffix`, `backup_dir`, `cluster_name`, `external_hostname` and `external_ipaddress` are checked, and a backup, restore or migration with a value that holds shell characters is refused with a message. A restore reads the files of a backup as data and checks the Secrets in it before it applies them. The mesh ingress pod signs its certificate in an init container and restarts once. The database password is given to the management pod as a file. The static files location of the web server ends with a slash.
- **Known limits:** the release notes of 1.4.1 list what the security check left open.

**Also fixed in 1.4.1** (no action): IRC notifications with "SSL Connection"; `regenerate_secret_key` now also re-encrypts the client secrets of archived OAuth applications and names the login methods that it skips; a SAML login request asks for a persistent NameID when no `UID_ATTRIBUTE` is set; no HTTP 500 right after an installation or restart while no task instance is ready; a job that ends while the database is away keeps its real result, and its last output lines and host summary (see [Jobs after a database outage](#upgrade-140)); the login page no longer stays empty until a reload; a database password, LDAP bind password or websocket secret with a double quote or a backslash no longer keeps the pods from starting; a restore into an external database works when the namespace has only instances with a managed database; deleting an `AWXMeshIngress` does not hang when its instance is gone; a restore directly after a delete starts at once; the web UI has Galaxy credentials in the organization form, the AWS SNS notifier, the source branch of an inventory source, a Teams tab on organizations, and no Automation Calculator in the Analytics menu.

## Upgrading to 1.4.0 { #upgrade-140 }

Any 1.x release can be upgraded straight to 1.4.0. Your `AWX` resource needs no changes, and nothing needs to be done by hand afterwards. Read this list first, because some things change on upgrade.

**Measured upgrade times** (small database, test cluster): 1.3.3 to 1.4.0 took 196 seconds, of which 70 seconds without service. 1.0.0 to 1.4.0 took 231 seconds, of which 109 seconds without service, including the move of the managed database from PostgreSQL 15 to 18. Larger databases take longer.

**Databases that came from AWX** get their migration history repaired automatically by `awx-manage migrate` before it migrates (1.4.0 and newer); there is nothing to do.

**Good to know if you come from AWX.** Belfry refuses notifications (webhook, Mattermost, Rocket.Chat, Grafana) to hosts that resolve to private, loopback or reserved addresses, until you list them in the setting `NOTIFICATION_IP_ALLOW_LIST` (Settings, System). This applies since 1.0.0, so a 1.x installation that already runs is not changed by 1.4.0. A CA certificate without the `keyUsage` extension is refused by Python 3.13 and newer. Details and the check: [Migrating](migrate.md#before-switch).

**Security fixes first (all 1.x).** What you have to do is in bold.

- **Use role on webhook and instance group credentials.** Before 1.4.0, a user who could edit one job template, workflow job template or instance group could attach a token credential (GitHub, GitLab, Bitbucket) or a Kubernetes credential of another organization to it. Belfry 1.4.0 requires the use role. Existing assignments are not removed: **review the webhook credentials of your templates and the credentials of your instance groups, and rotate tokens that were attached across organizations.**
- **Values in the custom resources are not evaluated** (CVE-2026-92982). A value with double curly braces (a Jinja2 template) in an `AWX`, `AWXBackup`, `AWXRestore` or `AWXMeshIngress` resource is used literally now. **Check your resources only if you used templates in them.**
- **No passwords in the metadata of Secrets.** Before, the operator wrote the admin password, the secret key and the database password into an annotation of its Secrets. 1.4.0 removes the annotation. **If people who may not read Secrets could read their metadata, change the admin password and the database password after the upgrade.** For the secret key, wait for the documented procedure.
- **OIDC login is bound to the browser that started it**, and PKCE is always on. Nothing to do. It matters only if you built your own links to the identity provider.

**From 1.3.3.**

- The operator runs the database migrations in the migration Job, as always. Without a login method, nothing changes for your users: local login works as before.
- **Single sign-on is off until you set it up.** See [Single sign-on](sso.md). Before you do, set the setting **Base URL of the service** (`TOWER_URL_BASE`, Settings, System) to your https address, and keep a local superuser as backup.
- **API tokens are available again** ([API tokens](api-tokens.md)). New tokens last one year by default (`API_TOKEN_EXPIRE_SECONDS`). Users of single sign-on cannot use tokens unless you set `ALLOW_OAUTH2_FOR_EXTERNAL_USERS`.
- **Tokens and login settings of an AWX migration.** If you migrated from AWX with a version before 1.4.0, they were deleted at that time and cannot be recovered. Only a migration with 1.4.0 or newer keeps them.
- **External database (not managed by the operator).** When the new image needs a database migration, the operator now **stops the old web and task pods** (scales them to 0) before it migrates, then starts the new pods. Expect downtime from that moment until the new pods are ready. The operator waits until the old pods have ended, so long-running jobs can lengthen it, up to `termination_grace_period_seconds`. Before, the old pods kept running while the schema changed. If the migration fails, the Deployments stay at 0 replicas until you fix the cause, and the next reconcile continues. The operator remembers the replica counts in the annotation `awx.ansible.com/replicas-before-migration`. With `auto_upgrade: false` nothing changes.
- **Database connections.** The operator now sets `connect_timeout` 10 seconds, TCP keepalives (`postgres_keepalives`, `postgres_keepalives_idle`, `postgres_keepalives_interval`, `postgres_keepalives_count`) and `tcp_user_timeout` 30000 milliseconds (new field `postgres_tcp_user_timeout` of the `AWX` resource) in the default database settings. A dead connection after a database outage or a failover is dropped after about 30 seconds instead of hanging. Queries that the database is still computing are not cut. Unix sockets are not affected. `extra_settings` can still override `DATABASES`.
- **Jobs after a database outage.** The task pod now waits up to 30 minutes (`DISPATCHER_DB_FINAL_UPDATE_TOLERANCE`, in seconds) to save the final status of a job, and keeps the job's receptor work unit until it is saved. Jobs whose work unit is gone end as `canceled` or `error` (never `successful`) after 5 minutes without events (`JOB_ORPHAN_GRACE_SECONDS`).
- **Before you use `force_drop_db` on 1.3.x or older:** do not use it with a database user that does not have the CREATEDB right. Those versions drop the database first and only then find out that they cannot create it again, and the data is gone. 1.4.0 checks the rights before it drops anything. Nothing to do after the upgrade.
- **Restore into an external PostgreSQL older than 17 now completes.** In 1.0.0 to 1.3.3 such a restore never finished (the `AWXRestore` stayed incomplete although the data was restored). Nothing to do. The failure message now holds the exit code and the last lines of the error output, with passwords replaced.
- **Migration Job.** The name of the migration Job now includes the database. After the upgrade the Job of an existing installation gets a new name once and runs again. It changes nothing when no migration is pending, and the pods keep running. Nothing to do.
- **Restoring an external database.** An `AWXRestore` of a backup of an installation with an external database now **refuses** to write into a database that already has AWX data. The restore stops with a message on the `AWXRestore` and changes nothing. To replace the data on purpose, set `confirm_overwrite_external_database: true` in the `AWXRestore`. `force_drop_db` is not consent: if you set it routinely, add the new field when you really want to overwrite. To restore into another database, use `spec_overrides.postgres_configuration_secret` (the Secret must exist). See [Backup and restore](backup-restore.md).
- **Custom resource definitions.** The four CRDs now carry `helm.sh/resource-policy: keep` and `argocd.argoproj.io/sync-options: Prune=false,Delete=false`, so Argo CD and kustomize no longer prune them. Deleting a CRD deletes every `AWX` resource in the cluster.
- **Helm: `helm uninstall` keeps your instance.** With `AWX.enabled: true`, the chart now keeps the `AWX` resource and the secret key, database and admin password secrets when you run `helm uninstall` (value `keepOnUninstall`, default `true`). Before, the uninstall deleted them, and without the secret key every credential in the database is lost. Scripts that relied on the old behaviour need extra steps: set `keepOnUninstall: false` and run `helm upgrade` before `helm uninstall`. To install again over the kept objects, see the README of the chart ("Uninstalling"). Apply the CRDs first, as for every chart upgrade ([why](#helm)).

**From 1.0.0 to 1.3.2.** All of the above, and the changes of 1.3.3:

- Credential types and external secret lookups that were missing (AWS, Azure, Google, VMware, OpenStack, HashiCorp Vault, CyberArk and others) are loaded again. Test a credential of a cloud type or a lookup after the upgrade.
- The `LOCAL_PASSWORD_MIN_*` settings apply again when a local password is set.
- System auditors from AWX {{ awx.version }} get their role back. Check who is a system auditor.
- 1.3.2 fixes `projects_persistence: true` (pods did not start in 1.1.0 to 1.3.1).

**Installations that run jobs with podman (not Kubernetes)** and upgrade from 1.3.0 or older: see the release notes of 1.3.1 (`DEFAULT_CONTAINER_RUN_OPTIONS` uses `--network pasta`). Installations with the operator are not affected.

**Migrating from AWX.** 1.3.3 is the minimum version, and 1.4.0 is the first one that keeps your old login settings and API tokens: see [Migrating](migrate.md#login-methods).

## Following `main`

The `:main` images are built from every commit on `main`. They are for testing and development, not for production: they can contain unreleased database migrations, and there is no supported way back to a release from them. To try them, deploy an operator built from `main` (`?ref=main` and `newTag: main` in Kustomize), which deploys `ghcr.io/belfry-project/belfry:main`.
