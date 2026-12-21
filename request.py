#!/usr/bin/env python3
"""Handle 9. Adding a repository in README.md.

If the issue names an existing repository (owner/name or a URL), copy it into the org. The copy is a new
repository, not a fork, so the org repository is the original of its own network.
If the issue names only a repository name, create an org repository with that name from the github-template
repository and give the person who opened the issue Write access to it.

Environment variables:
  CHAOTIC_TOKEN  token that can create repositories in the org
  ISSUE_BODY     body of the issue opened from the issue form
  ISSUE_AUTHOR   login of the user who opened the issue
  GITHUB_OUTPUT  file to write the result (result, message, title) to
"""

import base64
import os
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

from chaotic import API, ORG, TOKEN, api, get, get_all

REPO_RE = re.compile(r"(?:https?://github\.com/)?([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?$")
NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,100}")
TEMPLATE = "github-template"


def output(result, message):
    print(message)
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as f:
        f.write(f"result={result}\n")
        f.write(f"message<<__EOF__\n{message}\n__EOF__\n")


def requested_repo(body):
    """Return ("copy", "owner/name"), ("new", "name") or (None, None)."""
    for line in body.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = REPO_RE.fullmatch(line)
        if m:
            return "copy", f"{m.group(1)}/{m.group(2)}"
        if NAME_RE.fullmatch(line) and line not in (".", ".."):
            return "new", line
    return None, None


def same_name_in_org(name):
    for org_repo in get_all(f"/orgs/{ORG}/repos", type="all"):
        if org_repo["name"].lower() == name.lower():
            return org_repo
    return None


def is_owner(login, owner):
    if not login:
        return False
    if owner["type"] == "User":
        return login.lower() == owner["login"].lower()
    # Admin rights in another org can't be read with our token; public membership is the closest check.
    # api() hides 404, but here 204 means a member and 404 means not one.
    req = urllib.request.Request(f"{API}/orgs/{owner['login']}/public_members/{login}",
                                 headers={"Authorization": f"Bearer {TOKEN}"})
    try:
        with urllib.request.urlopen(req) as res:
            return res.status == 204
    except urllib.error.HTTPError:
        return False


def main():
    kind, name = requested_repo(os.environ.get("ISSUE_BODY") or "")
    if name:
        # Every issue from the form has the same title, so name the repository in it.
        with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as f:
            f.write(f"title=Repository request: {name}\n")
    if kind == "new":
        return create_new(name, os.environ.get("ISSUE_AUTHOR") or "")
    if not name:
        return output("rejected", "No repository found. Please open a new issue with `https://github.com/owner/name` "
                                  "to copy a repository, or just a name to create a new one.")
    repo = get(f"/repos/{name}")
    if not repo:
        return output("rejected", f"Repository `{name}` was not found. Only public repositories are accepted.")
    if repo["owner"]["login"].lower() == ORG:
        return output("rejected", f"{repo['html_url']} is already an org repository.")
    if repo.get("private"):
        return output("rejected", "Only public repositories are accepted.")
    author = os.environ.get("ISSUE_AUTHOR") or ""
    if not is_owner(author, repo["owner"]):
        return output("rejected", f"Only the owner of `{name}` can request it: the user who owns it, "
                                  "or a public member of the organization that owns it.")

    existing = same_name_in_org(repo["name"])
    if existing:
        return output("rejected", f"The org already has a repository with the same name: {existing['html_url']}")

    try:
        created, _ = api("POST", f"/orgs/{ORG}/repos", {
            "name": repo["name"],
            "description": repo.get("description") or "",
            "homepage": repo.get("homepage") or "",
        })
    except urllib.error.HTTPError as e:
        print(e.read().decode())
        return output("failed", f"Could not create the repository (HTTP {e.code}). Please leave this issue open; an admin will look into it.")

    try:
        copy(repo, created)
    except subprocess.CalledProcessError:
        api("DELETE", f"/repos/{created['full_name']}")
        return output("failed", "Could not copy the repository. Please leave this issue open; an admin will look into it.")
    output("copied", f"Created {created['html_url']} from {repo['html_url']}. "
                     "No person reviews this, so use it at your own risk.")


