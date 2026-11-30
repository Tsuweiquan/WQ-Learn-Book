"""Render the Argo CD manifests in wq_practical_book/argocd/ and check the result.

1. Each ApplicationSet renders with Argo CD's own code (`argocd appset generate --core`).
   This catches template errors a dry run can't see, such as a missing key.
2. No two Applications share a name, for example after copying an ApplicationSet.
3. Each Application's chart renders with its values, and kubeconform accepts the result.

`argocd --core` needs a cluster with Argo CD's CRDs, settings, redis and repo-server in the
current kubeconfig context. .github/workflows/argocd-check.yml makes a throwaway kind
cluster for that. Don't point this at a real cluster.

What it doesn't check:
- ApplicationSets that use a generator needing live access (Git, SCM, cluster). They may
  fail or give different results here. This repo only uses list generators.
- The chart version in zot. CI can't reach zot, so those charts are rendered from their
  copy in wq_practical_book/helm/, whatever version the Application asks for.
- Values keys the chart doesn't use. Helm ignores them, unless the chart has a
  values.schema.json that forbids them.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFESTS = REPO_ROOT / "wq_practical_book" / "argocd"
CHARTS = REPO_ROOT / "wq_practical_book" / "helm"
THIS_REPO = "https://github.com/Tsuweiquan/WQ-Learn-Book"

# The same image and CRD schemas as helm-lint.yml.
KUBECONFORM_IMAGE = "ghcr.io/yannh/kubeconform:v0.8.0"
CRD_SCHEMAS = (
    "https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/"
    "{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json"
)

# The spec.source.helm fields this script renders. Any other field fails the check, because
# ignoring it would check something different from what Argo CD deploys.
SUPPORTED_HELM_FIELDS = {"releaseName", "valueFiles", "valuesObject"}


class CheckError(Exception):
    """A problem to report against the manifest being checked."""


def run(*command, stdin=None):
    result = subprocess.run(command, input=stdin, text=True, capture_output=True)
    if result.returncode != 0:
        output = (result.stdout + result.stderr).strip()
        raise CheckError(f"`{' '.join(command[:3])}` failed:\n{output}")
    return result.stdout


def is_this_repo(url):
    return url.lower().removesuffix(".git") == THIS_REPO.lower()


def generate(manifest):
    """The Applications that Argo CD would create from an ApplicationSet file."""
    output = json.loads(run("argocd", "appset", "generate", "--core", "-o", "json", str(manifest)))
    # The CLI prints a list, but a single Application on its own, and null for none.
    applications = output if isinstance(output, list) else [output] if output else []
    if not applications:
        raise CheckError("this ApplicationSet doesn't generate any Applications")
    return applications


def find_chart(source, workdir):
    """The source's chart folder, or None if the source is a folder of plain manifests."""
    url = source["repoURL"]

    if source.get("chart") and url.startswith("https://"):
        name = source["chart"]
        run("helm", "pull", name, "--repo", url, "--version", source["targetRevision"],
            "--untar", "--untardir", str(workdir))
        return workdir / name

    if url.startswith("oci://"):
        chart = CHARTS / url.rstrip("/").rsplit("/", 1)[-1]
        if not (chart / "Chart.yaml").is_file():
            raise CheckError(f"CI can't reach {url}, and there's no copy of it at {chart.relative_to(REPO_ROOT)}")
        return chart

    if is_this_repo(url) and source.get("path"):
        folder = REPO_ROOT / source["path"]
        if not folder.is_dir():
            raise CheckError(f"the folder {source['path']} doesn't exist")
        return folder if (folder / "Chart.yaml").is_file() else None

    raise CheckError(f"this check doesn't know how to render a source from {url}")


def find_values_file(value_file, chart, refs):
    if value_file.startswith("$"):
        # $name/path: a path from the root of the source that has `ref: name`.
        ref, _, path = value_file[1:].partition("/")
        if ref not in refs:
            raise CheckError(f"{value_file}: no source has `ref: {ref}`")
        if not is_this_repo(refs[ref]["repoURL"]):
            raise CheckError(f"{value_file}: this check can only read values files from this repo")
        found = REPO_ROOT / path
    else:
        found = chart / value_file
    if not found.is_file():
        raise CheckError(f"the values file {value_file} doesn't exist")
    return found


def check_source(application, source, refs, workdir):
    name = application["metadata"]["name"]
    chart = find_chart(source, workdir)
    if chart is None:
        print(f"{name}: {source['path']} has no chart to render")
        return

    helm = source.get("helm") or {}
    unsupported = sorted(set(helm) - SUPPORTED_HELM_FIELDS)
    if unsupported:
        raise CheckError(f"this check doesn't support these helm fields yet: {', '.join(unsupported)}")

    # Later files win in Helm, so valuesObject goes last, as in Argo CD.
    values = [find_values_file(value_file, chart, refs) for value_file in helm.get("valueFiles") or []]
    if helm.get("valuesObject"):
        values_object = workdir / "values-object.json"
        values_object.write_text(json.dumps(helm["valuesObject"]))
        values.append(values_object)

    manifests = run(
        "helm", "template", helm.get("releaseName") or name, str(chart),
        "--namespace", application["spec"]["destination"]["namespace"],
        *(argument for path in values for argument in ("--values", str(path))),
    )
    summary = run(
        "docker", "run", "--rm", "-i", KUBECONFORM_IMAGE, "-strict", "-summary", "-output", "text",
        "-schema-location", "default", "-schema-location", CRD_SCHEMAS,
        stdin=manifests,
    )
    print(f"{name}: {chart.name} chart rendered. {summary.strip()}")


def check_application(application):
    spec = application["spec"]
    # Argo CD ignores `source` when `sources` is set.
    sources = spec.get("sources") or [spec["source"]]
    refs = {source["ref"]: source for source in sources if source.get("ref")}
    for source in sources:
        if source.get("ref") and not source.get("path"):
            continue  # only there to provide values files
        with tempfile.TemporaryDirectory() as workdir:
            check_source(application, source, refs, Path(workdir))


def main():
    problems = 0

    def report(manifest, message):
        nonlocal problems
        problems += 1
        # GitHub shows ::error lines on the PR. They need these characters escaped.
        escaped = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        print(f"::error file={manifest.relative_to(REPO_ROOT)}::{escaped}")

    applications = []  # (the file it comes from, the Application)
    for manifest in sorted(p for p in MANIFESTS.rglob("*") if p.suffix in {".yaml", ".yml"}):
        documents = [d for d in yaml.safe_load_all(manifest.read_text()) if d]
        kinds = [document.get("kind") for document in documents]
        if "ApplicationSet" in kinds:
            try:
                if len(documents) > 1:
                    raise CheckError("keep each ApplicationSet in its own file, so `argocd appset generate` can read it")
                applications += [(manifest, application) for application in generate(manifest)]
            except CheckError as error:
                report(manifest, str(error))
        else:
            applications += [(manifest, d) for d in documents if d.get("kind") == "Application"]

    first_seen = {}
    for manifest, application in applications:
        name = application["metadata"]["name"]
        if name in first_seen:
            other = first_seen[name].relative_to(REPO_ROOT)
            report(manifest, f"the Application {name} is already created by {other}")
        else:
            first_seen[name] = manifest
        try:
            check_application(application)
        except CheckError as error:
            report(manifest, f"{name}: {error}")

    print(f"{len(applications)} Applications checked, {problems} problem(s) found")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
