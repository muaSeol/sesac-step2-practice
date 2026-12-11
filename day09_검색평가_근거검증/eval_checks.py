"""9일차 채점 스크립트: 평가 문항을 읽고 근거 확인표와 방식별 비교표를 봅니다.

노트북에서 가져와 사용합니다. 이 파일은 고치지 않습니다. 맞힌 문항 수는 방식끼리 비교하는 숫자이며 합격 기준이 아닙니다.

- 평가 문항: (질문, 정답 낱말, 정답 쪽) 세 칸입니다. 정답 쪽은 사람이 적은 원본 쪽 번호입니다. 문서에 없는 질문은 정답 낱말이 "확인 불가", 정답 쪽이 "-"입니다.
- 정답 일치: 답에 정답 낱말이 들어 있으면 맞음입니다. 띄어쓰기와 영문 대소문자 차이는 따지지 않습니다. 문서에 없는 질문은 답에 "확인 불가"가 있으면 맞음입니다.
- 근거 일치: 찾은 청크 가운데 쪽이 정답 쪽과 같고 그 청크에 정답 낱말이 든 것이 있으면 맞음입니다. 문서에 없는 질문은 근거 일치를 계산하지 않습니다.
- 검색 실패: 정답이 틀리고 맞는 근거를 못 찾은 문항입니다. 생성 실패: 정답이 틀리고 맞는 근거는 찾은 문항입니다.
- 근거 없이 맞힘: 정답은 맞고 맞는 근거는 못 찾은 문항입니다. 표시만 하고 틀린 문항 분류에는 넣지 않습니다.
"""

import json
import re
import unicodedata
from pathlib import Path

from langchain_core.documents import Document

UNKNOWN_WORD = "확인 불가"  # grounded_tools.py 의 UNKNOWN 과 같은 글입니다


def normalize(text):
    """띄어쓰기를 지우고 영문을 소문자로 바꿉니다."""
    text = unicodedata.normalize("NFKC", str(text))
    return "".join(text.split()).casefold()


def contains(text, word):
    """text 에 word 가 들어 있으면 True. word 가 비었거나 None 이면 False."""
    if word is None:
        return False
    word = normalize(word)
    return bool(word) and word in normalize(text)


def _content(message):
    """메시지나 답에서 글자만 꺼냅니다."""
    content = getattr(message, "content", message)
    return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)


def chunk_pages(chunks, word):
    """사업보고서 청크 가운데 word가 나온 청크의 쪽 번호 목록입니다."""
    pages = {c.metadata["page"] for c in chunks if c.metadata.get("doc_type") == "사업보고서" and contains(c.page_content, word)}
    return sorted(pages)


def context_has(texts, word):
    """모델에 보낸 글(texts) 가운데 word가 있으면 True입니다."""
    return any(contains(text, word) for text in texts)


def _pages_text(pages):
    """쪽 번호 리스트를 '28, 71' 꼴의 글로 바꿉니다. 비었으면 '없음'."""
    return ", ".join(str(n) for n in pages) if pages else "없음"


def _short(text, size=60):
    """긴 답을 size 글자까지만 보여 줍니다."""
    text = " ".join(str(text).split())
    return text if len(text) <= size else text[:size] + "..."


def show_checks(name, runs, checks, chunks=None):
    """한 방식의 평가 문항 결과를 표로 보여 주고 요약을 돌려줍니다.

    runs 는 문항 순서대로 (보낸 글 목록, 모델의 답) 짝을 담은 리스트입니다.
    돌려주는 값: {"맞힘": 맞힌 문항 수, "문항": 문항 수, "입력 토큰": 평균, "빠진 사실": ["정답 낱말(쪽 n)", ...]}
    """
    print(f"[{name}]")
    if not runs:
        print("보낸 평가 문항이 없습니다. 평가 문항을 적은 셀과 앞 셀들을 먼저 실행합니다.")
        return {"맞힘": 0, "문항": 0, "입력 토큰": 0, "빠진 사실": []}
    print("문항 | 정답 낱말 | 정답 쪽 | 원문의 쪽 | 보낸 글에 정답 낱말 | 맞힘 | 답")
    hits, tokens, missed = 0, [], []
    for i, ((texts, response), (question, word, page)) in enumerate(zip(runs, checks), start=1):
        answer = _content(response)
        hit = contains(answer, word)
        hits += hit
        usage = getattr(response, "usage_metadata", None) or {}
        tokens.append(usage.get("input_tokens") or 0)
        found = chunk_pages(chunks, word) if chunks is not None else None
        found_text = "-" if found is None else _pages_text(found)
        if not hit:
            missed.append(f"{word}(쪽 {page if found is None else found_text})")
        sent = "있음" if context_has(texts, word) else "없음"
        print(f"{i} | {word} | {page} | {found_text} | {sent} | {'맞힘' if hit else '-'} | {_short(answer)}")
    average = round(sum(tokens) / len(tokens)) if tokens else 0
    print(f"맞힌 문항 {hits}개 / {len(tokens)}개, 평가 문항 호출의 입력 토큰 평균 {average:,}")
    return {"맞힘": hits, "문항": len(tokens), "입력 토큰": average, "빠진 사실": missed}


