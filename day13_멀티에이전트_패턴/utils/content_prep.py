"""노트북이 가져와 씁니다. 이 파일은 고치지 않습니다.

13일차 응용 노트북 03 의 앞단(불러오기, 데이터 이해, 전처리)입니다. 차례가 늘 같은 일이라 에이전트 워크플로로 두고,
노트북은 from utils.content_prep import load_contents, describe_raw, prepare 꼴로 가져와 결과만 읽습니다.

- data/contents.csv 는 유튜브 꼴의 수업용 가상 데이터입니다. 실제 유튜브 영상과 통계가 아닙니다.
- 전처리에서 하는 일: 같은 영상이 두 번 들어간 행 지우기, "1.2만" 꼴 조회수를 숫자로 바꾸기, 날짜 꼴 맞추기,
  60초 이하 표시(is_shorts), 달(month)과 좋아요율(like_rate) 열 더하기.
- 숨긴 좋아요(빈칸)는 0으로 채우지 않고 빈칸으로 둡니다. 0으로 채우면 좋아요율이 실제보다 낮게 나옵니다.
"""

from pathlib import Path

import pandas as pd

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "contents.csv"  # 13일차 폴더의 data/contents.csv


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
