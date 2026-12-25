# Older AWX versions

!!! warning "Status: not yet tested"
    Belfry has only been tested against AWX {{ awx.version }}. This page says what is expected for older versions, and the safe way to go.

The database migrations of Belfry continue from AWX {{ awx.version }}. The chain of migrations from AWX 17 onwards is complete in Belfry's code, so a direct migration from 22.x and 23.x is **expected to work**, from 21.14 **probably** too, and from older versions it is **unknown**.

## What to do

1. **Upgrade to AWX {{ awx.version }} first** with the matching awx-operator {{ awx.operator_version }}, following the [awx-operator upgrade notes](https://belfry-project.github.io/docs/operator/upgrade/upgrading.html), and check that it works. This is the supported path. Older operators have other resource layouts (for example PostgreSQL 13 in a managed database, and a single deployment before the split into web and task), which awx-operator {{ awx.operator_version }} knows how to move.
2. **Make sure the database is PostgreSQL 14 or newer.** If it is PostgreSQL 12 or 13, upgrade the database first, with AWX still running, and take a snapshot between the two changes. A managed database of an old operator is moved by the operator: see [Upgrading Belfry](../upgrade.md#postgresql-18).
3. **Then migrate**, with the [side by side route](side-by-side.md), which does not change the old database.

## If you want to migrate directly

Only on a **copy**, with the [side by side route](side-by-side.md), and never in place. Expect:

- A long migration. Migration `0144` rewrites the job event tables of databases from before AWX 19, which can take hours on a large history.
- Migration `0200` renames job templates, projects and workflow templates whose names are duplicated in the same organization (it adds a suffix). Check the names afterwards.
- A failed migration needs the copy to be dropped and made again. Report the error with the migration number.

Tell us how it went, especially the version you started from: [open an issue](https://github.com/belfry-project/belfry-operator/issues).