def show_ranks(name, runs, checks):
    """문항마다 정답 낱말이 든 청크의 검색 순위를 표로 보여 줍니다.

    runs 는 문항 순서대로 search_chunks 가 돌려준 (Document, 유사도) 목록입니다.
    돌려주는 값: {"순위": [문항마다 순위, 없으면 None], "문항": 문항 수}
    """
    print(f"[{name}]")
    if not runs:
        print("검색한 문항이 없습니다. 평가 문항을 적은 셀과 앞 셀들을 먼저 실행합니다.")
        return {"순위": [], "문항": 0}
    print("문항 | 정답 낱말 | 정답 청크 순위 | 정답 쪽 | 1위 청크의 쪽 | 1위 문서 종류")
    ranks = []
    for i, (results, (question, word, page)) in enumerate(zip(runs, checks), start=1):
        rank = next((n for n, (doc, similarity) in enumerate(results, start=1) if contains(doc.page_content, word)), None)
        ranks.append(rank)
        top = results[0][0] if results else None
        top_page = "-" if top is None or top.metadata.get("page") in (None, 0) else top.metadata["page"]  # 공고 청크는 쪽 번호가 0이므로 "-"로 보입니다
        top_type = top.metadata.get("doc_type", "-") if top is not None else "-"
        print(f"{i} | {word} | {rank if rank else '없음'} | {page} | {top_page} | {top_type}")
    in_top3 = sum(1 for rank in ranks if rank and rank <= 3)
    print(f"정답 청크가 상위 3개 안에 든 문항 {in_top3}개 / {len(ranks)}개")
    return {"순위": ranks, "문항": len(ranks)}


def _plain(text, size=100):
    """청크의 HTML 태그를 지우고 공백을 줄여 size 글자까지만 보여 줍니다."""
    text = " ".join(re.sub(r"<[^>]+>", " ", str(text)).split())
    return text if len(text) <= size else text[:size] + "..."


def read_eval(path):
    """평가 문항 파일을 읽어 (질문, 정답 낱말, 정답 쪽) 목록으로 돌려줍니다. 고칠 곳이 있으면 안내하고 빈 목록을 돌려줍니다."""
    if not Path(path).exists():
        print(f"{path} 파일이 없습니다. 노트북이 있는 폴더에서 실행했는지 확인합니다.")
        return []
    rows, problems = [], []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.strip().startswith("#"):  # 빈 줄과 # 으로 시작하는 줄은 건너뜁니다
            continue
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) != 3:
            problems.append(f"{number}번째 줄: 칸이 {len(cells)}개입니다. 질문 | 정답 낱말 | 정답 쪽 세 칸으로 적습니다.")
            continue
        question, word, page = cells
        if page != "-" and not page.isdigit():
            problems.append(f"{number}번째 줄: 정답 쪽은 숫자나 - 로 적습니다. 지금은 '{page}' 입니다.")
            continue
        if (word == UNKNOWN_WORD) != (page == "-"):
            problems.append(f"{number}번째 줄: 문서에 없는 질문은 정답 낱말을 '{UNKNOWN_WORD}', 정답 쪽을 '-' 로 함께 적습니다.")
            continue
        rows.append((question, word, page if page == "-" else int(page)))
    if len(rows) != 10:
        problems.append(f"평가 문항이 {len(rows)}개입니다. 10개로 맞춥니다.")
    if sum(1 for question, word, page in rows if word == UNKNOWN_WORD) != 2:
        problems.append("문서에 없는 질문(정답 낱말이 '확인 불가')은 2개여야 합니다.")
    for problem in problems:
        print(problem)
    return [] if problems else rows


