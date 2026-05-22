# Battery SOH Chat

Battery SOH Chat 是一个本地电池问答与电池健康状态（State of Health，
SOH）预测演示项目。它包含：

- 一个中文聊天前端，支持会话历史、CSV 上传、预测指标、生成曲线和文献
  引用展示；
- 一个同时提供 API 与静态前端资源的 FastAPI 后端；
- 一个两阶段电池 Agent 流程，由 LLM 路由 Agent 选择本地工具，再由回答
  Agent 汇总工具结果；
- 一个基于本地电池 PDF 文献的 RAG 流程；
- 一个用于 SOH 点预测和预测曲线绘制的曲线拟合模块。

本项目面向电池 AI 面试任务构建，用于展示真实前后端联动、基于文献的问答、
工具调用、CSV 预测上传、生成图片服务以及 MySQL 持久化能力。

## 功能

- 对电池领域问题进行问答，并从本地 PDF 文献库中检索支撑片段。
- 通过路由后的 `model_predict` 工具预测指定循环圈数的 SOH。
- 通过路由后的 `model_plot` 工具生成一张或多张带标注的 SOH 预测曲线。
- 上传 CSV 文件后返回拟合得到的 SOH 曲线，以及 500 圈和 1000 圈预测值。
- 在 MySQL 中持久化会话和详细 Agent 步骤日志。
- 在浏览器中恢复会话列表，并与服务端会话历史合并。
- 在前端渲染助手 Markdown、结构化预测区块、多张图片和可追溯的 RAG 引用。

## 界面预览

CSV 上传会进入 SOH 拟合流程，并返回结构化预测数值和生成曲线：

![CSV 上传预测结果](screenshots/upload_csv.png)

单轮聊天可以请求生成多张 SOH 预测曲线：

![单轮回答中的多张 SOH 预测图](screenshots/multi-image_display.png)

RAG 回答会在前端引用区块中展示论文标题、页码位置和检索片段：

![文献引用渲染效果](screenshots/reference_display.png)

## 工作流程

```mermaid
flowchart LR
    Browser["静态聊天前端<br/>front_end/"] --> API["FastAPI 应用<br/>back_end/app.py"]
    API --> Store["MySQL<br/>conversations + agent_log"]
    API --> Upload["CSV 上传拟合<br/>SOHModel"]
    API --> Agent["BatteryAgentSystem"]
    Agent --> Router["RouterAgent<br/>选择工具"]
    Router --> RAG["rag_search<br/>Chroma + PDF 文献"]
    Router --> Predict["model_predict<br/>样例 SOH 模型"]
    Router --> Plot["model_plot<br/>生成图片"]
    RAG --> Answer["AnswerAgent"]
    Predict --> Answer
    Plot --> Answer
    Answer --> API
    Upload --> API
    Plot --> Images["images/<br/>通过 /images 提供访问"]
    Upload --> Images
    API --> Browser
```

项目中存在两条预测路径：

1. 聊天请求会进入 `BatteryAgentSystem`。`RouterAgent` 读取用户会话，并让
   LLM 从 `rag_search`、`model_predict` 和 `model_plot` 中选择零个或多个
   函数；`AnswerAgent` 接收工具结果并生成最终中文回答。
2. CSV 上传会由后端上传接口直接调用 `SOHModel`。后端会拟合上传数据，
   预测第 500 圈和第 1000 圈的 SOH，生成带标注的曲线，并将上传过程保存为
   一个会话步骤。

## 技术栈

| 层级 | 实现 |
| --- | --- |
| 前端 | 静态 HTML、CSS 和浏览器 JavaScript |
| 后端 | Python 3.12+、FastAPI、Uvicorn |
| LLM | 通过 `openai` Python 包调用 OpenAI Responses API |
| Agent 提示 | 本地路由与回答 `SKILL.md` 文件 |
| RAG | LangChain 文档工具、Chroma、Hugging Face Embeddings、PyMuPDF |
| SOH 模型 | NumPy、scikit-learn 线性回归参数搜索、Matplotlib |
| 持久化 | MySQL 和 PyMySQL |

## 仓库结构

