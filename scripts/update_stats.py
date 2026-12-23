#!/usr/bin/env python3
"""Builds assets/stats.svg and assets/stats-grade.svg with total stars across:
   - repos you own
   - org repos you belong to / collaborate on
   - repos you contributed to (commits, PRs, reviews, issues)
Each repo is counted once. Needs a token that can read your public profile + orgs.
Usage: GH_TOKEN=... python scripts/update_stats.py   (add --placeholder to skip the API)
"""
import datetime, html, json, math, os, sys, urllib.request

LOGIN = os.environ.get("GH_LOGIN", "ShabdVasudeva")
TOKEN = os.environ.get("GH_TOKEN", "")
OUT = os.environ.get("OUT", "assets/stats.svg")
GRADE_OUT = os.environ.get("GRADE_OUT", "assets/stats-grade.svg")


def gql(query, variables=None):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors") and not body.get("data"):
        raise RuntimeError(body["errors"])
    return body["data"]


def paged(field, args):
    q = """query($login:String!,$after:String){user(login:$login){%s(first:100,after:$after,%s){
        nodes{id nameWithOwner stargazerCount} pageInfo{hasNextPage endCursor}}}}""" % (field, args)
    repos, after = [], None
    while True:
        conn = gql(q, {"login": LOGIN, "after": after})["user"][field]
        repos += [n for n in conn["nodes"] if n]
        if not conn["pageInfo"]["hasNextPage"]:
            return repos
        after = conn["pageInfo"]["endCursor"]


def collect():
    owned = paged("repositories", "ownerAffiliations:[OWNER]")
    member = paged("repositories", "ownerAffiliations:[ORGANIZATION_MEMBER,COLLABORATOR]")
    contributed = paged(
        "repositoriesContributedTo",
        "includeUserRepositories:false,contributionTypes:[COMMIT,PULL_REQUEST,PULL_REQUEST_REVIEW,ISSUE]",
    )
    seen = {r["id"] for r in owned}
    others = []
    for r in member + contributed:
        if r["id"] not in seen:
            seen.add(r["id"])
            others.append(r)

    own_stars = sum(r["stargazerCount"] for r in owned)
    other_stars = sum(r["stargazerCount"] for r in others)
    top = max(owned + others, key=lambda r: r["stargazerCount"], default=None)

    m = gql(
        """query($login:String!){user(login:$login){name followers{totalCount}
        repositories(ownerAffiliations:[OWNER]){totalCount} pullRequests{totalCount}
        contributionsCollection{totalCommitContributions totalIssueContributions}}}""",
        {"login": LOGIN},
    )["user"]
    return {
        "name": m.get("name") or LOGIN,
        "total": own_stars + other_stars,
        "own": own_stars,
        "other": other_stars,
        "commits": m["contributionsCollection"]["totalCommitContributions"],
        "issues": m["contributionsCollection"]["totalIssueContributions"],
        "prs": m["pullRequests"]["totalCount"],
        "repos": m["repositories"]["totalCount"],
        "contributed_to": len(others),
        "followers": m["followers"]["totalCount"],
        "top": f'{top["nameWithOwner"]}  ★ {top["stargazerCount"]:,}' if top and top["stargazerCount"] else "",
    }


def fmt(v):
    return "–" if v is None else f"{v:,}"


def render_stats(d):
    esc = lambda s: html.escape(str(s))
    updated = datetime.date.today().isoformat()
    metric = lambda x, y, val, label: (
        f'<text x="{x}" y="{y}" font-size="34" font-weight="700" fill="#E6E1E5">{esc(fmt(val))}</text>'
        f'<text x="{x}" y="{y + 24}" font-size="13" fill="#938F99">{esc(label)}</text>'
    )
    top = f'<text x="48" y="206" font-size="13" fill="#938F99">Most starred  <tspan fill="#CAC4D0">{esc(d["top"])}</tspan></text>' if d.get("top") else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 240" width="840" height="240" role="img" aria-label="GitHub stats for {esc(LOGIN)}">
  <defs>
    <linearGradient id="card" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2B2930"/><stop offset="1" stop-color="#1C1B1F"/></linearGradient>
    <linearGradient id="num" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#D0BCFF"/><stop offset="1" stop-color="#EFB8C8"/></linearGradient>
    <radialGradient id="glow" cx="0.1" cy="0.2" r="0.6"><stop offset="0" stop-color="#6750A4" stop-opacity="0.45"/><stop offset="1" stop-color="#6750A4" stop-opacity="0"/></radialGradient>
  </defs>
  <g font-family="'Segoe UI', Roboto, Helvetica, Arial, sans-serif">
    <rect x="0.5" y="0.5" width="839" height="239" rx="24" fill="url(#card)" stroke="#49454F"/>
    <rect x="0.5" y="0.5" width="839" height="239" rx="24" fill="url(#glow)"/>
    <g transform="translate(48,42) scale(1.05)" fill="#D0BCFF"><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></g>
    <text x="82" y="60" font-size="13" font-weight="600" letter-spacing="2" fill="#CAC4D0">TOTAL STARS EARNED</text>
    <text x="46" y="148" font-size="76" font-weight="800" fill="url(#num)">{esc(fmt(d["total"]))}</text>
    <text x="48" y="178" font-size="14" fill="#CAC4D0">{esc(fmt(d["own"]))} own repos  ·  {esc(fmt(d["other"]))} org &amp; contributed</text>
    {top}
    <line x1="400" y1="40" x2="400" y2="200" stroke="#49454F"/>
    {metric(440, 92, d["commits"], "Commits, past year")}
    {metric(640, 92, d["prs"], "Pull requests")}
    {metric(440, 172, d["repos"], "Public repositories")}
    {metric(640, 172, d["followers"], "Followers")}
    <text x="800" y="222" font-size="11" text-anchor="end" fill="#625B71">@{esc(LOGIN)} · updated {updated}</text>
  </g>
