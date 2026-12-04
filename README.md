# Tomhui News Radar - 实时热点趋势分析系统

Tomhui News Radar 是一个功能强大的实时热点趋势分析系统，支持多平台热点榜单聚合、趋势智能分析、实时数据推送以及跨渠道通知分发。系统采用前后端分离架构，后端基于 Python FastAPI 构建，前端采用 Vue 3 + TypeScript 开发，支持 Docker 容器化部署，适用于媒体监控、舆情分析、市场研究等多种业务场景。

## 核心功能特性

### 多平台热点聚合

Tomhui News Radar 能够实时抓取并聚合来自多个主流平台的热点榜单数据，包括微博、抖音、百度、知乎、B站、头条、贴吧、澎湃新闻、财经郎眼等超过 15 个热门平台。系统通过统一的 API 接口向上层应用提供标准化的热点数据结构，屏蔽了不同平台数据格式差异带来的复杂性。每 10 分钟自动执行一次全量抓取，确保热点数据的时效性和完整性。

### 智能趋势分析

系统内置强大的数据分析引擎，支持新闻权重计算、关键词频次统计、热度趋势预测等多种分析功能。权重计算算法综合考虑排名位置、历史出现频次、热度变化趋势等多维因素，为热点事件提供精准的优先级排序。关键词统计模块能够自动识别高频词汇，帮助用户快速把握热点主题脉络。

### AI 深度分析

Tomhui News Radar 集成了先进的大语言模型分析能力，支持 GPT、DeepSeek、Claude 等多种 AI 提供商接入。AI 分析模块能够对热点事件进行深度解读，生成热点摘要、趋势解读报告、舆情分析报告等多种分析内容。系统支持日报、周报等多种报告模式，可根据业务需求灵活配置分析策略。

### 实时数据推送

系统采用 WebSocket 协议实现数据的实时推送，前端仪表盘能够实时展示热点排名变化、趋势波动等动态信息。WebSocket 连接支持自动重连和心跳检测，确保数据传输的稳定性和可靠性。实时推送功能使用户能够第一时间掌握热点动态，无需频繁刷新页面。

### 多渠道通知分发

Tomhui News Radar 提供完善的 notification 模块，支持飞书、Telegram、微信、Webhook 等多种通知渠道的分发。系统支持多账号配置、消息模板定制、发送频率控制等高级功能，满足企业级消息推送的各类需求。推送记录自动保存，支持历史查询和统计报表生成。

## 技术架构概览

### 后端技术栈

后端系统采用 Python 3.11 作为开发语言，核心框架选用 FastAPI，这一选择带来了卓越的异步性能和自动 API 文档生成能力。定时任务调度采用 APScheduler，支持 cron 表达式和间隔任务两种模式，灵活满足各种调度需求。数据存储层采用 SQLite 作为默认存储后端，通过抽象的 StorageBackend 接口设计，支持本地存储和远程存储的灵活切换。异步任务处理方面，系统支持 Celery 集成，可扩展为分布式任务队列架构。

### 前端技术栈

前端采用 Vue 3 框架，配合 TypeScript 实现完整的类型安全保障。UI 组件库选用 Element Plus，提供了丰富的高质量组件，加速界面开发进程。数据可视化采用 ECharts 库，支持折线图、饼图、雷达图等多种图表类型，满足多样化的数据展示需求。状态管理采用 Pinia 框架，提供了简洁直观的 API 设计。构建工具选用 Vite，带来极速的开发体验和优化的生产构建。

### 系统架构设计

系统整体采用分层架构设计，从下至上依次为存储层、数据层、核心业务层、API 层和展示层。存储层通过统一的抽象接口屏蔽底层存储实现细节，支持 SQLite、PostgreSQL、远程存储等多种后端。数据层负责原始数据的获取、清洗和转换，包括数据抓取器、RSS 解析器等组件。核心业务层实现热点分析、趋势计算、AI 分析等核心算法。API 层基于 FastAPI 构建 RESTful 和 WebSocket 接口。展示层通过 Vue 3 前端实现用户交互界面。

## 项目结构说明

