# app.py
import asyncio
import uuid
import json
import re
import os
import sys
from datetime import datetime
from contextlib import suppress
from pathlib import Path

import websockets

from audio_io import AudioStreamer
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
    SV_SESSION_STARTED,
    SV_SESSION_FAILED,
    SV_TTS_RESPONSE,
    SV_ASR_RESPONSE,
    MSG_AUDIO_ONLY_RESP,
    SV_COMMON_ERROR,
    SER_JSON,
)
from reporter import generate_report

# -----------------------------
# 配置区域
# -----------------------------
EXIT_KEYWORDS = ["到这里", "结束对话", "谢谢您", "谢谢爷爷", "谢谢奶奶", "再见", "不打扰"]
LOG_DIR = Path("logs")
LOG_DIR.mkdir(exist_ok=True)


async def main():
    if not all([REALTIME_APP_ID, REALTIME_ACCESS_KEY, REALTIME_RESOURCE_ID, REALTIME_APP_KEY]):
        raise RuntimeError("Missing REALTIME_* configs in .env")

    session_id = str(uuid.uuid4())

    # 1. 初始化音频
    audio = AudioStreamer()
    audio.start()
    pump_task = asyncio.create_task(audio.pump_speaker())

    # 初始化客户端
    headers = RealtimeHeaders(REALTIME_APP_ID, REALTIME_ACCESS_KEY, REALTIME_RESOURCE_ID, REALTIME_APP_KEY)
    client = DoubaoRealtimeClient(headers)

    session_ready = asyncio.Event()
    should_exit = False
    exit_scheduled = False

    dialogue_records = []

    def record_log(role: str, content: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        dialogue_records.append({
            "timestamp": timestamp,
            "role": role,
            "content": content
        })

    def finish_and_analyze():
        if not dialogue_records:
            return
        filename = f"dialogue_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        filepath = LOG_DIR / filename
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(dialogue_records, f, ensure_ascii=False, indent=2)
            print(f"\n💾 [存档成功] 原始记录: {filepath}")
            generate_report(dialogue_records, str(LOG_DIR))
        except Exception as e:
            print(f"❌ [存档失败] {e}")

    # 任务：麦克风推流
    async def send_mic_loop():
        await session_ready.wait()
        # 【修改】打印提示更明确
        print("\n🎤 麦克风已就绪，请您先开口说话 (例如：'你好' 或 '开始')...")
        while not should_exit:
            chunk = await audio.mic_queue.get()
            if chunk:
                try:
                    await client.send_audio(session_id, chunk)
                except:
                    break
            await asyncio.sleep(0)

    mic_task = asyncio.create_task(send_mic_loop())

    # 主循环
    try:
        print("🚀 正在连接 WebSocket...")
        await client.connect()

        start_config = {
            "asr": {
                "audio_config": {"channel": 1, "format": "pcm_s16le", "sample_rate": 16000},
            },
            "dialog": {
                "bot_name": "小南护士",
                "system_role": SYSTEM_PROMPT,
                "speaking_style": "温柔、耐心",
                "extra": {"model": "O"}
            },
            "tts": {
                "speaker": "zh_female_vv_jupiter_bigtts",
                "audio_config": {"channel": 1, "format": "pcm_s16le", "sample_rate": 24000}
            },
        }
        await client.start(session_id, start_config)
        print(f"✅ 会话已启动: {session_id}")

        text_buffer = ""
        last_printed_sentence = ""
        # 过滤词里把那些指令也加上，以防万一
        ignore_content = ["我是小南护士", "营养评估", "姓名、年龄和性别", "开始自我介绍"]

        while True:
            if should_exit:
                break

            frame = await client.recv_frame()
            if frame is None:
                continue

            msg_type, serialization, ev, sid, payload = frame

            if ev in (SV_COMMON_ERROR, SV_SESSION_FAILED):
                print(f"❌ 服务端错误: {payload.decode('utf-8', errors='ignore')}")
                break

            # 【核心修改】收到 Session Started 后，不再搞任何花里胡哨的操作
            # 直接打开麦克风，把主动权交给用户
            if ev == SV_SESSION_STARTED:
                if not session_ready.is_set():
                    session_ready.set()
                continue

            # 收到音频包
            if msg_type == MSG_AUDIO_ONLY_RESP:
                await audio.spk_queue.put(payload)

            # 收到文字包
            if serialization == SER_JSON:
                try:
                    data = json.loads(payload.decode("utf-8", errors="ignore"))

                    if "results" in data:
                        for r in data["results"]:
                            if not r.get("is_interim"):
                                user_text = r.get("text", "")
                                if user_text:
                                    print(f"\n📝 用户: {user_text}")
                                    record_log("user", user_text)

                    elif "text" in data or "content" in data:
                        chunk = data.get("text") or data.get("content")
                        if chunk:
                            text_buffer += chunk
                            while True:
                                match = re.search(r"([，。！？：；,.!?、])", text_buffer)
                                if match:
                                    punc_idx = match.end()
                                    sentence = text_buffer[:punc_idx]
                                    text_buffer = text_buffer[punc_idx:]
                                    clean_sent = sentence.strip()

                                    is_ignored = any(ig in clean_sent for ig in ignore_content)
                                    if clean_sent and clean_sent != last_printed_sentence and not is_ignored:
                                        print(f"\n🤖 小南: {clean_sent}")
                                        last_printed_sentence = clean_sent
                                        record_log("bot", clean_sent)
                                else:
                                    break

                            if not exit_scheduled and any(k in text_buffer or k in chunk for k in EXIT_KEYWORDS):
                                print("\n🏁 [检测到结束语] 访谈即将结束...")
                                exit_scheduled = True

                                async def schedule_exit():
                                    nonlocal should_exit
                                    await asyncio.sleep(5)
                                    should_exit = True

                                asyncio.create_task(schedule_exit())

                except Exception as e:
                    pass

    except KeyboardInterrupt:
        print("\n👋 用户手动中断")
    except websockets.exceptions.ConnectionClosedError as e:
        print(f"\n⚠️ [网络波动] 连接意外断开 (Code: {e.code})")
    except Exception as e:
        print(f"💥 程序异常: {repr(e)}")
    finally:
        with suppress(Exception):
            await client.finish(session_id)
            await client.close()
        mic_task.cancel()
        pump_task.cancel()
        audio.close()
        finish_and_analyze()
        print("✅ 程序已完成并退出")


if __name__ == "__main__":
    asyncio.run(main())