"""노트북이 가져와 씁니다. 이 파일은 고치지 않습니다.

11일차 확인 도구: 질문별 정답 유형과 실제 경로를 표로 보여 주고 경로 정답률을 셉니다.

- 경로: 라우팅 함수가 질문을 보낸 첫 노드입니다. 질문 유형을 고르지 못해 라우팅 함수가 END 를 돌려주면 "분류 실패"로 보여 줍니다.
- 일치: 실제 경로가 정답 유형의 노드와 같은 것입니다. 분류 실패는 일치하지 않는 것으로 셉니다.
- 경로 정답률은 방식끼리 비교하는 숫자이며 합격 기준이 아닙니다.
"""

from langgraph.graph import END

TYPE_NODES = {"기업 조사": "research_company", "공고 문의": "ask_posting", "면접 연습": "practice_interview"}  # 정답 유형과 그 유형이 가야 하는 첫 노드
QUESTION_COUNT = 6


def _short(text, size=24):
    """긴 질문을 size 글자까지만 보여 줍니다."""
    text = " ".join(str(text).split())
    return text if len(text) <= size else text[:size] + "..."


def show_routes(name, rows):
    """질문, 정답 유형, 실제 경로, 일치를 표로 찍고 요약을 돌려줍니다."""
    if len(rows) != QUESTION_COUNT:
        print(f"질문은 {QUESTION_COUNT}개여야 합니다. 지금은 {len(rows)}개입니다. 질문 칸을 확인하고 앞 셀부터 다시 실행합니다.")
        return {"일치": 0, "질문": len(rows), "틀린 질문": []}
    print(f"[{name}]")
    print("번호 | 질문 | 정답 유형 | 실제 경로 | 일치")
    wrong = []
    for number, (question, answer_type, route) in enumerate(rows, start=1):
        if route == END:  # 라우팅 함수가 END 를 돌려준 질문은 분류 실패입니다
            route = "분류 실패"
        same = TYPE_NODES.get(answer_type) == route  # 분류 실패는 노드 이름이 아니라서 늘 다릅니다
        if not same:
            wrong.append(number)
        print(f"{number} | {_short(question)} | {answer_type} | {route} | {'일치' if same else '-'}")
    print("틀린 질문 번호:", ", ".join(str(n) for n in wrong) if wrong else "없음")
    print(f"경로 정답률 {len(rows) - len(wrong)}/{len(rows)}")
    return {"일치": len(rows) - len(wrong), "질문": len(rows), "틀린 질문": wrong}


def show_accuracy(scores):
    """방식 이름별 경로 정답률을 한 표로 비교합니다."""
    print("방식 | 경로 정답률")
    for name, summary in scores.items():
        print(f"{name} | {summary['일치']}/{summary['질문']}")