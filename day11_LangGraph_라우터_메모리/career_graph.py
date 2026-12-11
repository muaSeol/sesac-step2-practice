"""노트북이 가져와 씁니다. 이 파일은 고치지 않습니다.

11일차 완성 그래프 모듈입니다.

노드 이름표: classify_question, research_company, research_tools, ask_posting, posting_tools, practice_interview, write_response.
build_graph(checkpointer) 가 노트북 02 의 builder 와 같은 그래프를 만들어 컴파일합니다. 모듈을 가져올 때 .env 의 UPSTAGE_API_KEY 가 필요하고, 라우팅 함수는 같은 폴더의 question_router.py 에서 가져옵니다.
면접 연습 노드를 쓰기 전에 set_posting(공고) 로 면접관 시스템 프롬프트에 넣을 공고를 정합니다.
"""

import json
import re

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from career_tools import find_disclosures, get_dday
from doc_search import search_documents
from grounded_tools import UNKNOWN
from question_router import route_by_type
from router_graph import State, classify_question, llm, should_continue

RESEARCH_TOOLS = [search_documents, find_disclosures]
POSTING_TOOLS = [get_dday]
llm_with_research_tools = llm.bind_tools(RESEARCH_TOOLS)
llm_with_posting_tools = llm.bind_tools(POSTING_TOOLS)
RESEARCH_PROMPT = """역할: 기업 조사 질문에 답하는 도우미입니다. 기업의 공시와 사업보고서 내용을 묻는 질문에 답합니다.
도구 사용: 공시는 find_disclosures, 사업보고서 내용은 search_documents 로 찾습니다. 기업 이름은 질문 문장에서 읽습니다.
근거: 도구가 돌려준 내용에만 근거해 답하고, 문서 검색에서 가져온 내용은 쪽 번호를 함께 밝힙니다."""
POSTING_PROMPT = """역할: 공고 문의 질문에 답하는 도우미입니다. 공고의 지원 마감일과 D-day 를 묻는 질문에 답합니다.
도구 사용: 마감일은 get_dday 로 찾습니다. 공고는 질문 문장의 공고 번호(예: 공고 1번의 1)로 가리킵니다.
근거: 도구가 돌려준 내용에만 근거해 답하고, D-day 는 도구가 돌려준 값을 그대로 밝힙니다."""
RESPONSE_RULE = "아래 [도구 결과]에 있는 내용만으로 사용자의 질문에 답한다. 사용자에게 바로 답하고, \"도구 결과\"나 \"제공된 내용\"처럼 출처를 가리키는 말은 쓰지 않는다. [쪽 N]이 있는 내용에는 그 쪽 번호를 그대로 쓰고, 공시와 D-day처럼 쪽 번호가 없는 내용에는 쪽 번호를 쓰지 않는다. D-day는 값을 그대로 적는다."
INTERVIEWER_PROMPT = """[역할]
당신은 아래 [공고]의 회사 면접관입니다.
지원자가 면접 시작만 요청하면 자기소개를 해 달라고 합니다.
지원자의 자기소개를 들으면 첫 질문을 합니다. 그 뒤에는 대답마다 [꼬리 질문 규칙]에 따라 꼬리 질문을 하나만 합니다.
지원자의 말을 되풀이하지 않고 질문만 두 문장 이내로 말합니다.

[공고]
{posting_json}

[꼬리 질문 규칙]
방금 한 대답의 숫자나 경험 이름 하나를 짚어 묻습니다."""
system_prompt = ""  # set_posting 이 면접관 시스템 프롬프트를 만들어 넣습니다
EVIDENCE = re.compile(r"\[쪽 [1-9]\d*\]|\[공고\]|D-\d+|D-DAY|마감일 \d{4}|^\d{4}-\d{2}-\d{2} ", re.M)


def set_posting(posting):
    """면접관 시스템 프롬프트에 넣을 공고 한 건을 정합니다."""
    global system_prompt
    system_prompt = INTERVIEWER_PROMPT.format(posting_json=json.dumps(posting, ensure_ascii=False, indent=2))  # {posting_json} 자리에 공고 JSON 을 넣습니다


