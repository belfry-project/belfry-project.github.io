# API tokens

An API token lets a script, a CI job or a program call the Belfry API without a password. API tokens are back in Belfry 1.4.0. They work like the personal access tokens of AWX {{ awx.version }}, with stricter rules. You send the token in a header:

```bash
curl -H "Authorization: Bearer $TOKEN" https://belfry.example.com/api/v2/me/
```

The `awx` CLI (`--conf.token` or `CONTROLLER_OAUTH_TOKEN`), the `awx.awx` collection (`controller_oauthtoken`, `aap_token` or `CONTROLLER_OAUTH_TOKEN`) and awxkit send it the same way.

## Create a token

In the web UI: open your user, tab **Tokens**, **Create token**. Give it a description and the access, **read** or **write**. Belfry shows the token **once**, with a copy button. Afterwards only a placeholder is shown, and the API shows `$encrypted$`. Copy it to your password store at once.

With the API:

```bash
curl -X POST https://belfry.example.com/api/v2/tokens/ \
  -u alice:password -H 'Content-Type: application/json' \
  -d '{"description": "CI job", "scope": "write"}'
```

The answer holds the token in `token`. The same works with `awx login` (it asks for a token with your username and password) and at `/api/v2/users/<id>/personal_tokens/`.

- A token can be created **only for yourself**, also by a superuser. Nobody can create a token for another user through the API (see [service accounts](#service-accounts)).
- A token has the rights of its user. When the user loses a right, the token loses it too.
- Tokens can be listed at `/api/v2/tokens/` (your own tokens; superusers and system auditors see all of them). The tab Tokens of a user shows the access, whether it is active or expired, when it expires and when it was last used.
- `PATCH /api/v2/tokens/<id>/` changes the description or the access. `DELETE` revokes the token at once. Superusers can revoke the tokens of every user.

## Access: read and write

| Access | What it can do |
|---|---|
| `read` | Only `GET`, `HEAD` and `OPTIONS`. Everything that could change something is refused with 403: also launching jobs, and the websocket. |
| `write` | Everything the user may do. It includes read. |

A token without `read` or `write` cannot be used at all.

## Expiry

New tokens are valid for **one year**. Change this with the setting `API_TOKEN_EXPIRE_SECONDS` (Settings, Authentication; between 60 seconds and 10 years). It applies to tokens created after the change. Expired tokens are refused at once and removed after seven days by a periodic task (`awx-manage cleanup_expired_tokens`). Plan the renewal of tokens that scripts use: put the expiry date in your calendar.

## Service accounts { #service-accounts }

For automation, create a **local user** for the job (a service account) and a token for it. The token then does not depend on a person, and not on single sign-on. Because nobody can create tokens for another user through the API, an administrator with shell access does it:

```bash
kubectl -n awx exec -ti deployment/awx-task -c awx-task -- \
  awx-manage create_oauth2_token --user svc-ci --scope write --description "CI job"
```

The token is printed once, and is not stored in a readable form. Give the service account only the roles it needs, and use `--scope read` for scripts that only read.

`awx-manage revoke_oauth2_tokens --user svc-ci` revokes the tokens of one user. Without `--user` it revokes the tokens of **all** users.

The creation, change and removal of a token (through the API or these commands) are in the activity stream (`/api/v2/activity_stream/?object1=o_auth2_access_token`): who did it, for which user, the access, the expiry and the description. The token and its hash are never recorded.

## Single sign-on users { #sso-users }

By default, users who log in through [single sign-on](sso.md) **cannot use tokens**: creating one is refused, and tokens they had are refused. The reason: a token keeps working after the person has been disabled or removed at Okta or Entra ID. Belfry does not see that.

You can allow it with the setting `ALLOW_OAUTH2_FOR_EXTERNAL_USERS` (Settings, Authentication), if you accept this. It is checked each time a token is used. The better way for automation is a local service account with a token, as above.

## Tokens from AWX {{ awx.version }} { #from-awx }

When you migrate from AWX {{ awx.version }}, Belfry 1.4.0 and newer imports the **personal access tokens**. The holder keeps using the same token. The token keeps its expiry date, its description, its creation date and its last use; it is **not extended**, so a token that AWX created with a very distant expiry date keeps it. The scope is `read` or `write` as before; any other or empty scope becomes `read`. Belfry never kept the plain token: it stores a hash, and so does the import. Not imported:

- tokens that are expired at the time of the migration, tokens of users that no longer exist, and rows without a valid hash;
- tokens of **OAuth applications**: applications are not supported in Belfry, so these tokens stay in an archive table;
- OAuth refresh tokens.

Belfry versions before 1.4.0 delete the tokens during the migration. A database that was migrated with such a version cannot be repaired: create new tokens.

## What is different from AWX {{ awx.version }}

- Tokens have only the access `read` or `write`.
- There are no OAuth applications and no OAuth server: `/api/o/`, the password grant, `/api/v2/applications/` and `/api/v2/users/<id>/authorized_tokens/` do not exist.
- The module `awx.awx.token` (create a token in a playbook) is not part of Belfry yet.
- Tokens cannot be created for other users through the API.