```
TrendRadar/
├── trendradar/                    # 后端代码主目录
│   ├── api/                      # API 路由和控制器模块
│   │   ├── main.py               # FastAPI 应用入口
│   │   ├── routes/               # 路由定义
│   │   │   ├── hotlist.py        # 热点榜单相关接口
│   │   │   ├── trends.py         # 趋势分析相关接口
│   │   │   ├── websocket.py      # WebSocket 实时推送接口
│   │   │   └── ai.py             # AI 分析相关接口
│   │   ├── scheduler.py          # 定时任务调度器
│   │   └── state.py              # 应用状态管理
│   ├── core/                     # 核心业务逻辑模块
│   │   ├── analyzer.py           # 热点分析算法实现
│   │   ├── config.py             # 配置解析工具
│   │   ├── data.py               # 数据处理工具函数
│   │   ├── frequency.py          # 关键词频次统计
│   │   └── loader.py             # 数据加载器
│   ├── ai/                       # AI 分析模块
│   │   ├── analyzer.py           # AI 分析主逻辑
│   │   └── formatter.py          # AI 结果格式化
│   ├── crawler/                  # 数据爬取模块
│   │   ├── fetcher.py            # 主数据抓取器
│   │   └── rss/                  # RSS 源支持
│   │       ├── fetcher.py        # RSS 数据获取
│   │       └── parser.py         # RSS 内容解析
│   ├── storage/                  # 数据存储模块
│   │   ├── base.py               # 存储抽象基类和数据模型
│   │   ├── local.py              # 本地存储实现
│   │   ├── remote.py             # 远程存储实现
│   │   ├── manager.py            # 存储管理器
│   │   └── schema.sql            # 数据库 Schema 定义
│   ├── notification/             # 通知服务模块
│   │   ├── dispatcher.py         # 通知分发器
│   │   ├── senders.py            # 各渠道发送实现
│   │   ├── formatters.py         # 消息格式化
│   │   ├── renderer.py           # 消息渲染器
│   │   ├── batch.py              # 批量发送处理
│   │   └── splitter.py           # 消息拆分器
│   ├── report/                   # 报告生成模块
│   │   ├── generator.py          # 报告生成器
│   │   ├── html.py               # HTML 报告生成
│   │   ├── formatter.py          # 报告格式化
│   │   └── rss_html.py           # RSS HTML 报告
│   ├── utils/                    # 工具函数模块
│   │   ├── time.py               # 时间处理工具
│   │   └── url.py                # URL 处理工具
│   ├── context.py                # 应用上下文
│   └── __main__.py               # 模块入口
│
├── trend-fro/                    # 前端代码主目录
│   ├── src/
│   │   ├── api/                  # API 客户端模块
│   │   │   └── index.ts          # API 调用封装
│   │   ├── composables/          # 组合式函数
│   │   │   └── useWebSocket.ts   # WebSocket 使用封装
│   │   ├── stores/               # Pinia 状态管理
│   │   │   ├── data.ts           # 数据状态管理
│   │   │   └── websocket.ts      # WebSocket 状态管理
│   │   ├── router/               # Vue Router 配置
│   │   │   └── index.ts          # 路由定义
│   │   ├── views/                # 页面视图组件
│   │   │   ├── Dashboard.vue     # 仪表盘页面
│   │   │   ├── HotList.vue       # 热点榜单页面
│   │   │   ├── Trends.vue        # 趋势分析页面
│   │   │   ├── Platforms.vue     # 平台管理页面
│   │   │   └── AIAnalysis.vue    # AI 分析页面
│   │   ├── App.vue               # 根组件
│   │   └── main.ts               # 应用入口
│   ├── public/                   # 静态资源目录
│   │   └── logos/                # 平台图标资源
│   ├── Dockerfile                # 前端 Docker 配置
│   ├── nginx.conf                # Nginx 配置
│   ├── package.json              # NPM 依赖配置
│   └── vite.config.ts            # Vite 构建配置
│
├── config/                       # 配置文件目录
│   ├── config.yaml               # 主配置文件
│   ├── ai_analysis_prompt.txt    # AI 分析提示词模板
│   └── frequency_words.txt       # 频率统计词表
│
├── docker/                       # Docker 相关配置
│   ├── Dockerfile                # 后端 Docker 配置
│   ├── Dockerfile.mcp            # MCP 服务 Docker 配置
│   ├── docker-compose.yml        # Docker Compose 配置
│   ├── docker-compose-build.yml  # 构建用 Compose 配置
│   ├── entrypoint.sh             # 容器启动脚本
│   └── manage.py                 # Docker 管理脚本
│
├── mcp_server/                   # MCP 服务器模块
│   ├── services/                 # 服务层
│   ├── tools/                    # 工具层
│   ├── utils/                    # 工具函数
│   └── server.py                 # MCP 服务器入口
│
├── docker-compose.yml            # Docker Compose 入口配置
├── Dockerfile                    # 后端 Docker 入口配置
├── run_api.py                    # API 启动脚本
├── requirements.txt              # Python 依赖列表
├── pyproject.toml                # Python 项目配置
└── README.md                     # 项目说明文档
```

