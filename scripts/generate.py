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
W, H = 920, 286
LEFT, TOP, STEP, CELL = 34, 114, 16, 12

THEMES = {
    "dark": dict(bg="#292321", panel="#352C28", line="#594638", text="#F4EFE6",
                 muted="#D2BDAB", empty="#443933", levels=["#443933","#53634A","#748760","#A1AE78","#D0D8A0"],
                 star="#F8D486", gold="#E6B86E", light="#FFF0C6", paw="#CE9161", shadow="#1E1917"),
    "light": dict(bg="#F4EFE6", panel="#E9E0D1", line="#CCB9A5", text="#362820",
                  muted="#755F50", empty="#DCD2C3", levels=["#DCD2C3","#B7C4A0","#92A67D","#688662","#42664A"],
                  star="#A66D23", gold="#B77B36", light="#FFF4D8", paw="#A66D3C", shadow="#BAA68E")
}

# Original 36x26 pixel tabby. The four legs have separate gait phases,
# with planted feet travelling back and lifted feet swinging forward.
CW, CH = 36, 26
PIXELS = {
    "o":"#35251E", "d":"#754128", "f":"#AE633B", "r":"#CB7535",
    "m":"#E89A4C", "l":"#F8B76A", "h":"#FFD08A", "w":"#FFF0CF",
    "c":"#E9C392", "p":"#D98279", "e":"#2A241F", "i":"#78AAB2",
    "s":"#FFFBF0"
}

def esc(value):
    return html.escape(str(value), quote=True)

def poly_mask(points):
    """Rasterize onto the pixel grid, no external libraries required."""
    result=set()
    for y in range(CH):
        for x in range(CW):
            px,py=x+.5,y+.5
            inside=False
            for i,(ax,ay) in enumerate(points):
                bx,by=points[i-1]
                if (ay>py)!=(by>py) and px < (bx-ax)*(py-ay)/(by-ay)+ax:
                    inside=not inside
            if inside:
                result.add((x,y))
    return result

def paint(grid, points, color, outlined=False):
    pixels=poly_mask(points)
    if outlined:
        for x,y in pixels:
            for ox,oy in ((-1,0),(1,0),(0,-1),(0,1)):
                q=(x+ox,y+oy)
                if 0<=q[0]<CW and 0<=q[1]<CH:
                    grid[q]="o"
    for p in pixels:
        grid[p]=color

def dots(grid, color, points):
    for x,y in points:
        if 0<=x<CW and 0<=y<CH:
            grid[x,y]=color

