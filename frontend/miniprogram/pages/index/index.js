// index.js
const app = getApp()

// ==================== 1. 核心配置 ====================
const YOUR_PC_IP = "192.168.0.214" // 公司IP
// const YOUR_PC_IP = "192.168.71.10" // 家IP
const WS_URL = `ws://${YOUR_PC_IP}:8000/ws/chat`
const FILE_BASE_URL = `http://${YOUR_PC_IP}:8000/logs/` 

const RECORDER_SAMPLE_RATE = 16000 
const PLAYER_SAMPLE_RATE = 24000   

Page({
  data: {
    // 界面开关
    isEntryView: true,     // 入口大门
    showChatView: false,   // 对话模式全屏开关
    showScaleView: false,  // 选择模式开关

    // 🔥 量表数据支持
    scaleData: null,       // 存放题目
    answers: {},           // 存放用户选择 {id: score}
    currentQuestionIndex: 0, // 🔥 新增：当前做到第几题 (索引从0开始)

    // 业务数据
    status: 0, 
    statusText: '准备就绪，点击开始',
    btnStartClass: 'btn-green',
    messages: [],    
    reportData: null,
    reportDebugStr: '',
    
    // 界面控制变量
    scrollId: '', // 用于自动滚动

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
    
    this._isPlayingLoop = false; 
    this._lastPlayEndTime = 0;    
    this._watchdogTimer = null; 
    this._lastScrollTime = 0; // 滚动节流
  },

  // ==================== 2. 入口交互逻辑 ====================
  
  // 1. 点击“选择模式” (蓝色) -> 获取题目
  onTapModeSelection() {
    wx.showLoading({ title: '加载题目中...' })
    
    // 请求后端接口获取题目
    wx.request({
        url: `http://${YOUR_PC_IP}:8000/api/get_scale`,
        method: 'GET',
        success: (res) => {
            wx.hideLoading()
            if (res.statusCode === 200 && res.data) {
                this.setData({
                    scaleData: res.data,  // 存题目
                    isEntryView: false,   // 关大门
                    showScaleView: true,  // 开量表页
                    showChatView: false,  // 关对话页
                    answers: {},          // 重置答案
                    reportData: null,     // 重置报告
                    currentQuestionIndex: 0 // 🔥 重置为第1题
                })
            } else {
                wx.showToast({ title: '获取失败', icon: 'none' })
            }
        },
        fail: (e) => {
            wx.hideLoading()
            console.error("请求失败", e)
            wx.showToast({ title: '连接服务器失败', icon: 'none' })
        }
    })
  },

  // 2. 点击“对话模式” (绿色)
  onTapModeDialogue() {
    this.setData({ 
        isEntryView: false,
        showScaleView: false, // 确保关闭量表
        showChatView: false   // 确保显示 Dashboard
    })
  },

  // 左上角返回
  onTapBackToEntry() {
    // 如果在量表模式下点击返回，确认是否退出
    if (this.data.showScaleView) {
        wx.showModal({
            title: '提示',
            content: '确定要退出评估吗？当前进度将丢失。',
            success: (res) => {
                if (res.confirm) {
                    this.setData({ 
                        isEntryView: true, 
                        showScaleView: false,
                        showChatView: false
                    })
                }
            }
        })
    } else {
        // 对话模式直接返回
        this.setData({ 
            isEntryView: true, 
            showScaleView: false,
            showChatView: false
        })
    }
  },

  // ==================== 🔥 3. 量表单题流交互逻辑 (核心修改) ====================

  // 用户点击选项 (选A/B/C) -> 自动下一题
  onTapOption(e) {
      const { qid, score } = e.currentTarget.dataset;
      // 更新答案列表
      const newAnswers = { ...this.data.answers, [qid]: score };
      this.setData({ answers: newAnswers });

      // 🔥 延迟 200ms 为了让用户看到点击效果，然后跳下一题
      setTimeout(() => {
          this.nextQuestion();
      }, 200);
  },

  // 点击“上一题”
  onTapPrevQuestion() {
      if (this.data.currentQuestionIndex > 0) {
          this.setData({ currentQuestionIndex: this.data.currentQuestionIndex - 1 });
      }
  },

  // 点击“跳过本题”
  onTapSkipQuestion() {
      // 跳过默认为 0分，或者您可以根据需求设为 null
      const currentQ = this.data.scaleData.questions[this.data.currentQuestionIndex];
      const newAnswers = { ...this.data.answers, [currentQ.id]: 0 };
      this.setData({ answers: newAnswers });
      this.nextQuestion();
  },

  // 核心：切题逻辑
  nextQuestion() {
      const nextIndex = this.data.currentQuestionIndex + 1;
      const total = this.data.scaleData.questions.length;

      if (nextIndex < total) {
          // 还有题，切到下一题
          this.setData({ currentQuestionIndex: nextIndex });
      } else {
          // 没题了，提交！
          this.onSubmitScale();
      }
  },

  // 提交并计算分数
  onSubmitScale() {
    if (!this.data.scaleData) return;
    const answers = this.data.answers;
    
    // 1. 检查是否做完
    if (Object.keys(answers).length < this.data.scaleData.questions.length) {
        wx.showToast({ title: '请先完成所有题目', icon: 'none' });
        return;
    }

    // 2. 本地算分
    let total = 0;
    for (let key in answers) { total += answers[key]; }

    // 3. 生成建议
    let suggestion = "";
    if (total >= 24) { suggestion = "您的营养状况良好。建议保持当前的饮食和生活习惯。"; } 
    else if (total >= 17) { suggestion = "您存在营养不良的风险。建议咨询医生或营养师，适当补充营养。"; } 
    else { suggestion = "您存在确定的营养不良。请尽快就医进行全面营养干预。"; }

    // 4. 先弹窗显示“生成中...”
    const tempReport = {
        patient_info: { name: "生成中..." },
        total_score: total,
        summary: suggestion
    };
    
    this.setData({ 
        reportData: tempReport,
        showReportModal: true,
        hasFiles: false // 先隐藏下载按钮
    });

    wx.showLoading({ title: '正在生成报告...' });

    // 5. 🔥 发送给后端生成 Excel
    wx.request({
        url: `http://${YOUR_PC_IP}:8000/api/submit_scale`,
        method: 'POST',
        data: {
            answers: answers,
            total_score: total,
            summary: suggestion
        },
        success: (res) => {
            wx.hideLoading();
            if (res.data.status === 'success') {
                // 6. 成功！保存文件名，显示下载按钮
                this.setData({
                    'reportData.patient_info.name': '自测用户', // 更新名字
                    reportFilename: res.data.report_url,        // 存下文件名
                    hasFiles: true                              // 显示下载按钮！
                });
            } else {
                wx.showToast({ title: '报告生成失败', icon: 'none' });
            }
        },
        fail: (e) => {
            wx.hideLoading();
            console.error(e);
            wx.showToast({ title: '连接服务器失败', icon: 'none' });
        }
    });
  },

  // ==================== 4. 对话交互 ====================

  // 主按钮分流逻辑
  onTapMainBtn() {
    if (this.data.status === 1) {
        // 如果正在评估，只切换界面
        this.setData({ 
            showChatView: true,
            scrollId: 'msg-' + (this.data.messages.length - 1) // 切回时滚到底
        });
    } else {
        // 否则执行开始流程
        this.startAssessment();
    }
  },

  // 关闭聊天 (仅隐藏，不断开)
  onTapCloseChat() {
      this.setData({ showChatView: false });
  },

  // 开始评估
  startAssessment() {
    if (this.data.status === 1) return; 
    
    // 重置状态
    this._isPlayingLoop = false;
    this._lastPlayEndTime = 0;
    this.audioQueue = [];
    if (this._watchdogTimer) clearTimeout(this._watchdogTimer);
    this._lastScrollTime = 0;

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
      isPaused: false,

      // --- 界面切换 ---
      showChatView: true,
      scrollId: ''
    })

    const system = wx.getSystemInfoSync();
    if (system.platform !== 'devtools') {
      wx.setInnerAudioOption({
        obeyMuteSwitch: false, mixWithOther: false, sessionCategory: 'playAndRecord',
        fail: (e) => console.error('音频配置失败', e)
      })
    }
    
    if (this.audioCtx && this.audioCtx.state === 'suspended') { this.audioCtx.resume() }

    this.connectServer()
  },

  // 暂停逻辑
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

  // 为了兼容之前的代码，保留这个空壳
  onTapStopAndExit() { this.finishAssessment(); },

  onTapViewChat() { 
      if (this.data.messages.length > 0) {
          this.setData({ showChatModal: true }) 
      } else {
          wx.showToast({ title: '暂无记录', icon: 'none' })
      }
  },
  
  // 对话模式和选择模式都可以看报告
  onTapViewReport() { 
      if (this.data.reportData || this.data.hasFiles) {
          this.setData({ showReportModal: true }) 
      } else {
          wx.showToast({ title: '暂无报告', icon: 'none' })
      }
  },
  
  // 🔥 修改：关闭报告 -> 判断是否需要回大门
  closeModal() { 
      // 如果是在做题模式下关闭了报告，说明流程结束，回到大门
      if (this.data.showScaleView && this.data.showReportModal) {
          this.setData({ 
              showReportModal: false, 
              showChatModal: false,
              showScaleView: false, // 关掉题目页
              isEntryView: true     // 回大门！
          })
      } else {
          // 对话模式下的普通关闭
          this.setData({ showChatModal: false, showReportModal: false })
      }
  },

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
                            fail: (e) => { wx.hideLoading(); wx.showModal({ title: '无法预览', content: '请尝试“用其他应用打开”', showCancel: false }); }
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

  // ==================== 5. 网络通信 (防聋版) ====================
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
      
      // 滚动节流优化
      const now = Date.now();
      const updateData = { messages: list };
      if (now - this._lastScrollTime > 500) {
          updateData.scrollId = 'msg-' + (list.length - 1)
          this._lastScrollTime = now;
      }
      this.setData(updateData)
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

  // ==================== 6. 录音逻辑 (智能锁) ====================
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

  // ==================== 7. 播放逻辑 (看门狗防死锁) ====================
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

  // 封装一个安全的播放触发器
  _safePlayNext() {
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

    // 计算时长 + 缓冲
    const duration = audioBuffer.duration || (chunk.byteLength / 2 / PLAYER_SAMPLE_RATE);
    const timeoutMs = Math.max(duration * 1000 + 1000, 1500);

    // 🐕 启动看门狗
    this._watchdogTimer = setTimeout(() => {
        console.warn(`🐕 Watchdog`);
        this._safePlayNext();
    }, timeoutMs);

    const source = this.audioCtx.createBufferSource()
    source.buffer = audioBuffer
    source.connect(this.audioCtx.destination)
    
    source.onended = () => {
        this._safePlayNext();
    }
    
    source.onerror = (e) => {
        console.error("播放出错", e);
        this._safePlayNext();
    }
    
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
    this.setData({ 
        status: 2, 
        statusText: '评估已完成', 
        btnStartClass: 'btn-green', 
        isPaused: false,
        showChatView: false // 结束时自动关掉全屏
    })
    wx.showToast({ title: '评估完成', icon: 'success' })
  }
})