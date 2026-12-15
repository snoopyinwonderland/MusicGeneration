# 검수 요청 · 양손이 함께 움직인 두 마디로 반주 선택

`codex/paired-piano-patterns`는 주제 발전판 `6b2e0b2`에서 분기했다. “왼손 오른손 따로 노는 느낌이에요”라는 청취 의견에 따라 세 곡의 오른손, 화성 계획, 템포를 고정하고 반주만 다시 썼다. 기본 생성에는 적용하지 않았다.

## 들어 볼 곳

[양손의 대화](http://127.0.0.1:8808/paired-piano.html)에서 두 판에 같은 악기, 같은 음량 설정을 쓴다. 왼손을 따로 들은 뒤 양손으로 바꿔 문장이 이어지는지 확인한다. 악보 파일은 `output/melody-studio/compositions/<id>` 아래 있다.

| 소품 | 비교할 대목 | 왼손 발음 횟수 | 가장 흔한 리듬의 사용 마디 수 |
|---|---|---:|---:|
| [햇살 아래 미뉴에트](http://127.0.0.1:8808/compose.html?piece=31e6baef34fb586ebfdeb5e5bfefab38) | 1–4마디와 5–8마디의 긴 받침과 짧은 응답 | 41 → 37 | 10 → 6 |
| [작은 극장의 메아리](http://127.0.0.1:8808/compose.html?piece=aeacb1a641d150a08efceacc6f7670d4) | 7–12마디, 긴 음 아래 이어지는 왼손과 11마디의 가속 | 57 → 61 | 12 → 7 |
| [정원을 도는 제비](http://127.0.0.1:8808/compose.html?piece=ea8df8d5edc25db1afbfd22ed6792e24) | 1–4마디 두 박 받침과 8마디 오른손 쉼 사이 왼손 움직임 | 78 → 41 | 10 → 9 |

한 마디 안에서 새로 누르는 시점의 조합을 리듬 하나로 세고, 동시 화음은 한 번으로 센다. 세 번째 소품은 반주 밀도가 크게 줄었다. 새로운 두 박 리듬이 단조롭게 느껴지는지도 검수한다.

## 자료와 적용

- `scripts/piano_pair_corpus.py`의 fit이 MusicXML/utf8 모차르트 피아노 59개 파일에서 3/4, 4/4, 6/8의 두 보표가 모두 있는 정규 마디를 읽었다. 40개 파일 4,062마디다. 반복선·볼타·빈 마디·박자 변경을 건너뛰어 이어 붙이지 않는다. 양손 음높이와 시각·길이가 같은 중복 창을 제거했다. 두 마디 창은 3/4 688개, 4/4 638개, 6/8 320개다. 인접한 창은 서로 겹칠 수 있다.
- melody_state는 오른손의 쉼, 지속, 발음, 곧바로 다음 음이 오는 발음을 16분음표 단위로 구분한다. texture는 왼손 발음 시각, 길이, 화음 두께, 베이스의 상대 높이를 보존한다. 왼손은 8분음표 격자에서 벗어나거나 성부가 겹치거나 붙임줄로 이어진 마디를 패턴 후보에서 뺐다. 모델 파일에 원곡 음열을 저장하지 않는다.
- `scripts/paired_piano.py`의 matching이 오른손 두 마디가 비슷한 원악보에서 왼손 패턴에 가중치를 준다. adapt가 주어진 화성에 맞춰 배치한다. select가 양손의 수직 음정 빈도, 왼손 밀도와 음역 이동을 반영해 연속 후보를 고른다. 화성 변경 시 재발음, 오른손 아래 보이싱, 병행 완전음정 감점, 긴 음 아래의 응답 가산, 마지막 화음 지속 등은 설계한 판단이다. 계수까지 학습한 모델은 아니다.
- `scripts/paired_piano_study.py`와 동명 HTML이 두 판과 구간 재생을 게시한다. `musigen/studio.py`, `workshop.html`은 결과가 있을 때 링크를 표시한다. `workshop_audio.js`, `workshop.js`는 신규 피아노 악보에서만 왼손 음당 재생 이득을 0.30에서 0.19로 조정한다. 비교 화면은 양쪽에 동시에 적용하거나 해제할 수 있다. 인쇄 악보의 셈여림에는 반영하지 않았다.

## 검증과 한계

- 파일 하나씩 제외해 27,528개 8분음표 위치에서 왼손 발음을 예측했다. 박자와 위치만 쓴 평균 로그 손실은 0.59967, 오른손 상태를 추가하면 0.59726이다. 차이는 작다. 이 검사는 개별 발음 예측만 검증하며 두 마디 선택이나 음악적 선호의 평가와 구분한다. 다른 파일에 같은 작품이 있을 수 있다.
- 같은 세 곡에서 오른손 리듬 거리만 0으로 바꾼 대조와 비교하면 왼손 발음 위치가 9, 11, 14마디에서 달라졌다. 실제 발음의 변화이며 선호 향상의 증거는 아니다.
- MusicXML 재읽기 후 세 곡 전부 오른손 피치·시작·끝 일치, 선율과 화성 파일 바이트 동일, 48마디 길이와 왼손 화성 소속 및 손 교차 없음 확인. `tests/test_paired_piano.py` 6개 통과. 기존 편집기 번들로 전체 306개 중 304개 통과. 기존 실패는 test_legacy_bytes의 마디 번호 지시와 test_phrase_observations_have_real_breaths_and_all_notes의 분할 수 차이다.

## 재현

주제 발전판과 작업실을 생성하고 MUSICOMP_ROOT와 PYTHONPATH를 설정한 뒤 실행한다. 마지막에 작업실 정적 파일을 다시 내보낸다.

```
python scripts/piano_pair_corpus.py "K:\Music Analysis\MusicXML\utf8" output/paired-piano/model.json
python scripts/paired_piano_study.py output/melody-studio output/paired-piano/model.json
python -m unittest discover -s tests -p test_paired_piano.py
```

선택한 원형과 적용 후 음, 비교 집계는 `output/paired-piano/review.json`에 남긴다.
