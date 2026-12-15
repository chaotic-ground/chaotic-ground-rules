#!/usr/bin/env python3
"""Handle 9. Adding a repository in README.md: find the repository in the issue body and fork it into the org.

Environment variables:
  CHAOTIC_TOKEN  token that can create repositories in the org
  ISSUE_BODY     body of the issue opened from the issue form
  GITHUB_OUTPUT  file to write the result (result, message) to
"""

import os
import re
import time
import urllib.error

from chaotic import ORG, api, get, get_all

REPO_RE = re.compile(r"(?:https?://github\.com/)?([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?$")


def output(result, message):
    print(message)
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as f:
        f.write(f"result={result}\n")
        f.write(f"message<<__EOF__\n{message}\n__EOF__\n")


def requested_repo(body):
    for line in body.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = REPO_RE.fullmatch(line)
        if m:
            return f"{m.group(1)}/{m.group(2)}"
    return None


def root_of(repo):
    return repo["source"]["full_name"] if repo.get("fork") else repo["full_name"]


def main():
    name = requested_repo(os.environ.get("ISSUE_BODY") or "")
    if not name:
        return output("rejected", "No repository found. Please open a new issue in the form `https://github.com/owner/name`.")
    repo = get(f"/repos/{name}")
    if not repo:
        return output("rejected", f"Repository `{name}` was not found. Only public repositories are accepted.")
    if repo["owner"]["login"].lower() == ORG:
        return output("rejected", f"{repo['html_url']} is already an org repository.")
    if repo.get("private"):
        return output("rejected", "Only public repositories are accepted.")

    root = root_of(repo)
    for org_repo in get_all(f"/orgs/{ORG}/repos", type="all"):
        if org_repo["name"].lower() == repo["name"].lower():
            return output("rejected", f"The org already has a repository with the same name: {org_repo['html_url']}")
        if root_of(get(f"/repos/{org_repo['full_name']}")) == root:
            return output("rejected", f"The org already has a repository from the same fork network: {org_repo['html_url']}")

    try:
        fork, _ = api("POST", f"/repos/{name}/forks",
                      {"organization": ORG, "default_branch_only": True})
    except urllib.error.HTTPError as e:
        print(e.read().decode())
        return output("failed", f"Could not fork (HTTP {e.code}). Please leave this issue open; an admin will look into it.")
    if not fork or fork["owner"]["login"].lower() != ORG:
        return output("failed", "Could not confirm the fork. An admin will look into it.")
    for _ in range(30):  # Forking is asynchronous, so wait a little.
        if get(f"/repos/{fork['full_name']}"):
            break
        time.sleep(10)
    output("forked", f"Created {fork['html_url']}. A champion election runs shortly, and the default branch will follow the champion. "
                     "No person reviews this, so use it at your own risk.")


if __name__ == "__main__":
    main()