```text
.
|-- agents/
|   |-- battery_agent_system.py  # 面向会话的 Agent 编排
|   |-- battery_llm.py           # OpenAI 客户端封装
|   |-- router_agent.py          # 函数路由 Agent
|   |-- answer_agent.py          # 工具结果回答 Agent
|   `-- skills/                  # 路由与回答提示说明
|-- back_end/
|   |-- app.py                   # FastAPI 应用、API 路由、静态前端挂载
|   `-- schema.sql               # MySQL 数据库和表结构创建脚本
|-- data/
|   `-- SOH.csv                  # 聊天预测工具使用的样例 SOH 数据
|-- front_end/
|   |-- index.html
|   |-- app.js
|   `-- styles.css
|-- papers/                      # 用于 RAG 索引的本地 PDF 文献
|-- screenshots/                 # README 中使用的前端截图
|-- images/                      # 由后端提供访问的运行时和样例 SOH 图像
|-- SOH_model.py                 # 曲线拟合、点预测和绘图逻辑
|-- vector_db.py                 # PDF 清洗、切块、索引和 RAG 检索
|-- rag_test.py                  # 简单检索冒烟脚本
|-- get_key.py                   # 读取本地 OpenAI key 文件
`-- pyproject.toml
```

生成后的 Chroma 向量库位于 `vector_db/papers/`。该目录被 Git 忽略，因此
在全新检出后，需要先构建或恢复向量库，RAG 问题才能检索到论文片段。

## 运行要求

- Python 3.12 或更高版本。
- 使用 `uv` 安装依赖并运行命令。
- 一个正在运行的 MySQL 服务，以及能够访问 `battery` 数据库的数据库用户。
- 一个本地 OpenAI API key，用于路由 Agent 和回答 Agent。
- 首次准备 RAG 时，需要足够磁盘空间，并能加载
  `EMBEDDING_MODEL_NAME` 配置的 embedding 模型。

## 快速开始

以下命令均在仓库根目录执行。

### 1. 安装依赖

```bash
uv sync
```

### 2. 创建 MySQL 表结构

表结构脚本会创建默认的 `battery` 数据库和两个应用表：

```bash
mysql -u root -p < back_end/schema.sql
```

如果本地 MySQL 配置不同，请替换为合适的数据库用户。FastAPI 启动钩子也会
检查表是否存在，但后端连接前目标数据库必须已经可用。

### 3. 配置 OpenAI key

`get_key.py` 会读取仓库根目录下 `openai_key.key` 的第一行：

```bash
printf '%s\n' 'your-openai-api-key' > openai_key.key
```

`openai_key.key` 已被 Git 忽略。默认 LLM 模型名称配置在
`agents/battery_llm.py` 中。

### 4. 配置数据库连接变量

```bash
export BATTERY_DB_HOST='localhost'
export BATTERY_DB_PORT='3306'
export BATTERY_DB_USER='admin'
export BATTERY_DB_NAME='battery'
export BATTERY_DB_PASSWORD='your MySQL password'
```

当其他配置与默认值一致时，当前启动路径只要求设置
`BATTERY_DB_PASSWORD`。后端也接受 `MYSQL_PASSWORD` 作为回退密码变量。

### 5. 构建论文向量库

```bash
uv run python vector_db.py
```

该命令会读取 `papers/` 中的 PDF，去除常见 PDF 提取噪声，切分清洗后的文本，
生成向量表示，重置本地 `papers` Chroma collection，并将持久化结果写入
`vector_db/papers/`。

当 `papers/` 中的 PDF 被新增、删除或替换后，需要重新运行该命令。

### 6. 启动集成应用

```bash
uv run uvicorn back_end.app:app --reload
```

在浏览器中打开 Uvicorn 地址，通常为 `http://127.0.0.1:8000`。后端会将
`front_end/` 挂载到 `/`，因此不需要额外的前端构建流程或开发服务器。

## 配置项

| 配置 | 默认值 | 作用 |
| --- | --- | --- |
| `BATTERY_DB_HOST` | `localhost` | MySQL 主机 |
| `BATTERY_DB_PORT` | `3306` | MySQL 端口 |
| `BATTERY_DB_USER` | `admin` | MySQL 用户名 |
| `BATTERY_DB_NAME` | `battery` | MySQL 数据库名 |
| `BATTERY_DB_PASSWORD` | 无 | 首选 MySQL 密码变量 |
| `MYSQL_PASSWORD` | 无 | 后端回退密码变量 |
| `EMBEDDING_MODEL_NAME` | `sentence-transformers/all-MiniLM-L6-v2` | RAG 使用的 Hugging Face embedding 模型 |

后端为本地演示启用了宽松 CORS，并通过 `/images` 提供生成图像访问。

## 使用方式

### 提问基于文献的电池问题

示例提示词：

```text
What factors affect lithium metal battery SEI stability?
```

```text
Please analyze electrolyte design strategies for a 600 Wh/kg liquid electrolyte lithium metal battery.
```

路由提示要求 RAG 检索词使用英文，即使前端用户使用中文提问也会先转换为英文
检索查询。检索结果会携带论文元数据，前端会展示引用片段和页码位置。

### 在聊天中请求 SOH 工具调用

示例提示词：

```text
Predict the SOH at 300, 500, and 1000 cycles.
```

```text
Plot the SOH prediction curves for 0-50 and 50-100 cycles.
```

聊天路由的 SOH 工具使用 `data/SOH.csv`，并用前 100 行拟合默认模型。聊天中
生成的曲线会写入 `images/`，文件名包含会话 id 和请求的循环范围。

### 上传 CSV 进行 SOH 预测

可以使用输入框中的 CSV 按钮，也可以直接调用上传 API。上传文件要求：

- 必须使用 `.csv` 扩展名；
- 不能为空；
- 文件大小不能超过 8 MB；
- 必须包含表头，并且表头后至少有两列数值数据。

模型会将前两列数值数据读取为循环圈数和 SOH。样例格式如下：

```csv
Cycle index,SOH
1,0.9918
2,0.99442
3,0.99555
```

