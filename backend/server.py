# # server.py
# import asyncio
# import uuid
# import json
# import re
# import logging
# import os
# from pathlib import Path
# from datetime import datetime
#
# import uvicorn
# from fastapi import FastAPI, WebSocket, WebSocketDisconnect
# from fastapi.staticfiles import StaticFiles
#
# from config import (
#     REALTIME_APP_ID,
#     REALTIME_ACCESS_KEY,
#     REALTIME_RESOURCE_ID,
#     REALTIME_APP_KEY,
# )
# from prompts import SYSTEM_PROMPT
# from doubao_ws import (
#     DoubaoRealtimeClient,
#     RealtimeHeaders,
#     MSG_AUDIO_ONLY_RESP,
#     SER_JSON,
# )
# from reporter import generate_report
#
# # ------------------------------------------------------------------
# # Initialization
# # ------------------------------------------------------------------
# app = FastAPI()
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
# logger = logging.getLogger("XiaonanServer")
#
# LOG_DIR = Path("logs")
# LOG_DIR.mkdir(exist_ok=True)
#
# # 挂载静态文件服务
# app.mount("/logs", StaticFiles(directory=LOG_DIR), name="logs")
#
# # 严格的结束触发词
# EXIT_KEYWORDS = [
#     "正在生成表格报告"
# ]
#
# # Filter specific thinking content if needed
# IGNORE_CONTENT = []
#
#
# # ------------------------------------------------------------------
# # WebSocket Endpoint
# # ------------------------------------------------------------------
# @app.websocket("/ws/chat")
# async def websocket_endpoint(client_ws: WebSocket):
#     await client_ws.accept()
#     client_ip = client_ws.client.host
#     logger.info(f"📱 New User Connected: {client_ip}")
#
#     session_id = str(uuid.uuid4())
#     headers = RealtimeHeaders(REALTIME_APP_ID, REALTIME_ACCESS_KEY, REALTIME_RESOURCE_ID, REALTIME_APP_KEY)
#     doubao_client = DoubaoRealtimeClient(headers)
#
#     # State flags
#     should_exit = False
#     report_generated = False
#     dialogue_records = []
#     is_paused = False
#     last_bot_sentence_memory = ""
#     doubao_ready = asyncio.Event()
#
#     def record_log(role: str, content: str):
#         dialogue_records.append({
#             "timestamp": datetime.now().strftime("%H:%M:%S"),
#             "role": role,
#             "content": content
#         })
#
#     # 🔥🔥🔥 核心任务：后台生成报告 🔥🔥🔥
#     async def run_report_generation_task():
#         nonlocal report_generated
#         logger.info("🚀 Background Task Started: Generating Report...")
#
#         if report_generated or not dialogue_records: return
#
#         timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
#
#         # 1. 保存 JSON
#         json_filename = f"dialogue_{timestamp}_{session_id[:8]}.json"
#         try:
#             with open(LOG_DIR / json_filename, "w", encoding="utf-8") as f:
#                 json.dump(dialogue_records, f, ensure_ascii=False, indent=2)
#         except Exception as e:
#             logger.error(f"Save JSON failed: {e}")
#
#         # 2. 保存 TXT
#         txt_filename = f"对话记录_{timestamp}.txt"
#         try:
#             with open(LOG_DIR / txt_filename, "w", encoding="utf-8") as f:
#                 f.write("=== 小南护士 · 营养评估访谈记录 ===\n")
#                 f.write(f"时间: {timestamp}\n")
#                 f.write("--------------------------------\n\n")
#                 for record in dialogue_records:
#                     role_name = "小南" if record['role'] == 'bot' else "老人"
#                     f.write(f"[{record['timestamp']}] {role_name}: {record['content']}\n")
#         except Exception as e:
#             logger.error(f"Save TXT failed: {e}")
#
#         # 3. 生成 Excel
#         excel_filename = ""
#         try:
#             # 🔥🔥🔥【关键修改】使用 to_thread 防止阻塞主线程音频流 🔥🔥🔥
#             # 这会将耗时的 API 请求和 Excel 生成扔到独立线程中运行
#             report_data, excel_path_str = await asyncio.to_thread(
#                 generate_report, dialogue_records, str(LOG_DIR)
#             )
#
#             if excel_path_str:
#                 excel_filename = Path(excel_path_str).name
#
#             # 发送数据给前端用于展示
#             if report_data:
#                 try:
#                     await client_ws.send_json({"type": "report", "data": report_data})
#                 except Exception:
#                     pass
#
#         except Exception as e:
#             logger.error(f"Generate Excel failed: {e}")
#
#         report_generated = True
#
#         # 4. 发送文件名给小程序
#         try:
#             await client_ws.send_json({
#                 "type": "files_ready",
#                 "data": {
#                     "transcript": txt_filename,
#                     "report": excel_filename
#                 }
#             })
#             logger.info(f"📂 Files Ready sent: {excel_filename}")
#         except Exception:
#             logger.warning("⚠️ Could not send 'files_ready', client probably disconnected.")
#
#         # 5. 任务完成后，发送结束指令
#         try:
#             # 发送 Finish 指令，触发前端倒计时
#             await client_ws.send_json({"type": "control", "action": "finish"})
#
#             # 服务器端多等一会 (15s)，确保前端收到文件通知，且等待语音播放完毕
#             logger.info("⏳ Report done. Keeping connection alive for 15s to ensure delivery...")
#             await asyncio.sleep(15)
#
#             # 关闭豆包连接
#             await doubao_client.close()
#             logger.info("👋 Closing connection cleanly.")
#         except Exception as e:
#             logger.error(f"Error during closing sequence: {e}")
#
#
#     # =============================================================
#     # Task A: Receive from App
#     # =============================================================
#     async def receive_from_app_loop():
#         nonlocal is_paused, last_bot_sentence_memory
#         await doubao_ready.wait()
#         try:
#             while True:
#                 message = await client_ws.receive()
#                 if "text" in message:
#                     try:
#                         cmd = json.loads(message["text"])
#                         if cmd.get("type") == "control":
#                             action = cmd.get("action")
#                             if action == "pause":
#                                 is_paused = True
#                             elif action == "resume":
#                                 is_paused = False
#                                 if last_bot_sentence_memory:
#                                     prompt = f"(系统提示：请重复问题“{last_bot_sentence_memory}”)"
#                                     await doubao_client.send_text(session_id, prompt)
#                                     await doubao_client.send_audio(session_id, b'\x00' * 6400)
#                     except Exception:
#                         pass
#                 if "bytes" in message and not is_paused:
#                     await doubao_client.send_audio(session_id, message["bytes"])
#         except WebSocketDisconnect:
#             return "disconnect"
#         except Exception:
#             return "error"
#
#     # =============================================================
#     # Task B: Receive from Doubao
#     # =============================================================
#     async def receive_from_doubao_loop():
#         nonlocal should_exit, report_generated, is_paused, last_bot_sentence_memory
#         text_buffer = ""
#         last_printed_sentence = ""
#         exit_scheduled = False
#
#         try:
#             await doubao_client.connect()
#             start_config = {
#                 "asr": {"audio_config": {"channel": 1, "format": "pcm_s16le", "sample_rate": 16000}},
#                 "dialog": {
#                     "bot_name": "小南护士",
#                     "system_role": SYSTEM_PROMPT,
#                     "speaking_style": "温柔、耐心",
#                     "extra": {"model": "O"}
#                 },
#                 "tts": {
#                     "speaker": "zh_female_vv_jupiter_bigtts",
#                     "audio_config": {"channel": 1, "format": "pcm_s16le", "sample_rate": 24000}
#                 },
#             }
#             await doubao_client.start(session_id, start_config)
#             doubao_ready.set()
#
#             while True:
#                 frame = await doubao_client.recv_frame()
#                 if frame is None: continue
#                 msg_type, serialization, ev, sid, payload = frame
#
#                 if is_paused: continue
#
#                 if msg_type == MSG_AUDIO_ONLY_RESP:
#                     # 音频流直接转发，不阻塞
#                     await client_ws.send_bytes(payload)
#
#                 if serialization == SER_JSON:
#                     try:
#                         data = json.loads(payload.decode("utf-8", errors="ignore"))
#                         if "results" in data:
#                             for r in data["results"]:
#                                 if not r.get("is_interim") and r.get("text"):
#                                     record_log("user", r.get("text"))
#                                     await client_ws.send_json(
#                                         {"type": "text", "role": "user", "content": r.get("text")})
#                         elif "text" in data or "content" in data:
#                             chunk = data.get("text") or data.get("content")
#                             if chunk:
#                                 text_buffer += chunk
#                                 while True:
#                                     match = re.search(r"([，。！？：；,.!?、])", text_buffer)
#                                     if match:
#                                         punc_idx = match.end()
#                                         clean_sent = text_buffer[:punc_idx].strip()
#                                         text_buffer = text_buffer[punc_idx:]
#                                         if clean_sent and clean_sent != last_printed_sentence and not any(
#                                                 ig in clean_sent for ig in IGNORE_CONTENT):
#                                             logger.info(f"🤖 Bot: {clean_sent}")
#                                             last_printed_sentence = clean_sent
#                                             last_bot_sentence_memory = clean_sent
#                                             record_log("bot", clean_sent)
#                                             await client_ws.send_json(
#                                                 {"type": "text", "role": "bot", "content": clean_sent})
#                                     else:
#                                         break
#
#                                 if not exit_scheduled and any(k in text_buffer or k in chunk for k in EXIT_KEYWORDS):
#                                     exit_scheduled = True
#                                     await client_ws.send_json(
#                                         {"type": "text", "role": "system", "content": "📋 正在生成评估报告..."})
#
#                                     # 🔥 启动后台任务 (非阻塞模式)
#                                     asyncio.create_task(run_report_generation_task())
#
#                     except Exception:
#                         pass
#         except Exception as e:
#             logger.error(f"Doubao loop error: {e}")
#         finally:
#             try:
#                 await doubao_client.finish(session_id)
#                 await doubao_client.close()
#             except:
#                 pass
#
#     try:
#         await asyncio.wait(
#             [asyncio.create_task(receive_from_app_loop()), asyncio.create_task(receive_from_doubao_loop())],
#             return_when=asyncio.FIRST_COMPLETED)
#     finally:
#         # 最后的防线：确保数据保存
#         if not report_generated:
#             asyncio.create_task(run_report_generation_task())
#         logger.info(f"✅ Session Closed: {session_id}")
#
#
# if __name__ == "__main__":
#     uvicorn.run(app, host="0.0.0.0", port=8000)
#
#

