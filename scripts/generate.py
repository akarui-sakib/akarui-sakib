#!/usr/bin/env python3
"""Pixel Cat: render the public GitHub activity calendar as animated SVG images.

No third-party packages required. Public contribution data only. The GraphQL
endpoint is attempted first; if the token cannot query the user, the public
contributions calendar is parsed instead. A failed refresh never replaces a
previous successful image with made-up data.
"""
import argparse
import datetime as dt
import html
import json
import math
import os
import re
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets"
USER = "akarui-sakib"
W, H = 920, 302
LEFT, TOP, STEP, CELL = 34, 130, 16, 12

THEMES = {
    "dark": dict(bg="#292321", panel="#352C28", line="#594638", text="#F4EFE6",
                 muted="#D2BDAB", empty="#443933", levels=["#443933","#53634A","#748760","#A1AE78","#D0D8A0"],
                 star="#F8D486", gold="#E6B86E", light="#FFF0C6", paw="#CE9161", shadow="#1E1917"),
    "light": dict(bg="#F4EFE6", panel="#E9E0D1", line="#CCB9A5", text="#362820",
                  muted="#755F50", empty="#DCD2C3", levels=["#DCD2C3","#B7C4A0","#92A67D","#688662","#42664A"],
                  star="#A66D23", gold="#B77B36", light="#FFF4D8", paw="#A66D3C", shadow="#BAA68E")
}

# Reference-inspired original hand-pixel-style artwork, stored as a compact
# transparent nine-frame PNG atlas. All walking frames share the same scale,
# head position, and planted-paw baseline. Frame eight is a curled sleeping pose.
SPRITES = json.loads((OUT / "cat-sprites.json").read_text(encoding="utf-8"))

def esc(value):
    return html.escape(str(value), quote=True)

def cat(width=82, frame=0, sleeping=False):
    idx = 8 if sleeping else frame % 8
    height = width * SPRITES["height"] / SPRITES["width"]
    image = SPRITES["frames"][idx]
    return (f'<image x="0" y="0" width="{width}" height="{height:.3f}" '
            f'href="data:image/png;base64,{image}" style="image-rendering:pixelated" '
            f'preserveAspectRatio="xMidYMid meet"/>')

def walk_sprite(width=82):
    return "".join(f'<g class="stride stride-{f}">{cat(width, frame=f)}</g>' for f in range(8))

def request(url, data=None, token=None):
    headers = {"User-Agent":"PixelCat-Profile-Calendar/1.0","Accept":"application/json" if data else "text/html"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if data:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data else None, headers=headers)
    with urllib.request.urlopen(req, timeout=35) as response:
        return response.read().decode("utf-8")

