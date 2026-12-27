"""Render the latest 31 days of public GitHub activity without a chart service."""
import json
import subprocess
from datetime import date
from pathlib import Path

query = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

def badge(label, number, color):
    value = f"{number:,}"
    split = 12 + 7 * len(label)
    width = split + 14 + 7 * len(value)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" role="img" aria-label="{label}: {value}">
<title>{label}: {value}</title>
<rect width="{width}" height="20" fill="{color}"/>
<rect width="{split}" height="20" fill="#112239"/>
<g fill="#fff" font-family="monospace" font-size="11" text-anchor="middle">
<text x="{split/2}" y="14">{label}</text>
<text x="{(width+split)/2}" y="14">{value}</text>
</g></svg>
"""

def graph(days):
    dates = [date.fromisoformat(day["date"]) for day in days]
    values = [int(day["contributionCount"]) for day in days]
    peak = max(4, ((max(values) + 3) // 4) * 4)
    points = [(48 + i * 28, 204 - round(n * 144 / peak)) for i, n in enumerate(values)]
    line = " ".join(f"{x},{y}" for x, y in points)
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="936" height="250" viewBox="0 0 936 250" font-family="monospace" fill="#bae1ff">',
        f'<title>Contribution Activity, {dates[0]} to {dates[-1]}</title>',
        '<rect width="936" height="250" fill="#112239"/>',
        '<text x="24" y="31" font-size="18" font-weight="bold">Contribution Activity</text>',
        f'<text x="910" y="31" text-anchor="end" fill="#a4e7de">{sum(values)} contributions / 31 days</text>',
    ]
    for i in range(5):
        y = 204 - i * 36
        out.append(f'<path d="M48 {y}H888" stroke="#395573" stroke-dasharray="4 5"/>')
        out.append(f'<text x="38" y="{y+4}" text-anchor="end">{peak*i//4}</text>')
    out.append(f'<polygon points="48,204 {line} 888,204" fill="#6588ab" opacity=".32"/>')
    out.append(f'<polyline points="{line}" fill="none" stroke="#a4e7de" stroke-width="2.5"/>')
    for i, (x, y) in enumerate(points):
        out.append(f'<rect x="{x-3}" y="{y-3}" width="6" height="6" fill="#ffd6a1"><title>{dates[i]} / {values[i]}</title></rect>')
        if i % 5 == 0:
            out.append(f'<text x="{x}" y="232" text-anchor="middle">{dates[i]:%b %d}</text>')
    return "\n".join(out + ["</svg>", ""])

if __name__ == "__main__":
    result = subprocess.check_output(["gh", "api", "graphql", "-f", "query=" + query, "-f", "login=Oriacgz"])
    user = json.loads(result)["data"]["user"]
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [day for week in weeks for day in week["contributionDays"]][-31:]
    if len(days) != 31:
        raise ValueError("Incomplete contribution calendar")
    Path("dist").mkdir(exist_ok=True)
    Path("dist/activity.svg").write_text(graph(days), encoding="ascii")

    # Sum stars on public, non-fork repositories across all pages.
    counts = subprocess.check_output([
        "gh", "api", "--paginate", "users/Oriacgz/repos?type=owner&per_page=100",
        "--jq", ".[] | select(.fork == false) | .stargazers_count"
    ])
    stars = sum(map(int, counts.split()))
    Path("dist/stars.svg").write_text(badge("Stars", stars, "#956230"), encoding="ascii")
    Path("dist/followers.svg").write_text(
        badge("Followers", user["followers"]["totalCount"], "#316f70"), encoding="ascii"
    )
