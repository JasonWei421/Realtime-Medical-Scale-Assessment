# MNA-SF大模型实时语音评估系统

微信小程序与 FastAPI 后端组成的评估应用，结合豆包 Realtime 实时语音交互、触屏填报、结构化提取、评分与 Excel 报告输出。

## 个人工作与业务背景

韦京良在上海与非智连科技有限公司 AI 研发实习期间，负责微信小程序及 FastAPI 后端开发、实时语音链路接入与 V3 二进制协议封装，参与评估流程设计及报告输出。语音/触屏双模式方案来自与 CTO、医院老年科主任的共同需求讨论，不能归为个人独立提出。主要承担面向医院的系统演示，并根据反馈调整系统；当前不宣称医院正式上线或临床效果。

## Architecture

```mermaid
flowchart LR
 Mini[WeChat Mini Program] --> WS[FastAPI / WebSocket session]
 WS <--> Realtime[Doubao Realtime]
 WS --> Extract[Structured assessment data]
 Touch[Touch answers] --> Extract
 Extract --> Score[Scoring and report generation]
 Score --> Excel[Excel / JSON output]
```

## 技术重点

- 将持续音频流、会话状态和服务端模型事件连接到小程序交互。
- 封装二进制通信协议与 WebSocket/HTTP 接口，而非仅做一次性文本请求。
- 语音交互和触屏模式汇入结构化评估与报告生成链路。
- 输出结构化结果与 Excel，连接模型输出和业务可用的交付物。

## 验证范围与边界

本次整理核对代码结构与原有运行说明，未重新调用付费语音服务完成端到端测试。该项目为评估流程辅助原型，不据此宣称诊断能力或已验证的医疗效果。仓库不包含真实对话记录、患者资料、生成报告或服务密钥。上线部署前需另行完善访问控制与日志隔离。

XiaoNan Nurse is a WeChat Mini Program plus Python backend for elderly nutrition risk assessment. It supports voice dialogue mode and manual choice mode.

## Structure

```text
backend/   Python FastAPI service, Doubao Realtime wrapper, Ark report generation
frontend/  WeChat Mini Program client
```

## Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python server.py
```

Configure `backend/.env` with your Doubao Realtime and Ark credentials before running.

## Frontend

Open `frontend/` in WeChat Developer Tools, then update `YOUR_PC_IP` in:

```text
frontend/miniprogram/pages/index/index.js
```

Use the LAN IP of the machine running the backend.

## Notes

This repository intentionally excludes API keys, generated logs, virtual environments, IDE files, and private WeChat developer configuration.

