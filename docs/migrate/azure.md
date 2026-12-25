# Provider notes: Azure (AKS and Azure Database for PostgreSQL)

These notes belong to the [side by side route](side-by-side.md). They list what is different when your cluster is Azure Kubernetes Service (AKS) and your database is an Azure Database for PostgreSQL flexible server.

!!! success "Status: tested"
    The side by side route was run on **AKS with Kubernetes 1.36** (two nodes), **Azure Database for PostgreSQL flexible server 15**, Argo CD 3.6, the F5 NGINX Ingress Controller (chart 2.0.0), AWX {{ awx.version }} from the awx-operator chart, and **Belfry 1.3.3-rc.1**, and again with **1.4.1-rc.1**: rehearsal, cut-over, and going back. The database was **small** (300 hosts, 12 jobs with long output); big event tables were not tested. **Use Belfry 1.4.0 or newer (1.3.3 at least):** with 1.3.1, users with the system auditor flag and the cloud credential types (AWS, Azure, VMware and others) did not work after the migration. Commands marked *from the documentation* were not run in the test (the test used the Azure REST API).

## 1. Make the copy: point-in-time restore to a new server

A point-in-time restore always creates a **new server** with the name you give, and does not touch the old one (Azure documentation). In the test it took **about 6 minutes** for the small database (337 to 378 seconds until the new server was ready). The restore is the longest part of the copy; plan for it.

*From the documentation* (Azure CLI):

```bash
az postgres flexible-server restore --resource-group RG --name belfrypg-rehearsal \
  --source-server belfrypg --restore-time "2026-12-24T17:43:01Z"
```

**Check:** the new server shows `Ready`, and `psql "host=belfrypg-rehearsal.postgres.database.azure.com dbname=awx user=awx sslmode=verify-full"` connects (after the next two points). Role, password and database are the same as on the old server; the host name is new.

- **Firewall rules are not copied** (the test saw an empty list on every restored server). Add the outbound address of your AKS cluster to the new server, or Belfry cannot connect. *From the documentation:*

    ```bash
    az postgres flexible-server firewall-rule create --resource-group RG --name belfrypg-rehearsal \
      --rule-name aks --start-ip-address OUTBOUND_IP --end-ip-address OUTBOUND_IP
    ```

    Also check the server parameters: they are not copied either. A server with private access can only be restored to private access, and public to public.
- **Choose the restore time after AWX has fully stopped.** For the cut-over, stop the old AWX first (step 17 of side by side), wait until **no old web or task pod runs**, and only then pick a time later than that. A restore point from before the stop misses the jobs and changes made until then, and the copy is then **missing data**. In the test, stopping the old pods took more than five minutes with Argo CD, so wait; do not guess.
- **Keep the old server.** Do not delete it, and keep its backups, until the end of your fallback period. Going back is starting the old AWX again on it (128 and 135 seconds in the tests).
- **Time of the window.** The restore of the final copy is part of the downtime. In the test with 1.4.1-rc.1, from the freeze to a usable Belfry took **654 seconds** (11 minutes): 64 for stopping the old AWX, 348 for the restore, 37 for the checks of the copy, and 205 for Belfry with its database migration. With 1.3.3-rc.1 it was 1328 seconds, because the old pods took longer to stop. Do the rehearsal with your own database to know your time.
- **A new server cannot be restored at once.** A restore that was started right after a server was created did not get ready within an hour. The same restore an hour later took 378 seconds.

## 2. Rights on the schema `public` (PostgreSQL 15)

On Azure with PostgreSQL 15, the schema `public` belongs to `azure_pg_admin`, and a database owner cannot create tables in it. A restored server already has the right grants (they are data). On **any new database** that you create yourself, as the administrator, run:

```bash
psql "host=NEWSERVER.postgres.database.azure.com dbname=awx user=pgadmin sslmode=verify-full" \
  -c 'GRANT ALL ON SCHEMA public TO awx'
```

**Check:** as the `awx` user, `create table t(i int); drop table t;` works. **If you see `permission denied for schema public`:** the grant is missing. The administrator of the server is not a superuser, and Belfry needs no more than this.

## 3. Extensions: none needed

The list of allowed extensions of the test server was empty. `hstore`, `pg_trgm`, `uuid-ossp` and others could not be enabled, and Belfry ran without them: the migrations create no extension. Do not try to enable any.

## 4. The CA certificate for `sslmode: verify-full`

For `verify-full`, the pods need the root certificates that sign the server certificate. Put them in a secret, and name the secret in the `AWX` resource. The key must be `bundle-ca.crt`. In the test, the **DigiCert Global Root G2** and the **DigiCert Global Root CA** were enough (the Microsoft RSA Root Certificate Authority 2017 could not be downloaded that time and was not needed). Check the current list in the Azure documentation for your server.

```bash
curl -fsSL https://cacerts.digicert.com/DigiCertGlobalRootG2.crt.pem >  bundle-ca.crt
curl -fsSL https://cacerts.digicert.com/DigiCertGlobalRootCA.crt.pem >> bundle-ca.crt
kubectl -n belfry create secret generic awx-db-ca --from-file=bundle-ca.crt=bundle-ca.crt
```

In the `AWX` resource:

```yaml
spec:
  bundle_cacert_secret: awx-db-ca
```

