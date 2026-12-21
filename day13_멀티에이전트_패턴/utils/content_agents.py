"""노트북이 가져와 씁니다. 이 파일은 고치지 않습니다.

13일차 응용 노트북 03 의 멀티 에이전트 모듈입니다. 스페셜리스트 넷, 에이전트 도구 넷, 수퍼바이저와 단일 에이전트를 만드는 함수가 있습니다.
노트북은 from utils.content_agents import build_supervisor 꼴로 가져옵니다.

- 스페셜리스트: 수치 분석(numeric_specialist), 텍스트 분석(text_specialist), 복합 분석(cross_specialist), 보고서(report_specialist, 도구 없음).
  도구는 utils/content_tools.py 의 9개를 나눠 붙입니다.
- 에이전트 도구(ask_*)는 노트북 02 기초 3 과 같은 꼴입니다. 스페셜리스트를 끝까지 실행하고 마지막 답만 돌려줍니다.
- build_supervisor 는 부를 때마다 스페셜리스트와 에이전트 도구를 새로 만듭니다. 그래서 report_prompt 로 넘긴 보고서 프롬프트가 바로 반영됩니다.
- RECURSION_LIMIT 는 한 번 실행의 단계 상한입니다. 수퍼바이저 실행과 에이전트 도구 안의 스페셜리스트 실행에 config 로 넘깁니다.
- 모듈을 가져올 때 저장소 맨 위 .env 의 UPSTAGE_API_KEY 로 llm 을 만들므로 키가 필요합니다(load_env 가 위로 올라가며 찾아 읽습니다).
"""

import os

from langchain.agents import create_agent
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from langchain_upstage import ChatUpstage

from utils.content_tools import ALL_TOOLS, CROSS_TOOLS, NUMERIC_TOOLS, TEXT_TOOLS
from utils.env_tools import load_env

RECURSION_LIMIT = 60  # 계획 미들웨어를 붙이면 할 일마다 단계가 셋씩 늘어 넉넉하게 둔 값입니다

NUMERIC_PROMPT = """역할: 콘텐츠 데이터의 숫자를 분석하는 수치 분석 스페셜리스트입니다. 조회수, 좋아요, 댓글, 좋아요율, 영상 길이를 계산합니다.
도구 사용: 열 하나의 요약은 describe_numbers, 상위 영상은 top_videos, 카테고리나 숏폼(60초 이하) 여부로 묶은 비교는 group_summary, 달별 변화는 monthly_trend 로 계산합니다.
마지막 답: 도구가 돌려준 숫자와 기준(기간, 영상 수)을 그대로 적습니다. 도구 결과에 없는 숫자는 만들지 않습니다."""
TEXT_PROMPT = """역할: 영상 제목과 태그의 낱말을 분석하는 텍스트 분석 스페셜리스트입니다.
도구 사용: 많이 나온 낱말은 top_keywords, 낱말의 달별 비율은 keyword_trend, 제목이나 태그에 낱말이 든 영상의 제목은 titles_with 로 찾습니다. 늘어난 낱말을 찾을 때는 첫 달(2026-06)과 마지막 달(2026-11)의 top_keywords 를 견주고, 많이 늘어난 낱말의 달별 비율을 keyword_trend 로 확인합니다.
마지막 답: 낱말, 나온 영상 수, 비율, 기간을 도구가 돌려준 그대로 적습니다."""
CROSS_PROMPT = """역할: 낱말과 성과를 함께 보는 복합 분석 스페셜리스트입니다. 낱말이 든 영상의 조회수와 좋아요율이 다른 영상과 어떻게 다른지 계산합니다.
도구 사용: 낱말 하나의 비교는 keyword_performance 로 계산하고, 숏폼(60초 이하)만 보려면 shorts_only 를 True 로 줍니다. 반응을 물으면 조회수(views)와 좋아요율(like_rate)을 모두 봅니다. 여러 낱말의 순위는 keyword_ranking 으로 계산합니다.
마지막 답: 낱말이 든 영상과 안 든 영상의 영상 수, 중앙값, 배수를 도구가 돌려준 그대로 적습니다."""
REPORT_PROMPT = """역할: 분석 결과를 짧은 보고서로 쓰는 보고서 스페셜리스트입니다. 도구는 쓰지 않습니다.
근거: 요청 문장에 담긴 숫자와 낱말만 씁니다. 요청 문장에 없는 숫자는 만들지 않습니다.
형식: 마크다운으로 "# 제목" 한 줄, "## 핵심 숫자" 아래 목록 3~5줄, "## 해석" 아래 두 문장을 씁니다. 요청 문장의 처음 물음에 답하는 숫자를 먼저 고르고, 물음마다 숫자 한 줄 이상을 넣습니다. 문장은 "~합니다"체로 씁니다."""
SUPERVISOR_PROMPT = """역할: 콘텐츠 데이터 분석 도우미의 수퍼바이저입니다. 요청을 나눠 알맞은 스페셜리스트에게 맡기고 받은 답을 모아 답합니다.
맡기기: 에이전트 도구의 이름과 설명을 보고 알맞은 스페셜리스트를 고릅니다. 스페셜리스트는 앞 대화를 모르므로 요청 문장에 필요한 낱말, 숫자, 조건(달, 숏폼만 보기 등)을 모두 적습니다. 앞 답이 있어야 하는 일은 앞 답을 받은 뒤 그 낱말과 숫자를 다음 요청 문장에 옮겨 적어 맡깁니다.
보고서: 보고서를 원하면 분석을 모두 받은 뒤 받은 숫자와 낱말을 요청 문장에 모두 옮겨 적어 보고서 스페셜리스트에게 맡기고, 받은 보고서를 그대로 최종 답으로 씁니다.
근거: 스페셜리스트가 돌려준 내용에만 근거해 답합니다. 이미 받은 내용으로 답할 수 있으면 스페셜리스트를 부르지 않습니다."""
SINGLE_PROMPT = """역할: 콘텐츠 데이터 분석 도우미입니다. 영상의 숫자, 제목과 태그의 낱말, 낱말별 성과를 분석합니다.
도구 사용: 숫자는 describe_numbers, top_videos, group_summary, monthly_trend, 낱말은 top_keywords, keyword_trend, titles_with, 낱말별 성과는 keyword_performance, keyword_ranking 으로 계산합니다.
근거: 도구가 돌려준 숫자와 기준(기간, 영상 수)을 그대로 적습니다. 도구 결과에 없는 숫자는 만들지 않습니다."""

