# 새 PDF 추가 절차

1. 파일 이름을 `NAMING.md` 기준으로 정한다(한 번 올린 이름은 영구 불변).
2. PDF를 스테이징 폴더 `C:\Users\Sangyun Lee\Downloads\GitHubFiles` 에 넣는다.
3. 저장소의 `catalog.json` 에 항목 하나를 추가한다(아래 키 전부, 값이 없으면 `""`·`[]`).
   `file` · `category`(own/court/kftc-decision/press/law/report/other) · `date`(`YYYY-MM-DD`, 일을 모르면 `YYYY-MM`, 월도 모르면 `YYYY`, 모르면 `""`) ·
   `citation`(기울임은 `*…*`, 끝 마침표 없음, 제목과 부제는 콜론으로 이음) ·
   `citation_ko`(한국어 문서, 그리고 한국 판결·공정위 의결의 영문 번역본·요약본은 원 사건의 한국어 인용; 그 밖에는 `""`) · `citation_ja`(선택; 일본어 문서의 일본어 인용, 없으면 키 생략) ·
   `title_orig`(원어 제목; 영문 번역본이라도 한국어 원제를 둘 수 있음) · `lang` · `official_url` ·
   `wayback_url` · `slideshare_url` · `other_links` · `note` · `verified` ·
   `duplicate_of`(같은 PDF가 다른 이름으로도 있을 때 주 항목의 file, 아니면 `""`)
   `summary`(선택; 영어 1–2문장 설명. 문서별 페이지·`llms.txt`·검색용 설명에 쓰인다. 문서에 적힌 사실만, 평가 금지, 없으면 키 생략)
4. 업로드: PowerShell에서 `upload-pdfs.ps1` 실행 → 스크립트가 PDF를 복사한 뒤 `build.py`로 검사·빌드하고 커밋·push한다.
   검사 오류가 나면(이때 PDF만 올라감) 메시지대로 catalog.json을 고친 뒤 `upload-pdfs.ps1 -CatalogOnly`로 다시 실행한다.
   PDF 없이 catalog.json만 고쳤으면 `upload-pdfs.ps1 -CatalogOnly`.
   안전장치: 이미 공개된 PDF(GitHub의 origin/main 기준)는 바꾸거나 지울 수 없다 — 같은 이름의 다른 내용은 거부되고, 저장소 폴더에서 공개 PDF가 수정·삭제돼 있으면 멈춘다.
   이 스크립트가 만들지 않은 예전 미push 커밋이 있으면 멈춘다(직접 push하거나 `-AllowUnpushed`로 다시 실행).
   스테이징 원본은 GitHub에 같은 내용이 올라간 것이 확인된 뒤에만 지워진다.
5. (선택) Wayback 링크 채우기: `python wayback.py` → 다시 `upload-pdfs.ps1 -CatalogOnly`.

참고: catalog에 없는 PDF는 페이지 맨 아래 "Not yet catalogued"에 자동으로 나온다.

번역 용어: 공정거래법 = MRFTA(‘Fair Trade Act’ 아님) · 과징금 = surcharge · 동의의결 = consent decision · 입법예고/행정예고 = Legislative/Administrative Pre-Announcement · 보도자료 날짜 = 보도시점. 발표자료의 장소는 표지나 SlideShare 설명에 있을 때만 적는다(온라인 표시는 필수 아님).

## 검색·AI 노출용 생성물 (2026-12-03)
`build.py`가 `catalog.json`에서 함께 만든다 — 손으로 고치지 말 것.
- `item/<이름>.html`: 문서 1건당 작은 페이지(인용·요약·링크·schema.org JSON-LD). `item/` 폴더는 build.py 소유(없어진 항목의 페이지는 자동 삭제).
- `llms.txt`: AI용 목록(https://llmstxt.org 형식).
- `index.html`의 JSON-LD(CollectionPage/ItemList)와 각 항목의 `Details` 링크, `sitemap.xml`의 item 주소.
- 검색 등록: Google Search Console(소유 확인 파일 `google24f9f47cf9e423eb.html`), Bing Webmaster Tools(WORK_LOG 참조).
