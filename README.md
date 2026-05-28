# 公众号文章选题拆解与信息图提示词 Agent

一个用 LangChain 编排的本地应用：读取公众号文章样例，筛选合适选题，拆解事件逻辑，组织成信息图结构，并输出可直接交给生图模型的信息图提示词。

## 运行

1. 在 PowerShell 运行：

```powershell
.\run.ps1
```

2. 打开 `http://127.0.0.1:8501`。
3. 在侧边栏粘贴 Moonshot API Key；也可以复制 `.env.example` 为 `.env` 后填入 `MOONSHOT_API_KEY`。

应用默认会读取 `D:\简历\券商研报验证-公众号.xlsx`，也可以在页面上传新的 Excel，或粘贴文章文本/链接。
