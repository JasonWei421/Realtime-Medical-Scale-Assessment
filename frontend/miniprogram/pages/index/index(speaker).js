// index.js
const app = getApp()

// ==================== 1. 核心配置 ====================
const YOUR_PC_IP = "192.168.0.214" // 公司IP
// const YOUR_PC_IP = "192.168.71.5" // 家IP
const WS_URL = `ws://${YOUR_PC_IP}:8000/ws/chat`
const FILE_BASE_URL = `http://${YOUR_PC_IP}:8000/logs/` 

const RECORDER_SAMPLE_RATE = 16000 
const PLAYER_SAMPLE_RATE = 24000   

Page({
  data: {
    status: 0, 
    statusText: '准备就绪，点击开始',
    btnStartClass: 'btn-green',
    messages: [],    
    reportData: null,
    reportDebugStr: '',
    
    showChatModal: false,
    showReportModal: false,
    isPaused: false,
    transcriptFilename: '',
    reportFilename: '',
    hasFiles: false
  },

  onLoad() {
    this.initPlayer()
    this.initRecorder()
    this.socket = null
    
    // 🔥 状态变量
    this._isPlayingLoop = false; 
    this._lastPlayEndTime = 0;    
    this._watchdogTimer = null; // 看门狗定时器
  },

  // ==================== 2. 交互逻辑 ====================
  onTapStart() {
    if (this.data.status === 1) return; 
    
    // 🔥 重置所有状态
    this._isPlayingLoop = false;
    this._lastPlayEndTime = 0;
    this.audioQueue = [];
    if (this._watchdogTimer) clearTimeout(this._watchdogTimer);

    this.setData({ 
      messages: [], 
      reportData: null,
      reportDebugStr: '', 
      transcriptFilename: '',
      reportFilename: '',
      hasFiles: false,
      status: 1, 
      statusText: '正在连接服务器...',
      btnStartClass: 'btn-disabled',
      isPaused: false
    })

    const system = wx.getSystemInfoSync();
    if (system.platform !== 'devtools') {
      wx.setInnerAudioOption({
        obeyMuteSwitch: false,
        mixWithOther: false,
        sessionCategory: 'playAndRecord',
        fail: (e) => console.error('音频配置失败', e)
      })
    }
    
    if (this.audioCtx && this.audioCtx.state === 'suspended') {
      this.audioCtx.resume()
    }

    this.connectServer()
  },

  onTapPause() {
    if (this.data.status !== 1) {
      wx.showToast({ title: '请先点击开始评估', icon: 'none' });
      return;
    }

    const nextState = !this.data.isPaused;

    if (nextState) {
      if (this.socket) this.socket.send({ data: JSON.stringify({ type: "control", action: "pause" }) });
      this.stopRecording();
      if (this.audioCtx) this.audioCtx.suspend();
      
      this.audioQueue = []; 
      this._isPlayingLoop = false;
      if (this._watchdogTimer) clearTimeout(this._watchdogTimer);
      
      this.setData({ isPaused: true, statusText: '已暂停，点击继续...' });
    } else {
      if (this.socket) this.socket.send({ data: JSON.stringify({ type: "control", action: "resume" }) });
      this.startRecording();
      if (this.audioCtx) this.audioCtx.resume();
      this.setData({ isPaused: false, statusText: '正在评估中...' });
      
      if (this.audioQueue.length > 0 && !this._isPlayingLoop) {
          this.playNextChunk();
      }
    }
  },

  onTapStopAndExit() { this.finishAssessment(); },

  onTapViewChat() { if (this.data.status === 2) this.setData({ showChatModal: true }) },
  onTapViewReport() { if (this.data.status === 2 && (this.data.reportData || this.data.hasFiles)) this.setData({ showReportModal: true }) },
  closeModal() { this.setData({ showChatModal: false, showReportModal: false }) },

  downloadFile(filename) {
    if (!filename) { wx.showToast({ title: '文件未生成', icon: 'none' }); return; }
    const url = FILE_BASE_URL + filename;
    wx.showLoading({ title: '下载中...' });
    wx.downloadFile({
        url: url,
        success: (res) => {
            if (res.statusCode === 200) {
                const fs = wx.getFileSystemManager();
                const newFilePath = `${wx.env.USER_DATA_PATH}/${filename}`;
                fs.saveFile({
                    tempFilePath: res.tempFilePath, filePath: newFilePath,
                    success: (saveRes) => {
                        const fileType = filename.split('.').pop().toLowerCase();
                        wx.openDocument({
                            filePath: saveRes.savedFilePath, fileType: fileType, showMenu: true,
                            success: () => wx.hideLoading(),
                            fail: (e) => {
                                wx.hideLoading();
                                wx.showModal({ title: '无法预览', content: '请尝试“用其他应用打开”', showCancel: false });
                            }
                        })
                    },
                    fail: (e) => { wx.hideLoading(); wx.showToast({ title: '保存失败', icon: 'none' }); }
                })
            } else { wx.hideLoading(); wx.showToast({ title: '文件不存在', icon: 'none' }); }
        },
        fail: (e) => { wx.hideLoading(); wx.showToast({ title: '下载失败', icon: 'none' }); }
    })
  },

  onTapDownloadLog() { this.downloadFile(this.data.transcriptFilename); },
  onTapDownloadReport() { this.downloadFile(this.data.reportFilename); },

  // ==================== 3. 网络通信 ====================
  connectServer() {
    this.socket = wx.connectSocket({ url: WS_URL })

    this.socket.onOpen(() => {
      this.setData({ statusText: '正在评估中...' })
      this.startRecording()
    })

    this.socket.onMessage((res) => {
      if (this.data.isPaused) return; 
      if (res.data instanceof ArrayBuffer) {
        this.queueAudio(res.data)
      } else {
        try {
          const msg = JSON.parse(res.data)
          this.handleSocketMsg(msg)
        } catch (e) { console.error(e) }
      }
    })

    this.socket.onClose(() => { if (this.data.status === 1) this.finishAssessment() })
    this.socket.onError(() => { this.setData({ statusText: '连接失败' }); this.finishAssessment() })
  },

  handleSocketMsg(msg) {
    const { type, role, content, action, data } = msg
    if (type === 'text') {
      if (content && content.includes("请开始自我介绍")) return; 
      const list = this.data.messages;
      list.push({ role, content });
      this.setData({ messages: list })
    } 
    else if (type === 'report') {
      this.setData({ reportData: data, reportDebugStr: JSON.stringify(data, null, 2) })
    }
    else if (type === 'files_ready') {
      this.setData({ hasFiles: true, transcriptFilename: data.transcript, reportFilename: data.report })
    }
    else if (type === 'control' && action === 'finish') {
      setTimeout(() => { this.finishAssessment() }, 12000)
    }
  },

  // ==================== 4. 录音逻辑 (智能锁) ====================
  initRecorder() {
    this.recorder = wx.getRecorderManager()
    this.recorder.onFrameRecorded((res) => {
      if (this.data.status === 1 && !this.data.isPaused && this.socket) {
        
        // 1. 正在播放？锁！
        if (this._isPlayingLoop) return;

        // 2. 刚播完？锁！(回声保护 500ms)
        const now = Date.now();
        if ((now - this._lastPlayEndTime) < 500) return;

        // 3. 队列里有货？锁！
        if (this.audioQueue.length > 0) return;

        this.socket.send({ data: res.frameBuffer })
      }
    })
  },

  startRecording() {
    this.recorder.start({
      duration: 600000, sampleRate: RECORDER_SAMPLE_RATE, numberOfChannels: 1, 
      encodeBitRate: 48000, format: 'PCM', frameSize: 1,
      aec: true, ns: true, agc: true
    })
  },

  stopRecording() { this.recorder.stop() },

  // ==================== 5. 播放逻辑 (🔥 看门狗防死锁版) ====================
  initPlayer() {
    this.audioCtx = wx.createWebAudioContext()
    this.audioQueue = []
  },

  queueAudio(arrayBuffer) {
    this.audioQueue.push(arrayBuffer)
    
    // 只有当前“闲置”时，才主动点火
    if (!this._isPlayingLoop) {
        this.playNextChunk()
    }
  },

  // 🔥 封装一个安全的播放触发器，防止 Watchdog 和 onended 冲突
  _safePlayNext() {
      // 只要进来了，先清除旧的看门狗，避免误杀
      if (this._watchdogTimer) {
          clearTimeout(this._watchdogTimer);
          this._watchdogTimer = null;
      }
      this.playNextChunk();
  },

  playNextChunk() {
    if (this.data.isPaused) {
        this._isPlayingLoop = false;
        return;
    }
    
    if (this.audioQueue.length === 0) {
      this._isPlayingLoop = false; // 🔓 正常解锁
      this._lastPlayEndTime = Date.now();
      // console.log("✅ 播放队列清空，进入回声保护期");
      return
    }

    // 🔒 标记为正在播放
    this._isPlayingLoop = true;

    const chunk = this.audioQueue.shift()
    const int16 = new Int16Array(chunk)
    const float32 = new Float32Array(int16.length)
    for (let i = 0; i < int16.length; i++) float32[i] = int16[i] / 32768.0

    const audioBuffer = this.audioCtx.createBuffer(1, float32.length, PLAYER_SAMPLE_RATE)
    audioBuffer.getChannelData(0).set(float32)

    // 🔥 计算音频大概时长 (秒)
    const duration = audioBuffer.duration || (chunk.byteLength / 2 / PLAYER_SAMPLE_RATE);
    // 设定超时时间：时长 + 1秒缓冲 (最少给 1.5秒)
    const timeoutMs = Math.max(duration * 1000 + 1000, 1500);

    // 🐕 启动看门狗：如果 timeoutMs 后还没播完，强制切下一首
    this._watchdogTimer = setTimeout(() => {
        console.warn(`🐕 看门狗触发！强制切歌 (超时: ${timeoutMs}ms)`);
        this._safePlayNext();
    }, timeoutMs);

    const source = this.audioCtx.createBufferSource()
    source.buffer = audioBuffer
    source.connect(this.audioCtx.destination)
    
    // 正常播完
    source.onended = () => {
        this._safePlayNext();
    }
    
    source.onerror = (e) => {
        console.error("播放出错", e);
        this._safePlayNext();
    }
    
    // 确保 Context 活着
    if (this.audioCtx.state === 'suspended') {
        this.audioCtx.resume();
    }
    
    try { source.start() } catch(e) { 
        console.error("启动失败", e);
        this._safePlayNext(); 
    }
  },

  finishAssessment() {
    this.stopRecording()
    if (this.socket) { try { this.socket.close() } catch(e){} }
    this.setData({ status: 2, statusText: '评估已完成', btnStartClass: 'btn-green', isPaused: false })
    wx.showToast({ title: '评估完成', icon: 'success' })
  }
})