def sprite_grid(frame=0, sleeping=False):
    g={}
    if sleeping:
        # A curled up tabby with a tucked tail, closed eyes and folded paws.
        paint(g,[(5,15),(7,10),(12,8),(21,8),(27,10),(29,16),(26,21),(10,21),(5,18)],"m",True)
        paint(g,[(7,15),(9,12),(17,11),(22,13),(20,16),(11,17),(9,19),(17,20),(24,19),(24,21),(10,22),(6,19)],"r",True)
        paint(g,[(10,12),(13,10),(15,10),(14,14),(11,15)],"f")
        paint(g,[(18,9),(21,9),(22,12),(20,14),(18,12)],"f")
        paint(g,[(21,14),(25,12),(29,13),(32,16),(32,19),(29,21),(21,21),(19,18)],"m",True)
        paint(g,[(22,14),(22,8),(26,11),(28,14)],"l",True)
        paint(g,[(28,13),(31,9),(32,15)],"l",True)
        paint(g,[(23,11),(24,12),(24,14),(23,13)],"p")
        paint(g,[(26,17),(30,16),(32,18),(31,20),(25,20),(24,19)],"w")
        dots(g,"o",[(24,16),(25,16),(26,17),(29,16),(30,16)])
        dots(g,"p",[(31,17)])
        paint(g,[(22,20),(27,20),(28,22),(22,22)],"w",True)
        return g

    # Tail is long, raised, articulated and ringed like an orange tabby's.
    sway=(0,-1,-1,0,1,1,0,0)[frame%8]
    paint(g,[(10,14),(8,15),(5,14),(3,12),(2,9+sway),(2,5+sway),(4,4+sway),(5,5+sway),
             (5,9+sway),(6,11),(9,11),(11,12)],"m",True)
    paint(g,[(2,6+sway),(5,6+sway),(5,8+sway),(2,8+sway)],"r")
    paint(g,[(3,10+sway),(6,9+sway),(7,11),(5,12)],"r")
    dots(g,"h",[(3,5+sway),(3,6+sway),(4,5+sway)])
    # A natural four-beat gait. Far feet are shaded and offset in depth.
    stride=((3,0),(1,0),(0,0),(-2,0),(-3,0),(-1,2),(1,3),(3,2))
    def leg(hip, phase, far=False, front=False):
        dx,lift=stride[(frame+phase)%8]
        floor=23-int(far)-lift
        ankle=hip+dx
        joint=hip+(1 if front else -1)+(dx//2)
        fur="f" if far else "m"
        paint(g,[(hip-2,16),(hip+2,16),(joint+2,19),(ankle+1,floor-2),
                 (ankle+3,floor-1),(ankle+3,floor+1),(ankle-1,floor+1),
                 (ankle-2,floor-1),(joint-2,20),(hip-3,18)],fur,True)
        paint(g,[(ankle-1,floor-1),(ankle+2,floor-1),(ankle+3,floor+1),(ankle-1,floor+1)],
              "c" if far else "w")
        dots(g,"d",[(joint,19)])
    leg(12,4,True)
    leg(25,6,True,True)
    # Torso: visible shoulders and haunch, elongated back, warm light and tabby stripes.
    paint(g,[(9,12),(11,10),(15,9),(21,9),(25,10),(27,13),(27,17),
             (24,19),(13,19),(10,17),(9,15)],"m",True)
    paint(g,[(11,11),(15,10),(21,10),(24,11),(24,13),(15,12),(11,14)],"l")
    paint(g,[(10,16),(13,18),(24,18),(25,16),(26,15),(26,18),(23,19),(13,19)],"r")
    paint(g,[(15,17),(20,17),(23,16),(24,18),(21,19),(15,19)],"c")
    paint(g,[(12,10),(14,10),(14,12),(13,14),(11,14),(12,12)],"r")
    paint(g,[(17,9),(19,10),(18,12),(18,15),(16,14),(17,12)],"r")
    paint(g,[(21,10),(23,10),(23,12),(22,14),(20,13)],"r")
    # Near legs are drawn after the torso: four feet, not a sliding silhouette.
    leg(13,0)
    leg(24,2,False,True)
    # Head and two pointed ears. Slight three-quarter view gives both eyes and muzzle.
    paint(g,[(21,5),(21,1),(24,2),(27,5),(29,5),(32,1),(34,2),(34,8),
             (35,10),(35,13),(33,16),(29,17),(24,16),(21,13),(20,10)],"m",True)
    paint(g,[(22,2),(24,3),(25,6),(22,6)],"p")
    paint(g,[(32,3),(33,2),(33,7),(30,6)],"p")
    paint(g,[(23,6),(27,5),(31,5),(33,8),(32,9),(28,8),(24,9)],"l")
    paint(g,[(26,5),(27,5),(27,7),(26,8),(25,7)],"r")
    paint(g,[(29,5),(30,5),(30,8),(29,9),(28,7)],"r")
    paint(g,[(21,9),(23,9),(24,10),(22,11),(21,11)],"r")
    paint(g,[(33,9),(35,10),(35,11),(33,11)],"r")
    # Big dark, blue-green eyes with glints; cream muzzle, cheeks and bib.
    paint(g,[(23,10),(24,9),(26,9),(27,10),(27,12),(25,13),(23,12)],"e")
    paint(g,[(30,9),(32,9),(33,10),(33,12),(31,13),(30,12)],"e")
    dots(g,"i",[(24,11),(25,12),(31,11),(32,12)])
    dots(g,"s",[(24,10),(31,10)])
    paint(g,[(26,13),(28,12),(30,12),(32,13),(34,13),(34,15),(31,16),(27,16),(24,14)],"w")
    dots(g,"p",[(28,13),(29,13),(30,13)])
    dots(g,"o",[(29,14),(28,15),(30,15)])
    dots(g,"d",[(25,13),(25,14),(33,14)])
    paint(g,[(24,16),(29,17),(28,19),(25,20),(24,18)],"w")
    return g

def cat(pixel=2, x=0, y=0, frame=0, sleeping=False):
    # Merge neighbouring pixels of the same colour to keep animations lightweight.
    grid=sprite_grid(frame, sleeping)
    parts=[]
    for ry in range(CH):
        rx=0
        while rx<CW:
            c=grid.get((rx,ry))
            if not c:
                rx+=1
                continue
            end=rx+1
            while end<CW and grid.get((end,ry))==c:
                end+=1
            parts.append(f'<rect x="{x+rx*pixel}" y="{y+ry*pixel}" width="{(end-rx)*pixel}" height="{pixel}" fill="{PIXELS[c]}"/>')
            rx=end
    return '<g shape-rendering="crispEdges">'+"".join(parts)+'</g>'

def walk_sprite(pixel=2):
    # Fixed-size frames; CSS swaps them discretely rather than crossfading.
    return "".join(f'<g class="stride stride-{f}">{cat(pixel, frame=f)}</g>' for f in range(8))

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
<g transform="translate(526 134)">{cat(3,frame=2)}</g>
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
    start_pos=(40,TOP+50)
    if not positions:
        positions=[(LEFT+(weeks-1)*STEP,TOP+40)]
    previous=start_pos
    segments=[]
    for x,y in positions:
        distance=math.hypot(x-previous[0],y-previous[1])
        segments.append(max(.25,distance/48)+.14)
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
        f'.route{{animation:route {duration:.3f}s linear infinite;transform:translate(40px,{TOP+50}px)}}',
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
        css.append(f'@keyframes stride{frame}{{{keys}}}.stride-{frame}{{animation:stride{frame} .64s steps(1,end) infinite}}')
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
    a.append(f'<g class="route"><g class="catVisibility"><ellipse cy="5" rx="28" ry="4" fill="{p["shadow"]}" opacity=".42"/><g class="walking" transform="translate(-36,-46)">{walk_sprite(2)}</g><g class="rest" transform="translate(-36,-46)">{cat(2,frame=2)}</g><g class="sleep"><g transform="translate(-36,-42)">{cat(2,sleeping=True)}</g><text x="-1" y="-36" fill="{p["gold"]}" font-family="monospace" font-weight="bold" font-size="11">z z z</text></g><g class="meow" transform="translate(-35,-69)"><rect x="0" y="0" width="72" height="19" rx="5" fill="{p["panel"]}" stroke="{p["line"]}"/><path d="M30 19l5 5 5-5" fill="{p["panel"]}" stroke="{p["line"]}"/><text x="36" y="13" fill="{p["gold"]}" text-anchor="middle" font-size="11" font-family="monospace">meow :3</text></g></g></g>')
    a.append(f'<path d="M28 238H{W-28}" stroke="{p["line"]}"/>')
    bottom=("Waiting for GitHub's first automated data refresh." if bootstrap else f"{start.strftime('%d %b %Y')} – {end.strftime('%d %b %Y')}   ·   {current}d current streak")
    a.append(f'<text x="28" y="262" fill="{p["muted"]}" font-family="monospace" font-size="11">{esc(bottom)}</text>')
    a.append(f'<text x="{W-28}" y="262" fill="{p["gold"]}" text-anchor="end" font-family="monospace" font-size="11">{"A tiny cat is getting ready…" if bootstrap else "●  Real GitHub activity • updated daily"}</text></svg>')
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
