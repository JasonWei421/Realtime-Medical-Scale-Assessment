# tests/test_client.py
import asyncio
import websockets
import json
import logging
import sys
import os

# 路径魔法
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.dirname(current_dir)
sys.path.append(root_dir)

from backend.audio_io import AudioStreamer

logging.basicConfig(level=logging.INFO, format='%(asctime)s - [Client] %(message)s')
logger = logging.getLogger("TestClient")

SERVER_URL = "ws://127.0.0.1:8000/ws/chat"

async def simulated_wechat_app():
    logger.info(f"正在连接服务器: {SERVER_URL} ...")

    audio = AudioStreamer()
    audio.start()
    pump_task = asyncio.create_task(audio.pump_speaker())

    try:
        async with websockets.connect(SERVER_URL) as ws:
            logger.info("✅ 已连接到服务器！")
            # 【提示语修改】明确告诉用户，连接好了就可以说话了
            print("\n" + "="*40)
            print("🎤 麦克风已就绪！")
            print("👉 请直接开口说话（例如：“你好” 或 “开始”）")
            print("="*40 + "\n")

            # 任务 A: 发送音频
            async def send_mic_loop():
                while True:
                    try:
                        chunk = await audio.mic_queue.get()
                        if chunk: await ws.send(chunk)
                        await asyncio.sleep(0)
                    except websockets.exceptions.ConnectionClosed:
                        break
                    except Exception:
                        break

            # 任务 B: 接收反馈
            async def recv_loop():
                while True:
                    try:
                        message = await ws.recv()

                        if isinstance(message, bytes):
                            await audio.spk_queue.put(message)
                        else:
                            data = json.loads(message)
                            msg_type = data.get("type")

                            if msg_type == "text":
                                role = data.get("role", "unknown")
                                content = data.get("content", "")
                                if role == "bot": print(f"🤖 小南: {content}")
                                elif role == "user": print(f"📝 用户: {content}")
                                elif role == "system": print(f"🔔 系统: {content}")

                            elif msg_type == "report":
                                report = data.get("data", {})
                                p_info = report.get("patient_info", {})
                                result = report.get("assessment_result", {})

                                print("\n" + "=" * 50)
                                print("          🏥 营养评估报告单")
                                print("=" * 50)
                                print(f"👤 档案: {p_info.get('name')} | {p_info.get('gender')} | {p_info.get('age')}")
                                print("-" * 50)
                                print(f"📌 风险等级: {result.get('risk_status')}")
                                print(f"💯 评估总分: {result.get('total_score')} 分")
                                print("=" * 50 + "\n")

                            elif msg_type == "control" and data.get("action") == "finish":
                                print("\n🏁 收到结束指令，等待服务器断开...")

                    except websockets.exceptions.ConnectionClosed:
                        logger.info("❌ 服务器已断开")
                        break
                    except Exception as e:
                        logger.error(f"接收异常: {e}")
                        break

            await asyncio.wait(
                [asyncio.create_task(send_mic_loop()), asyncio.create_task(recv_loop())],
                return_when=asyncio.FIRST_COMPLETED
            )

    except ConnectionRefusedError:
        logger.error("无法连接到服务器，请先运行 server.py")
    finally:
        pump_task.cancel()
        audio.close()
        print("👋 测试结束")

if __name__ == "__main__":
    try:
        asyncio.run(simulated_wechat_app())
    except KeyboardInterrupt:
        pass