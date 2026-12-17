# AquaSentinel-AI

## First milestone

Agree on who will use the first demo, what input they provide and what result they should see. Record one example with synthetic data in a GitHub issue before choosing the stack.

## Join the project

Accept the GitHub invitation to get push access. Open a terminal in Codex, Antigravity or your editor and run these commands once.

```sh
git clone https://github.com/RAJTECH01/AquaSentinel-AI.git
cd AquaSentinel-AI
```

Open the cloned folder in your editor. The repository currently contains project setup only.

## Pick up a task

1. Claim one issue and agree on a testable result. Check who else is changing the same files.
2. Start from a clean working tree. Replace `demo-example` with a short task name.

```sh
git switch main
git pull --ff-only
git switch -c feature/demo-example
```

3. Make and test the change. Review `git status` and stage only the intended files. For example, for a README edit run the following.

```sh
git add README.md
git diff --cached
git commit -m "Document the demo example"
git push -u origin HEAD
```

4. Open a pull request into `main`. Link the issue, describe how to test it and ask a teammate to review before merging.

This repository is public. Keep credentials, private datasets and personal information out of commits, issues and screenshots.
