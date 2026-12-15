"""Observe both staves together. Persist rhythmic shapes and ranks only."""
from collections import Counter, defaultdict
from fractions import Fraction as F
from math import log
import json
from pathlib import Path
import sys

from scripts.classical_bar_links import part_bars, read_xml


def melody_state(upper, length):
    # 0 quiet, 1 sustaining, 2 attack, 3 attack followed by another within an eighth.
    on = {t for t,_,_,tie in upper if not tie}
    return ''.join(str(2+int(any(t < u <= t+F(1,2) for u in on))) if t in on
                   else '1' if any(s<=t<s+d for s,_,d,_ in upper) else '0'
                   for t in (F(i,4) for i in range(length)))


def texture(lower, length):
    """An onset, time held, number of keys and relative register per LH attack."""
    by_time = defaultdict(list)
    for t,p,d,tie in lower:
        if tie or t*2%1 or d*2%1 or d<=0:
            return
        by_time[int(4*t)].append((p,int(4*d)))
    if not by_time:
        return
    groups = sorted(by_time.items())
    bass = [min(g)[0] for _,g in groups]
    levels = sorted(set(bass))
    result = []
    for i,(start,g) in enumerate(groups):
        stop = groups[i+1][0] if i+1<len(groups) else length
        durations = {d for _,d in g}
        if len(durations)!=1 or start+max(durations)>stop or len(g)>3:
            return
        rank = round(2*levels.index(bass[i])/max(1,len(levels)-1))
        result.append((start,max(durations),len(g),rank))
    return tuple(result)


def evaluate(files):
    # Leave one file out. Compare conditional and meter/position-only forecasts.
    total = Counter()
    for table in files:
        total.update(table)
    loss = base = 0
    n = 0
    for test in files:
        for (meter,pos,state,attack),k in test.items():
            def counts(s):
                return [total[meter,pos,s,v]-test[meter,pos,s,v] for v in (0,1)]
            a = counts(state)
            marginal = [sum(x) for x in zip(*(counts(s) for s in '0123'))]
            if not sum(marginal):
                continue
            p = (marginal[attack]+1)/(sum(marginal)+2)
            q = (a[attack]+8*p)/(sum(a)+8)
            base -= k*log(p)
            loss -= k*log(q)
            n += k
    return dict(positions=n,base=base/n,conditional=loss/n)


def accent(meter,t):
    return 'down' if t==0 else 'beat' if t%(6 if meter=='6/8' else 4)==0 else 'weak'


def fit(folder,out):
    seen = set()
    pairs = defaultdict(Counter)
    stats = Counter()
    vertical = defaultdict(Counter)
    files = []
    for path in sorted(folder.rglob('Mozart,*')):
        if path.suffix.lower() not in {'.xml','.musicxml','.mxl'}:
            continue
        # Skip obvious orchestral scores before loading their full XML.
        with path.open('rb') as f:
            if f.read(65536).count(b'<score-part ')>1:
                continue
        root = read_xml(path)
        parts = root.findall('part')
        if len(parts)!=1 or parts[0].findtext('.//staves')!='2':
            continue
        desc = root.find('part-list/score-part')
        if 'piano' not in desc.findtext('part-name','').lower() and desc.findtext('.//midi-program')!='1':
            continue
        stats['files'] += 1
        history = None
        table = Counter()
        for row in part_bars(parts[0],True,with_duration=True):
            prev, history = history, None
            if not row or row[0] not in ('3/4','4/4','6/8'):
                continue
            meter,(upper,lower) = row
            if not upper or not lower:
                continue
            length = int(16*F(meter))
            state = melody_state(upper,length)
            times = {t for t,p,d,tie in lower if not tie}
            for t in times:
                top = max((p for start,p,d,_ in upper if start<=t<start+d), default=None)
                if top is not None:
                    for s,q,_,tie in lower:
                        if s==t and not tie:
                            vertical[accent(meter,4*t)][(top-q)%12] += 1
            stats['bars'] += 1
            for j,s in enumerate(state):
                if j%2==0:
                    table[meter,j,s,int(F(j,4) in times)] += 1
            pattern = texture(lower,length)
            if not pattern:
                continue
            history = meter,state,pattern,tuple(upper),tuple(lower)
            if prev and prev[0]==meter and (prev,history) not in seen:
                seen.add((prev,history))
                pairs[meter][prev[1],state,prev[2],pattern] += 1
        if table:
            files.append(table)
        print(stats,flush=True)
    summary = dict(stats,contributing=len(files),validation=evaluate(files),
                   windows={k:sum(v.values()) for k,v in pairs.items()})
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(dict(summary=summary,vertical=vertical,
        pairs={k:[[*row,n] for row,n in v.items()] for k,v in pairs.items()})),encoding='utf8')
    print(summary)


if __name__=='__main__':
    fit(*map(Path,sys.argv[1:]))
