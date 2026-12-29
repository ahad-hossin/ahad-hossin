#!/usr/bin/env python3
"""Reads my public pull requests from GitHub and redraws the numbers in README.md.

Runs from .github/workflows/stats.yml. Needs only Python itself.
If GitHub can't be read, or the answer looks incomplete, nothing is changed.
"""
import collections
import datetime as dt
import html
import json
import os
import pathlib
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import draw

USER = "ahad-hossin"
# Closed on GitHub, but the owner added the change under my name.
ACCEPTED = {"https://github.com/fursonek/smooth/pull/1013"}
# No longer worked on: left out of the open list and the open count.
DROPPED = {"https://github.com/apache/arrow-rs/pull/12941"}

ROOT = pathlib.Path(__file__).resolve().parent.parent
HERE = ROOT / "stats"
DATA = HERE / "data.json"
README = ROOT / "README.md"
API = os.environ.get("STATS_API", "https://api.github.com")
OTHERS = f"type:pr author:{USER} -user:{USER}"
UTC = dt.timezone.utc


class ReadFailed(Exception):
    pass


# ---------- reading ----------

def get(path, token, **params):
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-stats"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    wait = float(os.environ.get("STATS_WAIT", "20"))
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                body = json.load(r)
            if body.get("incomplete_results") is not False:
                raise ReadFailed("GitHub sent an incomplete answer")
            return body
        except (OSError, ValueError, ReadFailed) as e:
            error = e
            if attempt < 2:
                time.sleep(wait * (attempt + 1))
    raise ReadFailed(f"{path}: {error}")


def search_prs(extra, token):
    """Every match, newest first. Steps back by date, so more than 1,000 also works."""
    found, before, total = {}, "", None
    while True:
        body = get("search/issues", token, q=f"{OTHERS} {extra}{before}".strip(),
                   sort="created", order="desc", per_page=100)
        total = body["total_count"] if total is None else total
        new = [i for i in body["items"] if i["html_url"] not in found]
        found.update((i["html_url"], i) for i in new)
        if len(found) >= total or not new:
            break
        before = f" created:<={body['items'][-1]['created_at']}"
    if len(found) < total:
        raise ReadFailed(f"got {len(found)} of {total} pull requests")
    return list(found.values())


def read(token, old):
    prs = []
    approved = {i["html_url"] for i in search_prs("is:open review:approved", token)}
    for i in search_prs("", token):
        url = i["html_url"]
        if not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+", url):
            raise ReadFailed("unexpected address in the answer")
        merged = (i.get("pull_request") or {}).get("merged_at") or (url in ACCEPTED and i["closed_at"])
        state = ("merged" if merged else
                 "closed" if i["state"] == "closed" or url in DROPPED else
                 "approved" if url in approved else "waiting")
        prs.append({"url": url, "title": i["title"], "state": state,
                    "opened": i["created_at"], "merged": merged or None})
    before = (old or {}).get("prs", [])
    for name, now, then in (
            ("pull requests", len(prs), len(before)),
            ("merged ones", count(prs, "merged"), count(before, "merged"))):
        if now < then * 0.9 or not now:
            raise ReadFailed(f"only {now} {name}, there were {then}. "
                             "If that is right, delete stats/data.json and run again")
    return {"prs": sorted(prs, key=lambda p: (p["opened"], p["url"])),
            **read_projects(prs, token)}


def read_projects(prs, token):
    names, found = sorted({project(p) for p in prs if p["state"] != "closed"}, key=str.lower), {}
    for start in range(0, len(names), 40):
        body = get("search/repositories", token, per_page=100,
                   q=" ".join("repo:" + n for n in names[start:start + 40]))
        for r in body["items"]:
            found[r["full_name"].lower()] = {"stars": r["stargazers_count"], "language": r["language"]}
    if len(found) < len(names) * 0.9:
        raise ReadFailed(f"got {len(found)} of {len(names)} projects")
    # Star counts are rounded, so they don't cause an update every day.
    out = {}
    for n in names:
        r = found.get(n.lower(), {"stars": 0, "language": None})
        out[n] = {"stars": r["stars"] // 1000 * 1000, "language": r["language"]}
    merged = {project(p).lower() for p in prs if p["state"] == "merged"}
    stars = sum(r["stars"] for n, r in found.items() if n in merged) // 10000 * 10000
    return {"projects": out, "stars": stars}


# ---------- small helpers ----------

def count(prs, *states):
    return sum(p["state"] in states for p in prs)


def project(p):
    return "/".join(p["url"].split("/")[3:5])


def when(text):
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))


def day(t):
    return f"{t.day} {'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[t.month - 1]}"


def plural(n, one, many=None):
    return f"{n:,} {one if n == 1 else many or one + 's'}"


def clean(text, limit=110):
    """Other people can edit titles, so a title is only ever shown as plain text."""
    text = "".join(" " if c.isspace() else c for c in text
                   if c.isspace() or unicodedata.category(c)[0] != "C")
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + "…"
    return html.escape(text).replace("$", "<span>$</span>")


# ---------- README ----------

def by_language(data):
    n = collections.Counter(data["projects"][project(p)]["language"] or "Other"
                            for p in data["prs"] if p["state"] == "merged")
    other = n.pop("Other", 0)
    top = sorted(n.items(), key=lambda kv: (-kv[1], kv[0]))
    other += sum(v for _, v in top[5:])
    return top[:5] + ([("Other", other)] if other else [])