CSV 上传预测会使用上传文件中的全部数据行进行拟合，返回第 500 圈和第
1000 圈的预测值，并至少绘制到第 1000 圈。该曲线拟合逻辑属于原型外推模型；
在将长周期预测视为具有物理意义的结果前，应检查异常数值和拟合质量。

## SOH 模型说明

`SOHModel` 会先用窗口大小为 5 的滚动中位数平滑观测 SOH，然后搜索非线性
形状参数，并通过正系数线性回归拟合线性系数。其预测形式结合了：

- 描述早期循环上升趋势的饱和项；
- 描述后期衰减趋势的幂次退化项。

对于面试编程题，可以使用独立模型脚本基于样例 CSV 重新生成根目录图片：

```bash
uv run python SOH_model.py
```

会生成：

- `soh_first_100_cycles.png`；
- `soh_first_100_model_comparison.png`；
- `soh_prediction.png`。

## RAG 说明

`vector_db.py` 同时承担索引构建和检索模块职责。

- 使用 PyMuPDF 提取 PDF 文本。
- 在索引前清理重复行、疑似页脚、图表标题、DOI 或 URL 片段以及参考文献部分。
- 文本会被组织成带来源、页码范围、主题和检索噪声元数据的 section-aware
  chunks。
- 检索时加载持久化 Chroma collection，先获取 embedding 候选，再重排为更
  连贯的正文片段，并返回排名靠前的论文 chunks。
- `back_end/app.py` 会将检索片段转换为前端引用，包含稳定 id、文件名、位置和
  摘录。

向量库构建完成后，可以运行检索冒烟脚本：

```bash
uv run python rag_test.py
```

## API

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| `GET` | `/api/health` | 检查 MySQL 连通性 |
| `GET` | `/api/conversations` | 列出已保存会话摘要 |
| `POST` | `/api/conversations` | 创建空会话 |
| `GET` | `/api/conversations/{conversation_id}` | 加载会话和前端可渲染消息 |
| `DELETE` | `/api/conversations/{conversation_id}` | 删除会话及其 Agent 日志 |
| `POST` | `/api/chat` | 执行一轮由 LLM 路由的文本对话 |
| `POST` | `/api/upload` | 拟合上传 CSV 并追加预测消息 |

创建一个会话：

```bash
curl -X POST http://127.0.0.1:8000/api/conversations
```

发送一轮聊天：

```bash
curl -X POST http://127.0.0.1:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{
    "conversation_id": "conv_replace_me",
    "content": "Explain battery SOH estimation using the local papers."
  }'
```

上传样例 CSV：

```bash
curl -X POST http://127.0.0.1:8000/api/upload \
  -F 'conversation_id=conv_replace_me' \
  -F 'file=@data/SOH.csv'
```

助手消息可以在纯文本回答之外同时包含以下任意组合：

- `prediction`，点预测工具返回的指标；
- `images`，生成的 SOH 曲线图；
- `references`，RAG 返回的论文引用片段。

## 持久化和运行时文件

MySQL 保存两个表：

| 表 | 内容 |
| --- | --- |
| `conversations` | 会话 id、序列化消息、模型回答、图片路径、步骤日志和时间戳 |
| `agent_log` | 每个会话步骤的一条详细记录，包括路由输入输出、函数结果和回答输出 |

前端也会使用浏览器 local storage 保存当前会话 id 和本地会话副本。当 API
不可用时，界面仍可展示本地会话状态；但 LLM 调用、上传、远程持久化和 RAG
检索都需要后端。

生成的预测图片会写入 `images/`，并由后端通过 `/images` 暴露。

## 常见问题

### 后端无法启动，或 `/api/health` 返回 503

- 确认 MySQL 正在运行。
- 确认 `battery` 数据库已存在，或先运行 `back_end/schema.sql`。
- 检查 `BATTERY_DB_HOST`、`BATTERY_DB_PORT`、`BATTERY_DB_USER`、
  `BATTERY_DB_NAME` 和密码变量。

### 聊天消息在回答出现前失败

- 确认仓库根目录存在 `openai_key.key`，且第一行包含可用 API key。
- 确认 `agents/battery_llm.py` 中配置的模型对该 key 可用。
- 查看后端日志，排查路由 JSON 解析或工具执行错误。

### RAG 问题引用缺失或效果较差

- 使用 `uv run python vector_db.py` 构建 Chroma 向量库。
- 修改 `papers/` 中 PDF 后重新构建向量库。
- 确认本地可以加载当前配置的 embedding 模型。

### 上传 CSV 失败

- 确认文件是非空 `.csv`，且小于 8 MB。
- 保留表头，并确保至少有两列数值数据。
- 将循环圈数放在第一列，将 SOH 放在第二列。

## 当前范围

- 这是一个带 MySQL 持久化的本地演示后端，不是经过加固的多租户部署方案。
- 仓库当前还没有自动化测试套件；可以使用健康检查接口、RAG 冒烟脚本、
  独立 SOH 模型脚本和前端流程进行手工验证。
- 长周期 SOH 外推依赖具体模型，在用于生产前应结合电池领域约束进一步验证。
