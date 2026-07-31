Markdown
# 小南护士 - 老年人营养评估 AI 系统 (Little Nan Nurse)

这是一个基于 **字节跳动豆包大模型（Doubao Realtime API）** 和 **火山引擎 Ark** 开发的智能医疗评估系统。

该项目核心是一个名为“小南护士”的 AI 智能体，旨在服务老年群体。系统支持双模态交互：既可以通过温柔、自然的 **语音对话** 引导老人完成评估，也支持通过清晰的 **触屏点选** 模式手动完成填报。无论哪种方式，系统最终都会自动生成标准的 **MNA-SF（老年人营养不良风险评估表）** Excel 报告。

## 📂 项目结构

```text
DouBao/
├── logs/                   # [自动生成] 存放对话日志(.txt/.json)及评估报告(.xlsx)
├── scales/                 # (旧) JSON格式量表定义
├── tests/                  # 测试脚本目录
├── .env                    # [必须] 环境变量配置文件（包含 API Key）
├── app.py                  # [本地端] PC端麦克风启动入口（用于调试语音逻辑）
├── server.py               # [服务端] FastAPI/WebSocket 入口（对接微信小程序）
├── scales_data.py          # [数据层] 静态量表题目定义 (供前端渲染和后端映射)
├── reporter.py             # [核心业务] 报告生成器 (含 LLM 分析与手动填报两种模式)
├── audio_io.py             # 音频流处理模块（采集与播放）
├── config.py               # 全局配置加载
├── doubao_ws.py            # 豆包 Realtime V3 协议封装库
├── prompts.py              # System Prompt 提示词管理（人设与话术控制）
└── requirements.txt        # Python 依赖列表

```

## ✨ 核心功能

1. **双模态交互体验**：
* **语音对话模式**：基于豆包 Realtime API，模拟真人护士语气，支持**防打断**、**智能静默**（25秒等待）、**单步提问**。
* **触屏选择模式**：**新增功能**，采用**“单题流”**沉浸式交互，支持上一题/跳过/自动切题，适合听力障碍或偏好手动的用户。


2. **专业的评估逻辑**：
* 内置 **MNA-SF** 标准问诊流程。
* 具备**单步提问**、**防打断**、**跳过机制**等对话控制逻辑。


3. **多模态报告生成**：
* **TXT 记录**：生成纯文本对话实录，方便回溯。
* **Excel 报表**：调用 `reporter.py` 生成高保真 `.xlsx` 报表，自动根据得分高亮风险项（黄色背景/红字）。
* **JSON 数据**：输出结构化的评分数据，便于前端展示。


4. **双模式运行**：
* **服务端模式 (`server.py`)**：基于 FastAPI，提供 WebSocket 接口，支持多并发，对接微信小程序或其他前端。
* **本地模式 (`app.py`)**：直接调用本机硬件进行测试，方便开发调试。


## 🛠️ 环境准备

### 1. 基础环境

* Python 3.10+
* 建议使用 PyCharm 打开项目并配置虚拟环境 (`.venv`)

### 2. 安装依赖

在项目根目录下运行终端命令：

```bash
pip install -r requirements.txt

```

> **注意**：`sounddevice` 库依赖系统的 PortAudio 组件。如果在 Windows 上通常可直接运行；Linux/Mac 可能需要额外安装 `libportaudio2`。

### 3. 配置 API 密钥 (.env)

在项目根目录创建一个 `.env` 文件，并填入以下配置（请替换为您的真实 Key）：

```ini
# ===== 豆包 Realtime API (语音交互) =====
REALTIME_APP_ID=您的AppID
REALTIME_ACCESS_KEY=您的AccessKey
REALTIME_RESOURCE_ID=volc.speech.dialog
REALTIME_APP_KEY=您的AppKey

# ===== 火山引擎 Ark API (报告分析) =====
ARK_API_KEY=您的ArkApiKey
ARK_MODEL=ep-m-20260113124817-fx7tw  # 或您的推理接入点名称

```

## 🚀 运行指南

### 方式一：启动服务端 (推荐)

适用于对接微信小程序或其他 WebSocket 客户端。

```bash
python server.py

```
* 语音服务：ws://0.0.0.0:8000/ws/chat
* 获取题目：GET http://0.0.0.0:8000/api/get_scale (获取题目 JSON)
* 提交答案：POST http://0.0.0.0:8000/api/submit_scale (提交答案生成 Excel)
* 报告下载：http://0.0.0.0:8000/logs/文件名
* 特性：支持 25秒 智能静默等待（防打断），后台异步生成报告。

### 方式二：启动本地客户端

适用于开发人员直接通过电脑麦克风测试对话逻辑。

```bash
python app.py

```

* 程序启动后，请对麦克风说话（如“你好”）。
* 输入 `Ctrl+C` 可手动停止，程序会自动保存日志并尝试生成报告。

## 📊 输出文件说明

对话结束后，系统会自动在 `logs/` 目录下生成以下文件：

1. **对话记录_Timestamp.txt**
* 纯文本格式的对话实录，包含时间戳和角色（小南/老人）。


2. **dialogue_Timestamp_SessionID.json**
* 原始对话日志数据，用于调试或二次分析。


3. **评估报告_姓名_Timestamp.xlsx**
* **高保真 Excel 表格**。
* 包含：患者基本信息、BMI自动计算、15项指标详细打分、总分及营养状况评级。
* **自动高亮**：得分项会自动填充黄色背景。



## 🔧 技术细节

* **音频采样率**：严格遵循豆包协议，上行（麦克风）`16000Hz`，下行（TTS）`24000Hz`。
* **协议封装**：`doubao_ws.py` 实现了火山引擎 Realtime V3 二进制协议的手动封包与解包（Gzip压缩/JSON序列化）。
* **AI 分析**：`reporter.py` 使用 Ark 大模型对非结构化的对话文本进行理解，提取出结构化的 MNA-SF 评分数据。
* **数据解耦**：新增 `scales_data.py` 作为静态数据层，实现了前后端题目定义的解耦；前端只负责渲染与交互，后端负责逻辑闭环与报告生成。
---
