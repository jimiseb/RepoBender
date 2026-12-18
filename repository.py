"""Git snapshots and a parent-before-child lane layout for RepoBender."""

import heapq
import json
import os
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path


class GitError(RuntimeError):
    pass


def git(folder, *args, optional=False, timeout=120):
    try:
        result = subprocess.run(
            ["git", "-C", str(folder), "-c", "i18n.logOutputEncoding=UTF-8", *args],
            capture_output=True, encoding="utf-8", errors="replace", timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except FileNotFoundError as exc:
        raise GitError("Git was not found. Install Git and put it on PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise GitError(f"Git {args[0]} timed out after {timeout} seconds.") from exc
    if result.returncode and not optional:
        raise GitError(result.stderr.strip() or f"Git {args[0]} failed.")
    return None if result.returncode else result.stdout


@dataclass
class Commit:
    sha: str
    parents: list[str]
    author: str
    date: str
    subject: str


@dataclass
class Snapshot:
    folder: str
    name: str
    commits: list[Commit]
    refs: dict[str, str]
    head: str | None
    branch: str | None
    upstream: str | None
    trunk: str | None
    ahead: int | None
    behind: int | None
    pending: list[str]
    remote_state: str

    def save(self, path):
        with open(path, "w", encoding="utf-8") as out:
            json.dump({"version": 1, **asdict(self)}, out, ensure_ascii=False, indent=2)
            out.write("\n")

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as source:
            data = json.load(source)
        if not isinstance(data, dict) or data.pop("version", None) != 1:
            raise ValueError("Unsupported .repo-bend file format.")
        data["commits"] = [Commit(**commit) for commit in data["commits"]]
        return cls(**data)


def short_ref(ref):
    return ref.removeprefix("refs/heads/").removeprefix("refs/remotes/")


def ancestors(commits, tips):
    seen = set()
    pending = list(tips)
    while pending:
        sha = pending.pop()
        if sha in commits and sha not in seen:
            seen.add(sha)
            pending.extend(commits[sha].parents)
    return seen


def scan(folder, refresh=True):
    root = Path(git(folder, "rev-parse", "--show-toplevel").rstrip("\r\n"))
    remotes = git(root, "remote").splitlines()
    if remotes and refresh:
        try:
            git(root, "fetch", "--all", "--prune", "--no-prune-tags", "--no-recurse-submodules")
            remote_state = "Remote-tracking refs refreshed"
        except GitError:
            remote_state = "Fetch failed; showing available remote-tracking refs (may be stale)"
    elif remotes:
        remote_state = "Cached remote-tracking refs (fetch not requested)"
    else:
        remote_state = "No remotes configured"

    rows = git(root, "for-each-ref", "--format=%(refname)%00%(objectname)%00%(symref)%00%(upstream)",
               "refs/heads", "refs/remotes").splitlines()
    refs, symrefs, upstreams = {}, {}, {}
    for row in rows:
        ref, sha, target, upstream = row.split("\0")
        if target:
            symrefs[ref] = target
        else:
            refs[ref] = sha
        if upstream:
            upstreams[ref] = upstream

    head = git(root, "rev-parse", "--verify", "HEAD", optional=True)
    head = head.strip() if head else None
    branch = git(root, "symbolic-ref", "--quiet", "HEAD", optional=True)
    branch = branch.strip() if branch else None
    upstream = upstreams.get(branch)
    ordered_remotes = sorted(remotes, key=lambda name: (name != "origin", name))
    trunk_candidates = []
    for remote in ordered_remotes:
        prefix = f"refs/remotes/{remote}/"
        trunk_candidates.extend((symrefs.get(prefix + "HEAD"), prefix + "main", prefix + "master"))
    trunk_candidates.extend(("refs/heads/main", "refs/heads/master", branch, *refs))
    trunk = next((ref for ref in trunk_candidates if ref in refs), None)

    raw = git(root, "log", "--all", "--date-order", "-z", "--format=%H%x00%P%x00%an%x00%as%x00%s",
              *([head] if head else []), "--")
    fields = raw[:-1].split("\0") if raw else []
    commits = [Commit(sha, parents.split(), author, date, subject)
               for sha, parents, author, date, subject in zip(*(iter(fields),) * 5, strict=True)]
    # Git lists children first; history is drawn in the opposite direction.
    commits.reverse()
    by_sha = {commit.sha: commit for commit in commits}
    remote_history = ancestors(by_sha, (sha for ref, sha in refs.items() if ref.startswith("refs/remotes/")))
    local_history = ancestors(by_sha, [head, *(sha for ref, sha in refs.items() if ref.startswith("refs/heads/"))])
    ahead = behind = None
    if head and upstream in refs:
        head_history = ancestors(by_sha, [head])
        upstream_history = ancestors(by_sha, [refs[upstream]])
        ahead = len(head_history - upstream_history)
        behind = len(upstream_history - head_history)

    return Snapshot(str(root), root.name or "repository", commits, refs, head, branch, upstream, trunk,
                    ahead, behind, sorted(local_history - remote_history), remote_state)


@dataclass
class Layout:
    lanes: dict[str, int]
    forks: dict[str, str]


def lane_layout(snapshot):
    commits = snapshot.commits
    indexes = {commit.sha: i for i, commit in enumerate(commits)}
    children = {}
    for i, commit in enumerate(commits):
        for parent in commit.parents[1:]:
            children[parent] = max(i, children.get(parent, i))

    names = {}
    for ref, sha in sorted(snapshot.refs.items()):
        names.setdefault(sha, short_ref(ref))
    trunk_tip = snapshot.refs.get(snapshot.trunk, snapshot.head)
    tips = [trunk_tip, *sorted(names, key=lambda sha: indexes.get(sha, -1), reverse=True),
            *(commit.sha for commit in reversed(commits))]
    claimed, intervals, lanes, forks = set(), [], {}, {}
    for i, tip in enumerate(tips):
        chain = []
        sha = tip
        while sha in indexes and sha not in claimed:
            chain.append(sha)
            claimed.add(sha)
            parents = commits[indexes[sha]].parents
            sha = parents[0] if parents else None
        if not chain:
            continue
        if i == 0:
            lanes.update(dict.fromkeys(chain, 0))
        else:
            base = indexes.get(sha, indexes[chain[-1]])
            end = max(indexes[tip], max(children.get(member, -1) for member in chain))
            intervals.append((base, end, chain))
            if sha in indexes and tip in names:
                forks[chain[-1]] = names[tip]

    active, free = [], []
    next_lane = 1 if lanes else 0
    for start, end, chain in sorted(intervals):
        while active and active[0][0] < start:
            _, lane = heapq.heappop(active)
            heapq.heappush(free, lane)
        if free:
            lane = heapq.heappop(free)
        else:
            lane = next_lane
            next_lane += 1
        lanes.update(dict.fromkeys(chain, lane))
        heapq.heappush(active, (end, lane))
    return Layout(lanes, forks)
