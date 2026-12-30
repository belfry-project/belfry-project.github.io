# Troubleshooting

Start with what the cluster says. The commands use the namespace `awx` and an instance named `awx`; change them if yours differ.

```bash
kubectl -n awx get awx,pods,jobs,pvc
kubectl -n awx get events --sort-by=.lastTimestamp
kubectl -n awx get awx awx -o jsonpath='{.status.conditions}{"\n"}'
```

The conditions of the `AWX` resource say if the operator succeeded or failed, and why. The [operator reference](https://belfry-project.github.io/docs/operator/troubleshooting/debugging.html) has more on debugging the operator. The sections below are about what Belfry itself shows.

## Where the logs are

| What | Command |
|---|---|
| Operator (it shows every step of the installation) | `kubectl -n awx logs deployment/awx-operator-controller-manager -c awx-manager` |
| Web: API, UI and WebSocket requests | `kubectl -n awx logs deployment/awx-web -c awx-web` |
| Task: dispatcher, task manager, `wait-for-migrations` | `kubectl -n awx logs deployment/awx-task -c awx-task` |
| Task pod, control plane execution environment and receptor | `kubectl -n awx logs deployment/awx-task -c awx-ee` |
| Log forwarding (rsyslog) | `kubectl -n awx logs deployment/awx-web -c awx-rsyslog` and `... deployment/awx-task -c awx-rsyslog` |
| Managed PostgreSQL | `kubectl -n awx logs awx-postgres-18-0` |
| Migration | `kubectl -n awx logs job/<name of the job>`, see [The migration Job](#the-migration-job) |
| A job | The output in the web UI, or `/api/v2/jobs/<id>/stdout/`. The pod of a running job has the label `ansible_job` and is gone when the job ends. |

Add `--previous` to see a container that restarted, and `-f` to follow.

## Pods do not start

Look at `kubectl -n awx get pods`, then `kubectl -n awx describe pod <pod>` and read the events at the end.

| You see | Likely cause | What to do |
|---|---|---|
| `Pending`, the PVC is `Pending` too | There is no default StorageClass, or none that can provide the volume | Create a StorageClass, or set `postgres_storage_class` and `projects_storage_class`. A `ReadWriteMany` volume for projects needs a class that supports it, see [Planning](planning.md#project-storage). |
| `Pending`, `Insufficient cpu` or `Insufficient memory` | The requests of the pods do not fit on the nodes | Add capacity or lower the requests, see [Planning](planning.md#size). |
| `ImagePullBackOff`, `ErrImagePull` | The node cannot pull the image: no access to the registry, wrong name, or a private registry | Read the image name in the event. For private or disconnected registries, see [Private registry and disconnected clusters](planning.md#private-registry-and-disconnected-clusters). |
| `awx-postgres-18-0` is in `CrashLoopBackOff` and its log says `Permission denied` for `/var/lib/pgsql/data` | The volume is not writable for the PostgreSQL user (UID 26), as with some hostPath volumes and storage classes | Set `postgres_data_volume_init: true`, see [database configuration](https://belfry-project.github.io/docs/operator/user-guide/database-configuration.html). |
| `awx-task` is `Running`, but the web or task pods never become useful | The task container waits for the database migrations | See below. |
| No `awx-web` and `awx-task` deployments, right after `kubectl apply` | The operator needs some time to create them, about 20 seconds in tests | Wait. See [Create the `AWX` resource](install.md#2-create-the-awx-resource). |
| The operator pod is not running | See the events of its deployment | `kubectl -n awx describe deployment awx-operator-controller-manager` |

### The task container waits for migrations

The task container starts with a script that retries without end until the database is reachable and has no pending migrations. Its log shows `[wait-for-migrations] Waiting for database migrations...`, then `Attempt 1`, `Attempt 2` and so on, with waits of up to 30 seconds. Two causes:

- **The database cannot be reached.** Check the host, port, user and password in the secret `<name>-postgres-configuration` (see [Using an external database](planning.md#using-an-external-database)), the network and, for an external database, `sslmode`. The error is in the log of the migration Job.
- **The migration has not run or failed.** See the next section.

## The migration Job

The operator starts the web and task pods, and when a web pod exists it runs the database migrations in a Job, `<name>-migration-<hash>`, with the application image (`awx-manage migrate --noinput`). A new Job is made for every image, so each upgrade has its own. The operator does not continue until the Job has succeeded.

```bash
kubectl -n awx get jobs
kubectl -n awx logs job/<name of the migration job>
kubectl -n awx describe job <name of the migration job>
```

- The operator waits for 15 minutes. After that, or when the Job failed, the reconciliation fails with `Migration Job <name> was not confirmed successful` in the operator log, and the `AWX` resource does not show the new version yet.
- A Job that failed for good is deleted and created again by the next reconciliation, so fix the cause first (the log of the Job tells it) and wait for the operator. Do not delete a Job that is still running.
- A Job that stays `Pending` is a pod problem: see [Pods do not start](#pods-do-not-start).
- In an upgrade from an older Belfry or from AWX, the same Job migrates the data. Restore a [backup](backup-restore.md) if it cannot succeed.

## "No task instances are READY and Enabled"

Writes to the API fail with HTTP 500 and this error in the web log (`awx-web`):

```
ValueError: No task instances are READY and Enabled.
```

The web pod hands work to a task pod, and there is none that is ready and enabled. Two common situations:

- **Right after an install or upgrade**, the web pod is up before the task pod has registered its instance. In 1.4.0 and older, creating a host or a project could fail with this error. Since 1.4.1, the work is addressed to a registered instance, and the periodic task manager continues once an instance is ready. In older versions it goes away by itself after some seconds (22 seconds in one test run). Wait until `/api/v2/ping/` shows an instance with a capacity above 0, see [Create the `AWX` resource](install.md#2-create-the-awx-resource).
- **It lasts.** Check that the task pod runs and is ready, and read its log (`awx-task`). List the instances:

```bash
kubectl -n awx exec deployment/awx-task -c awx-task -- awx-manage list_instances
```

An instance that is disabled (`enabled: false`) or unavailable has capacity 0 and is not used. `/api/v2/instances/` (with login) shows `enabled`, `node_state`, `capacity` and `errors` of every instance.

## Jobs stay pending

A pending job has not started yet. Check in this order:

1. **Is there capacity?** Open `/api/v2/ping/` (no login needed). Every instance in `instances` needs a `capacity` above 0, and a recent `heartbeat`. Capacity 0 or an old heartbeat is the previous problem: [No task instances are READY](#no-task-instances-are-ready-and-enabled).
2. **Is the pod of the job pending in the cluster?** Jobs run in pods with the label `ansible_job`, in the namespace of Belfry:

    ```bash
    kubectl -n awx get pods -l ansible_job
    kubectl -n awx describe pod <pod of the job>
    ```

    The events say why: not enough CPU or memory (each job pod requests 250m and 100Mi), or the execution environment cannot be pulled (a private registry needs a Container Registry credential on the execution environment, see [Execution environments](execution-environments.md#private-registries)). Receptor gives up on a job pod that stays pending for two hours (setting `AWX_CONTAINER_GROUP_POD_PENDING_TIMEOUT`).
3. **Is it blocked by limits?** The instance group `default` has no limit on forks or concurrent jobs, unless somebody set `max_forks` or `max_concurrent_jobs` on it.
4. **Is it waiting for its project or inventory?** Project updates and inventory syncs run first, in the task pod. Look at the jobs list for an update that is running or failed.

## Login problems

- **The admin password.** The generated password is in the secret `<name>-admin-password`, see [Install: Log in](install.md#3-log-in). The operator sets it **only when it creates the admin user**. Changing the secret later does not change the password. Set a new one in Belfry:

    ```bash
    kubectl -n awx exec deployment/awx-web -c awx-web -- awx-manage update_password --username=admin --password='choose-a-new-password'
    ```

    It prints `Password updated`.
- **Single sign-on** (OIDC and SAML) and **API tokens** exist from Belfry 1.4.0. A failed single sign-on login returns to `/?auth_failed=<code>`: see the [error codes](sso.md#troubleshooting). Belfry 1.0.0 to 1.3.3 allow only local users with a password, and scripts use a username and password. LDAP, RADIUS and TACACS+ are not supported. Users that came from external login in AWX need a link to a login method (see [Linking migrated users](sso.md#linking)) or a local password, see [Migrating](migrate.md#login-methods).
- **A login is refused with `access_denied` after the upgrade to 1.4.1.** The login method has `allow` maps and the user matches none of them. See [Groups and rights: maps](sso.md#allow-maps).
- **A session ends after some hours.** The setting `SESSION_ABSOLUTE_AGE` is set. See [Security settings](security.md#settings).
- **Secure cookies.** With `csrf_cookie_secure: true` or `session_cookie_secure: true`, the browser sends the cookies only over HTTPS. A login through plain HTTP, for example on a NodePort, then fails. Use HTTPS, or turn the settings off for the test.

## A lookup or a credential test is refused

A job or a credential test of an external credential fails with a message like "This lookup would authenticate with the Kubernetes service account token of the Belfry pod at https://vault.example.com:8200. That is only allowed for addresses listed in the setting CREDENTIAL_LOOKUP_AMBIENT_AUTH_ALLOW_LIST". This is a rule of 1.4.1. Either add the address to the list (Settings, System) after you checked that it is your own server, or change the credential to use a token, user name and password or AppRole. `awx-manage list_ambient_credentials` lists the credentials that are affected. See [Security settings](security.md#ambient-identity).

A test that says "The connection settings (...) differ from the saved ones, so the saved secrets are not used" needs the secret fields entered again, because the URL or another connection field was changed.

## A notification fails { #notifications }

Open the notification under **Notifiers**, or `/api/v2/notifications/<id>/`. The field `error` has the reason.

| You see | Likely cause | What to do |
|---|---|---|
| `the destination did not answer in time` | The destination is slow, or something between the pods and the destination drops the connection | Try the address from the task pod. For a slow destination, raise `NOTIFICATION_SEND_TIMEOUT` (Settings, System). |
| `Connection refused`, `the host name could not be resolved` or `Cannot resolve notification URL hostname` | Wrong address or port, or DNS in the cluster | Check the address from the task pod. |
| `certificate verify failed: unable to get local issuer certificate` | The certificate authority is not in the trust bundle. The message is the same when it **is** there but has no `keyUsage` extension with `Certificate Sign`. | Add the authority with `bundle_cacert_secret`. If it is there, [check the certificate](migrate.md#before-switch) and issue it again. |
| The address is refused because it is internal | The destination is not a public address | Add it to `NOTIFICATION_IP_ALLOW_LIST` ([details](migrate.md#before-switch)). |
| `Invalid JSON` with a line and column (1.4.3) | The body of a webhook message is not valid JSON, often because a value from the job has a quote in it | Write values with the filter `tojson`, without quotes around them (example below the table). Before 1.4.3 an empty message was sent and shown as successful. |
| The status is `failed` with an answer such as 302 or 404 (1.4.3) | Every answer outside 200 to 299 is a failure. A webhook follows redirects 301, 302, 303, 307 and 308 | Use the final address of the destination. |
| `failed` with no recipients (1.4.3) | The notifier has no channels, numbers or addresses | Fill in the recipients. |
| The host list in the message is cut (1.4.3) | A message lists at most 500 hosts, those that failed first. `hosts_left_out` says how many are left out | Set `NOTIFICATION_MAX_HOSTS` (0 lists all). |
| The default text arrives, not your own message | Your message has an error with the data of this job | The log of the task pod says `could not be rendered`, with the name of the template and the error. |

Example of a webhook body that stays valid JSON, also when the job name has a quote in it:

{% raw %}
```
{"job": {{ job.name | tojson }}, "status": {{ job.status | tojson }}}
```
{% endraw %}

## A credential lookup takes too long { #lookup-time }

Since 1.4.3 a lookup in an external vault (HashiCorp Vault, Azure Key Vault and others) ends after 60 seconds. The job fails and names the credential, the field and the reason. Secret values are not shown. Raise `CREDENTIAL_LOOKUP_TIME_LIMIT` (Settings, System, 5 to 600 seconds) if your vault is slow. A vault that is down no longer stops you from editing a machine credential whose SSH key comes from that vault, or from opening its template. AWS Secrets Manager keeps its own time limits. Azure Key Vault uses the field **Cloud Environment** of the credential for the login address (1.4.3). Before, it was always the public cloud.

## Workflows, jobs and schedules { #workflows-jobs-schedules }

- **A workflow step runs, or does not run, after a parent ended with an error.** A step that waits for **all** parents counts a parent that ended with `error` or `canceled`, or whose template was deleted, as failed (1.4.3).
- **A job says it was never started and can be launched again.** The start message of the job was lost. Belfry marks such a job as failed after about 10 minutes (1.4.3). Launch it again.
- **One job or workflow step that cannot be started** (for example because its saved password answer cannot be read, see [secret key](secret-key.md#unreadable)) fails with an explanation. Other jobs and workflows go on (1.4.3). With 1.4.2 and older, cancel that job.
- **A schedule is refused with a message** since 1.4.3 when its rule can never match a date, such as 30 February. A rule that is already saved does no harm. The limit of 999 for `COUNT` also holds for rules in lower case.
- **An hourly schedule skips one hour at the end of summer time.** When the clock goes back, the hour that happens twice runs once. This holds for rules with `FREQ=HOURLY` in a time zone that has summer time. A schedule in UTC does not have it. Belfry does not change this yet.
- **A multiselect survey question with a default** gets that default when a schedule, a workflow step or the API starts the job (1.4.3).

## Webhooks from Git servers { #webhooks }

- **GitHub:** a `ping` event gets an answer and starts no job (1.4.3). A signature header in a wrong form gives 403, a missing delivery header gives 400. The same delivery that arrives twice at once starts one job.
- **GitLab:** every event that the webhook sends starts a job, because GitLab has no ping and you choose the events in GitLab. Belfry sends the status of a job back for push, tag push and merge request events only. Turn on **only these events** in the GitLab webhook. A **pipeline event** can start extra jobs, because the status that Belfry sends to the commit can cause a new pipeline event, and that starts the next job.

## What to include in a bug report

Open an issue in [belfry](https://github.com/belfry-project/belfry/issues), or in [belfry-operator](https://github.com/belfry-project/belfry-operator/issues) if the operator, a backup or a restore is the problem. For a vulnerability, see [Security](security.md) and do not open an issue. Include:

- **Versions.** The Belfry version from `/api/v2/ping/`, the operator image, the Kubernetes version and distribution, and the storage class:

    ```bash
    kubectl -n awx get deployment awx-operator-controller-manager -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
    kubectl version
    ```

- **What you did and what you expected**, and whether it is a new install, an upgrade (from which version) or a restore.
- **The `AWX` resource**, without passwords: `kubectl -n awx get awx awx -o yaml`. It names secrets and does not hold their content, but `extra_settings` can hold values you do not want to publish.
- **The state of the cluster:** `kubectl -n awx get pods,jobs,pvc` and the events.
- **The logs** of the containers that matter, from the table above: the operator for install problems, `awx-web` and `awx-task` for application problems. Add `--previous` if a container restarted.
- **For a job:** the job ID, its output, and the execution environment image.

Never paste secrets, tokens, passwords or the content of `<name>-secret-key`.