## 快速开始指南

### 环境准备

在开始部署 Tomhui News Radar 之前，请确保开发或生产环境满足以下要求。操作系统推荐使用 Ubuntu 20.04 LTS 或 CentOS 7 以上版本，也支持 macOS 和 Windows 10/11 进行开发测试。Python 版本要求 3.11 或更高版本，可通过 `python --version` 命令验证版本信息。Node.js 版本要求 18.x 或更高版本，可通过 `node --version` 命令验证。Docker 和 Docker Compose 是容器化部署的必需组件，请确保已正确安装配置。

### 本地开发环境搭建

#### 步骤一：克隆项目

首先从代码仓库克隆 Tomhui News Radar 项目到本地工作目录。如果使用 Git 进行版本控制，可通过以下命令完成克隆操作。克隆完成后，进入项目根目录准备后续配置工作。

```bash
git clone <repository-url>
cd TrendRadar
```

#### 步骤二：后端环境配置

后端依赖通过 pip 管理，依赖列表定义在 `requirements.txt` 文件中。建议使用虚拟环境隔离项目依赖，避免与系统全局 Python 环境产生冲突。创建虚拟环境并激活后，执行依赖安装命令完成环境配置。

```bash
# 创建虚拟环境（推荐）
python -m venv venv

# 激活虚拟环境
# Linux/macOS:
source venv/bin/activate
# Windows:
venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt
```

#### 步骤三：配置文件调整

项目配置通过 `config/config.yaml` 文件进行管理。在首次启动前，需要根据实际环境调整相关配置项。主要配置项包括数据源设置、存储路径、AI 接口密钥、通知渠道凭证等。建议复制默认配置文件并进行个性化调整，确保生产环境的敏感信息不泄露到版本控制系统中。

```bash
# 复制配置文件
cp config/config.yaml config/config.yaml.bak
# 编辑配置文件
vim config/config.yaml
```

#### 步骤四：后端服务启动

依赖安装完成后，通过提供的启动脚本启动后端服务。服务默认监听 8000 端口，启动成功后可通过浏览器访问 API 文档页面进行接口调试。FastAPI 自动生成的 Swagger 文档提供了完整的 API 说明和在线测试功能。

```bash
# 启动后端服务
python run_api.py

# 或者使用开发模式启动（支持热重载）
python -m uvicorn trendradar.api.main:app --reload --host 0.0.0.0 --port 8000
```

服务启动后，访问以下地址验证部署状态：

- API 服务地址：http://localhost:8000
- API 文档地址：http://localhost:8000/docs
- 健康检查接口：http://localhost:8000/health

#### 步骤五：前端环境配置

前端项目位于 `trend-fro` 目录下，采用 npm 作为包管理器。进入前端目录后，执行依赖安装命令。安装过程可能需要从 npm 官方仓库下载依赖包，国内用户建议配置淘宝镜像源以加速下载过程。

```bash
# 进入前端目录
cd trend-fro

# 安装依赖
npm install

# 配置 npm 镜像（可选，国内加速）
npm config set registry https://registry.npmmirror.com
```

#### 步骤六：前端开发服务器启动

前端开发服务器支持热模块替换（Hot Module Replacement），能够在代码修改后自动刷新页面，极大提升开发效率。启动开发服务器后，通过浏览器访问本地地址即可查看前端界面。默认端口为 3000，如需修改可在配置文件中调整。

