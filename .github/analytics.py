"""Build the three ASCII profile cards with GitHub CLI and the standard library."""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
import json
import math
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1] / "assets"
COLORS = ["#a4e7de", "#ffd6a1", "#bae1ff", "#d9baf9", "#f0acb5", "#87b7dd", "#bddea4", "#edc5aa"]


def user(fields):
    query = 'query {user(login:"Oriacgz") {' + fields + '}}'
    raw = subprocess.check_output(["gh", "api", "graphql", "-f", "query=" + query])
    return json.loads(raw)["data"]["user"]


def repositories():
    cursor = "null"
    while True:
        page = user("""
          repositories(first:40,privacy:PUBLIC,ownerAffiliations:OWNER,isFork:false,after:%s) {
            pageInfo { hasNextPage endCursor }
            nodes { name defaultBranchRef {name} stargazerCount languages(first:100) { edges {size node {name}} } }
          }""" % cursor)["repositories"]
        yield from page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = json.dumps(page["pageInfo"]["endCursor"])


def source_sizes(repo, branch, extensions, prefix=""):
    tree = json.loads(subprocess.check_output([
        "gh", "api", f"repos/Oriacgz/{repo}/git/trees/{branch}?recursive=1"
    ]))
    if tree["truncated"]:
        raise ValueError(f"Incomplete source tree for {repo}")
    totals = Counter()
    for entry in tree["tree"]:
        path = Path(entry["path"])
        if entry["type"] != "blob" or not entry["path"].startswith(prefix):
            continue
        if {"myenv", "target", "node_modules", ".venv"} & set(path.parts):
            continue
        if path.suffix in extensions:
            totals[extensions[path.suffix]] += entry["size"]
    return totals


def language_sizes(repo):
    sizes = Counter({e["node"]["name"]: e["size"] for e in repo["languages"]["edges"]})
    name = repo["name"]
    if name == "rust_basic" and not sizes["Rust"]:
        # The source lives on master. main contains only a README.
        sizes.update(source_sizes(name, "master", {".rs": "Rust"}, "src/"))
    if name == "HistoFacts-Streamlit-" and sizes["Cython"]:
        # Cached Linguist totals still include myenv's compiled dependencies.
        return source_sizes(name, repo["defaultBranchRef"]["name"], {
            ".py": "Python", ".js": "JavaScript", ".css": "CSS", ".html": "HTML"
        })
    return sizes


def history(first, today):
    calendar = {}
    for year in range(first.year, today.year + 1):
        end = min(today, date(year, 12, 31))
        data = user(f"""
          contributionsCollection(from:"{year}-01-01T00:00:00Z",to:"{end}T23:59:59Z") {{
            contributionCalendar {{ weeks {{ contributionDays {{ date contributionCount }} }} }}
          }}""")
        for week in data["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                d = date.fromisoformat(day["date"])
                if first <= d <= today:
                    calendar[d] = day["contributionCount"]
    return calendar


def streaks(calendar, today):
    best = run = 0
    previous = None
    for day in sorted(d for d, n in calendar.items() if n):
        run = run + 1 if previous and (day - previous).days == 1 else 1
        best = max(best, run)
        previous = day
    active = run if previous and (today - previous).days <= 1 else 0
    return active, best


def text(x, y, value, size=15, color="#ecf5ff", align="start"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'text-anchor="{align}">{escape(str(value))}</text>')


def card(name, title, body, height=244):
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="456" height="{height}" '
        f'viewBox="0 0 456 {height}" font-family="monospace" font-weight="bold">',
        f'<title>{title}</title>',
        f'<path fill="#112239" stroke="#486c8a" d="M8 1H448v7h7V{height-8}h-7v7H8v-7H1V8h7Z"/>',
        text(22, 34, title, 20, COLORS[2]),
        text(431, 34, "+ * +", 15, COLORS[1], "end"),
        '<path d="M22 51H434" stroke="#486c8a" stroke-dasharray="4 4"/>',
        *body, "</svg>", ""
    ]
    (ROOT / f"analytics-{name}.svg").write_text("\n".join(svg), encoding="ascii",
                                                errors="xmlcharrefreplace")


