"""노트북이 가져와 씁니다. 이 파일은 고치지 않습니다.

13일차 응용 노트북 03 의 앞단(불러오기, 데이터 이해, 전처리, 텍스트 전처리)입니다. 차례가 늘 같은 일이라 모델을 부르지 않고 정해진 차례로 실행하는 코드로 두고,
노트북은 from utils.content_prep import load_contents, describe_raw, prepare, prepare_text 꼴로 가져와 결과만 읽습니다.

- data/contents.csv 는 AI 정보, 트렌드, 기술을 다루는 유튜브 꼴의 수업용 가상 데이터입니다. 실제 유튜브 영상과 통계가 아닙니다.
- 전처리에서 하는 일: 같은 영상이 두 번 들어간 행 지우기, "1.2만" 꼴 조회수를 숫자로 바꾸기, 날짜 꼴 맞추기,
  60초 이하 표시(is_shorts), 달(month)과 좋아요율(like_rate) 열 더하기.
- 숨긴 좋아요(빈칸)는 0으로 채우지 않고 빈칸으로 둡니다. 0으로 채우면 좋아요율이 실제보다 낮게 나옵니다.
- 텍스트 전처리에서 하는 일: 제목 끝의 편 번호 지우기, 9일차에 쓴 Kiwi(사용자 사전을 더함)로 두 글자 이상 명사(NNG, NNP) 뽑기,
  불용어 빼기로 제목 명사 열(title_nouns)을 만들고, 태그를 | 로 나눠 태그 낱말 열(tag_words)을 만들고, 둘을 합친 낱말 열(words)을 만듭니다.
  Kiwi 는 LLM 을 부르지 않아 결과가 매번 같습니다. 분석 도구(utils/content_tools.py)는 낱말을 다시 뽑지 않고 words 열로 셉니다.
"""

import re
from pathlib import Path

import pandas as pd
from kiwipiepy import Kiwi

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "contents.csv"  # 13일차 폴더의 data/contents.csv
# 사용자 사전: Kiwi 기본 사전으로는 둘 이상으로 나뉘는 낱말입니다(예: 오픈소스 → 오픈 + 소스, 현직자 → 현직 + 자).
# "에이전트"는 기본 사전으로도 한 낱말로 뽑혀 넣지 않았습니다.
USER_WORDS = ["현직자", "오픈소스", "멀티모달", "자동화", "비전공자"]
# 불용어: 이 데이터의 제목과 태그에 자주 나오지만 영상의 주제를 말해 주지 않는 낱말입니다.
# "이번", "오늘", "주간", "한눈"은 때나 꾸밈을 나타내고("이번 주", "한눈에 보기"), "소식", "정리"는 뉴스 영상의 꼴을 나타냅니다.
STOPWORDS = {"이번", "오늘", "주간", "한눈", "소식", "정리"}
KIWI = Kiwi()
for word in USER_WORDS:
    KIWI.add_user_word(word, "NNG")  # 한 낱말(일반 명사)로 뽑히게 사전에 더합니다


def load_contents(path=DATA_PATH):
    """contents.csv 를 고치지 않고 모든 열을 글자 그대로 읽습니다."""
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")


def to_views(text):
    """"1.2만" 꼴 글자나 숫자 글자를 조회수 정수로 바꿉니다."""
    if text.endswith("만"):
        return round(float(text[:-1]) * 10000)
    return int(text)


def describe_raw(raw):
    """원본 표의 행 수, 열, 빈칸 수, 값 꼴을 출력합니다."""
    print("행 수:", len(raw))
    print("열:", list(raw.columns))
    print("빈칸 수:", {column: int((raw[column] == "").sum()) for column in raw.columns if (raw[column] == "").any()})
    print("같은 video_id 가 두 번 이상 나온 행 수:", int(raw["video_id"].duplicated().sum()))
    print("'만' 이 붙은 조회수 수:", int(raw["views"].str.endswith("만").sum()), "| 예:", raw.loc[raw["views"].str.endswith("만"), "views"].head(3).tolist())
    print("'.' 으로 적은 날짜 수:", int(raw["published_at"].str.contains(".", regex=False).sum()), "| 예:", raw.loc[raw["published_at"].str.contains(".", regex=False), "published_at"].head(3).tolist())


def prepare(raw):
    """원본 표를 전처리해 분석 도구가 쓰는 깨끗한 표를 돌려줍니다."""
    df = raw.drop_duplicates(subset="video_id").copy()  # 같은 영상이 두 번 들어간 행을 지웁니다
    df["views"] = df["views"].map(to_views)
    df["likes"] = pd.to_numeric(df["likes"])  # 빈칸은 NaN(빈 값)으로 남습니다
    df["comments"] = df["comments"].astype(int)
    df["duration_sec"] = df["duration_sec"].astype(int)
    df["published_at"] = pd.to_datetime(df["published_at"].str.replace(".", "-", regex=False))
    df["is_shorts"] = df["duration_sec"] <= 60  # 60초 이하면 숏폼
    df["month"] = df["published_at"].dt.strftime("%Y-%m")
    df["like_rate"] = df["likes"] / df["views"]  # 좋아요가 빈칸이면 좋아요율도 빈칸
    return df.reset_index(drop=True)


def clean_title(title):
    """제목 끝의 편 번호(" 2편" 꼴)를 지웁니다. 편 번호는 같은 영상 묶음의 차례라 낱말로 세지 않습니다."""
    return re.sub(r"\s*\d+편$", "", title).strip()


def extract_nouns(text):
    """글을 정리한 뒤 Kiwi 로 두 글자 이상 명사(NNG, NNP)를 뽑고 불용어를 빼서, 나온 차례로 겹치지 않게 돌려줍니다."""
    tokens = KIWI.tokenize(clean_title(text))
    nouns = [token.form for token in tokens if token.tag in ("NNG", "NNP") and len(token.form) >= 2]
    return list(dict.fromkeys(noun for noun in nouns if noun not in STOPWORDS))  # 같은 낱말은 한 번만 남깁니다


def split_tags(tags, category):
    """태그 글을 | 로 나눠, 카테고리 이름과 같은 태그와 불용어를 뺀 낱말 목록을 돌려줍니다."""
    return [tag for tag in tags.split("|") if tag != category and tag not in STOPWORDS]


def prepare_text(df):
    """깨끗한 표에 제목 명사 열(title_nouns), 태그 낱말 열(tag_words), 둘을 합친 낱말 열(words)을 더한 표를 돌려줍니다."""
    df = df.copy()
    df["title_nouns"] = df["title"].map(extract_nouns)
    df["tag_words"] = [split_tags(tags, category) for tags, category in zip(df["tags"], df["category"])]  # 첫 태그는 카테고리 이름이라 뺍니다
    df["words"] = [list(dict.fromkeys(nouns + tags)) for nouns, tags in zip(df["title_nouns"], df["tag_words"])]  # 분석 도구가 세는 낱말
    return df
