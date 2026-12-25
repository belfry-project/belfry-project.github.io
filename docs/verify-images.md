# Verifying images

Every Belfry image is built by GitHub Actions in a public repository, and published with two signed [attestations](https://docs.github.com/en/actions/security-for-github-actions/using-artifact-attestations):

- **Build provenance**: which repository, commit and workflow run built the image.
- **SBOM** (SPDX): every package in the image, with its version. The development images `belfry_devel` and `belfry_kube_devel` only have provenance.

The attestations are signed with [Sigstore](https://www.sigstore.dev/) and stored in the registry next to the image, and on GitHub.

## Verify the provenance

With the [GitHub CLI](https://cli.github.com/), check each release image against the repository, the workflow and the tag it must come from:

```bash
gh attestation verify oci://ghcr.io/belfry-project/belfry:{{ release.version }} \
  --repo belfry-project/belfry \
  --signer-repo belfry-project/.github \
  --source-ref refs/tags/{{ release.version }}

gh attestation verify oci://ghcr.io/belfry-project/belfry-ee:{{ release.version }} \
  --repo belfry-project/belfry-ee \
  --signer-repo belfry-project/.github \
  --source-ref refs/tags/{{ release.version }}

gh attestation verify oci://ghcr.io/belfry-project/belfry-operator:{{ release.version }} \
  --repo belfry-project/belfry-operator \
  --signer-repo belfry-project/.github \
  --source-ref refs/tags/{{ release.version }}
```

The command exits with an error unless the image was built from the tag `{{ release.version }}` of that repository by the release workflow. The three options say:

| Option | What it requires |
|---|---|
| `--repo` | the repository whose code was built (the source of the image) |
| `--signer-repo` | the repository of the workflow that built and signed it: the images are published by one shared release workflow in `belfry-project/.github`, not by a workflow in the repository of the code |
| `--source-ref` | the tag the image was built from |

Add `--format json` to see the repository, commit and workflow of the attestation. For a release candidate use its tag, for example `1.5.0-rc.1`. The tag `:latest` is the newest final release: verify it with the tag of that release.

Verify the image you actually deploy by its digest, for example `oci://ghcr.io/belfry-project/belfry@sha256:...`, with the same options. A tag can move; a digest cannot.

!!! warning "Do not use `--owner belfry-project` alone, or `--repo` without `--signer-repo`"

    `--owner belfry-project` accepts every attested artifact of every repository in the organization, from any workflow and any branch. That includes the development builds (`:main`, `:feature_*`, `:branch-*`) and the test builds of a release (`:release-test`), which are attested too but are not releases. `--repo belfry-project/belfry` without `--signer-repo` fails for the release images, because the signing workflow is in another repository (`belfry-project/.github`).

In a cluster, policy engines such as [Kyverno](https://kyverno.io/) or the [Sigstore policy controller](https://docs.sigstore.dev/policy-controller/overview/) can check the attestations before a pod starts. The signing identity of the release images is:

- certificate identity: `https://github.com/belfry-project/.github/.github/workflows/release-image.yml@refs/heads/main`
- OIDC issuer: `https://token.actions.githubusercontent.com`

This identity is the same for the three images, for test builds and for every release, so a policy must also require the source repository (certificate extension `SourceRepositoryURI`, OID `1.3.6.1.4.1.57264.1.12`) and the tag (`SourceRepositoryRef`, OID `1.3.6.1.4.1.57264.1.14`, `refs/tags/<version>`), the way the commands above do.

## SBOMs

Download the SBOM of an image, verified in the same way:

```bash
gh attestation verify oci://ghcr.io/belfry-project/belfry-ee:{{ release.version }} \
  --repo belfry-project/belfry-ee \
  --signer-repo belfry-project/.github \
  --source-ref refs/tags/{{ release.version }} \
  --predicate-type https://spdx.dev/Document/v2.3 --format json \
  --jq '.[0].verificationResult.statement.predicate' > belfry-ee.spdx.json
```

Feed it to your scanner, for example `trivy sbom belfry-ee.spdx.json` or `grype sbom:belfry-ee.spdx.json`. Release SBOMs are also attached to the [GitHub releases](https://github.com/belfry-project/belfry/releases).

## Packages, install manifest and Helm chart

The awxkit and `awx.awx` collection files attached to the [belfry release](https://github.com/belfry-project/belfry/releases) are attested by the release workflow of the belfry repository itself, so `--repo` is enough:

```bash
gh attestation verify awx-awx-{{ release.version }}.tar.gz \
  --repo belfry-project/belfry --source-ref refs/tags/{{ release.version }}
```

For releases after 1.4.0, the operator install manifest and the Helm chart are attested as well. These commands apply to them, and not to older releases:

```bash
gh attestation verify belfry-operator.yaml \
  --repo belfry-project/belfry-operator --source-ref refs/tags/<version>

helm pull belfry/belfry-operator --version <version>
gh attestation verify belfry-operator-<version>.tgz \
  --repo belfry-project/helm-charts --source-ref refs/tags/<version>
```

The checksum file next to the manifest only protects against a damaged download: it comes from the same place as the manifest. The attestation is signed by the workflow, which a replaced file cannot copy.

## Known vulnerabilities

The images of AWX {{ awx.version }} and of Belfry are scanned with [Trivy](https://trivy.dev/) every day, and the result is shown on the [comparison page](https://belfry-project.github.io/#vulnerabilities). Belfry dependencies are updated through [Renovate](https://docs.renovatebot.com/) pull requests, which go through CI. To report a vulnerability, see [Security](security.md).