load_env()  # 저장소 맨 위 .env 의 키를 읽습니다
API_KEY = os.getenv("UPSTAGE_API_KEY")
llm = ChatUpstage(model="solar-mini-4-5", base_url="https://api.upstage.ai/v1", api_key=API_KEY, temperature=0)


def build_specialists(report_prompt=REPORT_PROMPT):
    """스페셜리스트 넷(수치, 텍스트, 복합, 보고서)을 만들어 그 차례로 돌려줍니다."""
    return (create_agent(llm, tools=NUMERIC_TOOLS, system_prompt=NUMERIC_PROMPT, name="numeric_specialist", checkpointer=False),
            create_agent(llm, tools=TEXT_TOOLS, system_prompt=TEXT_PROMPT, name="text_specialist", checkpointer=False),
            create_agent(llm, tools=CROSS_TOOLS, system_prompt=CROSS_PROMPT, name="cross_specialist", checkpointer=False),
            create_agent(llm, tools=[], system_prompt=report_prompt, name="report_specialist", checkpointer=False))


def build_agent_tools(numeric, text, cross, report):
    """스페셜리스트마다 에이전트 도구를 하나씩 만들어 넷을 돌려줍니다."""

    @tool
    def ask_numeric_specialist(request: str) -> str:
        """수치 분석 스페셜리스트에게 조회수, 좋아요, 댓글, 좋아요율, 영상 길이 계산(상위 영상, 카테고리별 합, 숏폼 비교, 달별 변화)을 맡기고 마지막 답을 받습니다. 낱말이 든 영상만 골라 견주는 일은 복합 분석 스페셜리스트가 맡습니다."""
        result = numeric.invoke({"messages": [HumanMessage(request)]}, {"recursion_limit": RECURSION_LIMIT})  # 스페셜리스트를 끝까지 실행합니다
        return result["messages"][-1].content  # 마지막 답만 돌려줍니다

    @tool
    def ask_text_specialist(request: str) -> str:
        """텍스트 분석 스페셜리스트에게 제목과 태그의 낱말 분석(많이 나온 낱말, 늘어난 낱말, 낱말이 든 영상의 제목)을 맡기고 마지막 답을 받습니다. 달을 보려면 요청 문장에 달을 적습니다."""
        result = text.invoke({"messages": [HumanMessage(request)]}, {"recursion_limit": RECURSION_LIMIT})
        return result["messages"][-1].content

    @tool
    def ask_cross_specialist(request: str) -> str:
        """복합 분석 스페셜리스트에게 낱말이 든 영상의 반응(낱말이 든 영상과 안 든 영상의 조회수, 좋아요율 비교)을 맡기고 마지막 답을 받습니다. 요청 문장에 낱말과 숏폼만 볼지를 적습니다."""
        result = cross.invoke({"messages": [HumanMessage(request)]}, {"recursion_limit": RECURSION_LIMIT})
        return result["messages"][-1].content

    @tool
    def ask_report_specialist(request: str) -> str:
        """보고서 스페셜리스트에게 보고서 쓰기를 맡기고 마크다운 보고서를 받습니다. 보고서에 쓸 숫자와 낱말을 요청 문장에 모두 적습니다."""
        result = report.invoke({"messages": [HumanMessage(request)]}, {"recursion_limit": RECURSION_LIMIT})
        return result["messages"][-1].content

    return [ask_numeric_specialist, ask_text_specialist, ask_cross_specialist, ask_report_specialist]


def build_supervisor(checkpointer=None, middleware=(), report_prompt=REPORT_PROMPT):
    """스페셜리스트와 에이전트 도구를 새로 만들어 붙인 수퍼바이저를 만듭니다. 체크포인터와 미들웨어, 보고서 프롬프트를 바꿀 수 있습니다."""
    agent_tools = build_agent_tools(*build_specialists(report_prompt))
    return create_agent(llm, tools=agent_tools, system_prompt=SUPERVISOR_PROMPT, middleware=middleware,
                        checkpointer=checkpointer, name="supervisor")


def build_single_agent():
    """도구 9개를 모두 붙인 단일 에이전트를 만듭니다."""
    return create_agent(llm, tools=ALL_TOOLS, system_prompt=SINGLE_PROMPT, name="single_agent")

