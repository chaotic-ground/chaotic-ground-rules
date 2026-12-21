# chaotic-ground-rules

These are the rules chaotic-ground uses to pick a champion and maintainers from a fork network mechanically. No person makes the call, so anything can change at any time. Use at your own risk.

Every repository in the chaotic-ground organization is managed. Per-repository settings can be overridden in [`chaotic.yaml`](chaotic.yaml).

## Terms

- **Fork network**: the set of repositories GitHub links together: one original repository, its forks, and their forks. The original is treated as just another repository in the network, with no special standing.
- **Champion**: the repository in a fork network that the rules currently pick as the one to trust and follow.
- **Org repository**: a repository in the chaotic-ground organization. Each org repository is one project, and the champion is picked from the fork network it belongs to.
- **N**: the activity window. Defaults to 3 months.
- **K**: the minimum number of commits needed to become a maintainer. Defaults to 3.
- **S**: the minimum number of stars a repository other than the org repository needs to be a candidate. Defaults to 10.

## 1. Candidates

A repository in the fork network is a candidate if all of the following hold:

- It is not archived.
- Its default branch has a commit within the last N.
- It has at least S stars. The org repository itself is exempt, so it can stay a candidate however few stars it has.

A repository can be a candidate even if its license differs from the original's.

## 2. Election

The candidate with the most stars is the champion. On a tie, the one whose default branch has the more recent last commit wins.

## 3. Replacement

When the current champion stops being a candidate, that is, when it is archived, its default branch has had no commits for N, or it has fallen below S stars, a new champion is elected under rule 2. As long as it stays a candidate it is not replaced, even if the star ranking changes. If there are no candidates at all, the champion, the default branch and maintainer permissions are all left as they are, and a new election runs once a candidate appears.

## 4. Org repository

The org repository's default branch follows the champion's default branch. Because the default branch is mirrored as is, the current champion and the time it was elected are recorded in this repository's [`champions.json`](champions.json) instead of the README. When the champion is not the org repository itself, it is also written in the org repository's description.

The org repository is itself part of the fork network, so if maintainers work directly in the org repository, it becomes the champion.

## 5. Maintainers

While the org repository itself is the champion, everyone who meets the following gets the Maintain role on the org repository. When another repository is the champion, its committers are not invited and the org repository has no maintainers.

- People with K or more commits on the org repository's default branch within the last N

Only commits linked to a GitHub account count.

This rule is re-applied on every check. Maintainers who no longer qualify are lowered to Write. An invitation not accepted within 7 days expires and is reconsidered on the next check.

## 6. Settings

The defaults for N and K are under `defaults` in [`chaotic.yaml`](chaotic.yaml). To change them for one repository, add it under `overrides` by name. Repositories not listed there are still managed with the defaults.

## 7. This repository

This repository is also in the organization, so it is managed too, and rule 5 applies to it the same way. People who actively commit here become maintainers and can change these rules.

## 8. Automation

[`.github/workflows/chaotic.yml`](.github/workflows/chaotic.yml) runs [`chaotic.py`](chaotic.py) daily to apply the rules above. It pushes to and changes permissions on org repositories, so it needs either the `CHAOTIC_APP_ID` and `CHAOTIC_APP_PRIVATE_KEY` secrets of a GitHub App installed on the organization, or a `CHAOTIC_TOKEN` secret holding a token created by an organization owner. Give the App Read and write access to Administration, Contents and Workflows, and install it on all repositories. A manual run from the Actions tab is a dry run by default: it only prints what it would do.

## 9. Adding a repository

Anyone can open a [repository request](../../issues/new?template=request.yml) issue. [`.github/workflows/request.yml`](.github/workflows/request.yml) then runs [`request.py`](request.py), which does one of the following and closes the issue. No person reviews it.

- **Copy**: if the issue names an existing repository (`owner/name` or its URL), its default branch and tags are copied into a new organization repository. The new repository is not a fork: it is the original of its own fork network, so it is its own champion until others fork it. Only the owner of a public repository can request a copy: the user who owns it, or a public member of the organization that owns it.
- **Create**: if the issue gives only a name, without an owner, an organization repository with that name is created from [github-template](https://github.com/chaotic-ground/github-template), which holds the shared CI set, and the person who opened the issue is invited with the Write role. The template's name is replaced with the new one; the rest of its setup is listed in its README. Anyone can request one. From then on rule 5 applies as usual, so the requester becomes a maintainer after K commits within N.

In the following cases it does nothing, and closes the issue with a comment giving the reason:

- The repository to copy can't be found or is private.
- The person who opened the issue is not the owner of the repository to copy, as described above.
- A repository with the same name is already in the organization.

Right after copying or creating, it runs the automation in rule 8. Repository ownership transfers are not accepted.