And `sslmode: verify-full` in the database secret. The operator adds the secret to the trust bundle of the pods, and the database connection uses that bundle as its root. **Check:** Belfry connects, and `show ssl` is on. **If you see `certificate verify failed`:** the root is missing, or the host name of the restored server is not the name in the certificate (the restored server has its own certificate, signed by the same chain: `verify-full` worked on all restored servers in the test). Non-TLS connections are refused by Azure.

## 5. Connection limits depend on the server size

`max_connections` depends on the size (SKU) of the server. The test server allowed **50** (with 10 reserved for the superuser and 5 more reserved). **AWX {{ awx.version }} used 17 connections, Belfry used 25** with one web and one task pod. Look at yours before you start:

```bash
psql "host=NEWSERVER.postgres.database.azure.com dbname=postgres user=pgadmin sslmode=verify-full" -Atc 'show max_connections'
```

**Check:** the number is well above the connections of AWX and Belfry together if both talk to the **same** server (17 + 25 = 42 would already be too many on that small server). With a copy on a new server, each stack has its own server. More web and task replicas, and the migration job, use more. **If you see `too many connections`:** use a larger size, or fewer replicas.

## 6. Load balancer idle timeout: websockets

The Azure load balancer closes connections that are silent for a while. Live job output is a websocket, and it can be silent. In the test, a silent websocket through the default setting was **closed after 142 seconds**. After the idle timeout of the load balancer was raised to 30 minutes, it **survived 330 seconds of silence**. Set the annotation on the `LoadBalancer` service of your ingress controller (the value is in minutes, 4 to 30):

```bash
kubectl -n nginx-ingress annotate svc SERVICE_NAME \
  service.beta.kubernetes.io/azure-load-balancer-tcp-idle-timeout=30 --overwrite
```

**Check:** open a job, start a long playbook with a `pause` and watch the output stay open. A database connection that was silent for 330 seconds also kept working through the cluster's outbound connection in the test.

## 7. The F5 NGINX Ingress Controller

- One host name can be in **only one Ingress**. Delete the old Ingress (made by the old operator) before Belfry takes the production host name, see step 17 of side by side. The old operator creates its Ingress again when you go back.
- The service is a `LoadBalancer` (set `loadBalancerSourceRanges` if the cluster must not be open to the world while you test). The annotations of `ingress_annotations` are copied as they are: annotations of another controller are ignored.
- `externalTrafficPolicy: Local` and the health check port are set by the chart; Azure derives the health probe from them.

## 8. Isolating the rehearsal copy with Cilium

On AKS with the Cilium network policy engine, a `CiliumNetworkPolicy` can **deny** egress, and a deny beats the allow-all policy that the operator creates. A plain Kubernetes NetworkPolicy cannot do this. Put it in the rehearsal namespace (replace the namespace, the addresses and the ports with your own protected targets, and the address of the **production database server**):

```yaml
apiVersion: cilium.io/v2
kind: CiliumNetworkPolicy
metadata:
  name: copy-guard
  namespace: belfry-rehearsal
spec:
  endpointSelector: {}
  egress:
    - toEntities: [all]        # explicit allow-all, or Cilium denies everything that is not listed
  egressDeny:
    - toCIDR: ["PRODUCTION_DB_IP/32"]
    - toCIDR: ["PROTECTED_TARGET_IP/32"]
      toPorts:
        - ports: [{port: "22", protocol: TCP}, {port: "443", protocol: TCP}]
```

Results in the test: pods of the copy could not open the ports of the protected target and could not reach the production database server; a test notification of a webhook failed, a job against the real SSH target failed, no marker job ran from the copy, and the **old namespace was not affected**. A check that the read-only Git port stays open for project syncs **failed** in the test and is not settled: test project syncs yourself. Remove the policy together with the rehearsal (`kubectl delete ciliumnetworkpolicy copy-guard`). Without Cilium, use a firewall or network security group on the node subnet.

## 9. Copy the TLS secret before you delete the rehearsal

The Ingress of Belfry needs the TLS secret named in `ingress_tls_secret`. If it was created in the rehearsal namespace, **it disappears when you delete that namespace** (step 15). Copy it to the namespace of the cut-over first, while the rehearsal still exists:

```bash
kubectl -n belfry-rehearsal get secret awx-tls -o json \
  | jq '{apiVersion:"v1",kind:"Secret",metadata:{name:.metadata.name},type:.type,data:.data}' \
  | kubectl -n belfry apply -f -
```

**Check:** `kubectl -n belfry get secret awx-tls`. If cert-manager issues the certificate in the namespace, there is nothing to copy.

## 10. What else the test found

- **Users and credentials need Belfry 1.3.3** (auditors, cloud credential types and the variables they inject). See [Use Belfry 1.4.0 or newer](../migrate.md). The first run used 1.3.3-rc.1, the second one 1.4.1-rc.1.
- **API tokens and single sign-on settings were lost in the run with 1.3.3-rc.1** and kept in the run with 1.4.1-rc.1. From 1.4.0 the migration keeps them, see [Login and API tokens](../migrate.md#login-methods). Tokens worked again on the old AWX after going back.
- The old AWX's data was equal to the state before the cut-over after going back (checked), and tokens worked there again.
- **Backups on Azure Disk need Belfry 1.4.1.** Azure Disk is the default storage class of AKS, and a backup of an earlier version ends there with "Permission denied". The AWX operator starts its backup pod in the same way, so expect the same there (not tested). For those, use a volume of Azure Files (class `azurefile-csi`).
- **A restart of the database server** (58 seconds) gave errors for 12 seconds. The jobs that were running ended with their real result.
