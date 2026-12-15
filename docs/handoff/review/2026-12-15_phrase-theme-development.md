# 모차르트 악구의 첫머리와 세 소품의 주제 발전 실험

브랜치 `codex/phrase-theme-development`는 `f00fdb1`에서 분기했다. 기본 생성은 유지한다.

## 청취 요청

“일정한 주제를 갖고 확장시켜야 하는데 연결이 자연스럽지 못합니다.” 마디 끝과 다음 첫 음 사이 거리만 줄여서는 주제가 돌아오지 않았다. [전곡 비교](http://127.0.0.1:8808/phrase-development.html)에서 같은 곡의 이전판과 발전판을 차례로 들어 본다. 파일은 `output/melody-studio/compositions` 아래 별도 ID로 저장했다.

- 1–8마디에서 첫 마디를 기억할 수 있는지, 5마디 응답이 후반까지 그대로 반복되지는 않는지 듣는다.
- 7–11마디에서 미뉴에트의 하행, 단조 소품의 쉼표 뒤 동음 반복, 6/8 소품의 도약과 동음 반복이 새 구절로 이어지는지 듣는다.
- 11–16마디에서 첫 마디의 재현과 달라진 끝맺음을 확인한다. 이전과 선율·반주·화성을 함께 바꿔 개별 요소의 효과는 구분되지 않는다.

## 관찰 및 적용 범위

`scripts/classical_bar_links.part_bars`에 선택적으로 길이·붙임줄 정보를 보존하도록 했다. `scripts/phrase_transitions.py`의 `passages`, `upper_line`으로 MusicXML/utf8의 모차르트 단일 파트 두 보표 피아노 59개 파일에서 반복선·불완전 마디·빈 윗보표·조표 및 박자 변경을 건너지 않는 연속 구간을 찾았다. 파일마다 처음 채택한 16마디만 사용했다. 동시 발음 중 가장 높은 음을 사용하고 붙임줄은 앞 음과 합쳤다. 41구간 656마디에서 musicomp의 analyze_motifs와 segment_layers가 143개 악구를 찾았다. 각 네 음 이상인 인접 쌍 101개 중 뒤 악구의 한 마디 뒤 같은 박 위치에서도 네 음이 있는 38개 파일의 79쌍을 비교했다.

| 첫 네 음의 관계 | 실제 다음 악구 | 같은 악구 한 마디 뒤 |
|---|---:|---:|
| 발음 간격 세 개 일치 | 25/79 | 10/79 |
| 상승·유지·하강 순서 일치 | 20/79 | 9/79 |
| 두 조건 모두 일치 | 18/79 | 7/79 |
| 발음 간격과 반음 단위 음정 일치 | 12/79 | 2/79 |

`scripts/phrase_development.py`의 `category`, `choose`가 중복 없는 다섯 범주별로 양쪽 빈도에 1을 더해 로그 비율을 계산한다. `scripts/theme_sketches.txt`는 이번에 직접 쓴 세 소품의 악보 자료다. 공통 절차가 5마디의 세 응답 후보를 비교하며 동점은 앞 후보로 정한다. 9마디 발전, 13마디 재현, 화성, 편성은 수작업 설계다. `render`가 솔로와 선율·화성 악보를 함께 만든다. `observe`는 이전과 이후를 같은 방법으로 분석한다. `musigen/studio.py`, `musigen/workshop.html`은 결과가 있을 때만 링크를 표시한다.

자동 분석이 반복 단서를 사용하므로 첫머리 반복 빈도에는 분할 방식의 영향이 있다. 윗보표 최상음이 항상 주선율인 것도 아니다. 한 악보의 쌍들은 독립 표본이 아니며 16마디 절단과 대조 조건이 짧은 악구를 제외할 수 있다. 검증용 별도 작품에서 청취 선호를 측정하지 않았다.

## 비교 결과와 검증

| 소품 | 첫머리의 리듬과 방향이 일치한 설계 지점, 이전 → 발전 | 발전판 자동 악구 시작 |
|---|---|---|
| 햇살 아래 미뉴에트 | 13 → 5, 13 | 1, 9마디 |
| 작은 극장의 메아리 | 13 → 5, 9, 13 | 1, 5, 9, 13마디 첫 쉼표 뒤 |
| 정원을 도는 제비 | 5, 13 → 5, 9, 13 | 1, 5, 8마디 끝 여린박, 13마디 |

미뉴에트와 제비의 5마디 후보 1·2는 동점이었다. 메아리에서는 1번만 최고점이었다. 메아리의 8→9마디는 쉼 뒤 완전5도로 뛰어 주제 인지와 실제 연결감이 함께 좋아졌는지 청취가 필요하다.

세 곡의 내보낸 MusicXML을 다시 열어 16마디 길이, 이전 첫 마디 선율 보존, 두 버전의 오른손 동일성, 동시 발음 시 양손 음역 분리를 확인했다. 새 단위 테스트 3개 통과. 기존 번들을 재사용한 회귀 검사 297개 중 295개 통과. 기존 실패는 test_legacy_bytes의 마디 번호 인쇄 지시와 test_phrase_observations_have_real_breaths_and_all_notes의 악구 4개 검출·기대 6개 차이다.

## 재현

기존 3판과 작업실을 만든 뒤 MUSICOMP_ROOT와 PYTHONPATH를 설정하고 실행한다.

```
python scripts/phrase_transitions.py "K:\Music Analysis\MusicXML\utf8" output/phrase-study/opening.json
python scripts/phrase_development.py output/melody-studio output/phrase-study/opening.json
python -m unittest discover -s tests -p test_phrase_development.py
```

작업실 정적 파일을 다시 내보내면 목록 링크가 생긴다. 비교 기록은 `output/phrase-study/comparison.json`에 남는다.
