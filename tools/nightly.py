#!/usr/bin/env python3
"""Ночная сборка версий роликов для клиентов автопостинга (09.12.2026).

Для роликов, вышедших у владельца сегодня/вчера (archive.json: ig_posted), собирает N стилей (v0..v{N-1}),
пишет variants.json (версия k — для клиента с vslot k) и обновляет ветку apv ОДНИМ коммитом без истории
(старые файлы v1..v{N-1} старше KEEP_DAYS удаляются — репозиторий не растёт).

Запуск: python3 nightly.py --hooks hooks.json [--days 2] [--only ID] [--styles 11] [--dry]
hooks.json: {id: [строка для стиля 0, ..., N-1]} — новые первые строки подписи (проверены корректором).
Без строки для стиля — подпись архива (со сдвигом хэштегов).
"""
import argparse, datetime as dt, json, os, re, subprocess, sys, tempfile

OWNER, REPO = "sangoviskandar2-sketch", "media"
RAW = f"https://raw.githubusercontent.com/{OWNER}/{REPO}/apv"
DUSH = dt.timezone(dt.timedelta(hours=5))
HERE = os.path.dirname(os.path.abspath(__file__))
KEEP_DAYS = 3


def sh(*c, cwd=None, capture=False):
    r = subprocess.run(c, cwd=cwd, check=True, text=True, capture_output=capture)
    return r.stdout if capture else None


def caption(orig, hook, k):
    c = orig.strip()
    first, _, rest = c.partition("\n")
    new = (hook.strip() + "\n" + rest) if hook else c
    lines = new.split("\n")
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip().startswith("#"):
            t = lines[i].split()
            r = (k + 1) % len(t) if t else 0
            lines[i] = " ".join(t[r:] + t[:r])
            break
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hooks", default="")
    ap.add_argument("--days", type=int, default=2)
    ap.add_argument("--styles", type=int, default=11)
    ap.add_argument("--only", default="")
    ap.add_argument("--work", default=tempfile.mkdtemp(prefix="apv_"))
    ap.add_argument("--remote", default=f"https://github.com/{OWNER}/{REPO}.git")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    W = a.work
    hooks = json.load(open(a.hooks)) if a.hooks else {}
    M, V = f"{W}/main", f"{W}/apv"
    if not os.path.isdir(M):
        sh("git", "clone", "-q", "--filter=blob:none", "--no-checkout", "--depth", "1", "-b", "main", a.remote, M)
        sh("git", "checkout", "-q", "main", "--", "archive.json", "published.json", cwd=M)
    if not os.path.isdir(V):
        sh("git", "clone", "-q", "--filter=blob:none", "--no-checkout", "--depth", "1", "-b", "apv", a.remote, V)
    arch = {x["id"]: x for x in json.load(open(f"{M}/archive.json"))}
    # дата выхода у владельца: ig_posted из архива, иначе — из журнала публикатора published.json
    pub = {}
    for v in (json.load(open(f"{M}/published.json")).get("published") or {}).values():
        if v.get("video_url") and str(v.get("at") or "")[:10]:
            pub[v["video_url"]] = min(str(v["at"])[:10], pub.get(v["video_url"], "9999"))
    for x in arch.values():
        if not x.get("ig_posted") and x.get("video_url") in pub:
            x["ig_posted"] = pub[x["video_url"]]
    tree = set(sh("git", "ls-tree", "-r", "--name-only", "HEAD", cwd=V, capture=True).split())
    sh("git", "checkout", "-q", "HEAD", "--", "variants.json", cwd=V)
    old = json.load(open(f"{V}/variants.json")).get("items", {})
    today = dt.datetime.now(DUSH).date()
    days = {(today - dt.timedelta(days=i)).isoformat() for i in range(a.days)}
    keep = {(today - dt.timedelta(days=i)).isoformat() for i in range(KEEP_DAYS)}
    targets = [i for i, x in arch.items() if (x.get("ig_posted") in days or i == a.only) and (not a.only or i == a.only)]
    made = []
    for i in targets:
        x = arch[i]
        need = [k for k in range(a.styles) if f"v{k}/{i}.mp4" not in tree]
        if not need:
            continue
        f = "reels/" + x["video_url"].split("/reels/")[-1]
        sh("git", "checkout", "-q", "main", "--", f, cwd=M)
        for k in need:
            os.makedirs(f"{V}/v{k}", exist_ok=True)
            out = f"{V}/v{k}/{i}.mp4"
            sh("bash", f"{HERE}/mk.sh", f"{M}/{f}", out, str(k))
            tree.add(f"v{k}/{i}.mp4")
            made.append(f"v{k}/{i}.mp4")
            print("ok", k, i, flush=True)
    # чистка: v1..vN старше KEEP_DAYS (по дате выхода у владельца); v0 — навсегда (бэклог)
    drop = [p for p in tree if re.match(r"v([1-9]\d*)/(.+)\.mp4$", p)
            and (arch.get(p.split("/", 1)[1][:-4]) or {}).get("ig_posted", "9999") not in keep]
    tree -= set(drop)
    items = {}
    for i, x in arch.items():
        lst = []
        for k in range(a.styles):
            if f"v{k}/{i}.mp4" not in tree:
                continue
            h = (hooks.get(i) or [None] * a.styles)[k] if k < len(hooks.get(i) or []) else None
            prev = next((e for e in old.get(i, []) if e.get("url", "").endswith(f"/v{k}/{i}.mp4")), None)
            cap = caption(x.get("caption", ""), h, k) if (h or not prev) else prev.get("caption")
            lst.append({"url": f"{RAW}/v{k}/{i}.mp4", "caption": cap, "style": k})
        if lst:
            items[i] = lst
    json.dump({"v": 2, "note": "версии роликов для клиентов автопостинга: элемент k списка — клиенту с vslot k (по кругу)",
               "items": items}, open(f"{V}/variants.json", "w"), ensure_ascii=False, indent=1)
    os.makedirs(f"{V}/tools", exist_ok=True)
    for t in ("mk.sh", "nightly.py"):
        sh("cp", f"{HERE}/{t}", f"{V}/tools/{t}")
    sh("git", "read-tree", "HEAD", cwd=V)
    if drop:
        sh("git", "rm", "-q", "--cached", *drop, cwd=V)
    sh("git", "add", "variants.json", "tools", *made, cwd=V)
    t = sh("git", "write-tree", cwd=V, capture=True).strip()
    msg = f"apv {today}: +{len(made)} версий, −{len(drop)} старых, {len(items)} роликов\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
    c = sh("git", "-c", "user.name=claude", "-c", "user.email=noreply@anthropic.com", "commit-tree", t, "-m", msg, cwd=V, capture=True).strip()
    print(f"made {len(made)} drop {len(drop)} items {len(items)} commit {c}")
    if not a.dry:
        sh("git", "-c", "push.negotiate=true", "push", "-q", "-f", "origin", f"{c}:refs/heads/apv", cwd=V)
        print("pushed")


if __name__ == "__main__":
    main()
