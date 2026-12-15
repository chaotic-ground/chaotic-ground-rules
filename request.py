#!/usr/bin/env python3
"""README.md의 9. 저장소 추가를 처리합니다. 이슈 본문에서 저장소를 찾아 조직에 포크합니다.

환경 변수:
  CHAOTIC_TOKEN  조직에 저장소를 만들 수 있는 토큰
  ISSUE_BODY     이슈 양식으로 만든 이슈 본문
  GITHUB_OUTPUT  결과(result, message)를 적을 파일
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
        return output("rejected", "저장소 주소를 찾지 못했습니다. `https://github.com/owner/name` 형식으로 새 이슈를 열어 주세요.")
    repo = get(f"/repos/{name}")
    if not repo:
        return output("rejected", f"`{name}` 저장소를 찾지 못했습니다. 공개 저장소만 받습니다.")
    if repo["owner"]["login"].lower() == ORG:
        return output("rejected", f"{repo['html_url']} 는 이미 조직 저장소입니다.")
    if repo.get("private"):
        return output("rejected", "공개 저장소만 받습니다.")

    root = root_of(repo)
    for org_repo in get_all(f"/orgs/{ORG}/repos", type="all"):
        if org_repo["name"].lower() == repo["name"].lower():
            return output("rejected", f"조직에 이름이 같은 저장소 {org_repo['html_url']} 가 이미 있습니다.")
        if root_of(get(f"/repos/{org_repo['full_name']}")) == root:
            return output("rejected", f"같은 포크 네트워크의 {org_repo['html_url']} 가 이미 조직에 있습니다.")

    try:
        fork, _ = api("POST", f"/repos/{name}/forks",
                      {"organization": ORG, "default_branch_only": True})
    except urllib.error.HTTPError as e:
        print(e.read().decode())
        return output("failed", f"포크하지 못했습니다 (HTTP {e.code}). 다시 열지 말고 그대로 두면 관리자가 확인합니다.")
    if not fork or fork["owner"]["login"].lower() != ORG:
        return output("failed", "포크 결과를 확인하지 못했습니다. 관리자가 확인합니다.")
    for _ in range(30):  # 포크는 비동기라 잠시 기다립니다.
        if get(f"/repos/{fork['full_name']}"):
            break
        time.sleep(10)
    output("forked", f"{fork['html_url']} 를 만들었습니다. 곧 챔피언 선출이 돌아가 기본 브랜치가 챔피언을 따라갑니다. "
                     "사람이 검토하지 않으니 본인 책임하에 쓰세요.")


if __name__ == "__main__":
    main()
