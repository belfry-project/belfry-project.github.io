# Change the secret key

The secret key encrypts the secrets in the database: the secret fields of credentials, the passwords of notification templates, password survey answers (also the ones saved in schedules and in workflow steps), secret settings, and (from 1.4.0) the client secrets of login methods, the private key of a SAML login method and stored data of login links. On Kubernetes the key lives in the Secret `<name>-secret-key` (key `secret_key`), which the pods mount as `/etc/tower/SECRET_KEY`. The command `awx-manage regenerate_secret_key` re-encrypts the database in one transaction, but it **does not change the Secret**. If the database and the Secret do not match, every encrypted value is unreadable. Change both, in this order.

You need this when the key was exposed, for example when people who may not read Secrets could read their metadata (before 1.4.0 the operator wrote the key into an annotation), or when your policy requires rotation.

Replace `NS` with the namespace and `NAME` with the name of your `AWX` resource. With `secret_key_secret` in the `AWX` resource, the Secret has that name instead, and its source of truth (for example Git) must get the new key too.

This page is for **Belfry 1.4.3 and newer**. In 1.4.3 the command covers all of these values, checks before it changes anything, and can repair what an older version missed. If you change the key with 1.4.2 or older, read [Changing the key with 1.4.2 or older](#older) first. If you did that already, go to [Repair after a change with an older version](#repair).

The steps were first tested on a cluster with Belfry 1.4.0-rc.2: changing the key, both ways back, and all checks at the end. The new parts of 1.4.3 (the check, the repair and the values in schedules and workflow steps) were tested on a cluster with data from 1.4.2: a change of the key with 1.4.2, the upgrade, the repair, and a second change of the key with the new command. After it the schedule, the workflow, the relaunch and "Prompt on launch" worked again.

## Before you start

1. **Back up.** Take an `AWXBackup` (see [Backup and restore](backup-restore.md)). With an external database also take your own database dump. Save the old key separately: `kubectl -n NS get secret NAME-secret-key -o jsonpath='{.data.secret_key}' | base64 -d > old-secret-key`. Keep the file as safe as the key itself. The backup is your way back to the state before the change.
2. Pick a quiet time. Jobs that run during the change fail. Check that none runs: `/api/v2/jobs/?status=running` is empty.
3. **Check first.** Run the command with `--dry-run`. It does everything, tells you what it would change and which stored values cannot be read, and then undoes it all. The key is not changed, and the Secret is not touched. You can do this while Belfry is running:

    ```bash
    kubectl -n NS exec deploy/NAME-task -c NAME-task -- awx-manage regenerate_secret_key --dry-run
    ```

    If it lists values that cannot be read, fix them first (see [Values that cannot be read](#unreadable)). The real run stops in the same way.
4. Make a new key and keep it in a file. Use at least 32 random characters, no spaces:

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

It prints the key when it is done. If it fails, the database still has the old key. Go back to normal and stop here:

- Start the programs of the task pod again. Until you do, no job runs:

    ```bash
    kubectl -n NS exec deploy/NAME-task -c NAME-task -- supervisorctl -c /etc/supervisord_task.conf start tower-processes:dispatcher tower-processes:callback-receiver tower-processes:wsrelay
    ```

- Set `web_replicas` and `task_replicas` back to what they were.

The command re-encrypts a value only when it can read it. If one stored value cannot be read, the command **stops without any change**. It names each such value by type, number and field, for example `Credential 12, field password`, and never shows the value itself. See [Values that cannot be read](#unreadable). You can check this beforehand with `--dry-run` (see "Before you start").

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

All users are logged out and have to log in again. In our test with a small database Belfry was unavailable for two and a half to three minutes.

**5. Check.**

- Log in with the local administrator and with a single sign-on method (a client secret and, for SAML, the private key were re-encrypted).
- Run a job that uses a credential with a password or key, and test a credential with an external lookup.
- Send a test notification of a template with a password.
- Look at the logs of web and task for `InvalidToken` or `decrypt` errors: there should be none.
- Run a schedule and a workflow that have a password answer, and open a credential that has "Prompt on launch" for a password: it must still ask.
- Delete `old-secret-key` when you are sure, and keep the new key in a safe place and in your backups.

## The way back

- **Before step 2 succeeded:** nothing was changed. Set the replicas back.
- **After step 2, keep the changes made since:** rotate back to the old key. With the new key in the Secret and one task pod running (step 1 state), run step 2 again with `TOWER_SECRET_KEY` set to the *old* key (`$(cat old-secret-key)`). Then patch the Secret with `old-secret-key` in the same way (step 3) and start (step 4).
- **After step 2, back to the backup:** restore the `AWXBackup` taken before (see [Backup and restore](backup-restore.md)); it contains the old Secret and the database as it was. Changes made since the backup are lost.

## Values that cannot be read { #unreadable }

A value cannot be read when it was encrypted with another key than the current one. This happens when an earlier change of the key missed it (see [Repair](#repair)), or when someone restored a part of a database from another instance. The command does not guess and does not skip such a value, because then the database would hold values under two keys. It stops, changes nothing, and lists them:

```
Nothing was changed. 2 stored value(s) can not be read, so they can not be re-encrypted:
  Credential 12, field password
  Schedule 7, field extra_data, password question db_password
```

What to do: enter each listed value again (or delete the object), and run the command again, first with `--dry-run`. Only two kinds of values are left as they are and counted in one warning, because nobody can repair them any more: the saved answers of old jobs (in finished jobs and in their launch settings), and the steps of workflow jobs that are finished. Such an old job cannot be relaunched with its password answer.

## Repair after a change with an older version { #repair }

If you changed the key with Belfry 1.4.2 or older, some values may still be encrypted with the **old** key, and a credential may have lost "Prompt on launch". Signs: a schedule starts no jobs and the log of the task pod has `InvalidToken`; jobs start without asking for a password that they asked for before; one workflow with a password answer in a step stops all workflows.

1. **See what is wrong, without a change.** Use the key from before that change. If you still have the file `old-secret-key`, use it:

    ```bash
    kubectl -n NS exec deploy/NAME-task -c NAME-task -- \
      env TOWER_OLD_SECRET_KEY="$(cat old-secret-key)" awx-manage regenerate_secret_key --repair-only --dry-run
    ```

2. **Repair.** Run the same command without `--dry-run`:

    ```bash
    kubectl -n NS exec deploy/NAME-task -c NAME-task -- \
      env TOWER_OLD_SECRET_KEY="$(cat old-secret-key)" awx-manage regenerate_secret_key --repair-only
    ```

`--repair-only` does not change the key and does not touch the Secret. It does two things:

- It sets "Prompt on launch" (`ASK`) back for the fields of credentials that lost it. This needs no old key.
- With `TOWER_OLD_SECRET_KEY`, it re-encrypts the password answers in schedules, workflow steps, jobs and saved launch settings that the older command missed. A value that is readable with the current key is left alone, so you can run it again.

Without the old key, only the first part works. Then you enter the other answers again, in each schedule and each workflow step ([steps](#older)). Do not use `--repair-only` together with `--use-custom-key`: the command refuses that.

Cancel a workflow job that stops the other workflows (the log has `InvalidToken`) before you repair, or right after.

## Changing the key with 1.4.2 or older { #older }

The command of 1.4.2 and older **misses some values**. If you do not have to change the key now, upgrade to 1.4.3 first. If the key was exposed, change it, and do the repair right after.

- **Password survey answers that are saved in schedules, in the steps of workflow templates and in old jobs** stay encrypted with the old key. Such a schedule starts no jobs any more, and only the log shows an error (`InvalidToken`). An old job with such an answer cannot be relaunched.
- **One workflow with such a step stops all workflows**, until you cancel that workflow job. (1.4.3 also makes the task manager go on with the other workflows.)
- **Credentials with "Prompt on launch"** for a password lose that setting. Jobs start without asking for the password.

**Before** you change the key, make two lists:

- The schedules and the workflow template steps that have an answer to a survey question of the type password. You need the answers themselves too: Belfry does not show them.
- The credentials with "Prompt on launch" for a password, a key passphrase, a privilege escalation password or a vault password. After the change you cannot see which ones they were.

**After** the change, and with 1.4.3 not yet installed:

1. Cancel workflow jobs that hang, if the log of the task pod shows `InvalidToken`.
2. Open each schedule and each workflow step of the first list, enter the password answer again, and save.
3. Open each credential of the second list, turn "Prompt on launch" on again, and save. With the API, send **all** `inputs` of the credential: `ASK` for the fields to prompt for, `$encrypted$` for the other secret fields, and the other values as they were. Fields that you leave out are deleted.
4. Launch old jobs with a password answer again from their template. A relaunch does not work.

Keep the old key until you have checked all of them. With 1.4.3 or newer, the [repair command](#repair) does steps 2 and 3 for you, as long as you still have the old key.

## What the command covers, and what not

Re-encrypted (1.4.3): credentials (and "Prompt on launch" stays), notification templates, the start arguments of jobs, secret settings (also the archived login settings), password survey answers in templates and jobs, the password answers saved in schedules, in the steps of workflow templates and workflow jobs, and in saved launch settings, and from 1.4.0 the secret fields of login methods (client secret of Okta, Entra ID and OIDC, the private key of SAML) and the stored data of login links.

Not touched, because they do not depend on the key: API tokens (stored as a hash), passwords of users (hashed), the Secrets of the operator (database and admin password, receptor certificates). A leaked database password or admin password is changed separately.

The command also re-encrypts the client secrets of OAuth applications that were archived when you migrated from AWX (table `legacy_auth_oauth2application`), since 1.4.1. In 1.4.0 and older, these stayed readable with the old key. A login method whose plugin cannot be loaded is skipped, and the command writes a warning with its name to the error output: enter its secrets again after the rotation.
