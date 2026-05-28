from __future__ import annotations

import json
import os
import re
from typing import Any

from dotenv import load_dotenv
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
from langchain_openai import ChatOpenAI

from loaders import Article, prepare_article_payload


load_dotenv()


def extract_json(text: str) -> Any:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", text)
        if not match:
            raise
        return json.loads(match.group(1))


class WechatInfographicWorkflow:
    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        temperature: float = 0.25,
    ) -> None:
        self.llm = ChatOpenAI(
            api_key=api_key or os.getenv("MOONSHOT_API_KEY"),
            base_url=base_url or os.getenv("MOONSHOT_BASE_URL", "https://api.moonshot.cn/v1"),
            model=model or os.getenv("MOONSHOT_MODEL", "moonshot-v1-32k"),
            temperature=temperature,
        )

        self.workflow = (
            RunnableLambda(self._curate_topics)
            | RunnableLambda(self._decompose_topic)
            | RunnableLambda(self._structure_visual)
            | RunnableLambda(self._build_prompt)
        )

    def run(
        self,
        articles: list[Article],
        topic_count: int = 5,
        max_articles: int = 24,
        max_body_chars: int = 1200,
        visual_style: str = "克制、专业、适合财经公众号头图与长图",
        audience: str = "关注宏观、策略和资产配置的公众号读者",
    ) -> dict:
        state = {
            "articles": articles,
            "article_payload": prepare_article_payload(articles, max_articles, max_body_chars),
            "topic_count": topic_count,
            "visual_style": visual_style,
            "audience": audience,
        }
        return self.workflow.invoke(state)

    def _json_chain(self, system: str, human: str):
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", system),
                ("human", human),
            ]
        )
        return prompt | self.llm | StrOutputParser() | RunnableLambda(extract_json)

    def _curate_topics(self, state: dict) -> dict:
        chain = self._json_chain(
            system=(
                "你是财经公众号选题主编，擅长从券商研报和公众号文章中找出适合做信息图的选题。"
                "只输出合法 JSON，不要输出 Markdown。"
            ),
            human=(
                "请从以下文章中筛选 {topic_count} 个最适合做公众号信息图/配图的选题。"
                "偏好：事件清晰、因果链明确、可视觉化、有读者价值、能够用多篇文章互相支撑。\n\n"
                "输出 JSON 数组，每个元素包含："
                "topic_name, topic_explanation, why_now, visual_hook, recommended_angle,"
                "related_reports。其中 related_reports 是数组，元素包含 id,title,source,time,relevance。\n\n"
                "文章 JSON：\n{articles_json}"
            ),
        )
        topics = chain.invoke(
            {
                "topic_count": state["topic_count"],
                "articles_json": json.dumps(state["article_payload"], ensure_ascii=False),
            }
        )
        if isinstance(topics, dict):
            topics = topics.get("topics", [])
        state["topics"] = topics
        state["selected_topic"] = topics[0] if topics else {}
        return state

    def _decompose_topic(self, state: dict) -> dict:
        topic = state["selected_topic"]
        related_ids = {item.get("id") for item in topic.get("related_reports", [])}
        related_articles = [
            item for item in state["article_payload"]
            if item["id"] in related_ids
        ] or state["article_payload"][:6]

        chain = self._json_chain(
            system=(
                "你是财经内容策划分析师，负责把选题拆成可解释、可视觉化的事件逻辑。"
                "不要编造文章没有支撑的事实；如需推断，标注为“推断”。只输出合法 JSON。"
            ),
            human=(
                "请围绕选题做事件解析拆解。\n\n"
                "选题：{topic_json}\n\n"
                "相关文章：{articles_json}\n\n"
                "输出 JSON 对象，字段包括："
                "event_core, background, timeline, logic_chain, key_evidence, market_implications,"
                "risks_or_open_questions, audience_takeaway, source_notes。"
                "timeline/logic_chain/key_evidence/market_implications/source_notes 均为数组。"
            ),
        )
        state["decomposition"] = chain.invoke(
            {
                "topic_json": json.dumps(topic, ensure_ascii=False),
                "articles_json": json.dumps(related_articles, ensure_ascii=False),
            }
        )
        state["related_articles"] = related_articles
        return state

    def _structure_visual(self, state: dict) -> dict:
        chain = self._json_chain(
            system=(
                "你是信息图内容架构师，擅长把财经分析变成一屏图卡或公众号长图结构。"
                "内容要短、硬、有层次，适合设计师或生图模型直接使用。只输出合法 JSON。"
            ),
            human=(
                "请把以下选题拆解组织成信息图结构。\n\n"
                "目标读者：{audience}\n"
                "视觉风格：{visual_style}\n"
                "选题：{topic_json}\n"
                "事件拆解：{decomposition_json}\n\n"
                "输出 JSON 对象，字段包括："
                "layout_type, headline, subheadline, cover_text, narrative_order,"
                "sections, data_callouts, icon_suggestions, color_palette, footer_note。"
                "sections 为数组，每个元素包含 title, copy, visual_element, priority。"
            ),
        )
        state["visual_structure"] = chain.invoke(
            {
                "audience": state["audience"],
                "visual_style": state["visual_style"],
                "topic_json": json.dumps(state["selected_topic"], ensure_ascii=False),
                "decomposition_json": json.dumps(state["decomposition"], ensure_ascii=False),
            }
        )
        return state

    def _build_prompt(self, state: dict) -> dict:
        chain = self._json_chain(
            system=(
                "你是中文信息图生图提示词工程师。你会输出稳定、细致、可执行的提示词，"
                "用于生成财经公众号信息图或配图。只输出合法 JSON。"
            ),
            human=(
                "请基于结构化内容生成最终生图提示词。\n\n"
                "视觉结构：{visual_structure_json}\n\n"
                "输出 JSON 对象："
                "positive_prompt, negative_prompt, image_text, design_notes, aspect_ratio。"
                "positive_prompt 要包含版式、层级、色彩、字体气质、图形元素、留白、质感。"
                "image_text 单独列出建议出现在图片上的全部中文文案，避免生图模型漏字。"
            ),
        )
        state["image_prompt"] = chain.invoke(
            {
                "visual_structure_json": json.dumps(state["visual_structure"], ensure_ascii=False),
            }
        )
        return state