def read_chunks(store, company, doc_type="사업보고서"):
    """한 기업의 문서 종류별 청크 전체를 Document 목록으로 읽습니다."""
    found = store.get(where={"company": company, "doc_type": doc_type})  # 두 칸이 모두 같은 행만 가져옵니다
    return [Document(page_content=text, metadata=meta) for text, meta in zip(found["documents"], found["metadatas"])]


def show_questions(rows, store, company):
    """문항마다 정답 낱말이 질문에 이미 있는지, 정답 쪽의 청크에 정답 낱말이 있는지 보여 줍니다."""
    chunks = read_chunks(store, company)
    print("문항 | 정답 낱말 | 정답 쪽 | 질문에 정답 낱말 | 정답 쪽 청크에 정답 낱말")
    for i, (question, word, page) in enumerate(rows, start=1):
        if word == UNKNOWN_WORD:
            print(f"{i} | {word} | - | - | - (문서에 없는 질문)")
            continue
        in_question = "있음" if contains(question, word) else "없음"
        in_page = "있음" if any(c.metadata.get("page") == page and contains(c.page_content, word) for c in chunks) else "없음"
        print(f"{i} | {word} | {page} | {in_question} | {in_page}")
    print(f"평가 문항 {len(rows)}개, 문서에 없는 질문 {sum(1 for q, w, p in rows if w == UNKNOWN_WORD)}개")


def classify_row(answer_ok, evidence_ok, in_doc):
    """한 문항의 정답, 근거 표시를 분류 이름으로 바꿉니다."""
    if not in_doc:  # 문서에 없는 질문은 확인 불가로 답해야 맞습니다
        return "-" if answer_ok else "생성 실패"
    if answer_ok:
        return "-" if evidence_ok else "근거 없이 맞힘"
    return "생성 실패" if evidence_ok else "검색 실패"


def _judge_row(run, check):
    """한 문항의 (정답 일치 여부, 근거 일치 여부, 문서에 있는 질문인지 여부)를 돌려줍니다."""
    answer, pages, docs = run
    question, word, page = check
    in_doc = word != UNKNOWN_WORD
    answer_ok = contains(answer, word)
    evidence_ok = in_doc and any(doc.metadata.get("page") == page and contains(doc.page_content, word) for doc in docs)
    return answer_ok, evidence_ok, in_doc


def _label(kind, answer, in_doc):
    """분류 글에 확인 불가로 답한 생성 실패를 표시합니다(문서에 있는 질문인데 답이 확인 불가일 때)."""
    if kind == "생성 실패" and in_doc and contains(answer, UNKNOWN_WORD):
        return kind + "(확인 불가로 답함)"
    return kind


def _found_pages(docs):
    """찾은 청크의 쪽 번호를 나온 순서대로, 중복 없이 모읍니다."""
    pages = []
    for doc in docs:
        page = doc.metadata.get("page")
        if page not in pages:
            pages.append(page)
    return pages