```bash
# 启动开发服务器
npm run dev
```

开发服务器启动后，访问以下地址验证前端部署：

- 前端应用地址：http://localhost:3000

### Docker 容器化部署

对于生产环境部署，推荐使用 Docker Compose 进行容器化管理。Docker 容器化方式能够确保开发、测试、生产环境的一致性，简化部署和运维工作。系统提供了完整的 Docker 配置文件，支持一键启动所有服务组件。

#### 步骤一：准备 Docker 环境

确保目标服务器已安装 Docker Engine 和 Docker Compose Plugin。可以通过以下命令验证 Docker 环境状态。安装配置完成后，执行测试命令确认 Docker 服务正常运行。

```bash
# 验证 Docker 安装
docker --version
docker compose version

# 运行测试容器
docker run hello-world
```

#### 步骤二：构建并启动容器

在项目根目录下执行 Docker Compose 命令，系统将自动构建并启动所有服务组件。首次启动时需要下载基础镜像和构建应用镜像，可能需要较长时间。后续启动将使用缓存镜像，速度大幅提升。

```bash
# 构建并启动所有服务（后台运行）
docker-compose up -d

# 查看服务状态
docker-compose ps

# 查看服务日志
docker-compose logs -f

# 停止所有服务
docker-compose down
```

#### 步骤三：访问服务

容器启动成功后，各服务组件将通过以下地址访问。Nginx 反向代理将前端和后端服务统一暴露在 80 端口，通过路径区分不同服务。API 服务仍然可以通过 8000 端口直接访问，方便进行接口调试和问题排查。

- 前端应用：http://localhost
- 后端 API：http://localhost:8000
- API 文档：http://localhost:8000/docs

## 配置文件详解

### 主配置文件结构

`config/config.yaml` 是 Tomhui News Radar 的核心配置文件，采用 YAML 格式组织。配置文件包含数据源配置、存储配置、AI 分析配置、通知渠道配置等多个模块。下面详细介绍各配置项的含义和调整方法。

### 数据源配置

数据源配置定义了系统需要抓取的热点平台列表。每个平台配置包括平台标识、平台名称、抓取开关等参数。系统支持通过简单的配置调整来增删监控平台，无需修改代码逻辑。平台标识需要与上游 NewsNow API 保持一致，否则无法正常获取数据。

```yaml
# 数据源配置
data_sources:
  platforms:
    - id: weibo
      name: 微博
      enabled: true
    - id: douyin
      name: 抖音
      enabled: true
    - id: baidu
      name: 百度
      enabled: true
    - id: zhihu
      name: 知乎
      enabled: true
    - id: bilibili
      name: B站
      enabled: true
    # 更多平台配置...
```

### 存储配置

存储配置决定了系统数据的持久化方式和存储路径。默认采用本地文件系统存储方式，适合单机部署场景。对于需要数据持久化的生产环境，可以配置远程存储后端支持。存储配置还包括数据保留策略设置，可根据业务需求调整历史数据的保留天数。

```yaml
# 存储配置
storage:
  # 存储类型：local（本地）、remote（远程）
  type: local
  
  # 本地存储配置
  local:
    base_path: ./data
    # 数据保留天数（0 表示不清理）
    retention_days: 7
    
  # 远程存储配置（可选）
  remote:
    type: s3
    endpoint: ""
    bucket: ""
    access_key: ""
    secret_key: ""
```

### AI 分析配置

AI 分析配置模块管理大语言模型的接入参数。系统支持 OpenAI、DeepSeek、Claude、Google Gemini 等多种模型提供商，通过配置 provider 参数进行切换。API 密钥支持通过环境变量传入，生产环境强烈建议使用环境变量而非明文配置，避免密钥泄露风险。

```yaml
# AI 分析功能配置
ai_analysis:
  enabled: true
  
  # AI 提供商配置
  # 可选值：deepseek、openai、gemini、custom
  provider: "openai"
  
  # API 密钥（建议使用环境变量 AI_API_KEY）
  api_key: ""
  
  # 模型名称
  model: "gpt-4o"
  
  # API 基础地址（自定义 provider 时需要）
  base_url: ""
  
  # 请求超时时间（秒）
  timeout: 60
```

