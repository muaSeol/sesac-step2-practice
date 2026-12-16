"""노트북이 가져와 씁니다. 이 파일은 고치지 않습니다.

11일차 제공 도구: 그래프를 실행해 지난 노드를 보여 주는 ask_graph, 질문 유형을 고르는 분류 노드, 강사 시연이 쓰는 도구 에이전트 build_tool_graph 입니다.

- 노트북과 과제가 같은 본문으로 쓰는 함수를 한곳에 모았습니다.
- RECURSION_LIMIT 는 그래프 한 번 실행의 단계 상한입니다. LangGraph 의 기본값(10007)은 너무 커서 직접 넘깁니다.
- 모듈을 가져올 때 저장소 맨 위 .env 의 UPSTAGE_API_KEY 로 llm 을 만들므로 키가 필요합니다.
"""

from typing import Literal

from langchain.agents import create_agent
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_upstage import ChatUpstage
from langgraph.graph import END, START, MessagesState, StateGraph
from pydantic import BaseModel, Field

from env_tools import load_env

RECURSION_LIMIT = 14  # 그래프 한 번 실행의 단계 상한입니다(분류, 갈래, Response 노드에 넉넉한 값)
CLASSIFY_PROMPT = "당신은 취업 준비 도우미의 질문 분류기입니다. 질문 하나를 읽고 질문 유형을 기업 조사, 공고 문의, 면접 연습 가운데 하나로 고릅니다. 질문이 앞 대화에 이어지는 말(면접관 질문에 대한 대답, \"그럼 2번은?\" 같은 말)이면 앞 질문의 유형을 고르고, 새 요청이면 그 요청의 유형을 고릅니다."
TOOL_PROMPT = """역할: 취업 준비를 돕는 도우미입니다. 기업 공시, 공고 마감일, 사업보고서 내용을 묻는 질문에 답합니다.
도구 사용: 공시는 find_disclosures, 마감일은 get_dday, 사업보고서 내용은 search_documents 로 찾습니다. 도구가 필요 없는 말에는 도구를 쓰지 않고 바로 답합니다.
근거: 도구가 돌려준 내용에만 근거해 답하고, 문서 검색에서 가져온 내용은 쪽 번호를 함께 밝힙니다."""

load_env()  # 저장소 맨 위 .env 의 키를 읽습니다
llm = ChatUpstage(model="solar-mini-4-5", base_url="https://api.upstage.ai/v1", temperature=0)


class State(MessagesState):
    """질문 유형 키(question_type)를 더한 상태입니다."""

    question_type: str | None


class QuestionType(BaseModel):
    """분류 노드가 고르는 질문 유형입니다."""

    question_type: Literal["기업 조사", "공고 문의", "면접 연습"] = Field(description="질문 유형")


def classify_question(state):
    """앞 질문의 유형과 마지막 질문을 보고 질문 유형을 골라 상태의 question_type에 넣습니다."""
    system = f"{CLASSIFY_PROMPT}\n앞 질문의 유형: {state.get('question_type')}"  # 첫 질문이면 None 입니다
    messages = [SystemMessage(system), state["messages"][-1]]  # 분류 프롬프트와 마지막 질문만 보냅니다
    result = llm.with_structured_output(QuestionType, include_raw=True).invoke(messages)
    parsed = result["parsed"]  # 검증에 실패하면 None 입니다
    if parsed is None:
        return {"question_type": None}  # 분류 실패입니다
    return {"question_type": parsed.question_type}


def ask_graph(graph, text, thread_id="gildong-1"):
    """질문 하나를 그래프에 넣고 지난 노드, 호출한 도구, 모델의 답을 출력합니다."""
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": RECURSION_LIMIT}  # thread_id(대화 id)와 recursion_limit 을 함께 넘깁니다
    visited = []  # 지난 노드 이름을 모읍니다
    called = []  # 모델이 요청한 도구 이름을 모읍니다
    answer = "(답 없음)"
    for update in graph.stream({"messages": [HumanMessage(text)]}, config, stream_mode="updates"):  # 노드가 끝날 때마다 {노드 이름: 돌려준 값}이 옵니다
        for node, value in update.items():
            visited.append(node)
            if value is None:  # 값을 돌려주지 않은 노드(본문을 비운 노드)는 건너뜁니다
                continue
            for message in value.get("messages", []):  # messages 를 돌려주지 않은 노드(분류 노드)는 빈 리스트입니다
                if message.type == "ai" and message.tool_calls:  # 도구를 요청한 모델의 메시지입니다
                    for call in message.tool_calls:
                        called.append(call["name"])
                elif message.type == "ai":
                    answer = message.content  # 도구 요청이 없는 마지막 모델 메시지가 답입니다
    print("지난 노드:", " -> ".join(visited))
    if called:
        print("호출한 도구:", ", ".join(called))
    else:
        print("호출한 도구: 없음")
    print("모델:", answer)


def build_tool_graph(tools, checkpointer=None):
    """도구를 가진 에이전트를 create_agent 로 만듭니다. 시스템 프롬프트는 TOOL_PROMPT 입니다."""
    return create_agent(llm, tools, system_prompt=TOOL_PROMPT, checkpointer=checkpointer)
