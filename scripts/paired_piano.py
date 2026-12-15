"""Match paired Mozart windows to a fixed melody, then voice them in its harmony."""
from collections import Counter
from fractions import Fraction as F
from math import exp, log
from functools import lru_cache

from music21 import pitch
from scripts.piano_pair_corpus import melody_state, accent


def melody(measure, length):
    seq = [(F(n.offset),n.pitch.midi,F(n.quarterLength),False) for n in measure.notes]
    state = melody_state(seq,length)
    line = tuple(next((p for s,p,d,_ in seq if 4*s<=j<4*(s+d)),None)
                 for j in range(length))
    return state,line


def distance(a,b):
    # Missing an onset matters more than different spacing after a shared attack.
    return sum(1.0 if (x>='2')!=(y>='2') else .45 if x!=y else 0 for x,y in zip(a,b,strict=True))


def matching(rows, states):
    # Pool similar right-hand contexts before comparing the left-hand figures.
    votes = Counter()
    for a,b,x,y,count in rows:
        pair = tuple(tuple(map(tuple,bar)) for bar in (x,y))
        votes[pair] += count*exp(-.9*(distance(a,states[0])+distance(b,states[1])))
    return votes


@lru_cache(None)
def midi(name):
    return pitch.Pitch(name).midi


def spans(chords):
    out = []
    t = 0
    for d,ps in chords:
        stop = t+int(4*d)
        # Open voicings over low bass notes keep close thirds out of that register.
        tones = [ps[0]]
        for name in ps[1:]:
            n = pitch.Pitch(name)
            while n.midi-midi(ps[0])>12:
                n.octave -= 1
            if midi(ps[0])<48 and n.midi-midi(ps[0])<5:
                n.octave += 1
            tones.append(n.nameWithOctave)
        out.append((t,stop,tuple(sorted(tones,key=midi))))
        t = stop
    return tuple(out)


def adapt(pattern, harmony, line):
    """Preserve source gaps, but rearticulate the bass at harmonic changes."""
    result = []
    for start,stop,tones in harmony:
        notes = [event for event in pattern if start<=event[0]<stop]
        if not notes or notes[0][0]!=start:
            notes.insert(0,(start,(notes[0][0] if notes else stop)-start,1,0))
        for t,d,width,rank in notes:
            d = min(d,stop-t)
            ceiling = min((p for p in line[t:t+d] if p is not None),default=128)
            available = [p for p in tones if midi(p)<ceiling]
            if not available:
                return ()
            # Bass anchors the new harmony, subsequent gestures follow corpus rank.
            same_bass = result and result[-1][2][0]==tones[0]
            if t==start and not same_bass:
                rank = 0
            if same_bass and rank==0:
                rank = 1
            if d>=6 and (len(notes)==1 or line[t] is not None and (line[t]-midi(tones[0]))%12==0):
                width = max(width,2)
            if len(available)==3 and midi(available[2])-midi(available[0])>12:
                width = min(width,2)
            idx = min(rank,max(0,len(available)-width))
            chosen = tuple(available[idx:idx+width])
            if result and chosen==result[-1][2] and t!=start and len(available)>width:
                chosen = tuple(available[:width] if idx else available[-width:])
            result.append((t,d,chosen))
    return tuple(result)


def link(a,b):
    jump = abs(midi(a[-1][2][0])-midi(b[0][2][0]))
    return .2*max(0,jump-7)+.18*abs(len(a)-len(b))


def local_cost(bar, state, line, meter, vertical):
    # Listening concern: both hands play independent loops. Keep the tune clear
    # on busy beats, allow the accompaniment to answer during longer notes.
    penalty = vertical_loss = 0
    prior = None
    for t,d,ps in bar:
        table = vertical[accent(meter,t)]
        if line[t] is not None:
            for p in ps:
                interval = (line[t]-midi(p))%12
                vertical_loss += log((max(table.values())+1)/(table.get(str(interval),0)+1))
            if prior:
                r,l = prior
                motion = (line[t]-r,midi(ps[0])-l)
                if motion[0]*motion[1]>0 and (r-l)%12==(line[t]-midi(ps[0]))%12 in (0,7):
                    penalty += 1.8
            prior = line[t],midi(ps[0])
        else:
            prior = None
        if state[t]=='3':
            penalty += .2*(len(ps)-1)
        if t and state[t]=='1' and t+2<len(state):
            penalty -= .38
    # Discourage both pounding every subdivision and letting a long melody
    # hang over a single short bass note. These are listening heuristics.
    occupied = sum(d for _,d,_ in bar)
    penalty += .65*vertical_loss/sum(len(ps) for _,_,ps in bar)
    penalty += 1.25*max(0,3-len({p for t,d,ps in bar for p in ps}))
    penalty += .55*max(0,len(line)*.8-occupied)
    penalty += .6*max(0,len(bar)-sum(x!='3' for x in state[::2])-2)
    for (_,_,a),(_,_,b) in zip(bar,bar[1:]):
        penalty += .18*max(0,abs(midi(a[0])-midi(b[0]))-7)
        if a==b:
            penalty += .9
    return penalty


def density(votes):
    if not votes:
        raise ValueError('No reference windows for this meter')
    return [sum(len(pair[i])*v for pair,v in votes.items())/sum(votes.values()) for i in (0,1)]


def select(rows, contexts, harmonies, meter, vertical):
    """Global path over consecutive two-bar figures, with a sustained final chord."""
    if not contexts or len(contexts)%2 or len(harmonies)!=len(contexts):
        raise ValueError('Expected a nonempty sequence of two-bar units')
    paths = [(0,(),())]
    for i in range(0,len(contexts),2):
        states = [s for s,_ in contexts[i:i+2]]
        votes = matching(rows,states)
        targets = density(votes)
        candidates = {}
        for patterns,count in votes.items():
            pair = tuple(adapt(p,h,line) for p,h,(_,line) in
                         zip(patterns,harmonies[i:i+2],contexts[i:i+2],strict=True))
            if not all(pair):
                continue
            if i+2==len(contexts) and len(harmonies[-1])==1:
                line = contexts[-1][1]
                release = max(t for t,p in enumerate(line,1) if p is not None)
                pair = pair[0],adapt([(0,release,3,0)],harmonies[-1],line)
            cost = -log(count)+link(*pair)
            for j,(bar,(s,line),target) in enumerate(zip(pair,contexts[i:i+2],targets)):
                cost += local_cost(bar,s,line,meter,vertical)
                if i+j!=len(contexts)-1 or len(harmonies[-1])!=1:
                    cost += .52*(len(bar)-target)**2
            if pair not in candidates or cost<candidates[pair][0]:
                candidates[pair] = cost,patterns
        if not candidates:
            raise ValueError('No playable left-hand figure')
        # Use the best predecessor for each possible continuation.
        new = []
        for pair,(cost,source) in sorted(candidates.items(),key=lambda kv:kv[1][0])[:36]:
            def edge(item):
                score,bars,patterns = item
                if not bars:
                    return score
                return score+link(bars[-1],pair[0])+.8*(patterns[-1]==source)
            prev = min(paths,key=edge)
            new.append((edge(prev)+cost,prev[1]+pair,prev[2]+(source,)))
        paths = new
    return min(paths,key=lambda item:item[0])[1:]