def show_evidence_checks(name, runs, checks, chunks):
    """한 방식의 근거 확인표를 보여 주고 요약을 돌려줍니다.

    runs 는 문항 순서대로 (답 글, 쪽 번호 목록, 찾은 문서 목록)을 담은 리스트입니다.
    돌려주는 값: {"정답": 정답 일치 수, "근거": 근거 일치 수, "문항": 문항 수, "근거 대상": 문서에 있는 문항 수,
                  "검색 실패": [문항 번호], "생성 실패": [문항 번호], "정답 문항": [번호], "근거 문항": [번호]}
    """
    print(f"[{name}]")
    summary = {"정답": 0, "근거": 0, "문항": 0, "근거 대상": 0, "검색 실패": [], "생성 실패": [], "정답 문항": [], "근거 문항": []}
    if not runs:
        print("보낸 평가 문항이 없습니다. 평가 문항을 읽은 셀과 앞 셀들을 먼저 실행합니다.")
        return summary
    print("문항 | 정답 낱말 | 정답 쪽 | 찾은 쪽 | 정답 낱말이 나온 쪽 | 정답 | 근거 | 분류 | 답")
    for i, (run, check) in enumerate(zip(runs, checks), start=1):
        answer_ok, evidence_ok, in_doc = _judge_row(run, check)
        question, word, page = check
        kind = classify_row(answer_ok, evidence_ok, in_doc)
        summary["문항"] += 1
        summary["근거 대상"] += in_doc
        if answer_ok:
            summary["정답"] += 1
            summary["정답 문항"].append(i)
        if evidence_ok:
            summary["근거"] += 1
            summary["근거 문항"].append(i)
        if kind in ("검색 실패", "생성 실패"):
            summary[kind].append(i)
        found = _pages_text(_found_pages(run[2]))
        appears = _pages_text(chunk_pages(chunks, word)) if in_doc else "-"
        print(f"{i} | {word} | {page} | {found} | {appears} | {'맞음' if answer_ok else '틀림'} | {('맞음' if evidence_ok else '틀림') if in_doc else '-'} | {_label(kind, run[0], in_doc)} | {_short(run[0])}")
    print(f"정답 {summary['정답']}개 / {summary['문항']}개, 근거 {summary['근거']}개 / {summary['근거 대상']}개, 검색 실패 문항 {summary['검색 실패'] or '없음'}, 생성 실패 문항 {summary['생성 실패'] or '없음'}")
    return summary


def show_evidence_methods(scores):
    """방식마다 정답 일치 수, 근거 일치 수, 틀린 문항을 한 표로 보여 줍니다. scores 는 {방식 이름: show_evidence_checks 의 결과}로 받습니다."""
    print("방식 | 정답 일치 | 근거 일치 | 검색 실패 문항 | 생성 실패 문항")
    for name, result in scores.items():
        print(f"{name} | {result['정답']}/{result['문항']} | {result['근거']}/{result['근거 대상']} | {result['검색 실패'] or '-'} | {result['생성 실패'] or '-'}")


def show_missed(name, runs, checks):
    """틀린 문항의 상위 3개 쪽과 답을 보여 줍니다."""
    print(f"[{name}] 틀린 문항")
    missed = 0
    for i, (run, check) in enumerate(zip(runs, checks), start=1):
        answer_ok, evidence_ok, in_doc = _judge_row(run, check)
        if answer_ok:
            continue
        missed += 1
        print(f"문항 {i} | {_label(classify_row(answer_ok, evidence_ok, in_doc), run[0], in_doc)} | 정답 낱말 {check[1]} | 찾은 쪽 {_pages_text(_found_pages(run[2]))} | {_short(run[0], 80)}")
    print(f"틀린 문항 {missed}개" if missed else "틀린 문항이 없습니다")


def find_drops(scores, before, after):
    """앞 방식에서 맞았는데 뒤 방식에서 틀린 문항 번호를 찾습니다."""
    return [n for n in scores[before]["정답 문항"] if n not in scores[after]["정답 문항"]]


def save_eval_table(runs, checks, path):
    """근거 확인표를 README에 붙여 넣을 표로 저장합니다."""
    lines = ["| 번호 | 질문 | 정답 낱말 | 정답 쪽 | 정답 | 근거 | 분류 |", "|---|---|---|---|---|---|---|"]
    for i, (run, check) in enumerate(zip(runs, checks), start=1):
        answer_ok, evidence_ok, in_doc = _judge_row(run, check)
        question, word, page = check
        lines.append(f"| {i} | {question} | {word} | {page} | {'맞음' if answer_ok else '틀림'} | {('맞음' if evidence_ok else '틀림') if in_doc else '-'} | {_label(classify_row(answer_ok, evidence_ok, in_doc), run[0], in_doc)} |")
    Path(path).parent.mkdir(parents=True, exist_ok=True)  # outputs 폴더가 없으면 만듭니다
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{path} 에 표 {len(runs)}행을 저장했습니다")


def show_evidence(answer, pages, docs):
    """답 아래에 근거 문단과 쪽 번호를 출력합니다. 확인 불가이면 근거 없이 답만 보여 줍니다."""
    print("답:", answer)
    if answer == UNKNOWN_WORD:
        return
    for doc in docs:
        if doc.metadata.get("page") in pages:
            print(f"근거(쪽 {doc.metadata['page']}): {_plain(doc.page_content)}")