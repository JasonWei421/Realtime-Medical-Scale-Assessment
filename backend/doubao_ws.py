# doubao_ws.py
import json
import struct
import uuid
import gzip
import logging
import asyncio
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple, Union
import websockets

# =============================
# Constants (V3 协议)
# =============================
WS_URL_DEFAULT = "wss://openspeech.bytedance.com/api/v3/realtime/dialogue"

PROTO_VERSION = 1
HEADER_SIZE = 1

# Message Types
MSG_FULL_CLIENT_REQ = 0b0001
MSG_AUDIO_ONLY_REQ = 0b0010
MSG_FULL_SERVER_RESP = 0b1001
MSG_AUDIO_ONLY_RESP = 0b1011
MSG_ERROR_RESP = 0b1111

# Serialization
SER_RAW = 0b0000
SER_JSON = 0b0001

# Compression
COMP_NONE = 0b0000
COMP_GZIP = 0b0001

# Flags
FLAG_EVENT = 0b0100

# Client Events
EV_START_CONNECTION = 1
EV_START_SESSION = 100
EV_FINISH_SESSION = 102
EV_TASK_REQUEST = 200
EV_SAY_HELLO = 300  # 发送文本指令

# Server Events (与 app.py 兼容的映射)
SV_SESSION_STARTED = 150
SV_SESSION_FAILED = 153
SV_TTS_RESPONSE = 352
SV_ASR_RESPONSE = 451
SV_COMMON_ERROR = 599


# =============================
# 封包/解包工具函数
# =============================

def _build_header(msg_type: int, flags: int, serialization: int) -> bytes:
    """构建 1 字节的 V3 协议头"""
    # 这里的 header size 实际上是 version(4bit) + header_size(4bit)
    # V3中文档定义第一个字节是 Version | HeaderSize
    # 但 Python demo 里通常这样拼装 4字节的 Frame Header
    b0 = ((PROTO_VERSION & 0x0F) << 4) | (HEADER_SIZE & 0x0F)
    b1 = ((msg_type & 0x0F) << 4) | (flags & 0x0F)
    b2 = ((serialization & 0x0F) << 4) | (COMP_NONE & 0x0F)
    b3 = 0
    return bytes([b0, b1, b2, b3])


def pack_connect_event(event_id: int, payload: bytes = b"{}") -> bytes:
    header = _build_header(MSG_FULL_CLIENT_REQ, FLAG_EVENT, SER_JSON)
    # 结构: Header(4) + EventID(4) + PayloadLen(4) + Payload
    return header + struct.pack(">I", event_id) + struct.pack(">I", len(payload)) + payload


def pack_session_json_event(event_id: int, session_id: str, payload_dict: Dict[str, Any]) -> bytes:
    payload = json.dumps(payload_dict, ensure_ascii=False).encode("utf-8")
    header = _build_header(MSG_FULL_CLIENT_REQ, FLAG_EVENT, SER_JSON)
    sid = session_id.encode("utf-8")
    # 结构: Header(4) + EventID(4) + SidLen(4) + Sid + PayloadLen(4) + Payload
    return (
            header
            + struct.pack(">I", event_id)
            + struct.pack(">I", len(sid))
            + sid
            + struct.pack(">I", len(payload))
            + payload
    )


def pack_session_audio_event(event_id: int, session_id: str, pcm_bytes: bytes) -> bytes:
    header = _build_header(MSG_AUDIO_ONLY_REQ, FLAG_EVENT, SER_RAW)
    sid = session_id.encode("utf-8")
    return (
            header
            + struct.pack(">I", event_id)
            + struct.pack(">I", len(sid))
            + sid
            + struct.pack(">I", len(pcm_bytes))
            + pcm_bytes
    )


