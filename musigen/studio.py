"""로컬 모티프 입력 및 대화 작곡용 요청 보관. 모델 호출은 하지 않는다."""
import json
import os
import shutil
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from fractions import Fraction
from functools import lru_cache, partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from musigen.motif_clip import read_events
from musigen.listen import VEROVIO_CDN
from musigen.studio_library import library_html

KEY_SIGNATURES=json.loads(Path(__file__).with_name('key_signatures.json').read_text(encoding='utf8'))
KEYS=tuple(KEY_SIGNATURES)


def validate_request(data):
    if not isinstance(data,dict) or data.get('format')!='musicanote-composition-request' or data.get('version')!=1:
        raise ValueError('작곡 요청 version 1이 필요합니다')
    if set(data)!={'format','version','motif','preferences'}:raise ValueError('작곡 요청 필드를 확인하세요')
    events=read_events(data['motif'])
    if not any(e.pitches for e in events) or any(len(e.pitches)>1 for e in events):
        raise ValueError('현재 작곡 입력은 쉼을 포함한 단선율입니다. 멜로디 성부만 선택하세요')
    p=data['preferences']
    fields={'prompt','key','meter','tempo','bars','secondary','augmented_sixth','modulation','outputs'}
    if not isinstance(p,dict) or not fields<=set(p) or set(p)-fields-{'composer'}:raise ValueError('작곡 조건 필드를 확인하세요')
    if p.get('composer','none') not in ('none','mozart','beethoven','chopin'):raise ValueError('희망 작곡가 스타일을 확인하세요')
    if not isinstance(p['prompt'],str) or len(p['prompt'])>3000:raise ValueError('작곡 방향은 3000자 이내로 적어 주세요')
    if p['key'] not in KEYS or p['meter'] not in ('3/4','4/4','6/8'):raise ValueError('조성·박자를 확인하세요')
    if type(p['tempo']) is not int or not 40<=p['tempo']<=180:raise ValueError('빠르기는 40–180입니다')
    if type(p['bars']) is not int or p['bars'] not in (16,24,32,48,64):raise ValueError('마디 수를 확인하세요')
    if any(type(p[k]) is not bool for k in ('secondary','augmented_sixth','modulation')):raise ValueError('화성 선택을 확인하세요')
    if not isinstance(p['outputs'],list) or 'melody_harmony' not in p['outputs'] or len(set(p['outputs']))!=len(p['outputs']) or set(p['outputs'])-{'melody_harmony','piano_solo'}:
        raise ValueError('기본 출력은 멜로디 + 상세 화성이며 피아노 솔로를 추가할 수 있습니다')
    beats,unit=map(int,p['meter'].split('/'))
    if sum(e.dur for e in events)>Fraction(4*beats,unit)*p['bars']:raise ValueError('입력 모티프가 요청한 곡보다 깁니다')
    return data


