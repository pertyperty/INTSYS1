# Contribute this revision to the shared GitHub repository

Your groupmate will invite you as a collaborator to **pertyperty/INTSYS1**. Accept the invitation in GitHub first. With write access, use a feature branch in that same repository and open a pull request into `main`.

The deliverables include a complete source ZIP and an incremental **`INTSYS1_RAG_Final.patch`** based on commit `208bfee040a7216697dbe3d1da0ee30701491935`. The patch is recommended for the shared repository because Git can merge these revisions with newer work instead of replacing every file with an older snapshot. The private knowledge ZIP stays on the demo computer and is excluded from Git.

## Apply the revision on a feature branch

Download the patch outside the cloned repository. These commands assume it is in the parent folder of the clone. Keep any existing uncommitted work in a separate checkout or commit it before applying the patch.

```bash
git clone https://github.com/pertyperty/INTSYS1.git
cd INTSYS1
git switch main
git pull --ff-only origin main
git switch -c sandig/rag-final-presentation
git apply --3way ../INTSYS1_RAG_Final.patch
git status --short
git diff --cached --stat
```

`git apply --3way` stages successfully merged changes. If Git reports conflicts, review and resolve them with your groupmate before committing; do not discard their newer work. Do not reinitialize the repository or force push to replace its history.

For local running, extract the separate private package into the repository root, merging its `backend/` folder with the existing directory. Confirm that `backend/source-downloads/manifest.json` exists. Run the setup and doctor commands from the [README](../README.md), then verify a quotation in its cited PDF and a workbook row.

Before committing, confirm the private folder is ignored and review the staged file list:

```bash
git check-ignore backend/source-downloads/manifest.json
git diff --cached --check
git diff --cached --name-only
git commit -m "Add exact-quote RAG, workbook lookups and hazard map viewing"
git push -u origin sandig/rag-final-presentation
```

The staged list must contain only source/configuration/documentation changes, with no confidential PDFs, completed workbook, extracted text, vector index, `.env`, model weights, `vendor/` or `node_modules/`. `git check-ignore` should print the manifest path. If the patch required conflict resolution, stage the resolved files before committing.

On GitHub:

1. Open **Pull requests → New pull request**.
2. Select base **`main`** and compare **`sandig/rag-final-presentation`**.
3. Explain the RAG/default-mode change and the completed validation. The repository includes a PR description template.
4. Review the file changes and GitHub Actions checks with your groupmate.
5. Choose **Create a merge commit** when the PR is ready and your repository permissions/rules allow it.

This delivery prepares the code and instructions. It does not accept an invitation, push a branch, create a remote PR or merge into your groupmate's repository automatically.

## What the merge line means

`Merge pull request #2 from pertyperty/sandig/curated-retrieval-modes` is a commit message created when GitHub merged pull request number 2 from that feature branch. `208bfee` is the abbreviated commit identifier. The relative time indicates when that commit was made.

A real pull request merged with **Create a merge commit** preserves the branch's commits and adds a merge point. GitHub displays that latest commit message at the top of the repository. Your new PR number and hash are assigned by GitHub; they will differ from the old example. Copying the old message would not create a real pull request or merge history.

Reference: [GitHub documentation on pull request merges](https://docs.github.com/en/pull-requests/reference/pull-request-merges).

## What the complete source ZIP is for

The source ZIP is a standalone snapshot for inspection, local setup or a separate new project. It does not contain `.git` history. For the shared repository, prefer the clone-and-patch workflow above. Keep the confidential knowledge pack separate in either workflow.
