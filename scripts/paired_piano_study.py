"""Publish an A/B study without changing any notes in the original melody."""
from collections import Counter
from fractions import Fraction as F
from html import escape
import json
from pathlib import Path
from shutil import copyfile
import sys
from uuid import uuid5, NAMESPACE_URL

from music21 import converter
from scripts.mozart_cadence_pairs import clear_bar, put, PIECES
from scripts.phrase_development import sketches
from scripts.paired_piano import melody, select, spans, midi


def performance(score,bpm):
    result = []
    for i,part in enumerate(score.parts):
        for n in part.stripTies().flatten().notes:
            start = float(n.offset)*60/bpm
            for p in n.pitches:
                result.append(dict(start=start,end=start+float(n.quarterLength)*60/bpm,
                                   pitch=p.midi,bank='piano',left=bool(i)))
    return result


def replace_left(score, bars, size):
    for i,bar in enumerate(bars,1):
        m = clear_bar(score.parts[1],i)
        cursor = 0
        for t,d,ps in bar:
            if t<cursor or d<=0 or t+d>size or max(map(midi,ps))-min(map(midi,ps))>12:
                raise ValueError(f'Unplayable LH bar {i}')
            if t>cursor:
                put(m,F(cursor,4),F(t-cursor,4),[])
            put(m,F(t,4),F(d,4),ps)
            cursor = t+d
        if cursor<size:
            put(m,F(cursor,4),F(size-cursor,4),[])
        m.makeBeams(inPlace=True)


def measure_stats(notes,bpm,size):
    def tick(seconds):
        return round(seconds*bpm*4/60)
    rh = [(tick(n['start']),tick(n['end']),n['pitch']) for n in notes if not n['left']]
    lh = [n for n in notes if n['left']]
    attacks = sorted(set(tick(n['start']) for n in lh))
    counts = Counter()
    for t in attacks:
        same = any(start==t for start,_,_ in rh)
        held = any(start<t<end for start,end,_ in rh)
        counts['together' if same else 'held' if held else 'rest'] += 1
    shapes = Counter(tuple(t%size for t in attacks if t//size==i) for i in range(16))
    return dict(counts,attacks=len(attacks),shapes=len(shapes),common=shapes.most_common(1)[0][1])


def verify(before,after):
    right = lambda notes: [n for n in notes if not n['left']]
    if right(before)!=right(after):
        raise ValueError('Right hand changed')
    for n in after:
        if n['left'] and any(r['pitch']<=n['pitch'] and
                min(r['end'],n['end'])>max(r['start'],n['start'])+1e-6 for r in right(after)):
            raise ValueError('Hand crossing')


def build(root,model_file):
    book = sketches()
    model = json.loads(model_file.read_text('utf8'))
    report,clips,cards = {},[],[]
    for title,_,_,meter,bpm,seed,_ in PIECES:
        ids = [uuid5(NAMESPACE_URL,'musicanote/mozart-miniatures/'+v+'/'+str(seed)).hex
               for v in ('phrase-v4','paired-v5')]
        src,dst = [root/'compositions'/i for i in ids]
        base = converter.parse(src/'piano.musicxml')
        info = json.loads((src/'piece.json').read_text('utf8'))
        size = int(F(meter)*16)
        rows = book[meter]
        if info['chords']!=[r[3] for r in rows]:
            raise ValueError('Harmony plan mismatch')
        before = performance(base,bpm)
        contexts = [melody(base.parts[0].measure(i),size) for i in range(1,17)]
        bars,patterns = select(model['pairs'][meter],contexts,[spans(r[2]) for r in rows],
                               meter,model['vertical'])
        replace_left(base,bars,size)
        dst.mkdir(exist_ok=True)
        info.update(id=ids[1],title=title+' · 양손 대화판',soft_left=True)
        base.metadata.title = info['title']
        base.write('musicxml',fp=dst/'piano.musicxml')
        after = performance(converter.parse(dst/'piano.musicxml'),bpm)
        verify(before,after)
        copyfile(src/'melody.musicxml',dst/'melody.musicxml')
        (dst/'piece.json').write_text(json.dumps(info,ensure_ascii=False),encoding='utf8')
        clips.append(dict(A=before,B=after,barSeconds=size*15/bpm))
        a,b = [measure_stats(clip,bpm,size) for clip in (before,after)]
        report[title] = dict(ids=ids,before=a,after=b,figures=patterns,realized=bars)
        print(title,a,b)
        cards.append(f"""<section class="paper"><small>{meter}　·　♩ {bpm}</small>
        <h2>{escape(title)}</h2>
        <p>가장 자주 쓰인 왼손 리듬이 16마디 중 {a['common']}마디에서 {b['common']}마디로 바뀌었습니다.</p>
        <div class="actions"><select aria-label="{escape(title)} 재생 범위">
        <option value="1-16">전곡</option><option value="1-4">1–4마디 · 주제</option>
        <option value="5-8">5–8마디 · 응답</option><option value="7-12">7–12마디 · 전개</option>
        <option value="13-16">13–16마디 · 재현</option></select>
        <button data-v="A">이전 반주</button><button data-v="B">새 반주</button><button data-stop>정지</button></div>
        <a href="compose.html?piece={ids[0]}">이전 악보</a>
        <a href="compose.html?piece={ids[1]}">새 악보</a>
        <a download href="compositions/{ids[1]}/piano.musicxml">새 악보 XML 받기</a></section>""")
    (model_file.parent/'review.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    page = Path(__file__).with_suffix('.html').read_text('utf8')
    info = model['summary']
    page = page.replace('<!-- CARDS -->',''.join(cards)).replace('/* AUDIO */',json.dumps(clips))
    page = page.replace('<!-- INFO -->',f"""모차르트 피아노 악보 {info['contributing']}개 파일에서
    {info['bars']:,}마디를 분석했습니다. 박자별로 인접한 두 마디의 양손 패턴을
    {sum(info['windows'].values()):,}개 추려, 오른손이 음을 시작하고 이어 가거나 쉬는 위치가 비슷한 구간을 찾았습니다.
    왼손의 리듬과 음역 변화, 동시에 누르는 건반 수를 참고해 원래 화성에 맞춰 다시 썼습니다.""")
    (root/'paired-piano.html').write_text(page,encoding='utf8')


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
