#!/usr/bin/env python3
"""Generate an original isometric contribution district from GitHub calendar data."""
import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path
import urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

OUT = Path("assets/generated/vex-city.svg")
QUERY = """query($login:String!, $from:DateTime!, $to:DateTime!) {
  user(login:$login) { contributionsCollection(from:$from,to:$to) {
    contributionCalendar { weeks { contributionDays { date contributionCount } } }
  } }
}"""

def get_days(login, token, today):
    start = today - dt.timedelta(days=364)
    variables = {"login": login, "from": str(start)+"T00:00:00Z",
                 "to": str(today)+"T23:59:59Z"}
    req = urllib.request.Request("https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": "Bearer "+token, "Content-Type": "application/json",
                 "User-Agent": "vex-city-profile"})
    with urllib.request.urlopen(req, timeout=40) as response:
        payload = json.load(response)
    if payload.get("errors"):
        raise RuntimeError("GitHub contribution query failed")
    weeks = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = {dt.date.fromisoformat(d["date"]): int(d["contributionCount"])
            for w in weeks for d in w["contributionDays"]
            if start <= dt.date.fromisoformat(d["date"]) <= today}
    expected = {start+dt.timedelta(days=i) for i in range(365)}
    if set(days) != expected or any(n < 0 for n in days.values()):
        raise ValueError("Incomplete or invalid calendar; retaining previous asset")
    return days

def render(days):
    start, end = min(days), max(days)
    origin = start-dt.timedelta(days=(start.weekday()+1)%7)
    total = sum(days.values())
    active = sum(n>0 for n in days.values())
    peak = max(days.values())
    palette = ["#263a48","#307b6d","#49ad95","#79e5bc","#bdffe0"]
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 390" width="960" height="390" role="img" aria-labelledby="t d"><title id="t">VEX City contribution district</title><desc id="d">{total} contributions across {active} active days from {start} to {end}. Each plot is one day; higher buildings represent more contributions on a square-root scale.</desc>',
           '<defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="#142331"/><stop offset="1" stop-color="#080f17"/></linearGradient></defs>',
           '<style>@keyframes glow{0%,100%{opacity:.45}50%{opacity:1}}.beacon{animation:glow 3s ease-in-out infinite}@media(prefers-reduced-motion:reduce){.beacon{animation:none}}</style>',
           '<rect x="1" y="1" width="958" height="388" rx="18" fill="url(#bg)" stroke="#354957"/>',
           '<g font-family="ui-monospace,Consolas,monospace"><text x="25" y="29" fill="#79f5d0" font-size="15" font-weight="bold" letter-spacing="2">VEX CITY / CONTRIBUTION DISTRICT</text>',
           f'<text x="25" y="51" fill="#a9bdcb" font-size="12">{start} — {end} UTC · one plot per day</text>',
           f'<text x="935" y="29" text-anchor="end" fill="#f0f6fc" font-size="14">{total:,} contributions / {active} active days</text>',
           f'<text x="935" y="51" text-anchor="end" fill="#a9bdcb" font-size="12">Peak day: {peak:,}</text></g>']
    def poly(points, color, extra=""):
        return '<polygon points="'+ " ".join(f"{x:.1f},{y:.1f}" for x,y in points)+f'" fill="{color}" {extra}/>'
    weeks = {}
    for date, n in sorted(days.items()):
        i = (date-origin).days
        w, d = divmod(i, 7)
        weeks[w] = weeks.get(w,0)+n
        x = 35+15.5*w+6*d
        y = 164+1.05*w+13*d
        h = 0 if n == 0 else 7+min(104, 104*math.sqrt(n/max(peak,1)))
        level = 0 if n==0 else min(4, 1+int(3*n/max(peak,1)))
        a,b,c,e = (x,y),(x+12,y+3),(x+17,y-2),(x+5,y-5)
        svg.append(f'<g><title>{date}: {n} contributions</title>')
        svg.append(poly([a,b,c,e], "#263a48", 'stroke="#4a6575" stroke-width=".4"'))
        if n:
            top = [(px,py-h) for px,py in (a,b,c,e)]
            svg.extend([poly([a,b,top[1],top[0]],"#246557"),
                        poly([b,c,top[2],top[1]],"#163e49"),
                        poly(top,palette[level], 'stroke="#b0e8d2" stroke-width=".35"')])
            for row in range(1,int(h//12)):
                yy=y-row*10
                svg.append(f'<path d="M{x+2:.1f} {yy:.1f}l7 1.8" stroke="#9fe8cb" stroke-width=".8" opacity=".65"/>')
            if n==peak:
                svg.append(f'<circle cx="{x+8:.1f}" cy="{y-h-1:.1f}" r="2.5" fill="#c5ffe5" class="beacon"/>')
        svg.append("</g>")
    # Weekly signal uses the same real counts, not decorative random bars.
    svg.append('<path d="M25 310H935" stroke="#354957"/>')
    svg.append('<g font-family="ui-monospace,Consolas,monospace" font-size="11" fill="#a9bdcb"><text x="25" y="329">WEEKLY SIGNAL</text><text x="935" y="329" text-anchor="end">Normalized building height · square-root scale</text></g>')
    maxweek=max(weeks.values(),default=1) or 1
    for w,n in sorted(weeks.items()):
        h=24*n/maxweek
        svg.append(f'<rect x="{26+w*17:.1f}" y="{359-h:.1f}" width="11" height="{max(h,1):.1f}" rx="1.5" fill="{palette[2] if n else palette[0]}"><title>Week {w+1}: {n} contributions</title></rect>')
    svg.append('<g font-family="ui-monospace,Consolas,monospace" font-size="10" fill="#a9bdcb"><text x="25" y="378">OLDER → RECENT</text><text x="935" y="378" text-anchor="end">Source: GitHub contribution calendar · API-visible activity</text></g></svg>')
    result="\n".join(svg)+"\n"
    ET.fromstring(result)
    return result

def self_test():
    start=dt.date(2025,1,1)
    days={start+dt.timedelta(days=i):i%17 for i in range(365)}
    out=render(days)
    root=ET.fromstring(out)
    titles=[e.text for e in root.iter("{http://www.w3.org/2000/svg}title")]
    assert sum("contributions" in t and ":" in t and not t.startswith("Week") for t in titles if t)==365
    assert f"{sum(days.values()):,} contributions" in out
    empty=render({d:0 for d in days})
    assert "0 contributions / 0 active days" in empty
    print("VEX City tests passed: 365 plots, totals, zero-activity calendar, valid XML")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args=parser.parse_args()
    if args.self_test:
        self_test()
        return
    days=get_days(os.environ["GITHUB_USER"],os.environ["GITHUB_TOKEN"],dt.datetime.now(dt.timezone.utc).date())
    svg=render(days)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    temp=OUT.with_suffix(".tmp")
    temp.write_text(svg,encoding="utf-8")
    temp.replace(OUT)
    print("Generated VEX City from 365 API calendar days.")

if __name__=="__main__":
    main()
