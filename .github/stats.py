"""Render public GitHub activity. No credentials or private repository access."""
import collections
import datetime as dt
import html
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.request

OWNER = 'nyxxaro'
ZONE = dt.timezone(dt.timedelta(hours=4))
today = dt.datetime.now(ZONE).date()
root = Path(__file__).resolve().parents[1]
days = collections.Counter()
hours = collections.Counter()
langs = collections.Counter()
month = [0] * 12
added = deleted = 0


def api(path):
    req = urllib.request.Request('https://api.github.com/' + path,
                                 headers={'User-Agent': 'nyxxaro-profile-stats'})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


def collect(directory, profile):
    global added, deleted
    args = ['git', '-C', str(directory), 'log', '--no-merges', '--no-renames',
            '--format=@@%at %ae', '--numstat', '--', '.']
    if profile:
        args += [':(exclude)assets/**', ':(exclude).github/**']
    log = subprocess.check_output(args).decode('utf-8', 'replace')
    in_range = False
    for row in log.splitlines():
        if row.startswith('@@'):
            timestamp, email = row[2:].split(' ', 1)
            in_range = False
            if not re.fullmatch(r'63333439\+[^@]+@users\.noreply\.github\.com', email, re.I):
                continue
            moment = dt.datetime.fromtimestamp(int(timestamp), ZONE)
            date = moment.date()
            if date > today:
                continue
            days[date] += 1
            hours[moment.hour] += 1
            age = 12 * (today.year - date.year) + today.month - date.month
            in_range = 0 <= age < 12
            if in_range:
                month[11-age] += 1
        elif in_range and row:
            fields = row.split('\t')
            if len(fields) >= 3 and fields[0].isdigit() and fields[1].isdigit():
                added += int(fields[0])
                deleted += int(fields[1])


collect(root, True)
with tempfile.TemporaryDirectory() as tmp:
    for repo in api(f'users/{OWNER}/repos?type=owner&per_page=100'):
        name = repo['name']
        if (repo['private'] or repo['fork'] or name.lower() == OWNER or
                not re.fullmatch(r'[A-Za-z0-9._-]+', name) or not repo['size']):
            continue
        langs.update(api(f'repos/{OWNER}/{name}/languages'))
        path = Path(tmp) / str(repo['id'])
        subprocess.run(['git', 'clone', '-q', '--bare', '--single-branch', '--no-tags',
                        f'https://github.com/{OWNER}/{name}.git', str(path)],
                       check=True, timeout=180, env={**os.environ,'GIT_TERMINAL_PROMPT':'0'})
        collect(path, False)

best = streak = 0
prev = None
for date in sorted(days):
    streak = streak + 1 if prev and (date - prev).days == 1 else 1
    best = max(best, streak)
    prev = date
if not prev or (today - prev).days > 1:
    streak = 0

svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="896" height="398" viewBox="0 0 896 398" font-family="Segoe UI,Arial,sans-serif">']
purple, soft, white = '#aa91ff', '#b6adc9', '#f3efff'


def rect(x,y,w,h,fill,r=4,stroke='none'):
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}"/>')


def text(x,y,value,size=14,color=soft,weight=400,anchor='start'):
    svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" fill="{color}" font-weight="{weight}">{html.escape(str(value))}</text>')


def card(x,y,title,value,detail):
    rect(x+1,y+1,440,185,'#100e1d',11,'#362c50')
    text(x+21,y+30,title,16,'#d4c9f4',600)
    text(x+21,y+68,value,29,white,600)
    text(x+420,y+65,detail,13,soft,400,'end')


peak = max(range(24),key=lambda i:hours[i])
card(0,6,'Night Owl',f'{peak:02}:00' if hours else '—','peak commit hour · UTC+4')
for i in range(24):
    h = round(60*hours[i]/max(1,max(hours.values()))) if hours[i] else 3
    rect(22+i*16.8,151-h,10,h,('#d8caff' if i == peak else purple) if hours[i] else '#382e52',3)
for i in [0,6,12,18,23]:
    text(27+i*16.8,174,f'{i:02}',12,soft,400,'middle')

card(454,6,'Languages',len(langs),'public code · bytes')
rows = langs.most_common(4)
if len(langs)>4:
    rows = rows[:3] + [('Other',sum(langs.values())-sum(n for _,n in rows[:3]))]
x = 476
for i,(name,count) in enumerate(rows):
    ratio = count/sum(langs.values())
    w = round(396*ratio,2)
    color = [purple,'#838aff','#e2cdff','#6b5799'][i]
    rect(x,102,max(.5,w-1),12,color,3)
    x += w
    xx,yy = 476+(i%2)*206,142+(i//2)*27
    rect(xx,yy-9,8,8,color)
    text(xx+15,yy,name[:15])
    text(xx+185,yy,f'{ratio:.0%}',14,white,500,'end')

card(0,205,'Git Pulse',sum(month),'commits · 12 calendar months')
points=' '.join(f'{22+i*36},{341-50*n/max(1,max(month)):.1f}' for i,n in enumerate(month))
svg.append(f'<polyline points="{points}" fill="none" stroke="{purple}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')
for i,n in enumerate(month):
    if n:
        rect(18+i*36,337-50*n/max(month),8,8,'#e1d4ff')
text(22,373,f'+{added:,} lines',14,'#c7b9ff')
text(418,373,f'−{deleted:,} lines',14,soft,400,'end')

card(454,205,'Coding Streak',f'{streak} day'+('' if streak == 1 else 's'),'current streak')
for i in range(28):
    active = today-dt.timedelta(days=27-i) in days
    rect(476+i*14.25,300,11,40,purple if active else '#32294c',3)
text(476,373,'Last 28 days')
text(873,373,f'Personal best · {best} days',14,white,500,'end')
svg.append('</svg>')
(root/'assets/stats.svg').write_text('\n'.join(svg),encoding='utf-8')
print(dict(commits=sum(month), best=best, streak=streak, languages=len(langs), hour=peak, total=sum(days.values())))