def graph_days(token, start, end):
    query = """query($login:String!, $from:DateTime!, $to:DateTime!) {
      user(login:$login) { contributionsCollection(from:$from,to:$to) {
        contributionCalendar { weeks { contributionDays { date contributionCount contributionLevel } } }
      } }
    }"""
    reply = json.loads(request("https://api.github.com/graphql", {
        "query":query,"variables":{"login":USER,"from":str(start)+"T00:00:00Z","to":str(end)+"T23:59:59Z"}}, token))
    if reply.get("errors"):
        raise RuntimeError("GraphQL calendar unavailable")
    weeks = reply["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    levels = {"NONE":0,"FIRST_QUARTILE":1,"SECOND_QUARTILE":2,"THIRD_QUARTILE":3,"FOURTH_QUARTILE":4}
    return {d["date"]:(int(d["contributionCount"]), levels.get(d.get("contributionLevel"),min(4,int(d["contributionCount"])))) for w in weeks for d in w["contributionDays"]}

class PublicCalendar(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.days = {}
        self.ids = {}
        self.tip = None
        self.tip_text = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        date, level = a.get("data-date"), a.get("data-level")
        if date and re.fullmatch(r"\d{4}-\d\d-\d\d",date) and (level is not None or a.get("data-count") is not None):
            count = None
            try:
                count = int(a["data-count"])
            except (KeyError, ValueError):
                pass
            try:
                level = int(level) if level is not None else min(4,count or 0)
            except ValueError:
                return
            self.days[date] = (count, max(0,min(4,level)))
            if a.get("id"):
                self.ids[a["id"]] = date
        if tag=="tool-tip":
            self.tip = a.get("for")
            self.tip_text = []
    def handle_data(self, data):
        if self.tip:
            self.tip_text.append(data)
    def handle_endtag(self, tag):
        if tag=="tool-tip" and self.tip:
            date = self.ids.get(self.tip)
            if date:
                words = " ".join(self.tip_text)
                match = re.search(r"([\d,]+)\s+contribution",words,re.I)
                if match:
                    self.days[date] = (int(match[1].replace(",","")), self.days[date][1])
                elif re.search(r"no contributions",words,re.I):
                    self.days[date] = (0, self.days[date][1])
            self.tip = None
            self.tip_text = []

def retrieve(start, end):
    token = os.getenv("GITHUB_TOKEN")
    if token:
        try:
            days = graph_days(token,start,end)
            if len(days) >= 365:
                return days
            raise RuntimeError("Incomplete GraphQL calendar")
        except Exception as err:
            print(f"GraphQL unavailable ({type(err).__name__}); trying public calendar.",file=sys.stderr)
    parser=PublicCalendar()
    parser.feed(request(f"https://github.com/users/{USER}/contributions?from={start}&to={end}"))
    return parser.days

def star(x,y,r,fill):
    return f'<path d="M{x} {y-r}l2 {r-2} {r-2} 2 -{r-2} 2 -2 {r-2} -2 -{r-2} -{r-2} -2 {r-2} -2z" fill="{fill}"/>'

def header():
    # Tiny vintage CRT and original tabby: a single high-contrast illustrated banner.
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="920" height="288" viewBox="0 0 920 288" role="img" aria-label="Tanvir Hasan Sakib. CSE Student, Aspiring Data Scientist, Game Development, Complex Problem solving">
<title>Tanvir Hasan Sakib :3</title>
<defs><pattern id="dots" width="7" height="7" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".7" fill="#E5CAB1" opacity=".24"/></pattern><pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse"><path d="M0 0h4" stroke="#C8D6AA" opacity=".1"/></pattern></defs>
<rect x="1" y="1" width="918" height="286" rx="14" fill="#523A2E" stroke="#8C6B54" stroke-width="2"/>
<rect x="12" y="12" width="896" height="264" rx="8" fill="none" stroke="#B79A80" stroke-opacity=".45"/>
<rect x="540" y="15" width="365" height="258" fill="url(#dots)"/>
<text x="38" y="44" fill="#BFD0A2" font-family="monospace" font-size="13" letter-spacing="2.8">HELLO, WORLD. I'M</text>
<text x="37" y="96" fill="#F4EFE6" font-family="Georgia,serif" font-size="48" letter-spacing="-2">Tanvir Hasan</text>
<text x="37" y="143" fill="#F4EFE6" font-family="Georgia,serif" font-size="48" letter-spacing="-2">Sakib :3</text>
<path d="M40 159H485" stroke="#A68871" stroke-width="1"/>
<g fill="#E2D0BC" font-family="monospace" font-size="16">
<text x="39" y="185">- CSE Student</text>
<text x="39" y="207">- Aspiring Data Scientist</text>
<text x="39" y="229">- Game Development</text>
<text x="39" y="251">- Complex Problem solving</text>
</g>
<!-- CRT desk vignette -->
<g transform="translate(0 31)">
<path d="M576 210H881" stroke="#C4A483" stroke-width="3"/>
<rect x="624" y="42" width="212" height="124" rx="12" fill="#2F221C" opacity=".5"/>
<rect x="613" y="32" width="212" height="124" rx="10" fill="#D9C4A4" stroke="#342720" stroke-width="3"/>
<rect x="626" y="45" width="185" height="91" rx="8" fill="#8E7A5C" stroke="#6A533E" stroke-width="3"/>
<rect x="633" y="52" width="171" height="77" rx="7" fill="#263C2F"/>
<rect x="633" y="52" width="171" height="77" rx="7" fill="url(#scan)"/>
<text x="645" y="75" fill="#B8CDA0" font-family="monospace" font-size="10">&gt; sakib.dev</text>
<text x="645" y="94" fill="#D8E2BD" font-family="monospace" font-size="11">build();</text>
<text x="645" y="113" fill="#D8E2BD" font-family="monospace" font-size="11">play(); <tspan fill="#E4AB69">_</tspan></text>
<circle cx="810" cy="146" r="3" fill="#62794F"/>
<rect x="675" y="156" width="87" height="13" fill="#B19A7E" stroke="#594432" stroke-width="2"/>
<rect x="640" y="169" width="157" height="15" rx="2" fill="#D9C4A4" stroke="#594432" stroke-width="2"/>
<path d="M616 193l181-1 18 16H602z" fill="#CEB28C" stroke="#594432" stroke-width="2"/>
<path d="M624 196h169m-174 5h180m-169-8v13m15-13v13m15-13v13m15-13v13m15-13v13m15-13v13m15-13v13m15-13v13m15-13v13m15-13v13m15-13v13" stroke="#87745D" opacity=".8"/>
<path d="M846 173h28v29q0 7-14 7t-14-7z" fill="#A97047" stroke="#402C21" stroke-width="2"/><ellipse cx="860" cy="173" rx="14" ry="4" fill="#2F211B"/><path d="M874 180q18 0 9 14h-9" fill="none" stroke="#BE926B" stroke-width="3"/><path d="M855 164q-6-6 0-12m8 12q-6-6 0-12" fill="none" stroke="#D5BEA6" opacity=".8"/>
<g transform="translate(521 109)">{cat(112,frame=2)}</g>
</g></svg>'''

def streak(values):
    longest=run=0
    for active in values:
        run=run+1 if active else 0
        longest=max(longest,run)
    current=0
    for active in reversed(values[:-1] if values and not values[-1] else values):
        if not active: break
        current+=1
    return current,longest

def render(days, start, end, theme, bootstrap=False):
    p=THEMES[theme]
    sunday=start-dt.timedelta(days=(start.weekday()+1)%7)
    dated=[]
    for k in range((end-start).days+1):
        day=start+dt.timedelta(days=k)
        off=(day-sunday).days
        count,level=days.get(str(day),(None,0))
        dated.append((day,off//7,off%7,count,level))
    weeks=max(x[1] for x in dated)+1
    active=[d for d in dated if d[4]>0]
    current,longest=streak([d[4]>0 for d in dated])
    counts=[d[3] for d in dated if d[4]>0]
    has_counts=all(c is not None for c in counts)
    total=sum(c for c in counts if c is not None) if has_counts else None
    # Walk at a distance-based pace rather than bobbing between calendar cells.
    # Each successful collection gets a short planted stance.
    positions=[(LEFT+d[1]*STEP+CELL/2, TOP+d[2]*STEP+CELL/2) for d in active]
    start_pos=(45,TOP+50)
    if not positions:
        positions=[(LEFT+(weeks-1)*STEP,TOP+40)]
    previous=start_pos
    segments=[]
    for x,y in positions:
        distance=math.hypot(x-previous[0],y-previous[1])
        segments.append(max(.25,distance/45)+.14)
        previous=x,y
    base_travel=sum(segments)
    # Dense calendars run a little faster; sparse calendars retain a true stroll.
    travel=min(86,max(16,base_travel))
    duration=travel+6
    scale=travel/base_travel
    css=[]
    points=[(0,*start_pos)]
    elapsed=0
    for i,((x,y),segment) in enumerate(zip(positions,segments)):
        pause=min(.14*scale,.18)
        elapsed+=segment*scale-pause
        hit=elapsed/duration*100
        points.append((hit,x,y))
        elapsed+=pause
        points.append((elapsed/duration*100,x,y))
        if active:
            pre=max(0,hit-.06)
            after=min(98,hit+max(.3,65/duration))
            css.append(f'@keyframes c{i}{{0%,{pre:.3f}%{{opacity:1}}{hit:.3f}%,100%{{opacity:0}}}}')
            css.append(f'@keyframes b{i}{{0%,{pre:.3f}%{{opacity:0}}{hit:.3f}%{{opacity:1}}{after:.3f}%,100%{{opacity:0}}}}')
            css.append(f'@keyframes p{i}{{0%,{pre:.3f}%{{opacity:0}}{after:.3f}%,100%{{opacity:1}}}}')
    last=points[-1]
    end_time=travel/duration*100
    meow_end=(travel+1.5)/duration*100
    sleep_time=(travel+1.7)/duration*100
    fade_time=(duration-.5)/duration*100
    points.extend([(fade_time,last[1],last[2]),(100,*start_pos)])
    path="".join(f"{t:.5f}%{{transform:translate({x:.2f}px,{y:.2f}px)}}" for t,x,y in points)
    css.extend([
        "@keyframes route{"+path+"}",
        f"@keyframes meow{{0%,{end_time:.3f}%{{opacity:0}}{end_time+.1:.3f}%,{meow_end:.3f}%{{opacity:1}}{sleep_time:.3f}%,100%{{opacity:0}}}}",
        f"@keyframes walkOn{{0%,{end_time-.04:.3f}%{{opacity:1}}{end_time:.3f}%,100%{{opacity:0}}}}",
        f"@keyframes restOn{{0%,{end_time-.04:.3f}%{{opacity:0}}{end_time:.3f}%,{sleep_time-.04:.3f}%{{opacity:1}}{sleep_time:.3f}%,100%{{opacity:0}}}}",
        f"@keyframes sleep{{0%,{sleep_time-.04:.3f}%{{opacity:0}}{sleep_time:.3f}%,{fade_time:.3f}%{{opacity:1}}100%{{opacity:0}}}}",
        f"@keyframes disappear{{0%,{fade_time-.8:.3f}%{{opacity:1}}{fade_time:.3f}%,100%{{opacity:0}}}}",
        f'.route{{animation:route {duration:.3f}s linear infinite;transform:translate(45px,{TOP+50}px)}}',
        f'.catVisibility{{animation:disappear {duration:.3f}s linear infinite}}',
        f'.walking{{animation:walkOn {duration:.3f}s linear infinite}}',
        f'.rest{{opacity:0;animation:restOn {duration:.3f}s linear infinite}}',
        f'.sleep{{opacity:0;animation:sleep {duration:.3f}s linear infinite}}',
        f'.meow{{opacity:0;animation:meow {duration:.3f}s linear infinite}}',
        '.stride{opacity:0}.stride-0{opacity:1}',
    ])
    for frame in range(8):
        begin=frame*12.5
        finish=(frame+1)*12.5
        keys=(f"0%{{opacity:1}}{finish}%{{opacity:0}}100%{{opacity:0}}" if frame==0 else
              f"0%{{opacity:0}}{begin}%{{opacity:1}}{finish}%{{opacity:0}}100%{{opacity:0}}")
        # Discrete frame changes, no transparency or game-like floating.
        css.append(f'@keyframes stride{frame}{{{keys}}}.stride-{frame}{{animation:stride{frame} .76s steps(1,end) infinite}}')
    css.append('@media (prefers-reduced-motion:reduce){.route,.catVisibility,.meow,.star,.spark,.paw,.sleep,.rest,.walking,.stride{animation:none!important}.meow,.spark,.paw,.sleep,.walking{opacity:0!important}.rest{opacity:1!important}}')
    title="Pixel Cat • The Commit Collector"
    desc="A pixel cat collects stars from the public GitHub contribution calendar. Each square is one day."
    a=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title desc">',
       f'<title id="title">{esc(title)}</title><desc id="desc">{esc(desc)}</desc>',
       '<style>'+''.join(css)+'</style>',
       f'<rect x="1" y="1" width="{W-2}" height="{H-2}" rx="13" fill="{p["bg"]}" stroke="{p["line"]}" stroke-width="2"/>',
       f'<rect x="14" y="14" width="{W-28}" height="51" rx="7" fill="{p["panel"]}"/>',
       f'<text x="28" y="36" fill="{p["text"]}" font-family="monospace" font-weight="bold" font-size="18">PIXEL CAT</text>',
       f'<text x="28" y="53" fill="{p["muted"]}" font-family="monospace" font-size="11" letter-spacing="1">THE COMMIT COLLECTOR</text>']
    if bootstrap:
        hud=[("CALENDAR","Awaiting first refresh")]
    else:
        hud=[("CONTRIBUTIONS",str(total) if total is not None else "public calendar"),("ACTIVE DAYS",str(len(active))),("LONGEST STREAK",str(longest)+"d")]
    for i,(label,value) in enumerate(hud):
        x=550+118*i if len(hud)>1 else 687
        a.append(f'<text x="{x}" y="31" fill="{p["muted"]}" font-family="monospace" font-size="9">{esc(label)}</text><text x="{x}" y="51" fill="{p["gold"]}" font-family="monospace" font-weight="bold" font-size="{17 if len(hud)>1 else 11}">{esc(value)}</text>')
    # Calendar background with one cell per date; true levels are immutable.
    prior_month=None
    active_index=0
    for day,col,row,count,level in dated:
        x,y=LEFT+col*STEP,TOP+row*STEP
        if row==0 and day.month!=prior_month:
            a.append(f'<text x="{x}" y="{TOP-12}" fill="{p["muted"]}" font-family="monospace" font-size="10">{day.strftime("%b")}</text>')
            prior_month=day.month
        tooltip=day.isoformat()+(" • "+str(count)+" contributions" if count is not None else " • active day" if level else " • no public activity")
        a.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{p["levels"][level]}"><title>{esc(tooltip)}</title></rect>')
        if level and not bootstrap:
            cx,cy=x+CELL//2,y+CELL//2
            a.append(f'<g class="star" style="animation:c{active_index} {duration:.3f}s linear infinite">{star(cx,cy,4,p["star"])}</g>')
            a.append(f'<g class="spark" opacity="0" style="animation:b{active_index} {duration:.3f}s linear infinite" fill="{p["gold"]}"><rect x="{cx-8}" y="{cy-8}" width="3" height="3"/><rect x="{cx+6}" y="{cy-8}" width="3" height="3"/><rect x="{cx-8}" y="{cy+6}" width="3" height="3"/><rect x="{cx+6}" y="{cy+6}" width="3" height="3"/></g>')
            a.append(f'<g class="paw" opacity="0" style="animation:p{active_index} {duration:.3f}s linear infinite" fill="{p["paw"]}"><circle cx="{cx}" cy="{cy+2}" r="2.4"/><circle cx="{cx-3}" cy="{cy-2}" r="1.2"/><circle cx="{cx}" cy="{cy-3.4}" r="1.2"/><circle cx="{cx+3}" cy="{cy-2}" r="1.2"/></g>')
            active_index+=1
    # Cat's paws land on the tile. Separate walking, resting and curled poses.
    a.append(f'<g class="route"><g class="catVisibility"><ellipse cy="5" rx="30" ry="4" fill="{p["shadow"]}" opacity=".42"/><g class="walking" transform="translate(-41,-68)">{walk_sprite(82)}</g><g class="rest" transform="translate(-41,-68)">{cat(82,frame=2)}</g><g class="sleep"><g transform="translate(-41,-68)">{cat(82,sleeping=True)}</g><text x="-1" y="-50" fill="{p["gold"]}" font-family="monospace" font-weight="bold" font-size="11">z z z</text></g><g class="meow" transform="translate(-35,-87)"><rect x="0" y="0" width="72" height="19" rx="5" fill="{p["panel"]}" stroke="{p["line"]}"/><path d="M30 19l5 5 5-5" fill="{p["panel"]}" stroke="{p["line"]}"/><text x="36" y="13" fill="{p["gold"]}" text-anchor="middle" font-size="11" font-family="monospace">meow :3</text></g></g></g>')
    a.append(f'<path d="M28 254H{W-28}" stroke="{p["line"]}"/>')
    bottom=("Waiting for GitHub's first automated data refresh." if bootstrap else f"{start.strftime('%d %b %Y')} – {end.strftime('%d %b %Y')}   ·   {current}d current streak")
    a.append(f'<text x="28" y="278" fill="{p["muted"]}" font-family="monospace" font-size="11">{esc(bottom)}</text>')
    a.append(f'<text x="{W-28}" y="278" fill="{p["gold"]}" text-anchor="end" font-family="monospace" font-size="11">{"A tiny cat is getting ready…" if bootstrap else "●  Real GitHub activity • updated daily"}</text></svg>')
    return "".join(a)

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--bootstrap",action="store_true",help="Create an explicitly labeled empty waiting image")
    cli.add_argument("--snapshot",type=Path,help="Render a verified local date-to-[count,level] calendar")
    cli.add_argument("--end",type=dt.date.fromisoformat,default=dt.datetime.now(dt.timezone.utc).date())
    args=cli.parse_args()
    end=args.end
    start=end-dt.timedelta(days=364)
    if args.bootstrap:
        days={}
    elif args.snapshot:
        days=json.loads(args.snapshot.read_text())
    else:
        days=retrieve(start,end)
        in_range={d for d in days if str(start)<=d<=str(end)}
        if len(in_range)<365:
            raise RuntimeError(f"Calendar incomplete: only {len(in_range)} dated cells. Keeping previous images.")
    OUT.mkdir(exist_ok=True)
    (OUT/"header.svg").write_text(header(),encoding="utf-8")
    for theme in THEMES:
        (OUT/f"pixel-cat-{theme}.svg").write_text(render(days,start,end,theme,args.bootstrap),encoding="utf-8")
    print(f"Generated {len(days)} calendar entries in both color themes.")

if __name__=="__main__":
    main()