def save_request(root,data,origin='user'):
    validate_request(data)
    if origin not in ('user','author_demo'):raise ValueError('요청 출처를 확인하세요')
    request_id='request-'+uuid.uuid4().hex
    folder=Path(root)/'requests'/request_id
    folder.mkdir(parents=True)
    reference=None
    if data['preferences'].get('composer','none')!='none':
        from musigen.composer_reference import write
        try:
            reference=write(data['preferences']['composer'],data['motif'],data['preferences']['meter'],folder/'style-reference')
        except (OSError,ValueError) as exc:
            reference={'status':'unavailable','error':str(exc)}
    for name,value in [('request.json',data),('motif.json',data['motif']),
                       ('status.json',{'status':'awaiting_composer','origin':origin,'received_utc':datetime.now(timezone.utc).isoformat()})]:
        (folder/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if reference and reference['status']=='unavailable':
        (folder/'reference-error.json').write_text(json.dumps(reference,ensure_ascii=False),encoding='utf-8')
    return {'id':request_id,'status':'awaiting_composer','url':f'requests/{request_id}/request.json',
            'reference_bars':reference.get('matching_meter_bars') if reference else None,
            'reference_error':reference.get('error') if reference else None}


@lru_cache(maxsize=1)
def editor_bundle():
    build=Path(__file__).resolve().parents[1]/'editor/build.mjs'
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(['node',str(build),tmp],check=True,timeout=90)
        root=Path(tmp)
        return {file.relative_to(root):file.read_bytes() for file in root.rglob('*') if file.is_file()}


def key_picker_options():
    groups = {'major': {}, 'minor': {}}
    for key, fifths in KEY_SIGNATURES.items():
        mode = key.split()[1]
        # Twelve steps around the circle of fifths return to the same sounding key.
        groups[mode].setdefault(fifths % 12, []).append(key)
    options = []
    for mode, label in [('major', '장조'), ('minor', '단조')]:
        options.append(f'<optgroup label="{label}">')
        for keys in groups[mode].values():
            names = sorted(keys, key=lambda k: abs(KEY_SIGNATURES[k]))
            caption = ' / '.join(k.split()[0].replace('#', '♯').replace('b', '♭') for k in names)
            alternate = f' data-alternate="{names[1]}"' if len(names) > 1 else ''
            options.append(f'<option value="{names[0]}"{alternate}>{caption} {label}</option>')
        options.append('</optgroup>')
    return ''.join(options)


def write_studio(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    assets=out/'assets';assets.mkdir(exist_ok=True)
    source=Path(__file__).parent
    from musigen import MUSICOMP_ROOT
    for relative,content in editor_bundle().items():
        target=assets/'motif-input'/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(content)
    for name in ('key_picker.js','studio.js','studio.css','workshop.css','workshop.js','workshop_audio.js','workshop_import.js'):
        shutil.copyfile(source/name,assets/name)
    banks=MUSICOMP_ROOT/'workbench/public/samples'
    if (banks/'manifest.json').is_file():
        samples=assets/'samples'
        samples.mkdir(exist_ok=True)
        shutil.copyfile(banks/'manifest.json',samples/'manifest.json')
        for bank in ('piano','guitar','gayageum','violin','viola','cello'):
            if (banks/bank).is_dir():shutil.copytree(banks/bank,samples/bank,dirs_exist_ok=True)
    # Share the tested parser without attaching the listening-page UI handlers.
    core=(source/'motif_tools.js').read_text(encoding='utf-8').split('\n(() => {',1)[0]
    (assets/'motif-core.js').write_text(core,encoding='utf-8')
    shutil.copyfile(source/'assets/piano/piano.json',assets/'piano.json')
    shutil.copyfile(source/'assets/piano/ATTRIBUTION.md',assets/'piano-ATTRIBUTION.md')
    runtime=Path(os.environ.get('MUSICOMP_ROOT',str(source.parent.parent/'Music Composition')))/'node_modules/verovio/dist/verovio-toolkit-wasm.js'
    src=VEROVIO_CDN
    if runtime.is_file():shutil.copyfile(runtime,assets/'verovio.js');src='assets/verovio.js'
    key_options = key_picker_options()
    workshop=(source/'workshop.html').read_text(encoding='utf8').replace('/*VEROVIO_SRC*/',src).replace('<!-- KEY_OPTIONS -->',key_options)
    if (out/'longing-pair.html').is_file():
        workshop=workshop.replace('<!-- LISTENING_PAIR -->','<a href="longing-pair.html">창가에 두고 온 말 · 그리움 프레이즈 A/B 듣기</a>')
    if (out/'mozart-cadences.html').is_file():
        workshop=workshop.replace('<!-- MOZART_CADENCES -->','<p><a href="mozart-cadences.html">모차르트풍 세 소품 · 종지 비교 듣기</a></p>')
    if (out/'paired-piano.html').is_file():
        workshop=workshop.replace('<!-- PAIRED_PIANO -->','<p><a href="paired-piano.html">양손의 대화 · 같은 선율로 반주 비교</a></p>')
    if (out/'phrase-development.html').is_file():
        workshop=workshop.replace('<!-- PHRASE_DEVELOPMENT -->','<p><a href="phrase-development.html">주제가 돌아오는 길 · 세 곡 전후 비교</a></p>')
    if (out/'classical-continuity.html').is_file():
        workshop=workshop.replace('<!-- CLASSICAL_CONTINUITY -->','<p><a href="classical-continuity.html">세 소품 · 악구 연결 전곡 비교</a></p>')
    (out/'compose.html').write_text(workshop,encoding='utf8')
    text=(source/'studio.html').read_text(encoding='utf-8').replace('/*VEROVIO_SRC*/',src).replace('<!-- KEY_OPTIONS -->',key_options)
    library = library_html(out)
    if library:
        text = text.replace('<title>모티프에서 시작하기', '<title>작품 라이브러리')
    text = text.replace('<!-- STUDIO_LIBRARY -->', library)
    (out/'index.html').write_text(text,encoding='utf-8')
    return out.resolve()


class StudioHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path=='/api/compositions':
            works=Path(self.directory)/'compositions'
            rows=[]
            for path in sorted(works.glob('*/piece.json'),key=lambda p:p.stat().st_mtime,reverse=True):
                if len(path.parent.name)!=32:continue
                item=json.loads(path.read_text('utf8'))
                rows.append({k:item[k] for k in ('id','title','bars','key')})
            self.reply(200,{'works':rows});return
        if self.path=='/api/requests':
            from musigen.studio_delivery import catalog
            self.reply(200,{'requests':catalog(self.directory)});return
        if self.path.startswith('/api/'):
            self.send_error(404);return
        super().do_GET()

    def do_POST(self):
        binary=self.path in ('/api/import-midi','/api/import-mxl')
        if not binary and self.path not in ('/api/requests','/api/motif','/api/compose','/api/arrange','/api/workbench','/api/rhythm','/api/catalog','/api/score'):self.send_error(404);return
        origin=self.headers.get('Origin')
        allowed={f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'}
        if origin not in allowed or self.headers.get('Sec-Fetch-Site')=='cross-site':self.send_error(403);return
        if self.headers.get_content_type()!=('application/octet-stream' if binary else 'application/json'):self.send_error(415);return
        try:
            size=int(self.headers.get('Content-Length','0'))
            limit=16*1024*1024 if binary else 1024*1024
            if not 0<size<=limit:self.send_error(413);return
            raw=self.rfile.read(size)
            data=None if binary else json.loads(raw)
            if binary:
                from musigen.workshop_file import compressed_score,midi_score
                result=(midi_score if self.path=='/api/import-midi' else compressed_score)(raw)
            elif self.path=='/api/workbench':
                from musigen.workshop_arranger import open_workbench
                result=open_workbench(self.directory,data.get('id'))
            elif self.path=='/api/requests':
                result=save_request(self.directory,data)
            elif self.path in ('/api/catalog','/api/score'):
                from musigen.workshop_catalog import catalog,score
                result=(catalog if self.path=='/api/catalog' else score)(data)
            else:
                from musigen.motif_workshop import arrangements, compose, motif, rerhythm
                if self.path=='/api/motif':result=motif(data)
                elif self.path=='/api/rhythm':result=rerhythm(data.get('clip'))
                elif self.path=='/api/compose':result=compose(self.directory,data)
                else:result=arrangements(self.directory,data)
        except (ValueError,KeyError,TypeError,AttributeError) as exc:
            self.reply(400,{'error':str(exc)});return
        except (OSError,RuntimeError,TimeoutError) as exc:
            self.reply(503,{'error':str(exc)});return
        self.reply(201,result)

    def reply(self,status,data):
        body=json.dumps(data,ensure_ascii=False).encode('utf-8')
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)


def serve(out,port=8794):
    root=write_studio(out)
    server=ThreadingHTTPServer(('127.0.0.1',port),partial(StudioHandler,directory=str(root)))
    print(f'모티프 입력: http://127.0.0.1:{server.server_port}/',flush=True)
    try:server.serve_forever()
    finally:server.server_close()