def rank_ring(profile, stars):
    # github.com/anuraghazra/github-readme-stats/blob/master/src/calculateRank.js
    # Default annual commits mode, with lifetime PR and issue totals.
    c = profile["contributionsCollection"]
    followers = profile["followers"]["totalCount"]
    inputs = [
        (c["totalCommitContributions"], 250, 2),
        (profile["pullRequests"]["totalCount"], 50, 3),
        (profile["issues"]["totalCount"], 25, 1),
        (c["totalPullRequestReviewContributions"], 2, 1),
    ]
    points = sum(weight * (1 - 2 ** (-n / median)) for n, median, weight in inputs)
    points += 4 * stars / (stars + 50) + followers / (followers + 10)
    score = points / 12
    levels = ("S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C")
    limits = (1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100)
    grade = next(g for g, limit in zip(levels, limits) if 100 * (1 - score) <= limit)
    parts = [f'<g><title>GitHub Readme Stats rank {grade}</title>']
    for i in range(48):
        angle = i * math.tau / 48
        x, y = round(363 + 58 * math.sin(angle)), round(135 - 58 * math.cos(angle))
        color = "#395573"
        if i < round(score * 48):
            color = COLORS[2] if i < 9 else COLORS[0]
        parts.append(text(x, y + 5, "#", 13, color, "middle"))
    parts.extend([
        text(363, 144, grade, 44, COLORS[1], "middle"),
        text(363, 165, "RANK", 13, COLORS[2], "middle"),
        text(306, 91, "+", 15, COLORS[1], "middle"),
        text(420, 189, "*", 18, COLORS[1], "middle"),
        "</g>",
    ])
    return parts


def main():
    today = datetime.now(timezone.utc).date()
    profile = user("""
      createdAt followers {totalCount} issues {totalCount} pullRequests {totalCount}
      contributionsCollection {
        totalCommitContributions totalIssueContributions totalPullRequestContributions
        totalPullRequestReviewContributions
      }""")
    repos = list(repositories())
    languages = Counter()
    for repo in repos:
        languages.update(language_sizes(repo))
    calendar = history(date.fromisoformat(profile["createdAt"][:10]), today)
    if not languages or not calendar:
        raise ValueError("Missing GitHub profile data")
    c = profile["contributionsCollection"]
    stats = [
        ("Stars earned", sum(r["stargazerCount"] for r in repos)),
        ("Public repositories", len(repos)),
        ("Commits", c["totalCommitContributions"]),
        ("Pull requests", c["totalPullRequestContributions"]),
        ("Issues", c["totalIssueContributions"]),
        ("Code reviews", c["totalPullRequestReviewContributions"]),
    ]
    body = []
    for i, (label, n) in enumerate(stats):
        y = 78 + i * 25
        body += [text(23, y, "*", 16, COLORS[i]), text(46, y, label, 16),
                 text(271, y, f"{n:,}", 17, COLORS[0], "end")]
    body.append(text(23, 229, "Commits, PRs, issues and reviews: past year", 13, COLORS[5]))
    body.extend(rank_ring(profile, stats[0][1]))
    card("stats", "GitHub Statistics", body)
    body = []
    total = sum(languages.values())
    for i, (label, size) in enumerate(languages.most_common(8)):
        y = 76 + i * 21
        share = size / total
        bar = max(1, round(share * 22))
        body += [text(22, y, label, 14), text(173, y, "." * 22, 13, "#709cc0"),
                 text(173, y, "#" * bar, 13, COLORS[i]),
                 text(433, y, f"{share:.2%}", 15, COLORS[i], "end")]
    card("languages", "Most Used Languages", body)
    current, longest = streaks(calendar, today)
    body = []
    for i, (label, count) in enumerate([("Contributions", sum(calendar.values())),
                                         ("Current days", current), ("Longest days", longest)]):
        x = 82 + i * 146
        body += [text(x, 97, f"{count:,}", 31, COLORS[i], "middle"),
                 text(x, 122, label, 14, "#ecf5ff", "middle")]
    card("streak", "GitHub Streak", body, 148)


if __name__ == "__main__":
    main()

