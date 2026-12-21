"""노트북이 가져와 씁니다. 이 파일은 고치지 않습니다.

13일차 응용 노트북 03 의 분석 도구 9개입니다. 노트북과 utils/content_agents.py 는 from utils.content_tools import NUMERIC_TOOLS 꼴로 가져옵니다.

- 모듈을 가져올 때 data/contents.csv 를 한 번 읽어 전처리합니다(utils/content_prep.py). 도구는 모두 그 깨끗한 표 DF 를 씁니다.
- 모두 정해 둔 분석 함수입니다. 모델이 코드를 짜서 실행하지 않으므로 같은 인자면 결과가 늘 같습니다.
- 수치 도구 4개(describe_numbers, top_videos, group_summary, monthly_trend), 텍스트 도구 3개(top_keywords, keyword_trend, titles_with),
  복합 도구 2개(keyword_performance, keyword_ranking)입니다.
- 낱말 세기는 9일차에 쓴 Kiwi(kiwipiepy)로 제목에서 명사를 뽑아 코드로 셉니다. Kiwi 는 LLM 을 부르지 않아 결과가 매번 같습니다.
- 낱말이 든 영상을 찾을 때는 해당 글자가 들어 있는지 봅니다(예: "면접"을 찾으면 "면접관"이 든 영상도 찾습니다).
"""

import re
from collections import Counter
from typing import Literal

from kiwipiepy import Kiwi
from langchain_core.tools import tool

from utils.content_prep import load_contents, prepare

DF = prepare(load_contents())  # 전처리한 표(영상 588개)
PERIOD = f"{DF['month'].min()} ~ {DF['month'].max()}"  # 데이터 기간
KIWI = Kiwi()
KIWI.add_user_word("현직자", "NNG")  # 현직 + 자로 나뉘지 않게 한 낱말로 둡니다
KIWI.add_user_word("브이로그", "NNG")  # 브이 + 로그로 나뉘지 않게 한 낱말로 둡니다
Metric = Literal["views", "likes", "comments", "like_rate"]
METRIC_NAMES = {"views": "조회수", "likes": "좋아요", "comments": "댓글", "like_rate": "좋아요율", "duration_sec": "길이(초)"}


def show_value(column, value):
    """열에 맞게 값을 읽기 쉬운 글자로 바꿉니다(좋아요율은 %, 나머지는 천 단위 쉼표)."""
    return f"{value * 100:.2f}%" if column == "like_rate" else f"{value:,.0f}"


def nouns(text):
    """글에서 두 글자 이상의 명사를 Kiwi 로 뽑아 겹치지 않게 돌려줍니다."""
    return {token.form for token in KIWI.tokenize(text) if token.tag in ("NNG", "NNP") and len(token.form) >= 2}


def has_word(keyword):
    """제목이나 태그에 낱말이 든 영상을 True 로 표시한 열을 돌려줍니다."""
    return DF["title"].str.contains(keyword, regex=False) | DF["tags"].str.contains(keyword, regex=False)


@tool
def describe_numbers(column: Literal["views", "likes", "comments", "duration_sec", "like_rate"]) -> str:
    """숫자 열 하나의 영상 수, 평균, 중앙값, 최솟값, 최댓값을 계산합니다. 빈칸(숨긴 좋아요)은 빼고 셉니다."""
    values = DF[column].dropna()
    parts = [f"평균 {show_value(column, values.mean())}", f"중앙값 {show_value(column, values.median())}",
             f"최솟값 {show_value(column, values.min())}", f"최댓값 {show_value(column, values.max())}"]
    return f"{METRIC_NAMES[column]}({PERIOD}, 영상 {len(values)}개, 빈칸 {len(DF) - len(values)}개 제외): " + ", ".join(parts)


@tool
def top_videos(by: Metric = "views", n: int = 5) -> str:
    """조회수, 좋아요, 댓글, 좋아요율 가운데 하나로 상위 n개 영상의 제목, 카테고리, 올린 날, 값을 찾습니다."""
    rows = DF.dropna(subset=[by]).nlargest(n, by)
    lines = [f"{rank}. {row.title} | {row.category} | {row.published_at:%Y-%m-%d} | {METRIC_NAMES[by]} {show_value(by, row[by])}"
             for rank, (_, row) in enumerate(rows.iterrows(), start=1)]
    return f"{METRIC_NAMES[by]} 상위 {n}개({PERIOD}, 영상 {len(DF)}개 중)\n" + "\n".join(lines)


@tool
def group_summary(by: Literal["category", "is_shorts", "channel"] = "category", metric: Metric = "views") -> str:
    """카테고리, 숏폼 여부(60초 이하), 채널 가운데 하나로 묶어 묶음마다 영상 수, 합, 중앙값을 계산합니다. 합이 큰 차례로 적습니다."""
    table = DF.groupby(by)[metric].agg(["count", "sum", "median"]).sort_values("sum", ascending=False)
    labels = {True: "숏폼(60초 이하)", False: "숏폼 아님(60초 초과)"}
    lines = [f"- {labels.get(group, group)}: 영상 {DF[DF[by] == group].shape[0]}개, "
             + (f"중앙값 {show_value(metric, row['median'])}" if metric == "like_rate"
                else f"합 {show_value(metric, row['sum'])}, 중앙값 {show_value(metric, row['median'])}")
             for group, row in table.iterrows()]
    return f"{by} 별 {METRIC_NAMES[metric]}({PERIOD})\n" + "\n".join(lines)


