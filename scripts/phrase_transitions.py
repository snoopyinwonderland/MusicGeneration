"""Observe phrase relationships in continuous piano passages, retaining aggregates only."""
from collections import Counter
from fractions import Fraction as F
import json
from pathlib import Path
import sys

from scripts.classical_bar_links import part_bars, read_xml
from musicomp.analysis.motif import analyze_motifs
from musicomp.analysis.phrase import segment_layers
from musicomp.core.score import Measure, Melody, Note
from musicomp.theory import Key, spell


def upper_line(bars, length, key):
    notes = []
    for i, bar in enumerate(bars):
        top = {}
        for t, p, d, tie in bar:
            top[t] = max(top.get(t, (0,)), (p, d, tie))
        for t, (p, d, tie) in sorted(top.items()):
            on = i*length+t
            if tie:
                if notes and notes[-1].midi == p and notes[-1].end == on:
                    notes[-1].dur += d
                continue
            if notes and notes[-1].end > on:
                notes[-1].dur = on-notes[-1].onset
            if d > 0:
                notes.append(Note(on, d, p, spell(p,key), idx=len(notes)))
    return notes


def segment(notes, count, meter, key):
    length = F(meter)*4
    measures = [Measure(i,str(i+1),i*length,length,length,meter) for i in range(count)]
    mel = Melody('study', notes, measures, *map(int,meter.split('/')), key.sharps,
                 'minor' if key.minor else 'major')
    motifs = analyze_motifs(mel,cross_check=False)
    phrases,_ = segment_layers(mel,key,motifs)
    return [notes[p.first:p.last+1] for p in phrases]


def relation(a,b):
    """Compare the first four attacks, including the spaces between them."""
    def shape(line):
        pairs = list(zip(line[:3],line[1:4]))
        intervals = [y.midi-x.midi for x,y in pairs]
        return (intervals, [(x>0)-(x<0) for x in intervals],
                [y.onset-x.onset for x,y in pairs])
    x,y = shape(a),shape(b)
    rhythm = x[2] == y[2]
    contour = x[1] == y[1]
    return dict(pairs=1, rhythm=int(rhythm), contour=int(contour),
                intervals=int(x[0]==y[0]), both=int(rhythm and contour),
                exact=int(rhythm and x[0]==y[0]),
                breath=int(a[-1].end < b[0].onset),
                close=int(abs(b[0].midi-a[-1].midi)<=2))


def passages(part):
    run = []
    sig = None
    for m, row in zip(part.findall('measure'),part_bars(part,True,with_duration=True)):
        k = m.find('attributes/key')
        if k is not None:
            sig = (int(k.findtext('fifths','0')), k.findtext('mode')=='minor')
        current = (row[0],sig) if row and sig and row[1][0] else None
        if run and (current != prev or len(run)==48):
            yield (prev[0],prev[1],run)
            run = []
        if current:
            run.append(row[1][0])
        prev = current
    if run:
        yield (prev[0],prev[1],run)


def observe(folder,out):
    adjacent, shifted, returns = Counter(),Counter(),Counter()
    totals = Counter()
    seen = set()
    for path in sorted(folder.rglob('Mozart,*')):
        if path.suffix.lower() not in {'.xml','.musicxml','.mxl'}:
            continue
        root = read_xml(path)
        parts = root.findall('part')
        if len(parts)!=1 or parts[0].findtext('.//staves')!='2':
            continue
        desc = root.find('part-list/score-part')
        if 'piano' not in desc.findtext('part-name','').lower() and desc.findtext('.//midi-program')!='1':
            continue
        totals['files']+=1
        before = adjacent['pairs']
        for meter,sig,bars in passages(parts[0]):
            if len(bars)<16:
                continue
            # One opening per file so long sonatas cannot dominate short pieces.
            bars = bars[:16]
            key = Key(sig[0]+3*sig[1],sig[1])
            length = F(meter)*4
            notes = upper_line(bars,length,key)
            fingerprint = (meter,tuple((n.onset,n.dur,n.midi) for n in notes))
            if len(notes)<16 or fingerprint in seen:
                continue
            seen.add(fingerprint)
            lines = segment(notes,len(bars),meter,key)
            totals.update(passages=1,bars=len(bars),phrases=len(lines))
            for i,(a,b) in enumerate(zip(lines,lines[1:])):
                if min(len(a),len(b))<4:
                    continue
                totals['eligible']+=1
                if i>=1 and len(lines[0])>=4:
                    returns.update(relation(lines[0],b))
                # Matched control must also have four attacks in the same phrase.
                control = [n for n in b if n.onset>=b[0].onset+length]
                if len(control)<4 or control[0].onset!=b[0].onset+length:
                    continue
                adjacent.update(relation(a,b))
                shifted.update(relation(a,control))
            break
        totals['used']+=int(adjacent['pairs']>before)
        print(totals,flush=True)
    if not adjacent['pairs']:
        raise ValueError('No matched phrase pairs')
    out.parent.mkdir(exist_ok=True,parents=True)
    out.write_text(json.dumps(dict(totals=totals,adjacent=adjacent,shifted=shifted,
                                   later_vs_opening=returns),indent=2),encoding='utf8')


if __name__=='__main__':
    observe(*map(Path,sys.argv[1:]))
