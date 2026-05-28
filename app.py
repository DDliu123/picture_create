from __future__ import annotations

import os
from io import BytesIO

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from loaders import DEFAULT_EXCEL_PATH, Article, load_excel_articles, parse_pasted_articles
from pipeline import WechatInfographicWorkflow


load_dotenv()

st.set_page_config(
    page_title="公众号选题信息图 Agent",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    :root {
      --ink: #17201b;
      --muted: #66756d;
      --line: #d9dfd8;
      --paper: #f7f6f1;
      --panel: #ffffff;
      --accent: #b3261e;
      --accent-2: #1e5b4f;
    }
    .stApp { background: var(--paper); color: var(--ink); }
    [data-testid="stSidebar"] { background: #ece9df; border-right: 1px solid var(--line); }
    h1, h2, h3 { letter-spacing: 0 !important; color: var(--ink); }
    h1 { font-size: 30px !important; line-height: 1.15 !important; }
    h2 { font-size: 20px !important; }
    h3 { font-size: 16px !important; }
    .block-container { padding-top: 26px; padding-bottom: 48px; max-width: 1420px; }
    .metric-strip {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 10px;
      margin: 10px 0 18px;
    }
    .metric-cell {
      border: 1px solid var(--line);
      background: rgba(255,255,255,.72);
      padding: 12px 14px;
      border-radius: 6px;
    }
    .metric-cell span { color: var(--muted); font-size: 12px; display:block; }
    .metric-cell strong { font-size: 20px; }
    .result-box {
      border: 1px solid var(--line);
      background: rgba(255,255,255,.82);
      border-radius: 6px;
      padding: 16px;
      margin-bottom: 12px;
    }
    .topic-title { font-weight: 700; color: var(--accent-2); }
    .small-muted { color: var(--muted); font-size: 13px; }
    .stButton>button {
      border-radius: 6px;
      border: 1px solid #1e5b4f;
      background: #1e5b4f;
      color: #fff;
      font-weight: 700;
    }
    .stDownloadButton>button { border-radius: 6px; }
    textarea, input { border-radius: 6px !important; }
    @media (max-width: 900px) {
      .metric-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def get_api_key() -> str:
    value = st.session_state.get("api_key_input") or os.getenv("MOONSHOT_API_KEY", "")
    if value:
        return value
    try:
        return st.secrets.get("MOONSHOT_API_KEY", "")
    except Exception:
        return ""


@st.cache_data(show_spinner=False)
def cached_load_default(path: str) -> list[dict]:
    return [article.to_dict() for article in load_excel_articles(path)]


def load_articles_from_ui(source_mode: str, uploaded_file, pasted_text: str) -> list[Article]:
    if source_mode == "默认 Excel":
        return [Article(**item) for item in cached_load_default(DEFAULT_EXCEL_PATH)]
    if source_mode == "上传 Excel":
        if not uploaded_file:
            return []
        data = BytesIO(uploaded_file.getvalue())
        return load_excel_articles(data)
    return parse_pasted_articles(pasted_text)


def render_metrics(articles: list[Article]) -> None:
    sources = len({a.source or a.account_name for a in articles if a.source or a.account_name})
    categories = len({a.category for a in articles if a.category})
    avg_len = int(sum(len(a.body) for a in articles) / len(articles)) if articles else 0
    st.markdown(
        f"""
        <div class="metric-strip">
          <div class="metric-cell"><span>文章数</span><strong>{len(articles)}</strong></div>
          <div class="metric-cell"><span>来源数</span><strong>{sources}</strong></div>
          <div class="metric-cell"><span>分类数</span><strong>{categories}</strong></div>
          <div class="metric-cell"><span>平均正文长度</span><strong>{avg_len}</strong></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_topics(topics: list[dict]) -> None:
    for index, topic in enumerate(topics, start=1):
        reports = topic.get("related_reports", [])[:4]
        report_text = "；".join(
            f"{r.get('source','')}《{r.get('title','')}》" for r in reports
        )
        st.markdown(
            f"""
            <div class="result-box">
              <div class="topic-title">{index}. {topic.get("topic_name", "")}</div>
              <div>{topic.get("topic_explanation", "")}</div>
              <div class="small-muted">为什么现在：{topic.get("why_now", "")}</div>
              <div class="small-muted">视觉钩子：{topic.get("visual_hook", "")}</div>
              <div class="small-muted">支撑文章：{report_text}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def as_markdown(result: dict) -> str:
    topic = result.get("selected_topic", {})
    decomp = result.get("decomposition", {})
    visual = result.get("visual_structure", {})
    prompt = result.get("image_prompt", {})
    sections = visual.get("sections", [])

    lines = [
        f"# {topic.get('topic_name', '')}",
        "",
        "## 选题解释",
        topic.get("topic_explanation", ""),
        "",
        "## 事件核心",
        decomp.get("event_core", ""),
        "",
        "## 图片结构",
        f"- 标题：{visual.get('headline', '')}",
        f"- 副标题：{visual.get('subheadline', '')}",
        f"- 版式：{visual.get('layout_type', '')}",
        "",
    ]
    for section in sections:
        lines.append(f"- {section.get('title', '')}：{section.get('copy', '')}")
    lines.extend(
        [
            "",
            "## Positive Prompt",
            prompt.get("positive_prompt", ""),
            "",
            "## Negative Prompt",
            prompt.get("negative_prompt", ""),
            "",
            "## 图片文案",
            prompt.get("image_text", ""),
        ]
    )
    return "\n".join(lines)


with st.sidebar:
    st.header("配置")
    st.text_input("Moonshot API Key", type="password", key="api_key_input")
    model = st.selectbox("模型", ["moonshot-v1-32k", "moonshot-v1-128k", "moonshot-v1-8k"], index=0)
    source_mode = st.radio("数据源", ["默认 Excel", "上传 Excel", "粘贴文本/链接"])
    uploaded_file = st.file_uploader("Excel 文件", type=["xlsx", "xls"]) if source_mode == "上传 Excel" else None
    pasted_text = (
        st.text_area("文章文本或链接", height=220, placeholder="每篇文章可用 --- 分隔；也可以每行一个 URL")
        if source_mode == "粘贴文本/链接"
        else ""
    )
    st.divider()
    max_articles = st.slider("进入模型的文章数", 4, 60, 24, 2)
    max_body_chars = st.slider("单篇正文截断", 400, 3000, 1200, 100)
    topic_count = st.slider("候选选题数", 2, 8, 5)
    visual_style = st.text_input("视觉风格", "克制、专业、适合财经公众号头图与长图")
    audience = st.text_input("目标读者", "关注宏观、策略和资产配置的公众号读者")

st.title("公众号文章选题拆解与信息图提示词 Agent")

try:
    articles = load_articles_from_ui(source_mode, uploaded_file, pasted_text)
except Exception as exc:
    st.error(f"读取数据失败：{exc}")
    articles = []

render_metrics(articles)

left, right = st.columns([0.56, 0.44], gap="large")

with left:
    st.subheader("文章样例")
    if articles:
        preview_df = pd.DataFrame(
            [
                {
                    "ID": a.id,
                    "分类": a.category,
                    "来源": a.source or a.account_name,
                    "时间": a.time,
                    "标题": a.title,
                    "正文长度": len(a.body),
                }
                for a in articles[:120]
            ]
        )
        st.dataframe(preview_df, width="stretch", height=420)
    else:
        st.info("等待文章输入。")

with right:
    st.subheader("运行")
    run = st.button("生成选题与提示词", width="stretch", disabled=not articles)
    st.caption(f"默认路径：{DEFAULT_EXCEL_PATH}")

if run:
    api_key = get_api_key()
    if not api_key:
        st.error("请在侧边栏或 .env 中填写 MOONSHOT_API_KEY。")
    else:
        with st.status("工作流运行中", expanded=True) as status:
            st.write("提取候选文章与正文摘要")
            workflow = WechatInfographicWorkflow(api_key=api_key, model=model)
            st.write("筛选适合图片呈现的选题")
            try:
                result = workflow.run(
                    articles=articles,
                    topic_count=topic_count,
                    max_articles=max_articles,
                    max_body_chars=max_body_chars,
                    visual_style=visual_style,
                    audience=audience,
                )
                st.session_state["result"] = result
                status.update(label="工作流完成", state="complete")
            except Exception as exc:
                status.update(label="工作流失败", state="error")
                st.exception(exc)

result = st.session_state.get("result")
if result:
    st.divider()
    tab_topics, tab_structure, tab_prompt = st.tabs(["候选选题", "结构化内容", "生图提示词"])

    with tab_topics:
        render_topics(result.get("topics", []))

    with tab_structure:
        col_a, col_b = st.columns(2, gap="large")
        with col_a:
            st.subheader("事件解析")
            st.json(result.get("decomposition", {}), expanded=True)
        with col_b:
            st.subheader("图片结构")
            st.json(result.get("visual_structure", {}), expanded=True)

    with tab_prompt:
        prompt = result.get("image_prompt", {})
        st.subheader("Positive Prompt")
        st.text_area("positive_prompt", prompt.get("positive_prompt", ""), height=220)
        st.subheader("Negative Prompt")
        st.text_area("negative_prompt", prompt.get("negative_prompt", ""), height=120)
        st.subheader("图片文案")
        st.text_area("image_text", prompt.get("image_text", ""), height=160)
        markdown = as_markdown(result)
        st.download_button(
            "下载 Markdown",
            markdown,
            file_name="wechat_infographic_prompt.md",
            mime="text/markdown",
            width="stretch",
        )