### 通知渠道配置

通知配置支持多种消息推送渠道的独立配置。每个渠道的配置格式略有差异，需要根据具体渠道要求填写相应参数。系统支持多账号配置，多个账号之间用分号分隔，可实现消息的多账号分发。

```yaml
# 飞书配置
feishu:
  enabled: false
  app_id: ""
  app_secret: ""
  # 多账号支持
  webhook_urls: ""

# Telegram 配置
telegram:
  enabled: false
  bot_token: ""
  # 多账号支持：格式为 token;chat_id;token2;chat_id2
  multi_accounts: ""

# Webhook 配置
webhook:
  enabled: false
  url: ""
  method: "POST"
  headers: {}
```

### 定时任务配置

定时任务配置控制数据抓取和报告生成等周期性任务的执行策略。抓取间隔建议设置为 10 分钟至 30 分钟之间，过于频繁可能对上游 API 造成压力。报告生成时间可根据业务需求调整，确保在用户查看前完成数据处理。

```yaml
# 定时任务配置
scheduler:
  # 热榜抓取间隔（分钟）
  crawl_interval: 10
  
  # AI 分析报告生成时间（每日）
  ai_report_time: "08:00"
  
  # 清理任务执行时间（每日）
  cleanup_time: "03:00"
```

## API 接口文档

### 热点榜单接口

热点榜单接口提供热点数据的查询和管理功能，是系统最核心的 API 集合。所有接口均支持 JSON 格式响应，部分接口支持分页和筛选参数。

#### 获取最新热点榜单

获取当前时刻所有平台的热点榜单数据。返回结果按平台分组，每个平台包含热点标题列表及其排名信息。该接口返回数据量较大，建议在需要全量数据时调用，日常监控场景可使用增量接口。

**请求信息**

```
GET /api/hotlist/latest
```

**响应示例**

```json
{
  "code": 200,
  "message": "success",
  "data": {
    "date": "2025-01-13",
    "crawl_time": "14:30",
    "items": {
      "weibo": [
        {
          "title": "某明星宣布结婚",
          "rank": 1,
          "url": "https://weibo.com/...",
          "mobileUrl": "https://m.weibo.com/..."
        }
      ],
      "douyin": []
    },
    "id_to_name": {
      "weibo": "微博",
      "douyin": "抖音"
    },
    "failed_ids": []
  }
}
```

#### 获取指定平台热点

根据平台标识获取单个平台的热点榜单数据。该接口适合需要展示单一平台详情的场景，数据量较小，响应速度更快。

**请求信息**

```
GET /api/hotlist/platform/{platform_id}
```

**路径参数**

| 参数名 | 类型 | 必填 | 描述 |
|-------|-----|-----|-----|
| platform_id | string | 是 | 平台标识，如 weibo、douyin |

**响应示例**

```json
{
  "code": 200,
  "message": "success",
  "data": {
    "platform_id": "weibo",
    "platform_name": "微博",
    "items": [
      {
        "title": "热点话题标题",
        "rank": 1,
        "url": "https://weibo.com/...",
        "mobileUrl": "https://m.weibo.com/..."
      }
    ],
    "crawl_time": "14:30"
  }
}
```

#### 搜索热点

根据关键词搜索热点榜单。该接口支持模糊匹配，可在标题中搜索包含指定关键词的热点事件。

**请求信息**

```
GET /api/hotlist/search?keyword=关键词&platform=weibo
```

**查询参数**

| 参数名 | 类型 | 必填 | 描述 |
|-------|-----|-----|-----|
| keyword | string | 是 | 搜索关键词 |
| platform | string | 否 | 限定平台，不传则搜索所有平台 |
| limit | int | 否 | 返回结果数量限制，默认 20 |

### 趋势分析接口

趋势分析接口提供热点数据的统计分析功能，帮助用户了解热点发展趋势和规律。

#### 获取每日趋势

获取指定日期范围内的热点趋势统计信息。返回结果包含每日热点数量、关键词分布、平台对比等统计数据。

**请求信息**

```
GET /api/trends/daily?start_date=2025-01-01&end_date=2025-01-07
```

**查询参数**