# Demo版本------------------------------------------------------------

# server.py
import asyncio
import uuid
import json
import re
import logging
import os
from pathlib import Path
from datetime import datetime

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from config import (
    REALTIME_APP_ID,
    REALTIME_ACCESS_KEY,
    REALTIME_RESOURCE_ID,
    REALTIME_APP_KEY,
)
from prompts import SYSTEM_PROMPT
from doubao_ws import (
    DoubaoRealtimeClient,
    RealtimeHeaders,
    MSG_AUDIO_ONLY_RESP,
    SER_JSON,
)
from reporter import generate_report
from scales_data import NUTRITION_SCALE
from pydantic import BaseModel
from reporter import generate_report, generate_report_manual

# ------------------------------------------------------------------
# Initialization
# ------------------------------------------------------------------
app = FastAPI()
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("XiaonanServer")

LOG_DIR = Path("logs")
LOG_DIR.mkdir(exist_ok=True)

app.mount("logs", StaticFiles(directory=LOG_DIR), name="logs")

EXIT_KEYWORDS = ["正在生成表格报告"]
IGNORE_CONTENT = []


@app.get("/api/get_scale")
async def get_scale_data(scale_id: str = "nutrition"):
    """
    获取量表数据的接口
    小程序调用：http://192.168.0.214:8000/api/get_scale
    """
    # 目前只返回这一张表，未来可以根据 scale_id 返回不同的表
    return NUTRITION_SCALE


