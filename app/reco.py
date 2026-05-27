from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


TITLE_COL_CANDIDATES = ["title", "name", "exhibition", "전시명", "전시", "제목"]
KEYWORDS_COL_CANDIDATES = [
    "keywords",
    "keyword",
    "tags",
    "top_tags",
    "분위기키워드",
    "키워드",
    "tag",
]
GROUP_COL_CANDIDATES = ["group", "cluster", "그룹", "group_id", "cluster_id"]
GENRE_COL_CANDIDATES = ["genres", "genre", "장르", "대분류", "category"]
ID_COL_CANDIDATES = ["id", "exhibit_id", "exhibition_id", "전시id", "전시ID"]
SUPPORTED_DATA_EXTS = (".csv", ".xlsx", ".xls")


def _first_existing_col(df: pd.DataFrame, candidates: list[str]) -> str | None:
    lower_to_actual: dict[str, str] = {str(c).strip().lower(): str(c) for c in df.columns}
    for c in candidates:
        actual = lower_to_actual.get(c.strip().lower())
        if actual is not None:
            return actual
    return None


_SEP_RE = re.compile(r"[|,;/\t]+")


def parse_keywords(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, float) and (math.isnan(value)):
        return []
    if isinstance(value, (list, tuple, set)):
        parts = [str(x).strip() for x in value]
    else:
        s = str(value).strip()
        if not s:
            return []
        parts = [p.strip() for p in _SEP_RE.split(s)]
    out: list[str] = []
    for p in parts:
        if not p:
            continue
        out.append(p)
    return out


@dataclass(frozen=True)
class Exhibit:
    id: str
    title: str
    keywords: tuple[str, ...]
    group: str | None
    genres: tuple[str, ...]
    raw: dict[str, Any]


def _read_table(file_path: Path) -> pd.DataFrame:
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(file_path, encoding="utf-8-sig")
    if suffix in (".xlsx", ".xls"):
        return pd.read_excel(file_path)
    raise ValueError(f"지원하지 않는 파일 형식입니다: {file_path}")


def load_exhibits(file_path: Path) -> list[Exhibit]:
    df = _read_table(file_path)
    title_col = _first_existing_col(df, TITLE_COL_CANDIDATES)
    kw_col = _first_existing_col(df, KEYWORDS_COL_CANDIDATES)
    grp_col = _first_existing_col(df, GROUP_COL_CANDIDATES)
    genre_col = _first_existing_col(df, GENRE_COL_CANDIDATES)
    id_col = _first_existing_col(df, ID_COL_CANDIDATES)

    if title_col is None:
        raise ValueError(f"[{file_path.name}] 전시 제목 컬럼을 찾지 못했습니다. columns={list(df.columns)}")
    if kw_col is None and genre_col is None:
        raise ValueError(f"[{file_path.name}] 키워드 컬럼을 찾지 못했습니다. columns={list(df.columns)}")

    exhibits: list[Exhibit] = []
    for idx, row in df.iterrows():
        raw = {str(k): (None if (isinstance(v, float) and math.isnan(v)) else v) for k, v in row.items()}
        exhibit_id = str(raw.get(id_col) if id_col else idx)
        title = str(raw.get(title_col, "")).strip()
        keywords = tuple(parse_keywords(raw.get(kw_col))) if kw_col is not None else tuple(parse_keywords(raw.get(genre_col)))
        group = None
        if grp_col is not None:
            g = raw.get(grp_col)
            if g is not None and not (isinstance(g, float) and math.isnan(g)):
                group = str(g).strip() or None
        genres = tuple(parse_keywords(raw.get(genre_col))) if genre_col is not None else tuple()
        exhibits.append(Exhibit(id=exhibit_id, title=title, keywords=keywords, group=group, genres=genres, raw=raw))
    return exhibits


def _pick_data_files(data_dir: Path) -> tuple[Path | None, Path | None, list[Path]]:
    files = sorted([p for p in data_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_DATA_EXTS])
    past = None
    current = None
    for p in files:
        name = p.name.lower()
        if past is None and ("past" in name or "과거" in p.name):
            past = p
        if current is None and ("current" in name or "현재" in p.name):
            current = p
    return past, current, files


def keywords_to_doc(keywords: Iterable[str]) -> str:
    # TF-IDF에 넣기 위한 간단한 "문서" 표현 (키워드가 이미 토큰이므로 공백 join)
    return " ".join([k.strip().replace(" ", "_") for k in keywords if k and str(k).strip()])


def _norm_set(values: Iterable[str]) -> set[str]:
    out: set[str] = set()
    for v in values:
        s = str(v).strip().lower()
        if s:
            out.add(s)
    return out