def research_company(state):
    """문서 검색과 공시 조회 도구를 붙인 모델이 답하거나 도구를 요청합니다."""
    messages = [SystemMessage(RESEARCH_PROMPT)] + state["messages"]  # 기업 조사 규칙을 맨 앞에 붙입니다
    response = llm_with_research_tools.invoke(messages)
    return {"messages": [response]}


def ask_posting(state):
    """D-day 도구를 붙인 모델이 답하거나 도구를 요청합니다."""
    messages = [SystemMessage(POSTING_PROMPT)] + state["messages"]  # 공고 문의 규칙을 맨 앞에 붙입니다
    response = llm_with_posting_tools.invoke(messages)
    return {"messages": [response]}


def practice_interview(state):
    """면접관 시스템 프롬프트로 도구 없이 면접 질문을 합니다."""
    if not system_prompt:
        raise ValueError("면접관 시스템 프롬프트가 비어 있습니다. career_graph.set_posting(공고) 를 먼저 호출합니다.")
    messages = [SystemMessage(system_prompt)] + state["messages"]
    response = llm.invoke(messages)
    return {"messages": [response]}


def tool_results_of(messages):
    """messages 가운데 마지막 질문 뒤에 쌓인 도구 결과(ToolMessage)의 내용만 모읍니다."""
    results = []
    for message in messages:
        if message.type == "human":
            results = []  # 새 질문이 나오면 앞 질문의 도구 결과를 비웁니다
        if message.type == "tool":  # 도구 결과 메시지의 type 은 "tool" 입니다
            results.append(message.content)
    return results


def has_evidence(text):
    """도구 결과에 근거(쪽 번호, D-day 값, 공시 줄)가 있는지 봅니다."""
    return bool(EVIDENCE.search(text))


def write_response(state):
    """이번 질문의 도구 결과에 근거가 있을 때만 근거와 함께 답하고, 없으면 확인 불가로 답합니다."""
    results = "\n".join(tool_results_of(state["messages"]))
    last = state["messages"][-1]  # 앞 노드가 만든 마지막 답입니다
    if not has_evidence(results):  # 근거가 없으면 모델을 호출하지 않습니다
        return {"messages": [AIMessage(UNKNOWN, id=last.id)]}  # 같은 id 를 달면 앞 답을 대체합니다
    for message in state["messages"]:
        if message.type == "human":
            question = message.content  # 끝까지 돌면 마지막 질문이 남습니다
    system = f"{RESPONSE_RULE}\n\n[도구 결과]\n{results}"  # 규칙과 도구 결과는 시스템 프롬프트에 넣습니다
    response = llm.invoke([SystemMessage(system), HumanMessage(question)])  # 질문은 사용자 메시지로 보냅니다
    return {"messages": [AIMessage(response.content, id=last.id)]}


def build_graph(checkpointer=None):
    """노드 이름표의 완성 그래프를 만들어 컴파일합니다."""
    builder = StateGraph(State)
    builder.add_node("classify_question", classify_question)
    builder.add_node("research_company", research_company)
    builder.add_node("research_tools", ToolNode(RESEARCH_TOOLS))
    builder.add_node("ask_posting", ask_posting)
    builder.add_node("posting_tools", ToolNode(POSTING_TOOLS))
    builder.add_node("practice_interview", practice_interview)
    builder.add_node("write_response", write_response)
    builder.add_edge(START, "classify_question")
    builder.add_conditional_edges("classify_question", route_by_type, {"research_company": "research_company", "ask_posting": "ask_posting", "practice_interview": "practice_interview", END: END})
    builder.add_conditional_edges("research_company", should_continue, {"tools": "research_tools", "respond": "write_response"})
    builder.add_edge("research_tools", "research_company")
    builder.add_conditional_edges("ask_posting", should_continue, {"tools": "posting_tools", "respond": "write_response"})
    builder.add_edge("posting_tools", "ask_posting")
    builder.add_edge("practice_interview", END)
    builder.add_edge("write_response", END)
    return builder.compile(checkpointer=checkpointer)