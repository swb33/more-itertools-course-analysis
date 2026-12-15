"""采集完整的固定提交历史，以及明确标注边界的 GitHub 社区样本。"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

from .common import ROOT, config, git, now, read_json, run, write_json


def parse_git_log(text: str) -> list[dict]:
    rows = []
    for record in text.split("\x1e"):
        if not record.strip():
            continue
        fields = record.strip("\r\n").split("\x1f", 6)
        if len(fields) != 7:
            raise ValueError("Git 日志字段数不正确，拒绝静默丢弃记录")
        oid, author, email, authored_at, committed_at, parents, subject = fields
        rows.append(dict(sha=oid, author=author, author_email=email.lower(),
                         authored_at=authored_at, committed_at=committed_at,
                         parents=parents.split(), subject=subject))
    return rows


def collect_git(repo: Path, pin: str) -> dict:
    if not (repo / ".git").exists():
        repo.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "-c", "http.sslBackend=openssl", "clone", config()["clone_url"], str(repo)])
    actual = git(repo, "rev-parse", pin).strip()
    if actual != pin:
        raise ValueError("源代码提交必须使用完整 SHA")
    # 仅操作本项目下载的第三方副本；不触碰用户已有课堂文件。
    if git(repo, "status", "--porcelain").strip():
        raise ValueError("上游副本有改动，请保留改动并提供一个干净副本")
    if git(repo, "rev-parse", "HEAD").strip() != pin:
        git(repo, "checkout", "--detach", pin)
    fmt = "%x1e%H%x1f%aN%x1f%aE%x1f%aI%x1f%cI%x1f%P%x1f%s"
    commits = parse_git_log(git(repo, "log", pin, "--encoding=UTF-8", "--format=" + fmt))
    churn = Counter()
    for line in git(repo, "log", pin, "--format=", "--numstat").splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            churn[parts[2]] += int(parts[0]) + int(parts[1])
    tags = git(repo, "tag", "--merged", pin, "--sort=-version:refname").splitlines()
    return {"collected_at": now(), "commit": pin, "scope": "指定提交及其全部祖先，每个 SHA 只计一次",
            "commits": commits, "file_churn": dict(churn), "tags": tags,
            "commit_object": git(repo, "cat-file", "-p", pin)}


class GitHubClient:
    def __init__(self, cache: Path, refresh: bool = False, offline: bool = False):
        self.cache = cache
        self.refresh = refresh
        self.offline = offline

    def get(self, endpoint: str, name: str):
        path = self.cache / (name + ".json")
        if path.exists() and (self.offline or not self.refresh):
            return read_json(path)
        if self.offline:
            raise FileNotFoundError(f"离线缓存不存在: {path}")
        url = "https://api.github.com/repos/" + endpoint
        headers = {"User-Agent": "DLUT-OSS-Personal-Study/1.0",
                   "Accept": "application/vnd.github+json"}
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = "Bearer " + token
        for attempt in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=40) as response:
                    payload = json.load(response)
                    envelope = {"url": url, "collected_at": now(), "data": payload,
                                "has_next_page": 'rel="next"' in response.headers.get("Link", ""),
                                "rate_limit_remaining": response.headers.get("X-RateLimit-Remaining")}
                write_json(path, envelope)
                return envelope
            except urllib.error.HTTPError as error:
                if error.code in (403, 429):
                    raise RuntimeError("GitHub 限流；保留已有缓存，稍后重试或设置 GITHUB_TOKEN") from error
                if error.code < 500 or attempt == 2:
                    raise
            except (urllib.error.URLError, TimeoutError):
                if attempt == 2:
                    raise
            time.sleep(attempt + 1)


def collect_github(client: GitHubClient, cfg: dict) -> dict:
    repo = cfg["repository"]
    metadata = client.get(repo, "repository")
    rows, pages = [], []
    for page in range(1, cfg["github_pages"] + 1):
        response = client.get(f"{repo}/issues?state=all&sort=created&direction=desc&per_page={cfg['github_per_page']}&page={page}",
                              f"issues_page_{page}")
        rows.extend(response["data"])
        pages.append({k: response[k] for k in ("url", "collected_at", "has_next_page")})
        if not response["has_next_page"]:
            break
    unique = {r["number"]: r for r in rows}
    if len(unique) != len(rows):
        # 页面移动可能产生重复；保留去重后的统计并报告差值。
        duplicate_count = len(rows) - len(unique)
    else:
        duplicate_count = 0
    issues, prs = [], []
    for item in unique.values():
        row = {k: item.get(k) for k in ("number", "title", "state", "created_at", "updated_at", "closed_at", "html_url", "comments")}
        row["author"] = (item.get("user") or {}).get("login", "unknown")
        row["labels"] = [label["name"] for label in item.get("labels", [])]
        (prs if "pull_request" in item else issues).append(row)
    releases = client.get(f"{repo}/releases?per_page=100", "releases")
    return {"repository": metadata["data"], "collected_at": metadata["collected_at"],
            "issues": issues, "pull_requests": prs, "releases": releases["data"],
            "sample": {"method": "按创建时间倒序，GitHub issues 接口同时返回 Issue 和 PR，再分离",
                       "pages": pages, "duplicate_count": duplicate_count,
                       "truncated": bool(pages[-1]["has_next_page"]),
                       "releases_truncated": releases["has_next_page"],
                       "oldest_created_at": min((r["created_at"] for r in unique.values()), default=None),
                       "newest_created_at": max((r["created_at"] for r in unique.values()), default=None)}}


def collect(refresh: bool = False, offline: bool = False) -> dict:
    cfg = config()
    raw = ROOT / "data" / "raw"
    git_path = raw / "git_history.json"
    if offline:
        history = read_json(git_path)
    else:
        history = collect_git(ROOT / cfg["upstream_dir"], cfg["source_commit"])
        write_json(git_path, history)
    if history["commit"] != cfg["source_commit"]:
        raise ValueError("缓存提交与 config.json 不一致")
    community = collect_github(GitHubClient(raw / "github", refresh, offline), cfg)
    write_json(raw / "community.json", community)
    return {"git": history, "community": community}