def create_new(name, author):
    """Create an org repository from the template and give the requester Write so they can push."""
    if not author:
        return output("rejected", "Could not tell who opened this issue.")
    existing = same_name_in_org(name)
    if existing:
        return output("rejected", f"The org already has a repository with the same name: {existing['html_url']}")
    try:
        created, _ = api("POST", f"/repos/{ORG}/{TEMPLATE}/generate", {"owner": ORG, "name": name})
    except urllib.error.HTTPError as e:
        print(e.read().decode())
        created = None
    if not created:
        return output("failed", f"Could not create the repository from {TEMPLATE}. Please leave this issue open; an admin will look into it.")
    try:
        personalize(created)
    except (subprocess.CalledProcessError, TimeoutError):
        api("DELETE", f"/repos/{created['full_name']}")
        return output("failed", f"Could not set up the repository created from {TEMPLATE}. "
                                "Please leave this issue open; an admin will look into it.")
    try:
        api("PUT", f"/repos/{created['full_name']}/collaborators/{author}", {"permission": "push"})
    except urllib.error.HTTPError as e:
        print(e.read().decode())
        api("DELETE", f"/repos/{created['full_name']}")
        return output("failed", f"Could not give @{author} access to the new repository (HTTP {e.code}). "
                                "Please leave this issue open; an admin will look into it.")
    output("created", f"Created {created['html_url']} from https://github.com/{ORG}/{TEMPLATE} and invited @{author} "
                      "with Write access. Accept the invitation, then follow the remaining steps in "
                      f"https://github.com/{ORG}/{TEMPLATE}#starting-a-new-repository. "
                      "The usual rules apply from then on: K commits within N (3 commits in 3 months by default) "
                      "make you a maintainer. No person reviews this, so use it at your own risk.")


def personalize(created):
    """Replace the template's name with the new one; drop is_template, its ruleset import and its README."""
    name = created["name"]
    for _ in range(30):
        if get(f"/repos/{created['full_name']}/commits", per_page=1):
            break
        time.sleep(2)
    else:
        raise TimeoutError(created["full_name"])
    auth = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
    with tempfile.TemporaryDirectory() as d:
        header = ["-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {auth}"]
        git = ["git", "-C", d, *header, "-c", "user.name=github-actions[bot]",
               "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
        subprocess.run(["git", *header, "clone", "--depth", "1", created["clone_url"], d], check=True)
        files = subprocess.run(["git", "-C", d, "ls-files", "-z"], check=True, capture_output=True).stdout
        for path in files.decode().split("\0"):
            path = os.path.join(d, path)
            if not os.path.isfile(path):
                continue
            with open(path, encoding="utf-8") as f:
                text = f.read()
            new = text.replace(TEMPLATE, name)
            new = re.sub(r"(?m)^ *is_template *= *true\n", "", new)
            new = re.sub(r'(?m)^( *description *= *)".*"$', r'\1""', new) if path.endswith(".tf") else new
            if new != text:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new)
        ruleset_import = os.path.join(d, ".tf", "ruleset-import.tf")
        if os.path.exists(ruleset_import):
            os.remove(ruleset_import)
        with open(os.path.join(d, "README.md"), "w", encoding="utf-8") as f:
            f.write(f"# {name}\n\nUse at your own risk.\n")
        subprocess.run(git + ["commit", "-qam", f"chore: set up {name} from {TEMPLATE}"], check=True)
        subprocess.run(git + ["push", "origin", "HEAD"], check=True)


def copy(repo, created):
    """Push the default branch and tags of repo into the empty created repository."""
    auth = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
    branch = repo["default_branch"]
    with tempfile.TemporaryDirectory() as d:
        git = ["git", "-C", d, "-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {auth}"]
        subprocess.run(["git", "clone", "--bare", "--single-branch", "--branch", branch, repo["clone_url"], d], check=True)
        subprocess.run(git + ["push", created["clone_url"], f"refs/heads/{branch}:refs/heads/{branch}"], check=True)
        subprocess.run(git + ["push", created["clone_url"], "--tags"], check=True)


if __name__ == "__main__":
    main()
