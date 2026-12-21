"""노트북이 가져와 씁니다. 이 파일은 고치지 않습니다.

같은 요청을 단일 에이전트와 수퍼바이저에 넣어 토큰 수와 걸린 시간을 견주는 함수입니다(노트북 03 응용 5).
노트북은 from utils.measure_agents import measure_run, show_costs 꼴로 가져옵니다.

- 단일 에이전트는 도구 9개를 모두 붙인 에이전트 하나이고, 수퍼바이저는 에이전트 도구 넷으로 스페셜리스트 넷에게 맡깁니다(utils/content_agents.py).
- 토큰 수는 get_usage_metadata_callback 으로 한 번 실행하는 동안 생긴 모든 모델 호출의 토큰 수를 더한 값입니다. 에이전트 도구 안에서 부른 스페셜리스트의 호출도 들어갑니다.
- 걸린 시간은 time.perf_counter 로 센 초입니다. 같은 요청이라도 실행마다 달라집니다.
"""

import time

from langchain_core.callbacks import get_usage_metadata_callback
from langchain_core.messages import HumanMessage

from utils.content_agents import RECURSION_LIMIT


def measure_run(agent, request):
    """요청 하나를 실행해 입력 토큰, 출력 토큰, 걸린 초, 최종 답을 돌려줍니다."""
    with get_usage_metadata_callback() as callback:  # 이 블록 안의 모델 호출 토큰을 모델 이름별로 더합니다
        started = time.perf_counter()
        result = agent.invoke({"messages": [HumanMessage(request)]}, {"recursion_limit": RECURSION_LIMIT})
        seconds = time.perf_counter() - started
    input_tokens = sum(usage["input_tokens"] for usage in callback.usage_metadata.values())
    output_tokens = sum(usage["output_tokens"] for usage in callback.usage_metadata.values())
    return input_tokens, output_tokens, seconds, result["messages"][-1].content


def show_costs(rows):
    """(방식, 입력 토큰, 출력 토큰, 걸린 초) 목록을 표로 출력합니다."""
    print("| 방식 | 입력 토큰 | 출력 토큰 | 걸린 시간(초) |")
    print("|---|---|---|---|")
    for name, input_tokens, output_tokens, seconds in rows:
        print(f"| {name} | {input_tokens:,} | {output_tokens:,} | {seconds:.1f} |")
