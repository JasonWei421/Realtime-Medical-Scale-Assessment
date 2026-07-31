import os
from dotenv import load_dotenv

load_dotenv()

# ===== Audio config =====
MIC_SAMPLE_RATE = 16000      # 麦克风上行（TaskRequest，文档要求16k）
SPK_SAMPLE_RATE = 24000      # 扬声器下行（TTSResponse，pcm_s16le）

CHANNELS = 1
DTYPE = "int16"
CHUNK_MS = 20                # 推荐20ms一包

# ===== Realtime API credentials =====
REALTIME_APP_ID = os.getenv("REALTIME_APP_ID")
REALTIME_ACCESS_KEY = os.getenv("REALTIME_ACCESS_KEY")
REALTIME_RESOURCE_ID = os.getenv("REALTIME_RESOURCE_ID", "volc.speech.dialog")
REALTIME_APP_KEY = os.getenv("REALTIME_APP_KEY", "PlgvMymc7f3tQnJ6")
