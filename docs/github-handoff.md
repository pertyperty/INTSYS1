# Contribute code and knowledge sources to GitHub

Use a feature branch in **pertyperty/INTSYS1** and open a pull request into `main`. The earlier RAG, mode-control, and presentation updates are already merged for this revision; do not reapply their old patches. The source-inclusion update starts from `main` commit `3c4d37f` and tracks the knowledge inputs under `backend/source-downloads/` alongside the application.

## Start from the current repository

For a new checkout:

```bash
git clone https://github.com/pertyperty/INTSYS1.git
cd INTSYS1
```

For an existing checkout, enter its repository root. Preserve unrelated local work before updating. In an older checkout that ignored the source folder, save a separate copy of any edited workbook or source files before pulling the first revision that tracks them.

```bash
git status --short
git switch main
git pull --ff-only origin main
git switch -c sandig/include-project-sources
```

Run each command only after the previous one succeeds. If the working tree has unrelated changes, preserve them or use a separate clean checkout. If `--ff-only` refuses divergent history, or the branch name already exists, inspect the existing work with the group maintainer before continuing. Do not reset or force-push to discard it.

If preparing the initial source-inclusion update from the delivered patch, save **`INTSYS1_Track_Knowledge_Sources.patch`** in Downloads and apply it before staging. It updates the ignore/setup/documentation files; it does **not** carry the PDF, XLSX, map, or other knowledge-file contents. Keep the complete supplied source folder already extracted at `backend/source-downloads/` so it can be committed with the patch changes.

macOS:

```bash
git apply --check "$HOME/Downloads/INTSYS1_Track_Knowledge_Sources.patch"
git apply "$HOME/Downloads/INTSYS1_Track_Knowledge_Sources.patch"
```

Windows PowerShell:

```powershell
git apply --check "$env:USERPROFILE\Downloads\INTSYS1_Track_Knowledge_Sources.patch"
git apply "$env:USERPROFILE\Downloads\INTSYS1_Track_Knowledge_Sources.patch"
```

Stop if the check fails; do not force the patch or apply it twice. After this update is merged, teammates obtain both the instructions and source files by cloning or pulling, without applying this patch or extracting a separate pack.

## Include a consistent set of source inputs

Keep the intended PDFs, XLSX, maps, manifest, reviewed page-text sidecars, and provenance records under `backend/source-downloads/`. Preserve original publisher attribution, file markings, historical dates, and provisional worksheet status. A replacement PDF must have its matching manifest checksum and page text; do not combine a new original with an old sidecar.

The source directory is tracked. Generated vectors/indexes, `.env` files, local databases/sessions, model weights, `vendor/`, and `node_modules/` remain outside Git. The application still serves originals through its local asset routes, not `main/public/`.

Run setup, indexing, and doctor as appropriate from the [README](../README.md). Verify a quotation in its cited original PDF and a worksheet row before describing the update as ready. Source changes received through Git also require a local index rebuild.

## Review, commit, and open the pull request

Stage only the intended files. For the source-inclusion and setup-documentation change, the paths are:

```bash
git add .gitignore .gitattributes README.md backend/source-downloads/ docs/ scripts/setup.py
git diff --cached --check
git diff --cached --stat
git diff --cached --name-only
git ls-files backend/source-downloads/
```

Review that list before committing. It should include the intended knowledge files and documentation, with no runtime credentials or generated state. If other documentation work is present, stage the individual intended files instead of the entire `docs/` folder.

```bash
git commit -m "Include knowledge sources and simplify setup"
git push -u origin sandig/include-project-sources
```

On GitHub, open **Pull requests → New pull request**, use base **`main`** and compare **`sandig/include-project-sources`**, then review the source additions, setup changes, and checks with the group. Record the validation actually completed. Merge through the repository's normal review workflow. GitHub assigns the new PR number and commit hash; copying an old merge message does not create merge history.

## Teammates after the merge

Clone the repository or pull the merged `main` revision. Confirm that `backend/source-downloads/manifest.json` and the canonical workbook are present; a separate knowledge ZIP is not required. Open the entire repository in VS Code, open Ollama, and follow setup, doctor, and start in the [README](../README.md). Each machine installs its own dependencies, downloads the models, creates local credentials, and builds its own index.

A downloaded repository ZIP is useful for an offline source snapshot, but it has no `.git` history. Use a real clone for future pull requests and source updates.
