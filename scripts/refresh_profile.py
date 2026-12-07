"""Refresh public ZVM release downloads and the latest blog links."""
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from html import escape
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.github.com/repos/tristanisham/zvm/releases"
FEED = "https://www.tristanisham.com/rss"
START, END = "<!-- latest-writing:start -->", "<!-- latest-writing:end -->"


def get(url):
    headers = {"User-Agent": "tristanisham-profile-refresh"}
    token = os.environ.get("GH_TOKEN")
    if url.startswith(API) and token:
        headers["Authorization"] = "Bearer " + token
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=25) as response:
        return response.read(2_000_000)


def release_rows(releases):
    rows = []
    for release in releases:
        tag = release["tag_name"]
        if release["draft"] or release["prerelease"] or not re.fullmatch(r"v?\d+\.\d+\.\d+", tag):
            continue
        assets = [a for a in release["assets"] if re.fullmatch(r"zvm(?:[-_][\w.-]+)?\.(?:tar(?:\.(?:gz|xz|zst))?|tgz|zip|exe)", a["name"], re.I)]
        if assets:
            rows.append((tag, datetime.fromisoformat(release["published_at"]), sum(a["download_count"] for a in assets)))
    return sorted(rows, key=lambda r: r[1], reverse=True)


def chart(rows):
    latest, date, _ = rows[0]
    width, height = 640, 342
    highest = max(1, *(n for _, _, n in rows))
    desc = "; ".join(f"{version}: {n:,} downloads" for version, _, n in rows)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        '<title id="title">ZVM downloads</title>',
        f'<desc id="desc">{escape(desc)}. GitHub release binaries only. Totals since each release.</desc>',
        '<rect x="1" y="1" width="638" height="340" rx="17" fill="#141920" stroke="#334151" stroke-width="2"/>',
        '<g font-family="system-ui, sans-serif">',
        '<text x="26" y="40" font-size="25" font-weight="700" fill="#F7F9FC">ZVM downloads</text>',
        f'<text x="26" y="67" font-size="16" fill="#B9C5D4">Latest release: {escape(latest)} · {date:%b %d, %Y}</text>',
    ]
    for i, (version, _, count) in enumerate(rows):
        y = 91 + i * 34
        color = "#F7A840" if i == 0 else "#839CB7"
        bar = max(3, round(418 * count / highest)) if count else 0
        out.extend([
            f'<text x="26" y="{y + 16}" font-size="17" fill="#E8EDF4">{escape(version)}</text>',
            f'<rect x="112" y="{y}" width="418" height="19" rx="5" fill="#263342"/>',
            f'<rect x="112" y="{y}" width="{bar}" height="19" rx="5" fill="{color}"/>',
            f'<text x="612" y="{y + 16}" font-size="17" text-anchor="end" fill="#F7F9FC">{count:,}</text>',
        ])
    out.extend([
        '<text x="26" y="319" font-size="15" fill="#B9C5D4">GitHub release binaries only · totals since each release</text>',
        "</g></svg>",
    ])
    return "\n".join(out) + "\n"


def writing(data):
    items = []
    for item in ET.fromstring(data).findall("./channel/item"):
        link = item.findtext("link", "").strip()
        u = urlsplit(link)
        if u.scheme != "https" or u.netloc not in {"tristanisham.com", "www.tristanisham.com"} or not u.path.startswith("/blog/"):
            continue
        title = " ".join(item.findtext("title", "").split())
        if not title:
            continue
        date = parsedate_to_datetime(item.findtext("pubDate", ""))
        title = re.sub(r"([\\\\\[\]`*_])", r"\\\1", escape(title, quote=False))
        safe_link = quote(link, safe=":/%?=&#+~.-_")
        items.append((date, f"- [{title}]({safe_link}) · {date:%b %d, %Y}"))
    if len(items) < 2:
        raise ValueError("RSS did not supply two usable posts")
    return "\n".join(line for _, line in sorted(items, reverse=True)[:2])


def update(path, content):
    if not path.exists() or path.read_text(encoding="utf-8") != content:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def main():
    rows = []
    for page in range(1, 4):
        rows.extend(release_rows(json.loads(get(f"{API}?per_page=30&page={page}"))))
        if len(rows) >= 6:
            break
    if len(rows) < 6:
        raise ValueError("GitHub API did not supply six verified ZVM releases")
    posts = writing(get(FEED))
    p = ROOT / "README.md"
    readme = p.read_text(encoding="utf-8")
    if readme.count(START) != 1 or readme.count(END) != 1:
        raise ValueError("README writing markers are missing or repeated")
    head, tail = readme.split(START)
    _, tail = tail.split(END, 1)
    update(ROOT / "assets" / "zvm-downloads.svg", chart(rows[:6]))
    update(p, f"{head}{START}\n{posts}\n{END}{tail}")


if __name__ == "__main__":
    main()

