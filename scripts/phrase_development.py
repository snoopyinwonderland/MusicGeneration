"""Opt-in listening study. Score sketches are authored, only answer selection is fitted."""
from fractions import Fraction as F
from html import escape
import json
from math import log
from pathlib import Path
import sys
from uuid import uuid5, NAMESPACE_URL

from music21 import converter, pitch
from scripts.mozart_cadence_pairs import clear_bar, collect_events, put, PIECES
from scripts.phrase_transitions import Key, relation, segment, upper_line


def sketches():
    book = {}
    for line in Path(__file__).with_name('theme_sketches.txt').read_text('utf8').splitlines():
        if not line or line.startswith('#'):
            continue
        if line.startswith('@'):
            meter = line[1:]
            book[meter] = []
            continue
        rh,lh = line.split(';')
        options = []
        for option in rh.split(' / '):
            events = []
            for token in option.split():
                name,_,length = token.partition(':')
                if token.startswith('r'):
                    name,length = 'r',token[1:]
                events.append((F(length or 1)/2,[] if name=='r' else [name.replace('b','-')]))
            options.append(events)
        bass, chords, labels = [], [], []
        for span in lh.split('|'):
            label,low,middle,high,*pattern = span.split()
            labels.append(label)
            low,middle,high = triad = [p.replace('b','-') for p in (low,middle,high)]
            attacks = dict(b=[low],m=[middle],u=[high],c=triad[1:],a=triad,r=[])
            duration = 0
            for token in pattern:
                d = F(token[1:] or 1)/2
                bass.append((d,attacks[token[0]]))
                duration += d
            chords.append((duration,triad))
        if any(sum(d for d,_ in bar)!=4*F(meter) for bar in [*options,bass,chords]):
            raise ValueError(line)
        book[meter].append((options,bass,chords,' → '.join(labels)))
    return book


def heads(bars, length, key):
    attacks = []
    for bar in bars:
        t, row = F(0), []
        for d,ps in bar:
            if ps:
                row.append((t,pitch.Pitch(ps[0]).midi,d,False))
            t += d
        attacks.append(row)
    return upper_line(attacks,length,key)


def category(counts):
    # Disjoint buckets avoid counting rhythm + contour + exact three times.
    return [counts['exact'], counts['both']-counts['exact'],
            counts['rhythm']-counts['both'], counts['contour']-counts['both'],
            counts['pairs']-counts['rhythm']-counts['contour']+counts['both']]


def choose(a, answers, model):
    def dist(name):
        row = model[name]
        return [(n+1)/(row['pairs']+5) for n in category(row)]
    weights = [log(x/y) for x,y in zip(dist('adjacent'),dist('shifted'))]
    scores = [weights[category(relation(a,b)).index(1)] for b in answers]
    return scores.index(max(scores)), scores


def render(score,bars,key,model,solo):
    meter = score.parts[0].measure(1).timeSignature.ratioString
    length = F(meter)*4
    right = [row[0][0] for row in bars]
    decisions = []
    for i,(opts,*_) in enumerate(bars):
        if len(opts)>1:
            question = heads(right[:i],length,key)
            candidates = [heads([opt,*right[i+1:]],length,key) for opt in opts]
            winner,scores = choose(question,candidates,model)
            right[i] = opts[winner]
            decisions.append(dict(bar=i+1,winner=winner+1,scores=scores))
    for i,(_,bass,chords,_) in enumerate(bars):
        for part,events in zip(score.parts,[right[i],bass if solo else chords],strict=True):
            m = clear_bar(part,i+1)
            t = F(0)
            for d,ps in events:
                put(m,t,d,ps)
                t += d
            m.makeBeams(inPlace=True)
    return right,decisions


def observe(score,meter,key):
    length = 4*F(meter)
    bars = []
    for i in range(1,17):
        m = score.parts[0].measure(i)
        bars.append([(F(n.offset),n.pitch.midi,F(n.quarterLength),False) for n in m.notes])
    notes = upper_line(bars,length,key)
    phrases = segment(notes,16,meter,key)
    lines = [[n for n in notes if j*length<=n.onset<(j+4)*length] for j in range(0,16,4)]
    return dict(starts=[str(1+p[0].onset/length) for p in phrases],
                returns=[relation(lines[0],line) for line in lines[1:]],
                edges=[b[0].midi-a[-1].midi for a,b in zip(lines,lines[1:])])