def github_list(query):
    return "https://github.com/pulls?" + urllib.parse.urlencode({"q": query})


def item(p, projects):
    stars = projects.get(project(p), {}).get("stars", 0)
    about = f'<b>{project(p)}</b>' + (f" ({stars // 1000}k stars)" if stars else "")
    state = (f'merged {day(when(p["merged"]))}' if p["state"] == "merged" else
             "approved, waiting to be merged" if p["state"] == "approved" else f'opened {day(when(p["opened"]))}')
    return f'<li><a href="{p["url"]}">{clean(p["title"])}</a><br><sub>{about}, {state}</sub></li>'


def items(prs, projects):
    return "<ul>\n" + "\n".join(item(p, projects) for p in prs) + "\n</ul>"


def language(p, projects):
    return projects[project(p)]["language"] or "Other"


def blocks(data, stamp):
    prs, projects = data["prs"], data["projects"]
    merged = sorted((p for p in prs if p["state"] == "merged"), key=lambda p: p["merged"], reverse=True)
    waiting = sorted((p for p in prs if p["state"] in ("waiting", "approved")),
                     key=lambda p: (p["state"] == "approved", p["opened"]), reverse=True)
    helped = {project(p) for p in merged}
    title = (f"{plural(len(merged), 'pull request')} merged in {plural(len(helped), 'open source project')}, "
             f"{len(waiting):,} in review")
    facts = {
        "title": title, "merged": len(merged), "projects": len(helped), "review": len(waiting), "stars": data["stars"],
        "states": [p["state"] for p in prs if p["state"] != "closed"],
        "merges": [(when(p["merged"]), language(p, projects)) for p in reversed(merged)],
        "languages": by_language(data), "day": day,
        "best": [(n.split("/")[1], projects[n]["stars"]) for n in sorted(helped, key=lambda n: (-projects[n]["stars"], n.lower()))[:6]],
    }
    files = {"card.svg": draw.card(facts, phone=False), "card-phone.svg": draw.card(facts, phone=True)}
    known = ", ".join(f"{n} ({draw.short(s)} stars)" for n, s in facts["best"])
    alt = f"{title}. Languages: {', '.join(f'{a} {b}' for a, b in facts['languages'])}. Best-known projects: {known}."
    card = (f'<p><picture><source media="(max-width: 767px)" srcset="stats/card-phone.svg">'
            f'<img src="stats/card.svg" width="100%" alt="{html.escape(alt)}"></picture></p>')
    most = 200

    def full(name, prs_, query):
        more = (f'\n<p><a href="{html.escape(github_list(query))}">See the rest on GitHub</a></p>' if len(prs_) > most else "")
        return f"<details>\n<summary>{name}</summary>\n<br>\n{items(prs_[:most], projects)}{more}\n</details>"

    lists = full(f"All {len(merged):,} merged", merged, f"is:pr is:merged author:{USER} -user:{USER}")
    if waiting:
        lists += "\n" + full(f"All {len(waiting):,} in review", waiting, f"is:pr is:open author:{USER} -user:{USER}")
    updated = f"<p><sub>Updated {day(stamp)} {stamp.year}, {stamp:%H:%M} UTC. Refreshes by itself every four hours.</sub></p>"
    return files, {"card": card, "lists": lists, "updated": updated}


def place(readme, name, block):
    pattern = re.compile(f"(<!-- {name}:start -->\n).*?(<!-- {name}:end -->)", re.S)
    new, n = pattern.subn(lambda m: m[1] + block + "\n" + m[2], readme)
    if n != 1:
        raise SystemExit(f"README.md needs one pair of {name}:start and {name}:end comments")
    return new


def main():
    old = json.loads(DATA.read_text("utf-8")) if DATA.exists() else None
    now = dt.datetime.now(UTC).replace(microsecond=0)
    age = now - when(old["updated"]) if old else dt.timedelta(0)
    data = None
    # The workflow's own token first, then no token at all: everything read here is public.
    for token in dict.fromkeys((os.environ.get("GITHUB_TOKEN") or None, None)):
        try:
            data = read(token, old)
            break
        except (ReadFailed, KeyError, TypeError) as e:
            print(f"::warning::Could not read GitHub: {e!r}")
    if data is None:
        print("Kept the old numbers.")
        # One bad read is normal. More than a week of them should show up as a failed run.
        return 1 if old is None or age > dt.timedelta(days=8) else 0
    same = old and {k: old.get(k) for k in data} == data
    # The weekly rewrite keeps the date fresh, and keeps GitHub from switching the schedule off.
    stamp = when(old["updated"]) if same and age < dt.timedelta(days=7) else now
    files, parts = blocks(data, stamp)
    readme = README.read_text("utf-8")
    for name, block in parts.items():
        readme = place(readme, name, block)
    data["updated"] = f"{stamp:%Y-%m-%dT%H:%M:%SZ}"
    files["data.json"] = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    for name, body in files.items():
        (HERE / name).write_text(body, "utf-8")
    README.write_text(readme, "utf-8")
    print("No change." if stamp != now else "Updated.",
          f"{count(data['prs'], 'merged')} merged, {count(data['prs'], 'waiting', 'approved')} in review.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