def _jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    sa = _norm_set(a)
    sb = _norm_set(b)
    if not sa and not sb:
        return 0.0
    inter = sa & sb
    union = sa | sb
    if not union:
        return 0.0
    return float(len(inter) / len(union))


@dataclass
class RecoIndex:
    past_file: Path
    current_file: Path
    past: list[Exhibit]
    current: list[Exhibit]
    vectorizer: TfidfVectorizer
    current_matrix: Any


def build_index(data_dir: Path) -> RecoIndex:
    if not data_dir.exists():
        raise FileNotFoundError(f"data_dir not found: {data_dir}")

    env_past = os.environ.get("EXHIBIT_RECO_PAST_FILE")
    env_current = os.environ.get("EXHIBIT_RECO_CURRENT_FILE")

    if env_past and env_current:
        past_file = Path(env_past)
        current_file = Path(env_current)
        if not past_file.exists() or not current_file.exists():
            raise FileNotFoundError(
                "EXHIBIT_RECO_PAST_FILE 또는 EXHIBIT_RECO_CURRENT_FILE 경로가 존재하지 않습니다. "
                f"past={past_file} current={current_file}"
            )
    else:
        past_file, current_file, all_files = _pick_data_files(data_dir)
        if past_file is None or current_file is None:
            # 파일명 규칙이 없더라도, 데이터 파일이 2개 이상이면 일단 2개를 골라 MVP가 동작하도록 한다.
            # (운영에서는 파일명 규칙/관리 화면 등으로 명확히 지정하는 쪽이 안전)
            if len(all_files) >= 2:
                if past_file is None:
                    past_file = all_files[0]
                if current_file is None:
                    current_file = next((p for p in all_files if p != past_file), all_files[1])
            else:
                hint = ", ".join([p.name for p in all_files]) or "(no supported files)"
                raise FileNotFoundError(
                    "과거/현재 데이터를 자동으로 찾지 못했습니다. "
                    "data/ 안에 CSV/XLSX 파일을 2개 이상 넣거나, 파일명에 '과거'/'past' 및 '현재'/'current'가 포함되도록 해주세요. "
                    "또는 EXHIBIT_RECO_PAST_FILE / EXHIBIT_RECO_CURRENT_FILE 환경변수로 직접 지정하세요. "
                    f"현재 발견된 파일: {hint}"
                )

    past = load_exhibits(past_file)
    current = load_exhibits(current_file)

    vectorizer = TfidfVectorizer(
        tokenizer=str.split,
        preprocessor=None,
        lowercase=False,
        token_pattern=None,
        min_df=1,
    )
    current_docs = [keywords_to_doc(e.keywords) for e in current]
    current_matrix = vectorizer.fit_transform(current_docs)

    return RecoIndex(
        past_file=past_file,
        current_file=current_file,
        past=past,
        current=current,
        vectorizer=vectorizer,
        current_matrix=current_matrix,
    )


def recommend(index: RecoIndex, past_id: str, k: int = 10) -> list[dict[str, Any]]:
    past_item = next((e for e in index.past if e.id == past_id), None)
    if past_item is None:
        raise KeyError(f"past_id not found: {past_id}")

    q = index.vectorizer.transform([keywords_to_doc(past_item.keywords)])
    sims = cosine_similarity(q, index.current_matrix).ravel()

    past_genres = _norm_set(past_item.genres)
    past_keywords = _norm_set(past_item.keywords)

    scored: list[tuple[Exhibit, float, float, float, float]] = []
    for e, base_sim in zip(index.current, sims):
        genre_overlap = past_genres & _norm_set(e.genres)
        genre_score = 1.0 if genre_overlap else 0.0
        group_score = 1.0 if (past_item.group and e.group and str(past_item.group) == str(e.group)) else 0.0
        keyword_jaccard = _jaccard(past_keywords, e.keywords)

        # TF-IDF + 장르 + 그룹 + 키워드 교집합(Jaccard) 혼합 점수
        final_score = (0.55 * float(base_sim)) + (0.30 * genre_score) + (0.10 * group_score) + (0.05 * keyword_jaccard)
        scored.append((e, final_score, float(base_sim), genre_score, group_score))

    scored.sort(key=lambda x: (x[1], x[2]), reverse=True)

    out: list[dict[str, Any]] = []
    for e, score, base_score, genre_score, group_score in scored[: max(1, int(k))]:
        out.append(
            {
                "id": e.id,
                "title": e.title,
                "score": float(score),
                "base_score": float(base_score),
                "genre_score": float(genre_score),
                "group_score": float(group_score),
                "keywords": list(e.keywords),
                "group": e.group,
                "genres": list(e.genres),
            }
        )
    return out


def default_data_dir() -> Path:
    # allow override
    env = os.environ.get("EXHIBIT_RECO_DATA_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent.parent / "data"