@tool
def monthly_trend(metric: Metric = "views") -> str:
    """달마다 올라온 영상 수와 지표의 합, 중앙값을 계산해 달 차례로 적습니다."""
    table = DF.groupby("month")[metric].agg(["sum", "median"])
    counts = DF["month"].value_counts()
    lines = [f"- {month}: 영상 {counts[month]}개, " + (f"중앙값 {show_value(metric, row['median'])}" if metric == "like_rate"
             else f"합 {show_value(metric, row['sum'])}, 중앙값 {show_value(metric, row['median'])}")
             for month, row in table.iterrows()]
    return f"달별 {METRIC_NAMES[metric]}\n" + "\n".join(lines)


@tool
def top_keywords(field: Literal["title", "tags"] = "title", n: int = 10, month: str = "") -> str:
    """제목이나 태그에 많이 나온 낱말 n개와 그 낱말이 나온 영상 수를 셉니다. month 에 "2026-11" 꼴로 달을 주면 그 달 영상만 셉니다."""
    numbers = [number for number in re.findall(r"\d+", month) if number != "2026"]  # "11월", "2026-11" 에서 달 숫자만 남깁니다
    month = f"2026-{int(numbers[0]):02d}" if numbers else ""
    rows = DF[DF["month"] == month] if month else DF
    words = rows[field].map(nouns) if field == "title" else rows["tags"].map(lambda tags: set(tags.split("|")))
    counter = Counter(word for found in words for word in found)
    lines = [f"{rank}. {word}: 영상 {count}개" for rank, (word, count) in enumerate(counter.most_common(n), start=1)]
    return f"{month or PERIOD} {'제목' if field == 'title' else '태그'}에 많이 나온 낱말(영상 {len(rows)}개 중)\n" + "\n".join(lines)


@tool
def keyword_trend(keyword: str) -> str:
    """달마다 제목에 낱말이 든 영상 수와 그 달 영상 가운데 비율을 계산해, 낱말이 늘었는지 줄었는지 봅니다."""
    lines = [f"- {month}: 영상 {len(rows)}개 중 {rows['title'].str.contains(keyword, regex=False).sum()}개"
             f"({100 * rows['title'].str.contains(keyword, regex=False).mean():.1f}%)" for month, rows in DF.groupby("month")]
    return f"제목에 '{keyword}' 낱말이 든 영상의 달별 비율\n" + "\n".join(lines)


@tool
def titles_with(keyword: str, n: int = 5) -> str:
    """제목에 낱말이 든 영상 수를 세고, 최근에 올린 차례로 제목 n개를 보여 줍니다."""
    rows = DF[DF["title"].str.contains(keyword, regex=False)].sort_values("published_at", ascending=False)
    lines = [f"- {row.title} ({row.published_at:%Y-%m-%d})" for row in rows.head(n).itertuples()]
    return f"제목에 '{keyword}' 낱말이 든 영상: {len(rows)}개({PERIOD}, 영상 {len(DF)}개 중)\n" + "\n".join(lines)


@tool
def keyword_performance(keyword: str, metric: Metric = "views", shorts_only: bool = False) -> str:
    """제목이나 태그에 낱말이 든 영상과 안 든 영상의 지표 중앙값과 영상 수를 견줍니다. shorts_only=True 면 숏폼(60초 이하)만 견줍니다."""
    scope = DF["is_shorts"] if shorts_only else DF["views"] > 0
    found, other = DF[scope & has_word(keyword)][metric].dropna(), DF[scope & ~has_word(keyword)][metric].dropna()
    return (f"'{keyword}'의 {METRIC_NAMES[metric]} 비교({'숏폼(60초 이하)만' if shorts_only else '전체 영상'}, {PERIOD})\n"
            f"- 낱말이 든 영상 {len(found)}개: 중앙값 {show_value(metric, found.median())}\n"
            f"- 낱말이 안 든 영상 {len(other)}개: 중앙값 {show_value(metric, other.median())}\n"
            f"- 든 영상의 중앙값은 안 든 영상의 {found.median() / other.median():.2f}배")


@tool
def keyword_ranking(metric: Metric = "views", n: int = 5) -> str:
    """제목에 자주 나오는 낱말(영상 15개 이상)마다 그 낱말이 든 영상의 지표 중앙값을 계산해 높은 차례로 n개를 적습니다."""
    counter = Counter(word for found in DF["title"].map(nouns) for word in found)
    overall = DF[metric].median()
    scores = {word: DF[has_word(word)][metric].median() for word, count in counter.items() if count >= 15}
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:n]
    lines = [f"{rank}. {word}: 영상 {int(has_word(word).sum())}개, 중앙값 {show_value(metric, value)}(전체의 {value / overall:.2f}배)"
             for rank, (word, value) in enumerate(ranked, start=1)]
    return f"낱말별 {METRIC_NAMES[metric]} 중앙값 순위(전체 중앙값 {show_value(metric, overall)})\n" + "\n".join(lines)


NUMERIC_TOOLS = [describe_numbers, top_videos, group_summary, monthly_trend]
TEXT_TOOLS = [top_keywords, keyword_trend, titles_with]
CROSS_TOOLS = [keyword_performance, keyword_ranking]
ALL_TOOLS = NUMERIC_TOOLS + TEXT_TOOLS + CROSS_TOOLS
