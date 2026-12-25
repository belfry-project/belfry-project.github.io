# Change the secret key

The secret key encrypts the secrets in the database: the secret fields of credentials, the passwords of notification templates, password survey answers, secret settings, and (from 1.4.0) the client secrets of login methods, the private key of a SAML login method and stored data of login links. On Kubernetes the key lives in the Secret `<name>-secret-key` (key `secret_key`), which the pods mount as `/etc/tower/SECRET_KEY`. The command `awx-manage regenerate_secret_key` re-encrypts the database in one transaction, but it **does not change the Secret**. If the database and the Secret do not match, every encrypted value is unreadable. Change both, in this order.

You need this when the key was exposed, for example when people who may not read Secrets could read their metadata (before 1.4.0 the operator wrote the key into an annotation), or when your policy requires rotation.

Replace `NS` with the namespace and `NAME` with the name of your `AWX` resource. With `secret_key_secret` in the `AWX` resource, the Secret has that name instead, and its source of truth (for example Git) must get the new key too.

This procedure was tested on a cluster with Belfry 1.4.0-rc.2: changing the key, both ways back, and all checks at the end.

## Before you start

1. **Back up.** Take an `AWXBackup` (see [Backup and restore](backup-restore.md)). With an external database also take your own database dump. Save the old key separately: `kubectl -n NS get secret NAME-secret-key -o jsonpath='{.data.secret_key}' | base64 -d > old-secret-key`. Keep the file as safe as the key itself. The backup is your way back to the state before the change.
2. Pick a quiet time. Jobs that run during the change fail. Check that none runs: `/api/v2/jobs/?status=running` is empty.
3. Make a new key and keep it in a file. Use at least 32 random characters, no spaces:

    ```bash
    openssl rand -base64 33 | tr -d '\n' > new-secret-key
    ```

## Procedure

**1. Stop web and task, except one task pod to run the command.** In the `AWX` resource set:

```yaml
spec:
  web_replicas: 0
  task_replicas: 1
```

Wait until the web pods are gone. In the remaining task pod stop the processes that write to the database. They run as supervisor programs of the group `tower-processes`; list them with `kubectl -n NS exec deploy/NAME-task -c NAME-task -- supervisorctl -c /etc/supervisord_task.conf status` (the file is `/etc/supervisord_task.conf`):

```bash
kubectl -n NS exec deploy/NAME-task -c NAME-task -- supervisorctl -c /etc/supervisord_task.conf stop tower-processes:dispatcher tower-processes:callback-receiver tower-processes:wsrelay
```

**2. Re-encrypt the database with your key.** The command reads the old key from the mounted Secret and the new key from `TOWER_SECRET_KEY`. It runs in one transaction: if it fails, nothing is changed.

```bash
kubectl -n NS exec deploy/NAME-task -c NAME-task -- \
  env TOWER_SECRET_KEY="$(cat new-secret-key)" awx-manage regenerate_secret_key --use-custom-key
```

It prints the key when it is done. If it fails, the database still has the old key: set `web_replicas` and `task_replicas` back and stop here.

**3. Write the same key into the Secret, right away.** The database now has the new key, so do not start any pod before this:

```bash
kubectl -n NS patch secret NAME-secret-key --type merge \
  -p "{\"data\":{\"secret_key\":\"$(base64 -w0 < new-secret-key)\"}}"
```

Do not use `kubectl apply` for this Secret: it stores a readable copy of the key in the annotation `kubectl.kubernetes.io/last-applied-configuration`. The operator does not overwrite an existing Secret, and the patch keeps its labels.

**4. Start Belfry.** The pods read the key only when they start: delete the task pod first, then set the replicas back (`web_replicas` and `task_replicas` to the old values, or remove them):

```bash
kubectl -n NS delete pod -l app.kubernetes.io/name=NAME-task
```

All users are logged out and have to log in again. In our test with a small database Belfry was unavailable for two and a half minutes.

**5. Check.**

- Log in with the local administrator and with a single sign-on method (a client secret and, for SAML, the private key were re-encrypted).
- Run a job that uses a credential with a password or key, and test a credential with an external lookup.
- Send a test notification of a template with a password.
- Look at the logs of web and task for `InvalidToken` or `decrypt` errors: there should be none.
- Delete `old-secret-key` when you are sure, and keep the new key in a safe place and in your backups.

## The way back

- **Before step 2 succeeded:** nothing was changed. Set the replicas back.
- **After step 2, keep the changes made since:** rotate back to the old key. With the new key in the Secret and one task pod running (step 1 state), run step 2 again with `TOWER_SECRET_KEY` set to the *old* key (`$(cat old-secret-key)`). Then patch the Secret with `old-secret-key` in the same way (step 3) and start (step 4).
- **After step 2, back to the backup:** restore the `AWXBackup` taken before (see [Backup and restore](backup-restore.md)); it contains the old Secret and the database as it was. Changes made since the backup are lost.

## What the command covers, and what not

Re-encrypted: credentials, notification templates, the start arguments of jobs, secret settings (also the archived login settings), password survey answers in templates and jobs, and from 1.4.0 the secret fields of login methods (client secret of Okta, Entra ID and OIDC, the private key of SAML) and the stored data of login links.

Not touched, because they do not depend on the key: API tokens (stored as a hash), passwords of users (hashed), the Secrets of the operator (database and admin password, receptor certificates). A leaked database password or admin password is changed separately.

The command also re-encrypts the client secrets of OAuth applications that were archived when you migrated from AWX (table `legacy_auth_oauth2application`), since 1.4.1. In 1.4.0 and older, these stayed readable with the old key. A login method whose plugin cannot be loaded is skipped, and the command writes a warning with its name to the error output: enter its secrets again after the rotation.