</svg>
'''


def compute_grade(d):
    if d.get("total") is None:
        return "–", 0.0
    score = (d["total"] or 0) * 4 + (d["commits"] or 0) * 1 + (d["prs"] or 0) * 5 + (d["contributed_to"] or 0) * 20
    if score >= 10000:
        return "S", 0.92
    if score >= 3500:
        return "A+", 0.84
    if score >= 1200:
        return "A", 0.74
    if score >= 400:
        return "B+", 0.62
    return "B", 0.50


def render_grade_card(d):
    esc = lambda s: html.escape(str(s))
    grade, ratio = compute_grade(d)
    r = 54
    circ = 2 * math.pi * r
    dash = circ * ratio
    rows = [
        ("★", "Total Stars", fmt(d.get("total")), "#D0BCFF"),
        ("◉", "Total Commits", fmt(d.get("commits")), "#E6E1E5"),
        ("!", "Total Issues", fmt(d.get("issues")), "#E6E1E5"),
        ("⑂", "Contributed To", fmt(d.get("contributed_to")), "#E6E1E5"),
        ("▣", "Work Profile", "APW Labs", "#EFB8C8"),
        ("⚑", "Focus", "Systems & AI", "#CAC4D0"),
    ]
    row_svg = []
    for i, (icon, label, val, color) in enumerate(rows):
        y = 92 + i * 30
        row_svg.append(
            f'<text x="32" y="{y}" font-size="15" fill="#D0BCFF">{esc(icon)}</text>'
            f'<text x="58" y="{y}" font-size="15" fill="#CAC4D0">{esc(label)}</text>'
            f'<text x="392" y="{y}" font-size="15" font-weight="700" text-anchor="end" fill="{color}">{esc(val)}</text>'
        )
    title = f"{d.get('name') or LOGIN}'s GitHub Stats"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 268" width="600" height="268" role="img" aria-label="{esc(title)}">
  <defs>
    <linearGradient id="gcard" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2B2930"/><stop offset="1" stop-color="#1C1B1F"/></linearGradient>
    <linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#D0BCFF"/><stop offset="1" stop-color="#EFB8C8"/></linearGradient>
    <radialGradient id="gglow" cx="0.85" cy="0.55" r="0.45"><stop offset="0" stop-color="#6750A4" stop-opacity="0.32"/><stop offset="1" stop-color="#6750A4" stop-opacity="0"/></radialGradient>
  </defs>
  <g font-family="'Segoe UI', Roboto, Helvetica, Arial, sans-serif">
    <rect x="0.5" y="0.5" width="599" height="267" rx="24" fill="url(#gcard)" stroke="#49454F"/>
    <rect x="0.5" y="0.5" width="599" height="267" rx="24" fill="url(#gglow)"/>
    <text x="32" y="48" font-size="22" font-weight="700" fill="#D0BCFF">{esc(title)}</text>
    {"".join(row_svg)}
    <line x1="422" y1="68" x2="422" y2="238" stroke="#49454F" stroke-opacity="0.6"/>
    <circle cx="508" cy="154" r="{r}" fill="none" stroke="#36343B" stroke-width="11"/>
    <circle cx="508" cy="154" r="{r}" fill="none" stroke="url(#ring)" stroke-width="11" stroke-linecap="round"
      stroke-dasharray="{dash:.1f} {circ:.1f}" transform="rotate(-90 508 154)"/>
    <text x="508" y="169" font-size="40" font-weight="800" text-anchor="middle" fill="#E6E1E5">{esc(grade)}</text>
  </g>
</svg>
'''


def write_file(path, content):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


if __name__ == "__main__":
    if "--placeholder" in sys.argv:
        data = dict(
            name=LOGIN, total=None, own=None, other=None, commits=None,
            issues=None, prs=None, repos=None, contributed_to=None, followers=None, top=""
        )
    else:
        if not TOKEN:
            sys.exit("GH_TOKEN is empty. Add a repository secret named STATS_TOKEN (Settings > Secrets and variables > Actions > Repository secrets).")
        data = collect()
    write_file(OUT, render_stats(data))
    write_file(GRADE_OUT, render_grade_card(data))
    print("wrote", OUT, "and", GRADE_OUT, data)
