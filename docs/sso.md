# Single sign-on

Belfry {{ release.version }} lets people log in with Okta, Microsoft Entra ID, any other OpenID Connect (OIDC) provider, or SAML. Local users with a password keep working next to it, so you always have a way in when the identity provider is down.

Single sign-on is new in Belfry 1.4.0. AWX {{ awx.version }} had more login types. What Belfry has and has not brought back is in [What changes compared with AWX {{ awx.version }}](changes-since-awx.md#3-login-and-api-tokens). LDAP, RADIUS, TACACS+ and GitHub login are left out on purpose, in favour of OIDC and SAML.

!!! note "What we tested"
    The OIDC and SAML code is tested with a test provider and with Keycloak. The steps for Okta and Entra ID below follow the vendors' documentation. Menu names at the vendors change from time to time: if a name differs, use the vendor's own documentation for the same step, and tell us if this page needs a correction.

## How it works

- An administrator creates a **login method** (called an *authenticator* in the API) for each identity provider. Each login method gets its own button on the login page.
- A user presses the button, signs in at the identity provider, and comes back to Belfry signed in. Belfry does not store the tokens of the provider.
- Users created this way have **no password** in Belfry. They log in only through their provider. Belfry refuses to set a password for them, also for administrators.
- Rights follow the provider: **maps** turn groups (or other attributes) from the provider into superuser, organization, team or role rights. Rights are updated at every login.
- **Every OIDC login is bound to the browser that started it.** It must be finished in that browser, within ten minutes (up to ten logins can be open side by side, for example in several tabs). The answer of the provider is accepted only for the login it belongs to, and PKCE (S256) and the state are always on: no setting can switch them off.
- Login must start at Belfry. Starting from the tile in the Okta or Entra dashboard (provider-initiated login) is not supported for SAML and ends in the error code `invalid_state`.

## Before you start

1. Open Belfry over **https** at its final address.
2. Set **Base URL of the service** (setting `TOWER_URL_BASE`, in Settings, System) to that address, for example `https://belfry.example.com`. Belfry builds the callback URL from it, not from the address of the request. A wrong value gives a wrong callback URL, and the provider refuses the login. **Set it before you create a login method**: while it is empty, the placeholder `https://platformhost` of a new installation, not https or without a host, Belfry refuses to create or turn on a login method (error 400 that names the setting). If it is wrong when a user starts a login, the browser goes back to the login page with the error code `site_url_misconfigured`. The callback URL follows a changed Base URL, unless you entered the Callback URL by hand.
3. Log in as a superuser. Only superusers can create or change login methods and maps.
4. Keep a **local superuser with a known password**, for example the `admin` user of the `AWX` resource. It is your backup access, see [Local administrator as backup](#local-admin).

## Create a login method

In the web UI: **Administration**, **Login methods**, **Add**. Choose the type, fill in the form and save. The details page then shows the **callback URL** (with a copy button). You paste it into the identity provider as the redirect URI (OIDC) or the reply URL (SAML). Leave the field empty when you create the login method: Belfry fills it in.

The same is available in the API (superusers only). Create a login method:

```bash
curl -X POST https://belfry.example.com/api/v2/authenticators/ \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name": "Okta", "type": "awx.external_auth.plugins.okta", "enabled": true,
       "configuration": {"ISSUER": "https://example.okta.com/oauth2/default",
                         "KEY": "<client id>", "SECRET": "<client secret>"}}'
```

The answer holds `configuration.CALLBACK_URL` and `sso_login_url`. Types:

| Type | `type` in the API |
|---|---|
| Okta | `awx.external_auth.plugins.okta` |
| Microsoft Entra ID | `awx.external_auth.plugins.entra_id` |
| OpenID Connect (generic) | `awx.external_auth.plugins.oidc` |
| SAML | `awx.external_auth.plugins.saml` |

Types of the shared library, such as `ldap` or `azuread`, cannot be created. `GET /api/v2/authenticator_plugins/` lists the types with their fields.

Things to know:

- The client secret is never shown again. It appears as `$encrypted$`. Send `$encrypted$` back unchanged to keep it.
- When you change the `configuration` through the API with `PATCH`, send the **whole** configuration. To switch a login method on or off, send only `{"enabled": false}`.
- A login method that is disabled refuses logins with the code `authenticator_disabled`. You cannot disable or delete the last enabled one while `DISABLE_LOCAL_AUTH` is on.
- When a login method is switched off or deleted, or the link of a user to it is removed, the sessions that were made with it end within about 15 seconds (1.4.3). API tokens keep working. While local login is off, an administrator cannot switch off the method of their own session, unless they are linked to another method that is on.
- Changes to login methods and maps are in the activity stream (secrets are masked). `awx-manage regenerate_secret_key` re-encrypts the stored secrets.
- Providers must use https. Only for development, the setting `EXTERNAL_AUTH_ALLOW_INSECURE_HTTP` allows http.

## Okta

1. In the Okta admin console, create an app integration of type **OIDC - OpenID Connect**, application type **Web application**.
2. Sign-in redirect URI: the **callback URL** of the Belfry login method. Assign the people or groups that may log in.
3. Copy the **Client ID** and **Client secret**.
4. To send groups: add a **groups claim** to the ID token of the authorization server you use (Okta: Security, API, your authorization server, Claims), for example with the filter "Matches regex" `.*` or a prefix such as `belfry-.*`.
5. In Belfry, create a login method of type Okta:

| Field | Value |
|---|---|
| `ISSUER` | Issuer URL of the authorization server, for example `https://example.okta.com` (org server) or `https://example.okta.com/oauth2/default`. It must be exactly the `iss` in the tokens. |
| `KEY` | Client ID |
| `SECRET` | Client secret |
| `SCOPE` | Default `openid`, `profile`, `email`, `groups` |
| `GROUPS_CLAIM` | Name of the groups claim, default `groups` |
| `USERNAME_KEY` | Claim used as the user name, default `preferred_username` |

Belfry identifies the person by the `sub` claim, so renaming a user at Okta does not create a second user.

## Microsoft Entra ID

Belfry's Entra ID login is for **one tenant** and uses the v2.0 endpoints. It identifies the person by the object ID (`oid`) and checks the tenant (`tid`). It is not the old "Azure AD" login of AWX.

1. In the Entra admin center: **App registrations**, **New registration**. Account type: this organizational directory only. Redirect URI: platform **Web**, the **callback URL** of the Belfry login method. (You may add it afterwards: the callback URL exists only after the login method is created.)
2. Copy the **Application (client) ID** and the **Directory (tenant) ID**.
3. Decide how Belfry proves its identity to Entra ID: with a client secret (next section) or without one ([Entra ID without a client secret](#entra-nosecret)).
4. To send groups: **Token configuration**, **Add groups claim**, choose **Groups assigned to the application**, and assign the groups to the application in the enterprise application (Users and groups). The token then holds group **object IDs** (GUIDs), not names. Use those GUIDs in your maps.
5. Create the login method of type Microsoft Entra ID:

| Field | Value |
|---|---|
| `TENANT_ID` | Directory (tenant) ID, a GUID. Only users of this tenant can log in. |
| `KEY` | Application (client) ID |
| `CREDENTIAL_TYPE` | `client_secret` (default) or `federated` |
| `SECRET` | Client secret. Required for `client_secret`. Must be empty for `federated`. |
| `CLOUD` | `public` (default), `us_government` or `china` |
| `SCOPE` | Default `openid`, `profile`, `email` |
| `GROUPS_CLAIM` | Default `groups` |

**Many groups.** Entra ID does not put the groups in the token when a user is in too many groups (about 200). It sends a pointer instead (a "groups overage"). Belfry then **refuses the login** with the code `groups_overage`, because treating it as "no groups" would remove the user's rights. Use "Groups assigned to the application" so that only the groups of this application are sent.

**Guests.** Guest accounts (B2B) are never linked to existing users, even when "link existing users" is on.

### Entra ID with a client secret

In the app registration, **Certificates & secrets**, **New client secret**. Put the value in `SECRET` of the login method (`CREDENTIAL_TYPE` `client_secret`). Entra ID client secrets expire (at most 24 months): write down the expiry date, and create a new secret and update the login method before it passes. When it expires, the login fails.

### Entra ID without a client secret { #entra-nosecret }

With `CREDENTIAL_TYPE` set to `federated`, Belfry sends the token of its web pod's Kubernetes service account to Entra ID instead of a secret (*workload identity federation*). Nothing secret is stored in Belfry, and nothing expires or has to be rotated.

You need a cluster whose service account issuer (OIDC issuer) Microsoft can reach over https. On Azure Kubernetes Service, enable the OIDC issuer of the cluster.

1. Find the issuer URL of the cluster. On AKS:

    ```bash
    az aks show --resource-group <rg> --name <cluster> --query "oidcIssuerProfile.issuerUrl" -o tsv
    ```

    Use it exactly as printed, including the final slash. Microsoft compares it as an exact text.

2. In the app registration, **Certificates & secrets**, **Federated credentials**, **Add credential**, scenario "Kubernetes accessing Azure resources", or with the command line:

    ```bash
    az ad app federated-credential create --id <application id> --parameters '{
      "name": "belfry-web",
      "issuer": "<issuer URL from step 1>",
      "subject": "system:serviceaccount:<namespace>:<service account name>",
      "audiences": ["api://AzureADTokenExchange"]}'
    ```

    The operator names the service account after the `AWX` resource. For an `AWX` resource `belfry` in the namespace `belfry` the subject is `system:serviceaccount:belfry:belfry`. Check it with `kubectl -n belfry get deploy belfry-web -o jsonpath='{.spec.template.spec.serviceAccountName}'`. Issuer, subject and audience must match exactly; there are no wildcards. Entra ID does not complain when you save a wrong value: the error shows only at login. A new credential can take a few minutes to work.

3. Do **not** add a client secret to the app registration, and do not enable "Allow public client flows".

4. In the `AWX` resource, mount the token into the **web** pod. The existing fields `extra_volumes` and `web_extra_volume_mounts` are enough. No pod label and no Azure webhook are needed.

    ```yaml
    spec:
      extra_volumes: |
        - name: entra-token
          projected:
            sources:
              - serviceAccountToken:
                  audience: api://AzureADTokenExchange
                  expirationSeconds: 3600
                  path: token
      web_extra_volume_mounts: |
        - name: entra-token
          mountPath: /var/run/secrets/belfry/entra
          readOnly: true
    ```

    `expirationSeconds` must be at least 600. Kubernetes refreshes the file, and Belfry reads it at every login. The path `/var/run/secrets/belfry/entra/token` is the default. A different path is set with the environment variable `AZURE_FEDERATED_TOKEN_FILE` in the web container (server setting `ENTRA_FEDERATED_TOKEN_FILE`). The path is deliberately **not** part of the login method, so nobody with access to the API or the UI can make Belfry read another file. The file is limited to 16 KiB.

5. Create the login method with `CREDENTIAL_TYPE` `federated` and **no** `SECRET`:

    ```bash
    curl -X POST https://belfry.example.com/api/v2/authenticators/ \
      -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
      -d '{"name": "Microsoft Entra ID", "type": "awx.external_auth.plugins.entra_id", "enabled": true,
           "configuration": {"TENANT_ID": "<tenant id>", "KEY": "<application id>", "CREDENTIAL_TYPE": "federated"}}'
    ```

    A `SECRET` together with `federated` is refused, and so is a missing `SECRET` with `client_secret`. To switch an existing login method, send the whole configuration with the new `CREDENTIAL_TYPE` and `"SECRET": null` (to `federated`) or a new `SECRET` (back to `client_secret`).

## Other OpenID Connect providers

Use the type OpenID Connect (generic), for example for Keycloak. Belfry reads `<issuer>/.well-known/openid-configuration` and requires that its `issuer` is exactly the `ISSUER` you entered. Fields: `ISSUER`, `KEY` (client ID), `SECRET`, `SCOPE`, `USERNAME_KEY`, `GROUPS_CLAIM` (default `groups`), `JWT_ALGORITHMS` (default `RS256`). Belfry accepts only signed ID tokens with an asymmetric algorithm. Register the callback URL at the provider.

The generic login is **not tested with Google** yet. Google offers OIDC, so it may work, but we make no promise.

With the generic type, an existing user is linked by e-mail address only when the provider says `email_verified` is true.

## SAML

SAML works with Okta, Entra ID and other providers. Belfry always requires a **signed** response or assertion, and there is no setting to relax that. Belfry checks the issuer, audience, destination, recipient, the time window (60 seconds of clock difference are allowed), that the answer belongs to a login that this browser started, and that each assertion is used only once. SHA-1 signatures are refused. Keep the clock of the Belfry servers correct. The tolerance can be changed with the setting `EXTERNAL_AUTH_SAML_CLOCK_SKEW` (seconds, at most 300).

Belfry needs a **stable user ID**. It never uses the e-mail address or the name as the ID of a person, because they can change. Use a persistent NameID, or an immutable attribute set in `UID_ATTRIBUTE`. Without one, the login is refused with `provider_misconfigured`. With an empty `UID_ATTRIBUTE`, the identity provider must be **forced** to send a persistent NameID: in Keycloak turn on **Force name ID format** for the client and set the Name ID format to **persistent**; without it Keycloak answers with the format the user asks for or a transient one, and Belfry refuses the login. The web pod log then has an error line with `The identity provider did not send a stable user identifier: a persistent NameID, or the attribute configured as user id, is required.` Fix it at the provider, or set `UID_ATTRIBUTE` to an unchanging attribute.

Fields of the SAML login method:

| Field | Meaning |
|---|---|
| `PRESET` | `custom` (default), `okta` or `entra_id`. Fills in the attribute names that you leave empty. `entra_id` also uses the object ID as user ID. |
| `IDP_ENTITY_ID` | Entity ID (issuer) of the identity provider. Must match exactly. |
| `IDP_SSO_URL` | Sign-on URL of the provider (https) |
| `IDP_CERT` | Signing certificate of the provider, as PEM or the bare base64 text |
| `IDP_CERT_2` | Optional second certificate, for the change of a certificate (see below) |
| `SP_ENTITY_ID` | Belfry's entity ID (the audience). Left empty on create, it is filled in with the ACS URL. |
| `UID_ATTRIBUTE` | Attribute with an unchanging user ID. Empty: the NameID is the ID and must have the format `persistent`. |
| `ATTR_USERNAME`, `ATTR_EMAIL`, `ATTR_FIRST_NAME`, `ATTR_LAST_NAME`, `GROUPS_CLAIM` | Names of the attributes |
| `EMAIL_VERIFIED_BY_IDP` | Only when on, "link existing users" may also match on e-mail |
| `LINK_EXISTING_USERS` | See [Linking migrated users](#linking) |
| `SIGN_REQUESTS`, `WANT_ENCRYPTED_ASSERTIONS`, `SP_PUBLIC_CERT`, `SP_PRIVATE_KEY` | Only when your policy needs signed requests or encrypted assertions. Neither Okta nor Entra ID needs them. The private key is stored encrypted. |
| `CALLBACK_URL` | The ACS URL, filled in by Belfry |

After you create the login method, `GET /api/v2/authenticators/<id>/` shows `related.metadata`: the metadata of Belfry as the service provider (XML). It needs no login, so the provider can fetch it by URL, and it holds no secret. You can use it instead of typing the values at the provider.

### SAML with Okta

1. In the Okta admin console: **Applications**, **Create App Integration**, **SAML 2.0**.
2. Single sign-on URL: the Belfry `CALLBACK_URL`. Keep "Use this for Recipient URL and Destination URL" ticked. Audience URI (SP Entity ID): the Belfry `SP_ENTITY_ID`.
3. Name ID format **Persistent**. Attribute statements: `username` = `user.login`, `email` = `user.email`, `firstName` = `user.firstName`, `lastName` = `user.lastName`. Group attribute statement: name `groups`, filter "Matches regex" `.*` (or a prefix filter).
4. Signature algorithm RSA-SHA256, digest SHA256.
5. Assign the people or groups. On the **Sign On** tab, **View SAML setup instructions**: copy the issuer (`IDP_ENTITY_ID`), the sign-on URL (`IDP_SSO_URL`) and the certificate (`IDP_CERT`).
6. In Belfry, create the SAML login method with `PRESET` `okta` and these three values.

### SAML with Entra ID

1. In the Entra admin center: **Enterprise applications**, **New application**, **Create your own application**, "Integrate any other application you don't find in the gallery".
2. **Single sign-on**, **SAML**, Basic SAML Configuration: Identifier (Entity ID) is the Belfry `SP_ENTITY_ID`, Reply URL is the Belfry `CALLBACK_URL`.
3. Leave **Attributes & Claims** at the defaults. Belfry does not use the "Unique User Identifier (Name ID)" (it is the user principal name, which changes when someone is renamed). With `PRESET` `entra_id` it uses the object ID attribute.
4. Add a groups claim: **Groups assigned to the application**, source attribute **Group ID**. The claim holds group object IDs (GUIDs), so use the GUIDs in your maps. With more than 150 groups per user, Entra ID sends a link instead of the groups, and Belfry refuses the login with `groups_overage`.
5. **SAML Certificates**: sign the assertion, algorithm SHA-256. Download **Certificate (Base64)** for `IDP_CERT`. From "Set up": Login URL is `IDP_SSO_URL`, Microsoft Entra Identifier is `IDP_ENTITY_ID`.
6. Create the SAML login method with `PRESET` `entra_id`. Assign users and groups to the application.

### Changing the signing certificate

Providers renew their signing certificate. To change without a failed login: add the new certificate as `IDP_CERT_2` (keep the old one in `IDP_CERT`; either may sign), make the new one active at the provider, then move it to `IDP_CERT` and empty `IDP_CERT_2`.

## Groups and rights: maps { #maps }

A map says: when the user matches this trigger, give this right. In the web UI, open the login method and its **Maps**. In the API: `POST /api/v2/authenticator_maps/`.

```json
{"name": "admins", "authenticator": 1, "map_type": "is_superuser", "revoke": true, "order": 1,
 "triggers": {"groups": {"has_or": ["belfry-admins"]}}}
```

| `map_type` | Effect |
|---|---|
| `is_superuser` | The user is a superuser |
| `allow` | The login is **refused** (`access_denied`) when the user matches none of the `allow` maps of the login method. Without any `allow` map, every user of the provider can log in. |
| `organization` | Member of the organization in `organization` (a name) |
| `team` | Member of the team in `team` (a name, with its `organization`) |
| `role` | The role definition named in `role` (for example `Platform Auditor`), optionally for a given team or organization |

Triggers:

- `{"groups": {"has_or": [...], "has_and": [...], "has_not": [...]}}`: groups from the claim or attribute named in `GROUPS_CLAIM`.
- `{"attributes": {"join_condition": "and", "<claim>": {"equals": "..."}}}`: other claims. Operators: `equals`, `contains`, `matches`, `ends_with`, `in`.
- `{"always": {}}` and `{"never": {}}`.

In the web UI, each group or value has its own line, and a comma is part of the name (1.4.3). A trigger that the form cannot show is displayed as text and kept as it is. The form of 1.4.2 and older splits a name at a comma, and can drop conditions when you save.

### Allow only some groups { #allow-maps }

Use **one** `allow` map for "group A or group B", and let it list both groups:

```json
{"name": "may log in", "authenticator": 1, "map_type": "allow", "revoke": true, "order": 1,
 "triggers": {"groups": {"has_or": ["belfry-users", "belfry-admins"]}}}
```

Do not use one `allow` map per group. When a login method has several `allow` maps, the **last** one that applies to the user decides. The maps do not add up. A user who is only in group A is refused when the last map is for group B and has `revoke: true`.

Since 1.4.1, a login method that has at least one enabled `allow` map refuses a user for whom none of its `allow` maps applies, also when `revoke` is `false`. In 1.4.0, such a user was let in, and the documentation said the opposite. After the upgrade, people who were let in this way are refused at their next login. To list your maps, run `awx-manage shell` and enter:

```python
from ansible_base.authentication.models import AuthenticatorMap
AuthenticatorMap.objects.filter(map_type__in=['allow', 'is_superuser'], revoke=False).values('id', 'name', 'map_type', 'authenticator_id')
```

### Take rights back: revoke { #revoke }

- `revoke: true` takes a right away again when the user no longer matches at a later login. The web UI switches it on by default (the switch is called "Take back"). **The API default is `false`.** In scripts and Terraform, always send `"revoke": true` for `is_superuser` and `role` maps, or a person who leaves the group keeps the right.
- Organization and team maps are cleaned up at each login in any case: a membership that no map gives again is removed.

### Administrator rights { #superuser-maps }

- A login method with at least one enabled `is_superuser` map manages the superuser flag of its users. Since 1.4.1, a user for whom none of these maps applies at login loses the flag, also when `revoke` is `false`. In 1.4.0, the flag stayed for good.
- This includes a person that an administrator made a superuser by hand, when that person logs in through such a login method. Give the right through a map, or leave the person out of login methods that have an `is_superuser` map. A login method without an `is_superuser` map does not touch the flag.
- A login never takes over an existing superuser, see [Linking migrated users](#linking).
- Keep a local superuser as a backup, see [Local administrator as backup](#local-admin).

### Good to know about maps

- Rights change **only at login**: a user removed from a group at the provider keeps the right and the open session until the next login. To end sessions at once, run `awx-manage expire_sessions` (all sessions, or `--user <name>`), or set a maximum session age, see [Security settings](security.md#settings).
- With Entra ID, groups are GUIDs. With Okta and generic OIDC, they are the names in the claim.
- If the rights of a user cannot be applied, the login is refused (`roles_failed`) and nothing changes for the user.
- `GET /api/v2/trigger_definition/` describes the allowed triggers.

## Linking migrated users { #linking }

Users from AWX {{ awx.version }} who logged in with LDAP, SAML, OIDC or social login stay in the database, without a usable password. After single sign-on is set up, their first login would create a **new** user. That is the default on purpose: Belfry never takes over an existing account by name or e-mail address without being told to.

To link such people to their old user, with their teams, roles and job history, switch on **Link existing users** (`LINK_EXISTING_USERS`) on the login method. Then at a first login Belfry links the person to an existing user only when all of this is true:

- the user name (or, when the e-mail address is trusted, the e-mail address) matches and only one user matches. Since 1.4.3 the letter case of A to Z does not matter: `alice` matches `Alice`;
- the user is active and has **no usable password**;
- the user is **not a superuser or system auditor**;
- the user is not linked to another login yet.

Users with a local password, and administrators, are never linked: a login can never take over them. Entra ID guests are never linked. E-mail matches need a trusted address: Entra ID members, Okta with a verified e-mail, generic OIDC with `email_verified`, SAML with `EMAIL_VERIFIED_BY_IDP`. Every login that takes over an existing user is written to the activity stream and the log.

Switch the option off again when everybody has logged in once. Administrators who must keep their rights should get them through a map.

## Local administrator as backup { #local-admin }

- Local login stays. The login page always has the username and password form next to the buttons.
- When the provider is down, SSO shows `provider_unavailable`, and local users still log in.
- Keep a local superuser, and keep its password in your password store. `awx-manage createsuperuser` creates one, and `awx-manage update_password` sets a password.
- **Switching local login off.** The setting `DISABLE_LOCAL_AUTH` (Settings, Authentication, "Disable the built-in authentication system", also in the API under `/api/v2/settings/authentication/`) can be turned on as soon as at least one external login method is enabled. Before 1.4.0 it was always refused. **Effect: local users are logged out at once and cannot log in again**; only single sign-on users can. While it is on, the last enabled login method cannot be disabled or deleted, so you cannot lock yourself out by accident.
- **Test single sign-on first.** Log in through the provider with an administrator account (a user whose group map makes it a superuser) in a separate browser session, and check that it has the rights you need, before you turn local login off.
- **The way back.** If single sign-on stops working, run in a web or task pod: `awx-manage enable_local_authentication --enable`. It sets `DISABLE_LOCAL_AUTH` back to false, and local users can log in again.

## Troubleshooting { #troubleshooting }

When a login fails, the browser returns to Belfry at `/?auth_failed=<code>`, and no session is created. The login page shows a text for the code. The reason is in the log of the web pod (loggers starting with `awx.external_auth`), never in the page, and tokens and secrets are never logged.

| Code | Meaning and what to check |
|---|---|
| `authenticator_disabled` | The login method is disabled. |
| `invalid_token` | The provider sent a token or response that Belfry could not accept: signature, issuer, audience, nonce, expiry. For SAML also destination, replay and time. Check the log, the issuer, the certificate and the clocks. |
| `invalid_state` | The login session expired (ten minutes) or does not belong to this browser: OIDC and SAML logins must be finished in the browser that started them. Try again, from the Belfry button. For SAML: login must be started and finished in the same browser within 10 minutes, with cookies on. Provider-initiated login gives this code too. |
| `canceled` | The user canceled the login at the provider. |
| `wrong_tenant` | Entra ID: the login is not from the configured tenant. Check `TENANT_ID`. |
| `federated_token_unavailable` | Entra ID without secret: Belfry could not read its token file. Check the volume and the mount on the **web** container, and `AZURE_FEDERATED_TOKEN_FILE`. The log names the path and the reason. |
| `groups_overage` | Entra ID sent no groups, because there are too many. Limit the groups to those assigned to the application. |
| `inactive_user` | The user account in Belfry is disabled. |
| `access_denied` | An `allow` map did not match. |
| `identity_changed` | The settings of the provider changed since this user last logged in (for example another issuer). An administrator must check the link. |
| `roles_failed` | The rights of the user could not be updated, so the login was refused. Try again, then check the log. |
| `provider_unavailable` | The provider could not be reached (network, proxy, DNS), or answered with an error. It is also the code when the certificate of the provider is refused, for example when its CA has no `keyUsage` extension: the reason is in the log of the web pod (see [Migrating](migrate.md#before-switch)). |
| `provider_misconfigured` | The answer of the provider does not match the settings: another issuer, the wrong cloud, or no stable user ID in a SAML response. |
| `site_url_misconfigured` | The setting **Base URL of the service** (`TOWER_URL_BASE`) is empty, the placeholder `https://platformhost`, not https, or has no host, so Belfry cannot build a valid callback address. Set it to the https address of Belfry (Settings, System). Changing it also changes the callback URL of login methods that did not get one by hand: update the redirect URL at the provider. |
| `account_conflict` | The user could not be created. |
| `login_refused` | Generic refusal. |

An unknown login method address gives 404.

Entra ID errors show in the log with their `AADSTS` code. The ones we see most:

- `AADSTS50011`: the reply URL differs from the callback URL. They must be exactly equal.
- `AADSTS7000215`: wrong client secret, or an expired one (use the secret **value**, not the secret ID).
- `AADSTS700016`: application not found in the tenant: check `KEY` and `TENANT_ID`.
- Without secret: `AADSTS70021`, `AADSTS700211`, `AADSTS700212`, `AADSTS700213` (no matching federated credential): compare issuer, subject and audience of the token in the pod with the federated credential, and wait a few minutes after creating one. `AADSTS700024` (the token is not valid in time): the file is not refreshed, or the node clock is wrong. `AADSTS7000218`: "Allow public client flows" is on, or no assertion was sent.
- `AADSTS50020`, `AADSTS53003`, `AADSTS50105`: the user is in another tenant, or conditional access or the assignment of users blocked the login.

The callback address `https://<host>/api/social/complete/<slug>/` must be reachable from the browser. Behind a proxy or ingress that ends https, the Base URL setting makes the callback an https address.

## Good to know

- **Tokens of single sign-on users.** By default, single sign-on users cannot use [API tokens](api-tokens.md#sso-users).
- **Users API.** `GET /api/v2/users/<id>/` has a read-only `external_account`: empty for local users, and the login type (`okta`, `entra_id`, `oidc`, `saml`) for others. To make such a user local again, remove its link first.
- **Sessions.** Sessions, the `userLoggedIn` cookie and session limits work as for local login.
- **After `next`.** A login can send the person on to a page of Belfry (`?next=/#/jobs`). Other addresses are ignored.
- **Authority of the provider.** Someone who is disabled at the provider can still use an open session until it ends, and keeps their rights until the next login.
