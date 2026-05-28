from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, asdict
from io import BytesIO
from typing import Iterable

import pandas as pd
import requests
from bs4 import BeautifulSoup


DEFAULT_EXCEL_PATH = r"D:\简历\券商研报验证-公众号.xlsx"


@dataclass
class Article:
    id: str
    title: str
    body: str
    time: str = ""
    source: str = ""
    url: str = ""
    category: str = ""
    account_name: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _stable_id(*parts: object) -> str:
    raw = "|".join(str(p or "") for p in parts)
    return "doc_" + hashlib.md5(raw.encode("utf-8")).hexdigest()[:10]


def clean_text(value: object) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value).replace("\u3000", " ")
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_article_block(text: str, fallback_source: dict | None = None) -> Article | None:
    text = clean_text(text)
    if not text or ("标题" not in text and "正文" not in text):
        return None

    fallback_source = fallback_source or {}
    time_match = re.search(r"(?:时间|发布时间)\s*[:：]\s*([^\n]+)", text)
    title_match = re.search(r"标题\s*[:：]\s*([^\n]+)", text)
    body_match = re.search(r"正文\s*[:：]\s*([\s\S]+)", text)

    title = clean_text(title_match.group(1)) if title_match else ""
    body = clean_text(body_match.group(1)) if body_match else clean_text(text)
    published_at = clean_text(time_match.group(1)) if time_match else ""

    if not title and body:
        title = body.splitlines()[0][:60]
    if not title or len(body) < 20:
        return None

    source = clean_text(fallback_source.get("source", ""))
    account_name = clean_text(fallback_source.get("account_name", ""))
    category = clean_text(fallback_source.get("category", ""))
    url = clean_text(fallback_source.get("url", ""))

    article_id = _stable_id(title, published_at, source, body[:80])
    return Article(
        id=article_id,
        title=title,
        body=body,
        time=published_at,
        source=source,
        url=url,
        category=category,
        account_name=account_name,
    )


def load_excel_articles(path_or_file: str | BytesIO, sheet_name: str = "公众号名单") -> list[Article]:
    df = pd.read_excel(path_or_file, sheet_name=sheet_name)
    meta_cols = {"分类", "新财富得奖名单", "公众号名称", "转译名称", "公众号链接"}
    article_cols = [col for col in df.columns if col not in meta_cols]
    articles: list[Article] = []

    for _, row in df.iterrows():
        meta = {
            "category": row.get("分类", ""),
            "account_name": row.get("公众号名称", ""),
            "source": row.get("转译名称", "") or row.get("公众号名称", ""),
            "url": row.get("公众号链接", ""),
        }
        for col in article_cols:
            article = parse_article_block(row.get(col, ""), meta)
            if article:
                articles.append(article)

    return dedupe_articles(articles)


def parse_pasted_articles(raw: str) -> list[Article]:
    raw = clean_text(raw)
    if not raw:
        return []

    url_lines = [line.strip() for line in raw.splitlines() if line.strip().startswith(("http://", "https://"))]
    if url_lines and len(url_lines) == len([line for line in raw.splitlines() if line.strip()]):
        return [fetch_url_article(url) for url in url_lines]

    blocks = re.split(r"\n\s*-{3,}\s*\n|\n\s*#{2,}\s*\n", raw)
    articles = []
    for block in blocks:
        parsed = parse_article_block(block)
        if parsed:
            articles.append(parsed)
        elif len(block) >= 80:
            title = block.splitlines()[0][:60]
            articles.append(
                Article(
                    id=_stable_id(title, block[:100]),
                    title=title,
                    body=block,
                )
            )
    return dedupe_articles(articles)


def fetch_url_article(url: str, timeout: int = 12) -> Article:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"
        )
    }
    try:
        response = requests.get(url, headers=headers, timeout=timeout)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        title = ""
        if soup.find("meta", attrs={"property": "og:title"}):
            title = soup.find("meta", attrs={"property": "og:title"}).get("content", "")
        title = clean_text(title or (soup.title.string if soup.title else url))
        body_node = soup.select_one("#js_content") or soup.body
        body = clean_text(body_node.get_text("\n")) if body_node else ""
    except Exception as exc:
        title = url
        body = f"链接抓取失败：{exc}"

    return Article(id=_stable_id(url, title), title=title, body=body, url=url)


def dedupe_articles(articles: Iterable[Article]) -> list[Article]:
    seen: set[str] = set()
    result: list[Article] = []
    for article in articles:
        key = article.id
        if key in seen:
            continue
        seen.add(key)
        result.append(article)
    return result


def prepare_article_payload(
    articles: list[Article],
    max_articles: int = 24,
    max_body_chars: int = 1200,
) -> list[dict]:
    payload = []
    for article in articles[:max_articles]:
        item = article.to_dict()
        item["body"] = article.body[:max_body_chars]
        payload.append(item)
    return payload