| 参数名 | 类型 | 必填 | 描述 |
|-------|-----|-----|-----|
| start_date | string | 是 | 开始日期，格式 YYYY-MM-DD |
| end_date | string | 是 | 结束日期，格式 YYYY-MM-DD |

#### 获取热门排行

获取指定时间范围内的热门事件排行。该接口综合考虑出现频次、排名位置、持续时间等因素，计算热点事件的热度得分并排序。

**请求信息**

```
GET /api/trends/top?days=7&limit=50
```

**查询参数**

| 参数名 | 类型 | 必填 | 描述 |
|-------|-----|-----|-----|
| days | int | 否 | 统计天数，默认 7 |
| limit | int | 否 | 返回结果数量，默认 50 |

### WebSocket 实时推送

WebSocket 接口提供热点数据的实时推送功能。建立连接后，服务器会在每次抓取任务完成后主动推送最新数据到客户端。

**连接地址**

```
WS /ws/updates
```

**消息格式**

```json
{
  "type": "hotlist_update",
  "timestamp": "2025-01-13T14:30:00Z",
  "data": {
    "platform_id": "weibo",
    "new_items": [...],
    "changed_items": [...]
  }
}
```

### AI 分析接口

AI 分析接口提供基于大语言模型的热点分析功能。

#### 执行 AI 分析

触发 AI 对当前热点数据进行分析，生成分析报告。

**请求信息**

```
POST /api/ai/analyze
Content-Type: application/json

{
  "report_mode": "daily",
  "report_type": "当日汇总",
  "platforms": ["weibo", "douyin"],
  "keywords": ["AI", "科技"]
}
```

**请求参数**

| 参数名 | 类型 | 必填 | 描述 |
|-------|-----|-----|-----|
| report_mode | string | 是 | 报告模式：daily、weekly |
| report_type | string | 是 | 报告类型：当日汇总、趋势解读等 |
| platforms | array | 否 | 分析平台列表 |
| keywords | array | 否 | 关注关键词 |

**响应示例**

```json
{
  "code": 200,
  "message": "success",
  "data": {
    "report_id": "ai_20250113_001",
    "content": "## 热点分析报告\n\n今日热点主要集中在...",
    "generated_at": "2025-01-13T14:35:00Z"
  }
}
```

## 开发指南

### 添加新的数据源

Tomhui News Radar 的数据采集模块设计具有良好的扩展性，新增平台支持只需完成配置和实现两个步骤。在添加新平台前，需要确认上游 NewsNow API 是否支持该平台的数据获取，并获取对应的平台标识符。

#### 步骤一：配置数据源

在 `config/config.yaml` 的 `data_sources.platforms` 列表中添加新平台的配置项。每个平台配置包含唯一标识符（id）、显示名称（name）和启用状态（enabled）三个必要字段。

```yaml
- id: new_platform
  name: 新平台
  enabled: true
```

#### 步骤二：验证数据获取

新平台配置添加后，系统将在下次抓取任务执行时自动包含该平台。可以通过查看日志确认抓取是否成功，或直接调用 API 接口验证数据返回是否正常。

```bash
# 查看抓取日志
tail -f logs/crawler.log

# 测试 API 调用
curl http://localhost:8000/api/hotlist/platform/new_platform
```

### 添加新的通知渠道

通知模块采用插件化设计，新增通知渠道需要实现标准的消息发送接口。首先在 `trendradar/notification/senders.py` 中添加新的发送器实现，然后更新配置文件启用该渠道。

#### 发送器实现模板

```python
from .base import NotificationSender

class NewPlatformSender(NotificationSender):
    def __init__(self, config: dict):
        self.config = config
        self.enabled = config.get('enabled', False)
    
    def send(self, message: str, **kwargs) -> bool:
        if not self.enabled:
            return False
        
        # 实现消息发送逻辑
        # ...
        return True
```

### 添加新的前端页面

前端页面开发遵循 Vue 3 组件化规范。新增页面需要创建 Vue 组件、配置路由、添加导航入口三个步骤。

#### 创建页面组件

在 `trend-fro/src/views/` 目录下创建新的 Vue 组件文件。建议采用 Single File Component 格式组织代码，使用 `<script setup>` 语法糖简化组件定义。

