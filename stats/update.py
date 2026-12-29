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
import statistics
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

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
            "projects": read_projects({project(p) for p in prs if p["state"] != "closed"}, token)}


def read_projects(names, token):
    names, found = sorted(names, key=str.lower), {}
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
    return out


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


# ---------- drawing ----------

THEMES = {
    "light": {"ink": "#1f2328", "dim": "#59636e", "line": "#d1d9e0", "merged": "#8250df", "open": "#1a7f37", "bg": "#ffffff"},
    "dark": {"ink": "#f0f6fc", "dim": "#9198a1", "line": "#3d444d", "merged": "#ab7df8", "open": "#3fb950", "bg": "#0d1117"},
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"


def svg(w, h, title, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'role="img" font-family="{FONT}"><title>{html.escape(title)}</title>\n'
            + "\n".join(body) + "\n</svg>\n")


def text(x, y, size, fill, words, weight=400, anchor="start"):
    return (f'<text x="{x:g}" y="{y:g}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'text-anchor="{anchor}">{html.escape(str(words))}</text>')


def window(prs):
    """What the drawing covers: up to 30 days, ending at the newest event. Also says if anything is older."""
    events = [when(p["opened"]) for p in prs] + [when(p["merged"]) for p in prs if p["merged"]]
    first, end = min(events), max(events)
    start = max(first, end - dt.timedelta(days=30))
    return start, end, start > first


def headline(prs, c, title):
    W, L, R, BASE, TOP = 720, 14, 706, 372, 186
    merged, waiting = count(prs, "merged"), count(prs, "waiting", "approved")
    projects = len({project(p) for p in prs if p["state"] == "merged"})
    big = f"{merged:,}"
    size = 128 if len(big) < 4 else 84
    # Fonts differ in width, so this leaves room for the widest one.
    tx = 24 + size * sum(0.3 if ch == "," else 0.66 for ch in big)
    out = [
        text(0, 112 if size == 128 else 97, size, c["ink"], big, 700),
        f'<circle cx="{tx + 9}" cy="49" r="9" fill="{c["merged"]}"/>',
        text(tx + 28, 59, 30, c["ink"], "merged", 600),
        text(tx, 101, 30, c["dim"], "in " + plural(projects, "project")),
        text(R, 59, 44, c["ink"], f"{waiting:,}", 700, "end"),
        text(R, 101, 30, c["dim"], "in review", 400, "end"),
        f'<circle cx="{R - 143}" cy="91" r="7.5" fill="none" stroke="{c["open"]}" stroke-width="3.5"/>',
    ]
    start, end, _ = window(prs)
    span = max((end - start).total_seconds(), 3600)

    def x(t):
        return L + (R - L) * max(0, (t - start).total_seconds()) / span

    out.append(f'<path d="M{L} {BASE}H{R}" stroke="{c["line"]}" stroke-width="2"/>')
    # Above the line: one arc for each merged pull request, from opened to merged.
    arcs = sorted(((x(when(p["opened"])), x(when(p["merged"]))) for p in prs
                   if p["state"] == "merged" and when(p["merged"]) >= start), key=lambda a: a[0] - a[1])
    longest = max((b - a for a, b in arcs), default=1) or 1
    for a, b in arcs:
        height = 14 + (BASE - TOP - 14) * ((b - a) / longest) ** 0.7
        k = height * 4 / 3  # a cubic curve reaches 3/4 of its handles
        out.append(f'<path d="M{a:.1f} {BASE}C{a:.1f} {BASE - k:.1f} {b:.1f} {BASE - k:.1f} {b:.1f} {BASE}" '
                   f'fill="none" stroke="{c["merged"]}" stroke-width="2" stroke-opacity=".6"/>')
    for _, b in arcs:
        out.append(f'<circle cx="{b:.1f}" cy="{BASE}" r="5.5" fill="{c["merged"]}" stroke="{c["bg"]}" stroke-width="1.5"/>')
    # Below the line: one ring for each open pull request, as near as it fits to the time it was opened.
    rows, step, taken = 4, 15, set()
    columns = int((R - L) // step)
    for p in prs:
        if p["state"] not in ("waiting", "approved") or when(p["opened"]) < start:
            continue
        want = round((x(when(p["opened"])) - L) / step)
        spots = [(abs(col - want) * 1.6 + row, row, col) for col in range(columns + 1) for row in range(rows)
                 if (row, col) not in taken]
        if not spots:
            break
        _, row, col = min(spots)
        taken.add((row, col))
        out.append(f'<circle cx="{L + col * step}" cy="{BASE + 20 + row * step}" r="4.5" fill="none" '
                   f'stroke="{c["open"]}" stroke-width="2.2"/>')
    y = BASE + 108
    out += [text(0, y, 26, c["dim"], day(start)), text(W, y, 26, c["dim"], day(end), 400, "end")]
    return svg(W, y + 12, title, out)


def bars(rows, heading, note, c):
    W, LABEL, H = 410, 118, 30
    most = max(n for _, n in rows) or 1
    out = [text(0, 20, 17, c["ink"], heading, 600), text(0, 41, 14, c["dim"], note)]
    for i, (name, n) in enumerate(rows):
        y = 58 + i * H
        w = (W - LABEL - 40) * n / most
        out.append(text(0, y + 15, 15, c["ink"], name))
        if n:
            r = min(4, w)
            out.append(f'<path d="M{LABEL} {y}h{w - r:.1f}a{r} {r} 0 0 1 {r} {r}v{20 - 2 * r}a{r} {r} 0 0 1 -{r} {r}h-{w - r:.1f}z" '
                       f'fill="{c["merged"]}"/>')
        out.append(text(LABEL + w + 8, y + 15, 15, c["ink"], n, 600))
    return svg(W, 58 + len(rows) * H, f"{heading}: " + ", ".join(f"{a} {b}" for a, b in rows), out)


def by_language(data):
    n = collections.Counter(data["projects"][project(p)]["language"] or "Other"
                            for p in data["prs"] if p["state"] == "merged")
    other = n.pop("Other", 0)
    top = sorted(n.items(), key=lambda kv: (-kv[1], kv[0]))
    other += sum(v for _, v in top[5:])
    return top[:5] + ([("Other", other)] if other else [])


def hours_to_merge(prs):
    return [(when(p["merged"]) - when(p["opened"])).total_seconds() / 3600 for p in prs if p["state"] == "merged"]


def by_speed(prs):
    steps = [("Under 1 hour", 1), ("1 to 6 hours", 6), ("6 to 24 hours", 24),
             ("1 to 3 days", 72), ("3 to 7 days", 168), ("Over a week", float("inf"))]
    rows, low = [], 0
    for name, high in steps:
        rows.append((name, sum(low <= h < high for h in hours_to_merge(prs))))
        low = high
    return rows


# ---------- README ----------

def picture(name, alt, width):
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="stats/{name}-dark.svg">'
            f'<img src="stats/{name}-light.svg" width="{width}" alt="{html.escape(alt)}"></picture>')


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


def blocks(data, stamp):
    prs, projects = data["prs"], data["projects"]
    merged = sorted((p for p in prs if p["state"] == "merged"), key=lambda p: p["merged"], reverse=True)
    waiting = sorted((p for p in prs if p["state"] in ("waiting", "approved")),
                     key=lambda p: (p["state"] == "approved", p["opened"]), reverse=True)
    title = (f"{plural(len(merged), 'pull request')} merged in {plural(len({project(p) for p in merged}), 'project')}, "
             f"{len(waiting):,} in review")
    half = statistics.median(hours_to_merge(prs))
    half = plural(max(1, round(half)), "hour") if half < 48 else plural(round(half / 24), "day")
    recent = " The drawing covers the last 30 days." if window(prs)[2] else ""
    files = {}
    language, speed = by_language(data), by_speed(prs)
    for theme, c in THEMES.items():
        files[f"overview-{theme}.svg"] = headline(prs, c, title)
        files[f"languages-{theme}.svg"] = bars(language, "Languages", "Merged, by the project's main language", c)
        files[f"speed-{theme}.svg"] = bars(speed, "Time to merge", "From opened to merged", c)
    charts = "\n".join([
        f'<p>{picture("overview", title, "100%")}</p>',
        "<p>These are my pull requests to other people's projects. Each arc is one that was merged, drawn "
        f"from when I opened it to when it went in. Half of them took {half} or less. "
        f"Each ring is one still waiting.{recent}</p>",
        f'<p>{picture("languages", "Merged by language: " + ", ".join(f"{a} {b}" for a, b in language), 410)} '
        f'{picture("speed", "Merged by time from opening: " + ", ".join(f"{a} {b}" for a, b in speed), 410)}</p>',
        f"<p><sub>Updated {day(stamp)} {stamp.year}, {stamp:%H:%M} UTC. "
        "GitHub is checked every four hours, and this page changes when the numbers do.</sub></p>",
    ])
    biggest = sorted(merged, key=lambda p: -projects[project(p)]["stars"])
    seen = set()
    biggest = [p for p in biggest if not (project(p) in seen or seen.add(project(p)))][:5]
    most = 200

    def full(name, prs_, query):
        more = (f'\n<p><a href="{html.escape(github_list(query))}">See the rest on GitHub</a></p>' if len(prs_) > most else "")
        return (f"<details>\n<summary>{name}</summary>\n<br>\n{items(prs_[:most], projects)}{more}\n</details>")

    lists = "\n".join([
        "<h3>Merged in the best-known projects</h3>", items(biggest, projects),
        "<h3>Merged most recently</h3>", items(merged[:5], projects),
        full(f"All {len(merged):,} merged", merged, f"is:pr is:merged author:{USER} -user:{USER}"),
        "<h3>Waiting for review</h3>", items(waiting[:3], projects) if waiting else "<p>Nothing right now.</p>",
        full(f"All {len(waiting):,} waiting", waiting, f"is:pr is:open author:{USER} -user:{USER}") if len(waiting) > 3 else "",
    ])
    return files, {"charts": charts, "lists": lists}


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
