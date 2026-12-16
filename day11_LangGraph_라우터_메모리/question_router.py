# 11일차 노트북 01 함께 따라 하기 1-2 의 라우팅 함수와 같은 본문입니다
from langgraph.graph import END


def route_by_type(state):
    """질문 유형을 보고 다음 노드 이름을 돌려줍니다. 고르지 못했으면 END를 돌려줍니다."""
    if state["question_type"] == "기업 조사":
        return "research_company"
    if state["question_type"] == "공고 문의":
        return "ask_posting"
    if state["question_type"] == "면접 연습":
        return "practice_interview"
    return END
