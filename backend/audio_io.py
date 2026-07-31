# audio_io.py
import asyncio
import threading
import sounddevice as sd
import numpy as np
import sys

# ---------------------------------------------------------
# 为了防止 config.py 里的配置不对，这里强制写死关键参数
# ---------------------------------------------------------
MIC_SAMPLE_RATE = 16000  # 豆包识别必须 16k
SPK_SAMPLE_RATE = 24000  # 豆包 TTS 返回的是 24k
CHANNELS = 1
DTYPE = 'int16'
CHUNK_MS = 20  # 每次处理 20ms 的数据


def _mic_chunk_samples() -> int:
    return int(MIC_SAMPLE_RATE * (CHUNK_MS / 1000.0))


def _spk_chunk_samples() -> int:
    return int(SPK_SAMPLE_RATE * (CHUNK_MS / 1000.0))


def _spk_bytes_per_chunk() -> int:
    samples = _spk_chunk_samples()
    return samples * 2 * CHANNELS  # int16 = 2 bytes


class AudioStreamer:
    def __init__(self):
        self.mic_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self.spk_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._mic_stream = None
        self._spk_stream = None
        self._closed = False

        # 线程锁：防止播放回调和主线程同时操作 buffer 导致崩溃
        self._lock = threading.Lock()

        # 计算块大小
        self._mic_chunk_samples = _mic_chunk_samples()
        self._spk_chunk_samples = _spk_chunk_samples()

        # 播放缓冲区
        self._spk_buffer = bytearray()

    def start(self):
        """启动录音和播放流"""
        try:
            self._start_mic()
            self._start_spk()
            print(f"✅ [Audio] 音频设备已启动 (In: {MIC_SAMPLE_RATE}Hz, Out: {SPK_SAMPLE_RATE}Hz)")
        except Exception as e:
            print(f"❌ [Audio] 启动失败: {e}")
            # 如果没有插麦克风或扬声器，这里会报错，为了不闪退，捕获它
            pass

    def close(self):
        self._closed = True
        if self._mic_stream:
            self._mic_stream.stop()
            self._mic_stream.close()
        if self._spk_stream:
            self._spk_stream.stop()
            self._spk_stream.close()

    def _start_mic(self):
        loop = asyncio.get_event_loop()

        def mic_callback(indata, frames, time, status):
            if self._closed:
                return
            if status:
                print(f"⚠️ [Mic Status] {status}", file=sys.stderr)

            # 转为 bytes
            pcm = indata.tobytes()

            # 线程安全地放入 asyncio 队列
            try:
                loop.call_soon_threadsafe(self.mic_queue.put_nowait, pcm)
            except RuntimeError:
                pass  # loop closed

        self._mic_stream = sd.InputStream(
            samplerate=MIC_SAMPLE_RATE,
            channels=CHANNELS,
            dtype=DTYPE,
            blocksize=self._mic_chunk_samples,
            callback=mic_callback,
        )
        self._mic_stream.start()

    def _start_spk(self):
        out_chunk_bytes = _spk_bytes_per_chunk()

        def spk_callback(outdata, frames, time, status):
            if self._closed:
                outdata[:] = np.zeros((frames, CHANNELS), dtype=np.int16)
                return

            if status:
                # Underflow = 缓冲区没数据了，正常现象
                pass

                # 【加锁】从 buffer 取数据
            with self._lock:
                if len(self._spk_buffer) >= out_chunk_bytes:
                    # 拿出这一帧的数据
                    chunk = self._spk_buffer[:out_chunk_bytes]
                    del self._spk_buffer[:out_chunk_bytes]

                    # 转换为 numpy 数组填入声卡缓冲区
                    audio_data = np.frombuffer(chunk, dtype=np.int16)
                    outdata[:] = audio_data.reshape(frames, CHANNELS)
                else:
                    # 数据不够，填静音 (0)
                    outdata[:] = np.zeros((frames, CHANNELS), dtype=np.int16)

        self._spk_stream = sd.OutputStream(
            samplerate=SPK_SAMPLE_RATE,  # 24000
            channels=CHANNELS,
            dtype=DTYPE,
            blocksize=self._spk_chunk_samples,
            callback=spk_callback,
        )
        self._spk_stream.start()

    async def pump_speaker(self):
        """
        从队列获取音频数据，填入缓冲区
        """
        while not self._closed:
            try:
                pcm = await self.spk_queue.get()
                if pcm:
                    # 【加锁】写入 buffer
                    with self._lock:
                        self._spk_buffer.extend(pcm)

                self.spk_queue.task_done()
            except Exception as e:
                print(f"❌ [Pump Speaker Error] {e}")
                break