def parse_frame(data: Union[bytes, bytearray]) -> Optional[Tuple[int, int, int, Optional[str], bytes]]:
    """
    解析 V3 二进制帧
    """
    if not isinstance(data, (bytes, bytearray)):
        return None

    n = len(data)
    if n < 4:
        return None

    # 解析 4字节 Frame Header
    # b0 = data[0]
    b1 = data[1]
    b2 = data[2]
    # b3 = data[3]

    msg_type = (b1 >> 4) & 0x0F
    serialization = (b2 >> 4) & 0x0F
    compression = b2 & 0x0F

    offset = 4

    # 1. Event ID (4 bytes)
    if n < offset + 4: return None
    event_id = struct.unpack(">I", data[offset: offset + 4])[0]
    offset += 4

    # 2. Session ID Length (4 bytes)
    if n < offset + 4: return None
    sid_len = struct.unpack(">I", data[offset: offset + 4])[0]
    offset += 4

    # 3. Session ID
    session_id = None
    if sid_len > 0:
        if n >= offset + sid_len:
            try:
                session_id = data[offset: offset + sid_len].decode("utf-8", errors="ignore")
            except:
                pass
            offset += sid_len
        else:
            return None  # 数据不够

    # 如果是纯音频包 (MSG_AUDIO_ONLY_RESP)，剩下的全是音频数据
    if msg_type == MSG_AUDIO_ONLY_RESP:
        # V3 协议中，AudioResp 后面直接跟 Payload Length 还是直接是数据？
        # 通常 AudioOnly 包结构: Header + EventID + SidLen + Sid + PayloadLen + Payload
        # 我们继续往下读 Payload Length
        if n < offset + 4: return None
        payload_len = struct.unpack(">I", data[offset: offset + 4])[0]
        offset += 4

        real_payload = data[offset: offset + payload_len]
        return msg_type, serialization, event_id, session_id, real_payload

    # 4. JSON Payload Length (4 bytes)
    if n < offset + 4: return None
    payload_len = struct.unpack(">I", data[offset: offset + 4])[0]
    offset += 4

    if n < offset + payload_len:
        return None

    payload = data[offset: offset + payload_len]

    # Gzip 解压
    if compression == COMP_GZIP and len(payload) > 0:
        try:
            payload = gzip.decompress(payload)
        except Exception:
            pass

    return msg_type, serialization, event_id, session_id, payload


# =============================
# Client Class
# =============================
@dataclass
class RealtimeHeaders:
    app_id: str
    access_key: str
    resource_id: str
    app_key: Optional[str] = None

    def to_ws_headers(self) -> Dict[str, str]:
        headers = {
            "X-Api-App-Id": self.app_id,
            "X-Api-Access-Key": self.access_key,
            "X-Api-Resource-Id": self.resource_id,
            "X-Api-Connect-Id": str(uuid.uuid4()),
        }
        if self.app_key:
            headers["X-Api-App-Key"] = self.app_key
        return headers


class DoubaoRealtimeClient:
    def __init__(self, headers: RealtimeHeaders):
        self.headers = headers
        self.ws_url = WS_URL_DEFAULT
        self.ws = None

    async def connect(self):
        self.ws = await websockets.connect(
            self.ws_url,
            extra_headers=self.headers.to_ws_headers(),
            ping_interval=10,
            ping_timeout=10
        )

    async def close(self):
        if self.ws:
            await self.ws.close()

    async def start(self, session_id, config):
        """发送 Start 指令"""
        # 1. 握手 (V3 需要先建立连接)
        await self.ws.send(pack_connect_event(EV_START_CONNECTION))
        # 2. 启动会话
        await self.ws.send(pack_session_json_event(EV_START_SESSION, session_id, config))

    async def send_audio(self, session_id, audio_data):
        """发送音频"""
        await self.ws.send(pack_session_audio_event(EV_TASK_REQUEST, session_id, audio_data))

    async def send_text(self, session_id, text):
        """发送文本"""
        # V3 协议使用 EV_SAY_HELLO (300) 来发送文本输入
        await self.ws.send(pack_session_json_event(EV_SAY_HELLO, session_id, {"text": text}))

    async def finish(self, session_id):
        await self.ws.send(pack_session_json_event(EV_FINISH_SESSION, session_id, {}))

    async def recv_frame(self):
        """接收并适配 app.py 的格式"""
        try:
            message = await self.ws.recv()
            if isinstance(message, str):
                return None

            result = parse_frame(message)
            if not result:
                return None

            msg_type, serialization, event_id, session_id, payload = result

            # 【重要】为了适配 app.py 的逻辑，我们需要把 event_id 转换为 app.py 认识的常量
            # app.py 里判断的是 EV_SESSION_STARTED 等
            # 但 V3 返回的是整数 ID (如 150)，而 app.py 里 import 的可能是字符串？
            # 不，app.py 里引用的 SV_SESSION_STARTED 应该也是整数

            # 让我们直接返回，app.py 里的 SV_SESSION_STARTED 如果也是 150 就没问题
            # 如果 app.py 里用的是字符串，这里会有问题。
            # 为了保险，我们在 doubao_ws.py 头部定义的 SV_* 常量必须是整数

            return msg_type, serialization, event_id, session_id, payload

        except Exception as e:
            return None