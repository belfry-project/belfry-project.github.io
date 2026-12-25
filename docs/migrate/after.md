# After the migration: what to check and change

Work through this page after any route. Each section says what to check, and what to do if it is not right. Set the names as in [Prepare](prepare.md#1-set-your-names); `new` is your `kubectl` for the namespace of Belfry (for an in place route, the same as `old`).

!!! note "Status"
    Parts of this page follow the upgrade test (data, jobs, credentials, facts). The rest is not yet tested.

## Data and a first job

- [ ] Your organizations, inventories, credentials, projects and templates are there. Compare the counts with the numbers you wrote down (`counts-old.txt` in [side by side](side-by-side.md#4-write-down-what-you-have)).
- [ ] Finished jobs and their output are still there.
- [ ] Cached facts of your hosts are still there.
- [ ] A project sync works.
- [ ] A job runs, uses a credential created before the migration (the secret key is unchanged, so encrypted fields can still be decrypted), and updates the facts.
- [ ] The job ran in `ghcr.io/belfry-project/belfry-ee` (shown in the job details).

**If a credential does not work:** the secret key is not the one of the old installation. Compare `kubectl get secret <name>-secret-key -o jsonpath='{.data.secret_key}'` in both places.

## Things that were found wrong or different in a test migration

Test migrations (small synthetic databases) to Belfry 1.3.1 and to 1.4.0-rc.2 found these. Check each one. The credential items are fixed in 1.3.3, and the token and login items in 1.4.0, which is why you use 1.4.0 or newer.

- [ ] **API tokens.** With Belfry 1.4.0-rc.2, a token of AWX {{ awx.version }} was accepted with only the host name unchanged (read and write access as before). With 1.3.1 it answered `401`. Check one token of each kind that you use. A client that called the API every few seconds during the cut-over was never refused (`401`). It got `502` while the old AWX was stopped and `302` for about a minute while Belfry started; after that all tokens worked. Make sure that your scripts treat `302` and `502` as "not available", not as a wrong token.
- [ ] **System auditors.** Check that users with the system auditor flag (`is_system_auditor`) still have it, and that a normal user sees the same organizations, inventories and templates as before (compare `GET /api/v2/users/<id>/...` for two or three people).
- [ ] **Credential types and the variables they inject** (AWS, Azure, VMware, GCE, OpenStack, Satellite, RHV, Insights, GitHub, GitLab). Run one job per type that you use and check that it logs in. They got no variables before 1.3.3. The AAP credential also injects `AAP_*` variables.
- [ ] **The OAuth cleanup schedule** (removed with tokens) is no longer in the schedule list. That is expected.
- [ ] **A new API field `opa_query_path`** appears on templates. Scripts that compare whole objects may notice.
- [ ] **Notifications to internal hosts** are refused until `NOTIFICATION_IP_ALLOW_LIST` is set, see [Before you switch](../migrate.md#before-switch).
- [ ] **Execution environments:** `AWX EE (latest)` and the control plane EE now point to `belfry-ee`. See [below](#execution-environments-and-playbooks).
- [ ] **Job output.** With ansible-core 2.19, vaulted values in output are printed as `$REDACTED$`. Look at job output with that in mind.
- [ ] **Renamed duplicates and flattened teams:** see [Prepare](prepare.md#5b-data-that-the-migration-changes). List `name__contains=_dup` and check team roles.

## Login and tokens { #login-and-tokens }

Belfry 1.4.0 and newer has local login, OIDC and SAML ([Single sign-on](../sso.md)), and API tokens ([API tokens](../api-tokens.md)). See also [Login and API tokens](../migrate.md#login-methods).

1. **The local `admin` user** works with the password in the secret `<name>-admin-password`. The operator sets this password again on every reconcile, so it is the one login that always works, and a password you changed in the UI is overwritten.

    ```bash
    new get secret awx-admin-password -o jsonpath='{.data.password}' | base64 -d; echo
    ```

2. **Users who logged in with LDAP, SAML, OIDC or social login** are still users, with their teams and roles, but they have an unusable password. For OIDC and SAML: set up the login method (set `TOWER_URL_BASE` first) and switch on [Link existing users](../sso.md#linking). For the others, set a password for each person who needs access, as a superuser in the UI or API, or:

    ```bash
    new exec -ti deployment/awx-task -c awx-task -- awx-manage update_password --username alice --password 'a-new-password'
    ```

    To create a local superuser: `awx-manage createsuperuser`.

3. **Old login settings.** With Belfry 1.4.0 or newer, the settings of LDAP, SAML, OIDC, RADIUS, TACACS+ and social login stay in the database as `LEGACY_AUTH__...` rows. Belfry does not use them, and the settings API does not show them. There is **no import**: enter the settings again in the new login methods. The test checked that these rows kept the same ids and the same decrypted values, and that the settings API did not show them. Keep your own notes of the old settings anyway. The `ldap_cacert_secret` and `ldap_password_secret` fields of the `AWX` resource do nothing in Belfry. With a version before 1.4.0 the settings were deleted by the migration.
4. **API tokens.** From 1.4.0, personal tokens are imported and keep working. Expired tokens, tokens of users that no longer exist, tokens of OAuth applications and refresh tokens are not imported, and OAuth applications cannot be used (the applications endpoint answers 404). See [API tokens](../api-tokens.md#from-awx). Before 1.4.0, tokens and applications were deleted, and scripts had to use a username and password.

**Check:** log in as `admin`, as one ordinary local user, and run one script with its token. If you set up single sign-on, test it with a person who is not an administrator.

## Differences seen in the test { #differences-seen-in-the-test }

In the 1.4.0-rc.2 side by side test, a comparison of the old AWX and Belfry **field by field** (counts, objects, settings, who can see what, job output, credentials) accepted only the differences below. Everything else counted as a failure. The data was small and synthetic, so your data may show more.

- The applications endpoint is gone (404).
- Two new credential types (GitHub App Installation Access Token Lookup, HCP Terraform), two more fields in the Insights credential type, and the AAP credential type also injects `AAP_*` variables.
- The schedule "Cleanup Expired OAuth 2 Tokens" is gone.
- A new execution environment of the release is added, `AWX EE (latest)` and the control plane EE point to `belfry-ee`, and the API field `opa_query_path` is new.
- Users get the `copy` permission on credentials that they may edit.
- A few settings were added or changed by the release (for example `NOTIFICATION_IP_ALLOW_LIST`, `REMOTE_HOST_HEADERS`), and the operator has one new default, `postgres_tcp_user_timeout`.
- **Some users see more users than before.** Members and holders of any role in an organization see its administrators. This is intended.

Credentials decrypted, jobs with credentials succeeded, and projects synced again by themselves in the new pods (no projects persistence).

## Schedules running twice

Two instances must never run the same schedules against the same hosts.

- [ ] **Side by side:** the old AWX is stopped (zero web and task pods, operator stopped). In Belfry, the schedules are on, and `Next run` is in the future. Look at the **Jobs** list for ten minutes: each schedule ran once.
- [ ] **In place:** nothing to do, there is one instance.

**If a schedule runs twice:** one instance is still running. List the pods of both places (`kubectl --context "$OLD_CTX" -n "$OLD_NS" get pods`).

## Webhooks, callbacks and URLs { #webhooks-callbacks-and-urls }

Webhook keys and provisioning callback keys are in the database and survive. The URLs that use them are in other systems.

- [ ] **If the host name is the same** (a DNS switch, or in place), nothing changes. Send a test webhook from your Git server and check that a job starts once.
- [ ] **If the host name changed:** change the webhook URLs in your Git server (GitHub, GitLab: `https://<host>/api/v2/job_templates/<id>/github/` and the like), and the callback URLs in your provisioning scripts.
- [ ] The setting `TOWER_URL_BASE` (Settings, System) is the public URL of Belfry. It is copied from the old AWX; change it if the host name changed:

    ```bash
    curl -s -u "admin:$NEW_PW" -X PATCH -H 'Content-Type: application/json' \
      -d '{"TOWER_URL_BASE":"https://awx.example.com"}' https://awx.example.com/api/v2/settings/system/ | jq .TOWER_URL_BASE
    ```

- [ ] Links in notification messages use `TOWER_URL_BASE`; send one test notification to a safe target.

## DNS, ingress and certificates

- [ ] The DNS name points to Belfry: `curl -s https://awx.example.com/api/v2/ping/ | jq .version`.
- [ ] The `ingress_class_name` and `ingress_annotations` are the ones of your ingress controller (see [Prepare](prepare.md#8-check-the-ingress)).
- [ ] **Live job output** works (it uses `/websocket/`): start a job and watch its output in the browser. **If the output only appears at the end:** the ingress controller does not pass websockets; look for its websocket annotation.
- [ ] A large upload or inventory import is not cut off by the limits of the controller.
- [ ] The certificate is valid for the host name, and the old certificate expiry does not matter any more.

## Execution environments and playbooks { #execution-environments-and-playbooks }

**ansible-core {{ awx.ansible_core }} to {{ release.ansible_core }}.** The AWX {{ awx.version }} execution environment has ansible-core {{ awx.ansible_core }} on Python 3.9. `belfry-ee` has ansible-core {{ release.ansible_core }} on Python 3.14. This is the largest change for your playbooks. Read the porting guides:

- [ansible-core 2.16](https://docs.ansible.com/ansible/latest/porting_guides/porting_guide_core_2.16.html)
- [ansible-core 2.17](https://docs.ansible.com/ansible/latest/porting_guides/porting_guide_core_2.17.html): drops Python 2.7 and 3.6 on managed nodes
- [ansible-core 2.18](https://docs.ansible.com/ansible/latest/porting_guides/porting_guide_core_2.18.html)
- [ansible-core 2.19](https://docs.ansible.com/ansible/latest/porting_guides/porting_guide_core_2.19.html): **data tagging and templating changes**. Templates in conditionals must be expressions, not `{{ '{{ ... }}' }}`; broken or untrusted templates fail instead of being passed through; implicit conversion of strings to booleans in conditionals is deprecated. Most playbook breakage comes from here.
- [ansible-core 2.20](https://docs.ansible.com/ansible/latest/porting_guides/porting_guide_core_2.20.html)
- [ansible-core 2.21](https://docs.ansible.com/ansible/latest/porting_guides/porting_guide_core_2.21.html)
- [ansible-core 2.22](https://docs.ansible.com/projects/ansible/devel/porting_guides/porting_guide_core_2.22.html)

To keep a template on the old image while you test the new one, select `AWX EE ({{ awx.version }})` in that template (see [Prepare](prepare.md#5b-data-that-the-migration-changes)); change it back to `AWX EE (latest)` when its playbooks pass.

To test your playbooks **before** the migration, run them against `ghcr.io/belfry-project/belfry-ee:{{ release.version }}` in AWX {{ awx.version }}: add it as an execution environment and select it in a copy of a job template.

**`AWX EE ({{ awx.version }})`** stays registered with its old image `quay.io/ansible/awx-ee:{{ awx.version }}`, and job templates, projects, organizations or inventory sources that select it keep using it. Find them, and switch them to `AWX EE (latest)` or `AWX EE ({{ release.version }})`:

```bash
BELFRY=https://awx.example.com
curl -s -u admin "$BELFRY/api/v2/execution_environments/?image__startswith=quay.io/ansible" | python3 -m json.tool
# for each id found:
curl -s -u admin "$BELFRY/api/v2/unified_job_templates/?execution_environment=<id>" | python3 -m json.tool
curl -s -u admin "$BELFRY/api/v2/organizations/?default_environment=<id>" | python3 -m json.tool
```

Then delete the old execution environment if nothing uses it.

**Custom execution environments.** If you built your own EE on `quay.io/ansible/awx-ee`, rebuild it on `ghcr.io/belfry-project/belfry-ee:{{ release.version }}`, see [Execution environments](../execution-environments.md#building-your-own). Old images keep working as long as they have a compatible ansible-runner, but keep their old ansible-core. A private registry needs its pull credential as a credential in Belfry.

**Custom CA.** If your playbooks, projects or inventory sources talk to servers with a private CA, check that `bundle_cacert_secret` is set and the secret exists in the new namespace. Test a project sync from a server with that CA.

**Collection and CLI.** Install `awx.awx` and `awxkit` from the [belfry releases](https://github.com/belfry-project/belfry/releases). The 24.6.1 versions from Galaxy and PyPI generally keep working against the Belfry API, but they warn about the version difference and miss newer fields.

## Execution and hop nodes { #execution-and-hop-nodes }

- [ ] The list of instances (Administration, Instances, or `GET /api/v2/instances/`) shows the new task pod with capacity above 0. Old pod names from the old installation have capacity 0; remove them:

    ```bash
    new exec deployment/awx-task -c awx-task -- awx-manage list_instances
    new exec deployment/awx-task -c awx-task -- awx-manage deprovision_instance --hostname=<old hostname>
    ```

- [ ] **Execution and hop nodes** connect to the control plane with receptor. After a side by side or new cluster route, the control plane is new: download the install bundle of each node again (Instances, Install bundle) and run it. In place, the receptor certificates are kept. Mixed versions of receptor on the control plane and on old nodes are not tested.
- [ ] Belfry creates default NetworkPolicies. Connections from outside into the cluster (nodes that connect inward) need a test.
- [ ] Container groups and instance groups are in the list.

## Projects on a shared volume

- [ ] Git projects sync again. **Manual projects** (files on the volume) must have been copied: check they exist.
- [ ] If the volume is a network share, the init container sets the mode and group of the directory (`775`, group `1000`); some share types ignore or refuse that. Check a project sync and a job that uses the project.

## Keep or remove the old things

Keep the old AWX (stopped), its database and its secrets for the fallback period that you decided, and the database snapshot and the backup. After that:

- [ ] Delete the old namespace or the old instance **yourself**, knowing that nothing runs there. Never delete a CRD (see [the danger of deleting CRDs](side-by-side.md#if-argo-cd-manages-your-awx)).
- [ ] Delete the old PostgreSQL volume `postgres-15-...` of a managed database, and the old external database or server.
- [ ] Remove your DNS TTL change.
- [ ] Take a [backup](../backup-restore.md) of Belfry.
