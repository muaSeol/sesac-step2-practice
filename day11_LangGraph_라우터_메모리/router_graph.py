"""노트북이 가져와 씁니다. 이 파일은 고치지 않습니다.

11일차 제공 도구: 그래프를 실행해 지난 노드를 보여 주는 ask_graph, 질문 유형을 고르는 분류 노드, 도구 반복문 그래프를 만드는 build_tool_graph 입니다.

- 노트북 01~03 과 응용 과제에서 같은 본문으로 쓰는 함수를 한곳에 모았습니다. 노트북 안의 정의와 같은 코드입니다.
- RECURSION_LIMIT 는 그래프 한 번 실행의 단계 상한입니다. 도구를 5번 호출하는 질문까지 끝낼 수 있는 값입니다.
- 모듈을 가져올 때 .env 의 UPSTAGE_API_KEY 로 llm 을 만들므로 키가 필요합니다.
"""

from typing import Literal

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_upstage import ChatUpstage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel, Field

RECURSION_LIMIT = 14  # 도구를 5번 호출하는 질문(분류 노드와 Response 노드 포함)까지 끝낼 수 있는 값입니다
CLASSIFY_PROMPT = "당신은 취업 준비 도우미의 질문 분류기입니다. 질문 하나를 읽고 질문 유형을 기업 조사, 공고 문의, 면접 연습 가운데 하나로 고릅니다. 질문이 앞 대화에 이어지는 말(면접관 질문에 대한 대답, \"그럼 2번은?\" 같은 말)이면 앞 질문의 유형을 고르고, 새 요청이면 그 요청의 유형을 고릅니다."
TOOL_PROMPT = """역할: 취업 준비를 돕는 도우미입니다. 기업 공시, 공고 마감일, 사업보고서 내용을 묻는 질문에 답합니다.
도구 사용: 공시는 find_disclosures, 마감일은 get_dday, 사업보고서 내용은 search_documents 로 찾습니다. 도구가 필요 없는 말에는 도구를 쓰지 않고 바로 답합니다.
근거: 도구가 돌려준 내용에만 근거해 답하고, 문서 검색에서 가져온 내용은 쪽 번호를 함께 밝힙니다."""

load_dotenv(".env", override=True)
llm = ChatUpstage(model="solar-mini-4-5", base_url="https://api.upstage.ai/v1", temperature=0)


class State(MessagesState):
    """질문 유형 칸(question_type)을 더한 상태입니다."""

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


def should_continue(state):
    """마지막 메시지에 도구 요청이 있으면 tools, 없으면 respond를 돌려줍니다."""
    if state["messages"][-1].tool_calls:
        return "tools"
    return "respond"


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
    """도구를 붙인 모델 노드와 ToolNode를 이은 그래프를 만듭니다."""
    llm_with_tools = llm.bind_tools(tools)  # 이 함수를 호출할 때마다 도구 설명을 새로 붙입니다
    system_prompt = TOOL_PROMPT

    def call_model(state):
        """시스템 프롬프트와 상태의 messages를 도구를 붙인 모델에 보내고 답을 돌려줍니다."""
        messages = [SystemMessage(system_prompt)] + state["messages"]  # 시스템 프롬프트를 맨 앞에 붙입니다
        response = llm_with_tools.invoke(messages)
        return {"messages": [response]}

    builder = StateGraph(MessagesState)
    builder.add_node("call_model", call_model)
    builder.add_node("tools", ToolNode(tools))
    builder.add_edge(START, "call_model")
    builder.add_conditional_edges("call_model", should_continue, {"tools": "tools", "respond": END})
    builder.add_edge("tools", "call_model")
    return builder.compile(checkpointer=checkpointer)