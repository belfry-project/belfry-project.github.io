"""Fail the build when the status labels of docs/changes-since-awx.md are out of date.

The labels are in extra.status of mkdocs.yml. Rules:
- "Coming in X" is wrong once extra.release.version is X or newer: change it to "Available since X".
- "Available since X" must name a version in extra.released_versions, and not a newer one than the release.
- Every version in a label must be a plain X.Y.Z that is either released or newer than the release.
"""

import re

from mkdocs.exceptions import PluginError

VERSION = re.compile(r"\b(\d+)\.(\d+)\.(\d+)\b")


def _tuple(text):
    match = VERSION.fullmatch(str(text).strip())
    if not match:
        raise PluginError(f"status_check: {text!r} is not a version like 1.4.0")
    return tuple(int(part) for part in match.groups())


def on_config(config):
    extra = config["extra"]
    release = _tuple(extra["release"]["version"])
    released = {_tuple(v) for v in extra["released_versions"]}
    if release not in released:
        raise PluginError("status_check: extra.release.version is not in extra.released_versions")
    problems = []
    for key, label in extra["status"].items():
        label = str(label)
        found = VERSION.findall(label)
        if label.startswith("Not planned"):
            if found:
                problems.append(f"status.{key}: 'Not planned yet' must not name a version")
            continue
        if len(found) != 1:
            problems.append(f"status.{key}: {label!r} must name exactly one version")
            continue
        version = tuple(int(part) for part in found[0])
        if label.startswith("Available since"):
            if version not in released:
                problems.append(f"status.{key}: {label!r} names version {'.'.join(found[0])}, which is not in extra.released_versions")
        elif label.startswith("Coming in"):
            if version <= release:
                problems.append(f"status.{key}: {label!r} but release {'.'.join(map(str, release))} is out; change it to 'Available since'")
        else:
            problems.append(f"status.{key}: {label!r} must start with 'Available since', 'Coming in' or 'Not planned yet'")
    if problems:
        raise PluginError("status labels of docs/changes-since-awx.md are out of date:\n  " + "\n  ".join(problems))