def build(root,profile):
    model = json.loads(profile.read_text('utf8'))
    book = sketches()
    report,audio,cards = {},[],[]
    for title,tonic,mode,meter,bpm,seed,_ in PIECES:
        ids = [uuid5(NAMESPACE_URL,'musicanote/mozart-miniatures/'+v+'/'+str(seed)).hex
               for v in ('continuity-v3','phrase-v4')]
        src,dst = [root/'compositions'/i for i in ids]
        dst.mkdir(exist_ok=True)
        info = json.loads((src/'piece.json').read_text('utf8'))
        piano,lead = [converter.parse(src/(name+'.musicxml')) for name in ('piano','melody')]
        key = Key(piano.parts[0].measure(1).keySignature.sharps+3*(mode=='minor'),mode=='minor')
        before,events = observe(piano,meter,key),collect_events(piano)
        bars = book[meter]
        for score,name in [(piano,'piano'),(lead,'melody')]:
            right,decisions = render(score,bars,key,model,name=='piano')
            score.metadata.title = title+' · 주제 발전판'
            score.write('musicxml',fp=dst/(name+'.musicxml'))
        info.update(id=ids[1],title=piano.metadata.title,chords=[row[3] for row in bars])
        info['clip']['events'] = [dict(duration=str(d),pitches=[p.replace('-','b') for p in ps])
                                  for bar in right[:2] for d,ps in bar]
        (dst/'piece.json').write_text(json.dumps(info,ensure_ascii=False),encoding='utf8')
        revised = converter.parse(dst/'piano.musicxml')
        after = observe(revised,meter,key)
        report[title] = dict(ids=ids,before=before,after=after,choices=decisions)
        audio.append(dict(A=events,B=collect_events(revised),barSeconds=float(4*F(meter))*60/bpm))
        cards.append(card(escape(title),meter,ids,before,after))
    (profile.parent/'comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    publish(root,cards,audio,model)
    print(report)


def card(title,meter,ids,before,after):
    def marks(result):
        return ' · '.join(str(i)+'마디' for i,r in zip((5,9,13),result['returns']) if r['both']) or '없음'
    return f"""<section class="paper"><h2>{title} · {meter}</h2>
    <p>첫 네 음의 리듬과 진행 방향이 돌아오는 곳<br>이전판 {marks(before)} → 발전판 {marks(after)}</p>
    <select aria-label="{title} 재생 구간"><option value="1-16">전곡 1–16마디</option>
    <option value="1-8">1–8마디 · 질문과 응답</option><option value="7-11">7–11마디 · 주제 분해</option>
    <option value="11-16">11–16마디 · 재현과 끝맺음</option></select>
    <div class="actions"><button data-v="A">이전판 듣기</button><button data-v="B">주제 발전판 듣기</button>
    <button data-stop>정지</button></div>
    <a href="compose.html?piece={ids[0]}">이전 악보</a> <a href="compose.html?piece={ids[1]}">발전판 악보</a></section>"""


def publish(root,cards,audio,model):
    template = Path(__file__).with_name('classical_continuity_study.html').read_text('utf8')
    player = template[template.index('<script src='):].replace('/* AUDIO */',json.dumps(audio))
    a,b,t = model['adjacent'],model['shifted'],model['totals']
    rows = ''.join(f'<tr><th>{label}</th><td>{a[k]/a["pairs"]:.1%}</td><td>{b[k]/b["pairs"]:.1%}</td></tr>'
                   for k,label in [('rhythm','리듬'),('contour','진행 방향'),('both','리듬과 방향'),('exact','리듬과 반음 간격')])
    body = f"""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>주제가 돌아오는 길</title><link rel="stylesheet" href="assets/workshop.css">
    <style>main{{max-width:900px;margin:auto;padding:1rem}}.paper{{margin:1rem 0}}td,th{{padding:.35em .8em;text-align:left}}
    #status{{position:sticky;top:0;background:#fff;color:#174039;z-index:2}}section a{{margin-right:1em}}</style>
    <main><a href="compose.html">작곡 작업실</a><h1>주제가 돌아오는 길</h1>
    <p>5마디에서 첫 질문에 답하고 9마디에서 주제를 잘게 나눕니다. 13마디에서 첫 음형이 돌아옵니다.
    두 판은 같은 빠르기와 피아노 음원으로 재생됩니다.</p><p id="status" role="status"></p>
    {''.join(cards)}
    <details class="paper"><summary>모차르트 악구에서 배운 것</summary>
    <p>MusicXML/utf8에서 모차르트 피아노 악보별로 연속된 16마디 한 곳을 골랐습니다.
    자동 분할한 {t['phrases']}개 악구 중 앞뒤로 네 음 이상이고 비교 지점도 있는
    {t['used']}개 파일의 {a['pairs']}쌍을 비교했습니다.</p>
    <table><tr><th>첫 네 음의 공통점</th><th>다음 악구 첫머리</th><th>한 마디 뒤</th></tr>{rows}</table>
    <p>리듬은 음이 시작되는 시간 간격 세 개, 방향은 상승·유지·하강 순서입니다.
    직접 쓴 선율과 반주에서 5마디 응답 후보를 고를 때 두 열의 상대 빈도를 이용했습니다.
    위 곡별 표시는 설계한 네 마디 단위의 비교입니다. 원악보의 윗보표 최상음과 자동 분할에는 오차가 있습니다.</p>
    </details></main>"""
    (root/'phrase-development.html').write_text(body+player,encoding='utf8')


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