# 1. 定义接收数据的格式
class ScaleSubmit(BaseModel):
    answers: dict
    total_score: float
    summary: str


# 2. 新增 POST 接口
@app.post("/api/submit_scale")
async def submit_scale_data(data: ScaleSubmit):
    """
    接收前端选择模式的答案 -> 生成 Excel -> 返回下载链接
    """
    print(f"📥 收到选择模式提交: 总分 {data.total_score}")

    # 转成字典传给 reporter
    frontend_data = data.dict()

    # 调用刚才写的“手动模式”生成器
    filename = generate_report_manual(frontend_data, "logs")

    if filename:
        return {"status": "success", "report_url": filename}
    else:
        return {"status": "error", "message": "生成失败"}

# ------------------------------------------------------------------
# WebSocket Endpoint
# ------------------------------------------------------------------
@app.websocket("/ws/chat")
async def websocket_endpoint(client_ws: WebSocket):
    await client_ws.accept()
    client_ip = client_ws.client.host
    logger.info(f"📱 New User Connected: {client_ip}")

    session_id = str(uuid.uuid4())
    headers = RealtimeHeaders(REALTIME_APP_ID, REALTIME_ACCESS_KEY, REALTIME_RESOURCE_ID, REALTIME_APP_KEY)
    doubao_client = DoubaoRealtimeClient(headers)

    # State flags
    report_generated = False
    dialogue_records = []
    is_paused = False
    last_bot_sentence_memory = ""
    doubao_ready = asyncio.Event()

    def record_log(role: str, content: str):
        dialogue_records.append({
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "role": role,
            "content": content
        })

    # 🔥🔥🔥 核心任务：后台生成报告 🔥🔥🔥
    async def run_report_generation_task():
        nonlocal report_generated
        logger.info("🚀 Background Task Started: Generating Report...")
        if report_generated or not dialogue_records: return
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

        # 1. JSON
        try:
            with open(LOG_DIR / f"dialogue_{timestamp}.json", "w", encoding="utf-8") as f:
                json.dump(dialogue_records, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

        # 2. TXT
        txt_filename = f"对话记录_{timestamp}.txt"
        try:
            with open(LOG_DIR / txt_filename, "w", encoding="utf-8") as f:
                f.write("=== 小南护士 · 营养评估访谈记录 ===\n")
                f.write(f"时间: {timestamp}\n--------------------------------\n\n")
                for record in dialogue_records:
                    role_name = "小南" if record['role'] == 'bot' else "老人"
                    f.write(f"[{record['timestamp']}] {role_name}: {record['content']}\n")
        except Exception:
            pass

        # 3. Excel
        excel_filename = ""
        try:
            report_data, excel_path_str = await asyncio.to_thread(
                generate_report, dialogue_records, str(LOG_DIR)
            )
            if excel_path_str: excel_filename = Path(excel_path_str).name
            if report_data:
                try:
                    await client_ws.send_json({"type": "report", "data": report_data})
                except:
                    pass
        except Exception:
            pass

        report_generated = True

        # 4. Notify Client
        try:
            await client_ws.send_json({
                "type": "files_ready",
                "data": {"transcript": txt_filename, "report": excel_filename}
            })
            logger.info(f"📂 Files Ready: {excel_filename}")
        except Exception:
            pass

        # 5. Finish
        try:
            await client_ws.send_json({"type": "control", "action": "finish"})
            await asyncio.sleep(15)
            await doubao_client.close()
            logger.info("👋 Connection closed.")
        except Exception:
            pass

    # =============================================================
    # Task A: Receive from App
    # =============================================================
    async def receive_from_app_loop():
        nonlocal is_paused, last_bot_sentence_memory
        await doubao_ready.wait()
        try:
            while True:
                message = await client_ws.receive()

                if "bytes" in message and not is_paused:
                    await doubao_client.send_audio(session_id, message["bytes"])

                if "text" in message:
                    try:
                        cmd = json.loads(message["text"])
                        if cmd.get("type") == "control":
                            action = cmd.get("action")
                            if action == "pause":
                                is_paused = True
                            elif action == "resume":
                                is_paused = False
                                if last_bot_sentence_memory:
                                    await doubao_client.send_text(session_id, f"(请重复: {last_bot_sentence_memory})")
                                    await doubao_client.send_audio(session_id, b'\x00' * 3200)
                    except Exception:
                        pass
        except WebSocketDisconnect:
            return "disconnect"
        except Exception:
            return "error"

    # =============================================================
    # Task B: Receive from Doubao (带 音频聚合缓冲)
    # =============================================================
    async def receive_from_doubao_loop():
        nonlocal report_generated, is_paused, last_bot_sentence_memory
        text_buffer = ""
        last_printed_sentence = ""
        exit_scheduled = False

        # 🔥🔥🔥 新增：音频缓冲区 🔥🔥🔥
        audio_buffer = bytearray()
        # 阈值：24000采样率 * 2字节 * 0.25秒 = 12000字节
        # 设置为 12KB (约0.25秒)，避免发太细碎的包
        AUDIO_FLUSH_THRESHOLD = 12000

        try:
            await doubao_client.connect()
            start_config = {
                "asr": {"audio_config": {"channel": 1, "format": "pcm_s16le", "sample_rate": 16000}},
                "dialog": {
                    "bot_name": "小南护士",
                    "system_role": SYSTEM_PROMPT,
                    "speaking_style": "温柔、耐心",
                    "server_silence_trigger_interval": 20000,
                    "extra": {"model": "O"}
                },
                "tts": {"speaker": "zh_female_vv_jupiter_bigtts",
                        "audio_config": {"channel": 1, "format": "pcm_s16le", "sample_rate": 24000}},
            }
            await doubao_client.start(session_id, start_config)
            doubao_ready.set()

            while True:
                frame = await doubao_client.recv_frame()
                if frame is None: continue
                msg_type, serialization, ev, sid, payload = frame

                # 🛑 监控 VAD 事件
                if ev == 2000:
                    logger.warning("🔴 [打断] 用户开始说话 - 清空音频缓冲")
                    # 🔥 如果用户打断，立即清空还没发的音频，防止串音
                    audio_buffer.clear()
                elif ev == 2010:
                    logger.info("🟢 [结束] 用户说话结束，开始识别...")

                if is_paused: continue

                # 🔥🔥🔥 修改点 1：音频聚合逻辑 🔥🔥🔥
                if msg_type == MSG_AUDIO_ONLY_RESP:
                    # 不再直接发，而是先存入 buffer
                    audio_buffer.extend(payload)

                    # 只有攒够了 0.25秒 才发一次
                    if len(audio_buffer) >= AUDIO_FLUSH_THRESHOLD:
                        await client_ws.send_bytes(bytes(audio_buffer))
                        audio_buffer.clear()

                if serialization == SER_JSON:
                    try:
                        data = json.loads(payload.decode("utf-8", errors="ignore"))

                        if "results" in data:
                            for r in data["results"]:
                                if not r.get("is_interim") and r.get("text"):
                                    user_txt = r.get("text")
                                    logger.info(f"👂 [识别结果] 用户说: '{user_txt}'")
                                    record_log("user", user_txt)
                                    await client_ws.send_json({"type": "text", "role": "user", "content": user_txt})

                        elif "text" in data or "content" in data:
                            chunk = data.get("text") or data.get("content")
                            if chunk:
                                text_buffer += chunk
                                while True:
                                    match = re.search(r"([，。！？：；,.!?、])", text_buffer)
                                    if match:
                                        punc_idx = match.end()
                                        clean_sent = text_buffer[:punc_idx].strip()
                                        text_buffer = text_buffer[punc_idx:]
                                        if clean_sent and clean_sent != last_printed_sentence and not any(
                                                ig in clean_sent for ig in IGNORE_CONTENT):
                                            logger.info(f"🤖 Bot: {clean_sent}")
                                            last_printed_sentence = clean_sent
                                            last_bot_sentence_memory = clean_sent
                                            record_log("bot", clean_sent)
                                            await client_ws.send_json(
                                                {"type": "text", "role": "bot", "content": clean_sent})

                                            # 🔥🔥🔥 修改点 2：一句话说完，强制清空音频缓冲 🔥🔥🔥
                                            # 保证音画同步，防止尾音卡在服务器里
                                            if len(audio_buffer) > 0:
                                                await client_ws.send_bytes(bytes(audio_buffer))
                                                audio_buffer.clear()

                                    else:
                                        break

                                if not exit_scheduled and any(k in text_buffer or k in chunk for k in EXIT_KEYWORDS):
                                    exit_scheduled = True
                                    # 发送最后一段残留音频
                                    if len(audio_buffer) > 0:
                                        await client_ws.send_bytes(bytes(audio_buffer))
                                        audio_buffer.clear()

                                    await client_ws.send_json(
                                        {"type": "text", "role": "system", "content": "📋 正在生成评估报告..."})
                                    asyncio.create_task(run_report_generation_task())

                    except Exception:
                        pass
        except Exception as e:
            logger.error(f"Doubao loop error: {e}")
        finally:
            try:
                await doubao_client.finish(session_id)
                await doubao_client.close()
            except:
                pass

    try:
        await asyncio.wait(
            [asyncio.create_task(receive_from_app_loop()), asyncio.create_task(receive_from_doubao_loop())],
            return_when=asyncio.FIRST_COMPLETED)
    finally:
        if not report_generated: asyncio.create_task(run_report_generation_task())
        logger.info(f"✅ Session Closed: {session_id}")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)

