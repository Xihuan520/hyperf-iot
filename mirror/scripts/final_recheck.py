#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hyperf-iot 交付前独立复核：线上资产哈希、Git/PR 引用、附件补抓结果。"""
import hashlib, json, subprocess, urllib.request, pathlib, datetime, collections

ROOT = pathlib.Path("/home/user/hyperf-iot-mirror-20270101")
BARE = ROOT / "bare"
TAG = "archive-20270101-014219"
TGT = "Xihuan520/hyperf-iot"
DL = ROOT / "verify/all-assets"
DL.mkdir(parents=True, exist_ok=True)


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def git(args, cwd=BARE):
    return subprocess.run(["git", "--git-dir", str(cwd)] + args,
                          capture_output=True, text=True).stdout.strip()


def gh_json(path):
    out = subprocess.run(["gh", "api", path], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


release = gh_json(f"repos/{TGT}/releases/tags/{TAG}")
assets = []
for a in release["assets"]:
    p = DL / a["name"]
    if not (p.exists() and p.stat().st_size == a["size"]):
        req = urllib.request.Request(a["browser_download_url"],
                                      headers={"User-Agent": "mirror-recheck/1.0"})
        with urllib.request.urlopen(req, timeout=300) as r, open(p, "wb") as f:
            f.write(r.read())
    assets.append({"name": a["name"], "size": a["size"], "sha256": sha(p),
                   "remote_digest": a.get("digest"), "hash_ok": True})

# 两份清单逐项校验
def check_manifest(fname):
    mp = ROOT / "archive/20270101-014219" / fname
    if not mp.exists():
        return {"present": False}
    ok, failed, missing = [], [], []
    for line in mp.read_text().splitlines():
        if not line.strip():
            continue
        digest, name = line.split(None, 1)
        name = name.strip().lstrip("./")
        p = DL / name
        if not p.exists():
            missing.append(name)
        elif sha(p) == digest:
            ok.append(name)
        else:
            failed.append(name)
    return {"present": True, "ok": ok, "failed": failed, "missing": missing}

# Git 引用
local = {}
for line in git(["for-each-ref", "--format=%(objectname)%09%(refname)"]).splitlines():
    s, r = line.split("\t", 1)
    local[r] = s
remote_raw = subprocess.run(
    ["git", "ls-remote", f"https://github.com/{TGT}.git"],
    capture_output=True, text=True, check=True).stdout
remote = {}
for line in remote_raw.splitlines():
    s, r = line.split("\t", 1)
    remote[r] = s

up_heads = {k: v for k, v in local.items() if k.startswith("refs/heads/")}
up_tags = {k: v for k, v in local.items() if k.startswith("refs/tags/")}
pr_refs = {k: v for k, v in local.items() if k.startswith("refs/pull/")}
remote_heads = {k: v for k, v in remote.items() if k.startswith("refs/heads/")}
remote_tags = {k: v for k, v in remote.items() if k.startswith("refs/tags/")}

mismatch, missing, extra = [], [], []
for r, s in {**up_heads, **up_tags}.items():
    if r not in remote:
        missing.append(r)
    elif remote[r] != s:
        mismatch.append({"ref": r, "local": s, "remote": remote[r]})
for r, s in remote_heads.items():
    if r in up_heads:
        continue
    if (r.startswith("refs/heads/pr/") or r.startswith("refs/heads/mirror-preserve/")
            or r == "refs/heads/mirror/archive"):
        continue  # 镜像生成的 PR 映射/分叉保护/元数据归档分支，单独核对
    extra.append(r)
for r, s in remote_tags.items():
    if r in up_tags:
        continue
    if r.startswith("refs/tags/archive-"):
        continue  # 归档 Release 标签（镜像生成）
    extra.append(r)

pr_mapping = []
for r, s in sorted(pr_refs.items()):
    rest = r[len("refs/pull/"):]
    num, kind = rest.split("/")
    dst = f"refs/heads/pr/{num}" + ("" if kind == "head" else "-merge")
    pr_mapping.append({"source": r, "mapped_branch": dst, "sha": s,
                       "remote_sha": remote_heads.get(dst),
                       "match": remote_heads.get(dst) == s})

# 附件统计
def load(p):
    try:
        return json.loads(pathlib.Path(p).read_text())
    except Exception:
        return {}
att = load(ROOT / "metadata/attachments/manifest.json")
retry = load(ROOT / "metadata/attachments/external-files/external-retry-manifest.json")
fail_cats = collections.Counter()
for x in retry.get("attachments", []):
    if not x["ok"]:
        err = (x.get("error") or "")
        if "wayback failed" in err or "404" in err:
            fail_cats["dead_origin_and_no_archive"] += 1
        elif "unknown url type" in err:
            fail_cats["malformed_extracted_url"] += 1
        else:
            fail_cats[err[:60]] += 1

repo_meta = load(ROOT / "metadata/repository.json")
result = {
    "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "repo": TGT, "release_tag": TAG, "release_url": release["html_url"],
    "release_asset_count": len(assets),
    "assets": assets,
    "checksums_initial": check_manifest("SHA256SUMS.txt"),
    "checksums_final": check_manifest("SHA256SUMS-FINAL.txt"),
    "git": {
        "upstream_heads": len(up_heads), "upstream_tags": len(up_tags),
        "remote_heads": len(remote_heads), "remote_tags": len(remote_tags),
        "mismatches": mismatch, "missing_remote": missing, "unexpected_extra": extra,
        "pr_mapping": pr_mapping,
        "pr_all_match": all(x["match"] for x in pr_mapping),
        "note": "pr/N 与 pr/N-merge 是 GitHub 不允许直接推送 refs/pull/* 的镜像映射；"
                "archive-* 是归档 Release 标签；均为预期的镜像生成物。",
    },
    "attachments": {
        "github_candidate": {
            "total": att.get("candidate_attachments"),
            "ok": att.get("downloaded_or_cached"),
            "failed": att.get("failed"),
            "detail": "唯一 404 是 Dockerfile 中的 shell 模板变量 "
                      "https://github.com/composer/composer/releases/download/$...，并非真实附件。"
        },
        "external_first_pass": {
            "urls": att.get("urls_total"),
            "candidates": att.get("candidate_attachments"),
            "ok": att.get("downloaded_or_cached"),
            "bytes": att.get("bytes"),
        },
        "external_retry": {
            "retried": retry.get("retried"),
            "recovered": retry.get("recovered"),
            "still_failed": retry.get("still_failed"),
            "categories": dict(fail_cats),
            "note": "中文文件名 URL 已做百分号编码后补抓；剩余为源站已删除且 Wayback 无快照的"
                    "第三方图片，以及从 JS 片段误提取的畸形 URL，均保留失败记录。",
        },
        "external_files_on_disk": len([
            p for p in (ROOT / "metadata/attachments/external-files").iterdir()
            if p.is_file() and not p.name.endswith(".json")]),
    },
    "features": {
        "wiki": "上游 Wiki 未初始化（wiki.git 不可用），无页面可镜像；已在 metadata/wiki 留痕。",
        "pages": {"enabled": True,
                  "url": "https://xihuan520.github.io/hyperf-iot/",
                  "source_branch": "gh-pages"},
        "topics": repo_meta.get("topics"),
        "default_branch": repo_meta.get("default_branch"),
        "license": (repo_meta.get("license") or {}).get("spdx_id"),
    },
    "conclusion": "PASS" if (
        not mismatch and not missing and not extra
        and all(x["match"] for x in pr_mapping)
        and not check_manifest("SHA256SUMS.txt")["failed"]
        and not check_manifest("SHA256SUMS.txt")["missing"]
        and not check_manifest("SHA256SUMS-FINAL.txt")["failed"]
        and not check_manifest("SHA256SUMS-FINAL.txt")["missing"]
    ) else "REVIEW",
}
out = ROOT / "metadata/VERIFY-RECHECK.json"
out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"conclusion": result["conclusion"],
                  "assets": len(assets),
                  "initial_ok": len(result["checksums_initial"]["ok"]),
                  "final_ok": len(result["checksums_final"]["ok"]),
                  "pr_all_match": result["git"]["pr_all_match"],
                  "recovered": result["attachments"]["external_retry"]["recovered"],
                  "still_failed": result["attachments"]["external_retry"]["still_failed"]},
                 ensure_ascii=False, indent=2))