```vue
<template>
  <div class="new-page">
    <h2>新页面标题</h2>
    <!-- 页面内容 -->
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const data = ref(null)

onMounted(async () => {
  // 加载数据
})
</script>

<style scoped>
.new-page {
  padding: 20px;
}
</style>
```

#### 配置路由

在 `trend-fro/src/router/index.ts` 中添加新页面的路由配置。路由配置包括路径、组件、名称等基本信息。

```typescript
const routes = [
  // ... 现有路由
  {
    path: '/new-page',
    name: 'NewPage',
    component: () => import('../views/NewPage.vue'),
    meta: { title: '新页面' }
  }
]
```

### 代码规范与风格

项目遵循统一的代码规范，后端 Python 代码采用 PEP 8 风格指南，前端 TypeScript 代码遵循 ESLint 配置规则。提交代码前请确保通过 lint 检查，保持代码风格的一致性。

```bash
# 后端代码检查
pip install flake8
flake8 trendradar/ --max-line-length=120

# 前端代码检查
cd trend-fro
npm run lint
```

## 常见问题解答

### 问题一：数据抓取失败怎么办？

数据抓取失败可能由多种原因导致，首先检查网络连接是否正常，然后确认上游 API 服务是否可用。查看 `logs/crawler.log` 日志文件获取详细的错误信息。常见原因包括网络超时、API 限流、配置错误等。如果是临时性网络问题，系统会在下次抓取周期自动重试。

### 问题二：如何调整抓取频率？

抓取频率通过配置文件中的 `scheduler.crawl_interval` 参数控制，单位为分钟。调整后需要重启后端服务使配置生效。需要注意的是，过于频繁的抓取可能对上游 API 造成压力，建议将间隔设置为 10 分钟以上。

### 问题三：AI 分析接口返回错误？

AI 分析接口返回错误通常是由于 API 密钥配置问题或网络连接问题导致。首先确认 `config.yaml` 中的 AI 配置正确无误，包括 API 密钥、模型名称、base_url 等参数。如果使用自定义 API 提供商，请确保 base_url 格式正确且 API 兼容 OpenAI 接口规范。

### 问题四：WebSocket 连接不稳定？

WebSocket 连接不稳定可能与网络环境或代理配置有关。确保服务器和客户端之间的网络通畅，不存在防火墙阻断 WebSocket 端口的情况。前端代码已实现自动重连机制，如果需要调整重连策略，可修改 `trend-fro/src/composables/useWebSocket.ts` 文件中的相关参数。

### 问题五：如何备份和恢复数据？

数据备份可通过复制整个 `data` 目录完成，该目录包含 SQLite 数据库文件和生成的报告文件。建议定期执行备份操作并保存到安全的位置。数据恢复只需将备份的 `data` 目录还原到相应位置即可，系统会自动识别并加载历史数据。

## 贡献指南

我们欢迎社区开发者为 Tomhui News Radar 项目贡献代码和 ideas。在开始贡献之前，请阅读以下指南以确保提交符合项目规范。

### 提交规范

提交代码前请确保完成代码审查和自测。提交信息应清晰描述本次修改的目的和范围，采用语义化的提交前缀如 `feat:`、`fix:`、`docs:` 等格式组织提交信息。

### 代码审查

所有代码提交都需要经过审查流程才能合并到主分支。审查重点包括代码质量、功能正确性、性能影响、安全性等方面。请保持审查过程中的沟通礼貌和建设性。

### 问题反馈

发现项目问题或有功能建议时，欢迎通过 Issue 反馈。提交 Issue 时请提供详细的问题描述、复现步骤、环境信息等，以便开发者定位和解决问题。

## 许可证

本项目采用 MIT 许可证开源，您可以自由使用、修改和分发本项目的代码，但需要保留原始的版权声明和许可证文本。详细信息请参阅项目根目录下的 LICENSE 文件。

## 致谢

感谢所有为 Tomhui News Radar 项目贡献代码、反馈问题、提供建议的开发者们。正是有了社区的支持，这个项目才能不断发展和完善。我们期待更多志同道合的伙伴加入我们的开源社区，共同打造更优秀的热点趋势分析平台。
也感谢 TrendRadar 团队提供的项目模板。
