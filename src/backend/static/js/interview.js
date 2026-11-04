/**
 * AI模拟视频面试 — 前端核心逻辑
 * 状态机: IDLE → SETUP → CONNECTING → ACTIVE → EVALUATING → DONE
 * 使用 IIFE 模式（与 resume.js 一致）
 */
(function () {
'use strict';

// ===================== 工具函数 =====================
function escapeHtml(str) {
    if (!str) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#x27;');
}

// ===================== 全局状态 =====================
var APP = {
    state: 'IDLE',        // IDLE | SETUP | CONNECTING | ACTIVE | EVALUATING | DONE
    sessionId: null,
    ws: null,
    wsToken: null,
    stream: null,         // MediaStream
    audioCtx: null,       // AudioContext
    analyser: null,       // AnalyserNode
    recognition: null,    // SpeechRecognition
    isSpeaking: false,
    currentAnswer: '',
    totalQuestions: 8,
    currentQuestionNum: 0,
    faceAnalysisTimer: null,
    voiceAnalysisTimer: null,
    voiceFeatures: [],
    lastPitchData: [],
    transcript: [],
    hasCamera: false,
    hasMic: false,
};

// ===================== 初始化 =====================
async function init() {
    var user = await checkAuth();
    if (!user) return;

    // 加载行业选择
    try {
        var inds = await api.get('/interview/config');
        if (inds && inds.difficulties) {
            // 行业下拉
            var isel = document.getElementById('setup-industry');
            (inds.industries || []).forEach(function(c) {
                isel.innerHTML += '<option value="' + c + '">' + c + '</option>';
            });
        }
    } catch (e) { console.log('Config load:', e); }

    loadHistory();
}

// ===================== 历史记录 =====================
async function loadHistory() {
    try {
        var data = await api.get('/interview/list', {page: 1, limit: 20});
        var items = data.items || [];
        var tbody = document.getElementById('history-table');
        if (!items.length) {
            tbody.innerHTML = '<tr><td colspan="8" style="text-align:center;padding:20px;color:var(--text-muted)">暂无面试记录</td></tr>';
            return;
        }
        tbody.innerHTML = items.map(function(h) {
            var statusMap = {pending: '待开始', in_progress: '进行中', completed: '已完成', aborted: '已中断'};
            var scoreClass = h.overall_score >= 80 ? 'tag-green' : h.overall_score >= 60 ? 'tag-orange' : 'tag-red';
            var mins = Math.floor((h.duration_seconds || 0) / 60);
            var secs = (h.duration_seconds || 0) % 60;
            return '<tr>' +
                '<td>' + escapeHtml(h.position || '--') + '</td>' +
                '<td><span class="tag tag-purple">' + escapeHtml(h.industry || '--') + '</span></td>' +
                '<td><span class="tag tag-gray">' + escapeHtml(h.difficulty || 'medium') + '</span></td>' +
                '<td>' + (statusMap[h.status] || h.status) + '</td>' +
                '<td><span class="tag ' + scoreClass + '">' + (h.overall_score != null ? h.overall_score + '分' : '--') + '</span></td>' +
                '<td>' + mins + '分' + secs + '秒</td>' +
                '<td style="font-size:0.78rem">' + (h.created_at || '').substring(0, 10) + '</td>' +
                '<td><button class="btn btn-sm btn-secondary" onclick="viewSession(' + h.id + ')">查看</button> ' +
                '<button class="btn btn-sm btn-danger" onclick="deleteSession(' + h.id + ')">删除</button></td>' +
                '</tr>';
        }).join('');
    } catch (e) {
        document.getElementById('history-table').innerHTML =
            '<tr><td colspan="8" style="text-align:center;padding:20px;color:#DC2626">加载失败: ' + e.message + '</td></tr>';
    }
}

window.viewSession = async function(id) {
    try {
        var data = await api.get('/interview/detail/' + id);
        data = data || {};
        showResults(data);
    } catch (e) {
        showToast('加载面试详情失败: ' + e.message, 'error');
    }
};

window.deleteSession = async function(id) {
    if (!confirm('确定删除该面试记录？')) return;
    try {
        await api.post('/interview/delete/' + id);
        showToast('删除成功', 'success');
        loadHistory();
    } catch (e) {
        showToast('删除失败: ' + e.message, 'error');
    }
};

// ===================== 开始面试 =====================
window.startInterview = async function() {
    // 防止重复点击
    if (APP.state !== 'IDLE') { showToast('面试正在准备中，请稍候', 'info'); return; }
    APP.state = 'SETUP';

    var position = document.getElementById('setup-position').value.trim();
    if (!position) { showToast('请填写应聘岗位', 'error'); APP.state = 'IDLE'; return; }

    var industry = document.getElementById('setup-industry').value;
    var difficulty = document.getElementById('setup-difficulty').value;

    // 创建面试会话
    try {
        var data = await api.post('/interview/create', {
            position: position, industry: industry, difficulty: difficulty
        });
        APP.sessionId = data.id;
    } catch (e) {
        showToast('创建面试失败: ' + e.message, 'error');
        return;
    }

    // 获取 WebSocket token
    try {
        var wsData = await api.get('/interview/ws-token/' + APP.sessionId);
        APP.wsToken = wsData.token;
    } catch (e) {
        showToast('获取连接凭证失败: ' + e.message, 'error');
        return;
    }

    // 切换UI
    document.getElementById('setup-panel').style.display = 'none';
    document.getElementById('interview-panel').style.display = 'block';
    APP.state = 'SETUP';

    // 初始化摄像头和麦克风
    try {
        await initMedia();
    } catch (e) {
        console.error('Media init failed:', e);
        showToast('摄像头/麦克风初始化失败: ' + (e.message || '未知错误'), 'error');
        // 即使媒体失败，仍可继续纯文本面试
    }

    // 连接 WebSocket
    connectWebSocket();
};

// ===================== 媒体初始化 =====================
async function initMedia() {
    var constraints = { video: { width: 640, height: 480, facingMode: 'user' }, audio: true };

    try {
        APP.stream = await navigator.mediaDevices.getUserMedia(constraints);
    } catch (e) {
        console.warn('getUserMedia failed:', e);
        // 尝试仅音频
        try {
            APP.stream = await navigator.mediaDevices.getUserMedia({ video: false, audio: true });
            APP.hasCamera = false;
            APP.hasMic = true;
        } catch (e2) {
            // 尝试仅视频
            try {
                APP.stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
                APP.hasCamera = true;
                APP.hasMic = false;
            } catch (e3) {
                APP.hasCamera = false;
                APP.hasMic = false;
            }
        }
    }

    // 检查轨道（stream 为 null 时所有 fallback 均失败）
    if (!APP.stream) {
        APP.hasCamera = false;
        APP.hasMic = false;
        document.getElementById('no-camera-msg').style.display = 'flex';
        document.getElementById('webcam-video').style.display = 'none';
        document.getElementById('mic-status').textContent = '不可用';
        showToast('摄像头和麦克风均不可用，请检查设备权限', 'error');
        return;
    }
    var videoTracks = APP.stream.getVideoTracks();
    var audioTracks = APP.stream.getAudioTracks();
    APP.hasCamera = videoTracks.length > 0;
    APP.hasMic = audioTracks.length > 0;

    if (APP.hasCamera) {
        var video = document.getElementById('webcam-video');
        video.srcObject = APP.stream;
        document.getElementById('no-camera-msg').style.display = 'none';
        document.getElementById('overlay-canvas').style.display = 'block';
    } else {
        document.getElementById('no-camera-msg').style.display = 'flex';
        document.getElementById('webcam-video').style.display = 'none';
    }

    if (APP.hasMic) {
        document.getElementById('mic-status').textContent = '就绪';
        document.getElementById('btn-speak-toggle').style.display = 'inline-flex';
        initAudioContext();
        initSpeechRecognition();
    } else {
        document.getElementById('mic-status').textContent = '未检测到';
        document.getElementById('text-fallback').classList.add('show');
        showToast('未检测到麦克风，使用文字输入模式', 'info');
    }
}

function initAudioContext() {
    try {
        APP.audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        var source = APP.audioCtx.createMediaStreamSource(APP.stream);
        APP.analyser = APP.audioCtx.createAnalyser();
        APP.analyser.fftSize = 2048;
        APP.analyser.smoothingTimeConstant = 0.8;
        source.connect(APP.analyser);
    } catch (e) {
        console.warn('AudioContext init failed:', e);
    }
}

function initSpeechRecognition() {
    var SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
        showToast('浏览器不支持语音识别，使用文字输入模式', 'info');
        document.getElementById('text-fallback').classList.add('show');
        return;
    }

    APP.recognition = new SpeechRecognition();
    APP.recognition.lang = 'zh-CN';
    APP.recognition.interimResults = true;
    APP.recognition.continuous = true;
    APP.recognition.maxAlternatives = 1;

    APP.recognition.onresult = function(event) {
        var transcript = '';
        for (var i = event.resultIndex; i < event.results.length; i++) {
            transcript += event.results[i][0].transcript;
        }
        APP.currentAnswer = transcript;
        document.getElementById('answer-text').textContent = transcript || '...';
        document.getElementById('btn-submit-answer').disabled = !transcript.trim();
    };

    APP.recognition.onerror = function(event) {
        console.warn('Speech recognition error:', event.error);
        if (event.error === 'not-allowed') {
            showToast('麦克风权限被拒绝', 'error');
            document.getElementById('text-fallback').classList.add('show');
        }
        // 任何错误后停止自动重启，防止无限循环
        APP.isSpeaking = false;
        document.getElementById('recording-indicator').style.display = 'none';
    };

    APP.recognition.onend = function() {
        if (APP.isSpeaking && APP.state === 'ACTIVE') {
            // 自动重启（continuous模式下通常不会结束）
            try { APP.recognition.start(); } catch (e) {}
        }
    };
}

// ===================== WebSocket =====================
function connectWebSocket() {
    APP.state = 'CONNECTING';
    var proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    // 使用页面同源地址，避免端口硬编码导致连接失败
    var host = window.location.host;
    var url = proto + '//' + host + '/ws/interview/' + APP.sessionId + '/?token=' + APP.wsToken;

    // 关闭已有连接，防止连接泄漏
    if (APP.ws) {
        APP.ws.onclose = null;
        APP.ws.close();
        APP.ws = null;
    }

    APP.ws = new WebSocket(url);

    APP.ws.onopen = function() {
        console.log('WebSocket connected');
        APP.state = 'ACTIVE';
        // 清除可能存在的超时定时器
        if (APP._endTimeout) { clearTimeout(APP._endTimeout); APP._endTimeout = null; }
        // 发送开始信号
        APP.ws.send(JSON.stringify({
            type: 'start_session',
            data: {
                position: document.getElementById('setup-position').value.trim(),
                industry: document.getElementById('setup-industry').value,
                difficulty: document.getElementById('setup-difficulty').value,
            }
        }));
    };

    APP.ws.onmessage = function(event) {
        var msg = JSON.parse(event.data);
        handleMessage(msg);
    };

    APP.ws.onerror = function(err) {
        console.error('WebSocket error:', err);
        var hint = '请确认服务器已通过 Daphne 启动（非 runserver），WebSocket 端口与页面一致';
        showToast('连接异常 — ' + hint, 'error');
    };

    APP.ws.onclose = function(event) {
        console.log('WebSocket closed:', event.code, event.reason);
        if (event.code === 4001) {
            showToast('身份验证失败，请刷新页面重试', 'error');
        } else if (event.code === 4004) {
            showToast('面试会话不存在', 'error');
        } else if (APP.state === 'ACTIVE') {
            showToast('连接已断开 (code: ' + event.code + ')', 'error');
        }
        // 更新状态并停止采集
        if (APP.state === 'ACTIVE' || APP.state === 'CONNECTING') {
            APP.state = 'DONE';
        }
        stopListening();
    };
}

function handleMessage(msg) {
    var type = msg.type;
    var data = msg.data || {};

    // 收到任何结束相关消息时清除超时（包括 evaluating 确认后端已接收）
    if (type === 'evaluating' || type === 'evaluation_complete' || type === 'session_aborted' || type === 'session_ended') {
        if (APP._endTimeout) { clearTimeout(APP._endTimeout); APP._endTimeout = null; }
        // 仅 terminal 消息关闭 WebSocket，evaluating 时需保持连接接收后续结果
        if (type !== 'evaluating' && APP.ws && APP.ws.readyState === WebSocket.OPEN) {
            APP.ws.close();
            APP.ws = null;
        }
    }

    // 状态守卫：面试已结束后忽略非终端消息，防止隐私泄露
    if (APP.state === 'DONE') return;
    if (APP.state === 'EVALUATING' && type !== 'evaluation_complete' && type !== 'error') return;

    switch (type) {
        case 'session_started':
            APP.totalQuestions = data.total_questions || 8;
            document.getElementById('q-total').textContent = APP.totalQuestions;
            updateProgress(0);
            break;

        case 'question':
            APP.submitting = false;  // 新问题已到，允许提交
            APP.currentQuestionNum = (data.sequence || APP.currentQuestionNum + 1);
            document.getElementById('question-text').textContent = data.text;
            document.getElementById('q-current').textContent = APP.currentQuestionNum;
            updateProgress(APP.currentQuestionNum);
            // 更新题型标签
            var tag = document.getElementById('question-type-tag');
            tag.textContent = ({
                'opening': '开场', 'behavioral': '行为', 'technical': '技术',
                'stress': '压力', 'closing': '收尾', 'follow_up': '追问'
            })[data.type] || data.type;
            tag.className = 'question-type qtype-' + (data.type || 'follow_up');

            // 重置回答区
            document.getElementById('answer-text').textContent = 'AI面试官正在提问...';
            document.getElementById('btn-submit-answer').disabled = true;
            document.getElementById('text-answer-input').value = '';
            APP.currentAnswer = '';

            // 添加对话记录
            APP.transcript.push({role: 'interviewer', content: data.text});
            updateTranscriptLog();

            // TTS 朗读问题，播完后自动开始监听（避免麦克风拾取TTS音频）
            // 最长等待 15 秒防超时，TTS 失败时 1 秒后兜底启动
            var _ttsTimeout = setTimeout(function() { startListening(); }, 15000);
            speakQuestion(data.text, function() {
                clearTimeout(_ttsTimeout);
                startListening();
            });
            break;

        case 'face_analysis':
            updateEmotionDisplay(data);
            break;

        case 'voice_analysis':
            updateVoiceDisplay(data);
            break;

        case 'answer_received':
            APP.submitting = false;  // 服务端确认收到，允许下次提交
            showToast('回答已收到 [OK]', 'success');
            break;

        case 'closing_phase':
            showToast('即将进入收尾阶段', 'info');
            break;

        case 'evaluating':
            // 正在生成评估报告，禁用操作按钮，防止用户误操作
            APP.state = 'EVALUATING';
            stopListening();
            document.getElementById('btn-submit-answer').disabled = true;
            document.getElementById('btn-speak-toggle').style.display = 'none';
            showToast('[Wait] ' + (data.message || '正在生成评估报告...'), 'info');
            document.getElementById('answer-text').textContent = '[Wait] 正在生成综合评估报告，请稍候...';
            break;

        case 'evaluation_complete':
            APP.state = 'EVALUATING';
            stopListening();
            // 直接使用完整数据渲染结果（无需二次API请求）
            document.getElementById('interview-panel').style.display = 'none';
            showResults(data);
            break;

        case 'session_aborted':
            APP.state = 'DONE';
            stopListening();
            showToast('面试已中断', 'info');
            // 返回设置面板
            document.getElementById('interview-panel').style.display = 'none';
            document.getElementById('setup-panel').style.display = 'block';
            loadHistory();
            break;

        case 'session_ended':
            APP.state = 'DONE';
            stopListening();
            showToast(data.message || '面试已结束', 'info');
            // 返回设置面板
            document.getElementById('interview-panel').style.display = 'none';
            document.getElementById('setup-panel').style.display = 'block';
            loadHistory();
            break;

        case 'error':
            APP.submitting = false;  // 出错时允许重试
            showToast('错误: ' + (data.message || '未知'), 'error');
            break;
    }
}

// ===================== TTS =====================
function speakQuestion(text, onDone) {
    if (!('speechSynthesis' in window)) {
        // 浏览器不支持 TTS，直接回调
        if (onDone) onDone();
        return;
    }
    // 先取消任何正在播放的 TTS
    speechSynthesis.cancel();
    var utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = 'zh-CN';
    utterance.rate = 0.9;
    utterance.pitch = 1.0;
    utterance.volume = 1.0;
    var voices = speechSynthesis.getVoices();
    var zhVoice = voices.find(function(v) { return v.lang.startsWith('zh'); });
    if (zhVoice) utterance.voice = zhVoice;

    if (onDone) {
        utterance.onend = onDone;
        utterance.onerror = onDone;
    }
    speechSynthesis.speak(utterance);
}

// ===================== 语音/视频分析循环 =====================
function startListening() {
    // 停止 TTS，防止 AI 播报声被麦克风拾取
    if ('speechSynthesis' in window) {
        speechSynthesis.cancel();
    }
    APP.isSpeaking = true;

    // 启动语音识别
    if (APP.recognition) {
        try { APP.recognition.start(); } catch (e) {}
        document.getElementById('recording-indicator').style.display = 'inline';
    }

    // 每2秒抽一帧发后端
    if (APP.hasCamera) {
        APP.faceAnalysisTimer = setInterval(captureAndSendFrame, 2000);
    }

    // 每3秒提取语音特征发后端
    if (APP.hasMic && APP.analyser) {
        APP.voiceAnalysisTimer = setInterval(extractAndSendVoiceFeatures, 3000);
    }
}

function stopListening() {
    APP.isSpeaking = false;
    if (APP.faceAnalysisTimer) { clearInterval(APP.faceAnalysisTimer); APP.faceAnalysisTimer = null; }
    if (APP.voiceAnalysisTimer) { clearInterval(APP.voiceAnalysisTimer); APP.voiceAnalysisTimer = null; }
    if (APP.recognition) { try { APP.recognition.stop(); } catch (e) {} }
    document.getElementById('recording-indicator').style.display = 'none';
}

// 帧捕获
function captureAndSendFrame() {
    if (!APP.hasCamera || !APP.ws || APP.ws.readyState !== WebSocket.OPEN) return;

    var video = document.getElementById('webcam-video');
    var canvas = document.getElementById('overlay-canvas');
    canvas.width = 320;
    canvas.height = 240;
    var ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, 320, 240);
    var jpegData = canvas.toDataURL('image/jpeg', 0.35);

    APP.ws.send(JSON.stringify({
        type: 'frame',
        data: { image: jpegData }
    }));
}

// 语音特征提取
function extractAndSendVoiceFeatures() {
    if (!APP.analyser || !APP.ws || APP.ws.readyState !== WebSocket.OPEN) return;

    var bufferLength = APP.analyser.fftSize;
    var timeData = new Float32Array(bufferLength);
    var freqData = new Float32Array(bufferLength);
    APP.analyser.getFloatTimeDomainData(timeData);
    APP.analyser.getFloatFrequencyData(freqData);

    // RMS能量（音量）
    var rms = 0;
    for (var i = 0; i < timeData.length; i++) { rms += timeData[i] * timeData[i]; }
    rms = Math.sqrt(rms / timeData.length);

    // 音调估计（自相关法简化）
    var pitch = estimatePitch(timeData, APP.audioCtx.sampleRate);

    // 语速估计（基于RMS变化）
    var wpm = estimateSpeechRate(rms);

    // 停顿检测
    var hesitations = 0;
    if (rms < 0.02) hesitations = 1;

    var features = {
        pitch_mean: pitch || 150,
        pitch_variance: APP.lastPitchData.length > 1 ? calcVariance(APP.lastPitchData) : 30,
        rms_mean: Math.round(rms * 1000) / 1000,
        rms_variance: 0.05,
        speaking_rate_wpm: wpm,
        hesitation_count: hesitations,
        filler_word_count: 0,
    };

    if (pitch) {
        APP.lastPitchData.push(pitch);
        if (APP.lastPitchData.length > 10) APP.lastPitchData.shift();
    }

    APP.ws.send(JSON.stringify({
        type: 'voice_features',
        data: features
    }));
}

function estimatePitch(timeData, sampleRate) {
    // 简化自相关音调估计（降采样优化版）
    // 降采样到 1024 点，减少 4x 计算量
    var dsFactor = timeData.length > 1024 ? Math.floor(timeData.length / 1024) : 1;
    var ds = [];
    for (var i = 0; i < timeData.length; i += dsFactor) {
        ds.push(timeData[i]);
    }
    var dsRate = sampleRate / dsFactor;

    // 语音基频范围 80-350Hz（缩小搜索范围）
    var minLag = Math.floor(dsRate / 350);
    var maxLag = Math.floor(dsRate / 80);
    if (maxLag >= ds.length) maxLag = ds.length - 1;
    if (minLag >= maxLag) return null;

    var bestCorr = -1, bestLag = -1;
    for (var lag = minLag; lag <= maxLag; lag++) {
        var corr = 0;
        for (var i = 0; i < ds.length - lag; i++) {
            corr += ds[i] * ds[i + lag];
        }
        if (corr > bestCorr) { bestCorr = corr; bestLag = lag; }
    }
    if (bestLag <= 0) return null;
    return Math.round(dsRate / bestLag);
}

function estimateSpeechRate(rms) {
    // 基于音量变化粗略估算语速
    APP.lastRmsValues = APP.lastRmsValues || [];
    APP.lastRmsValues.push(rms);
    if (APP.lastRmsValues.length > 20) APP.lastRmsValues.shift();

    // 计算RMS过零点频率 → 反映说话节奏
    var crossings = 0;
    for (var i = 1; i < APP.lastRmsValues.length; i++) {
        var prev = APP.lastRmsValues[i-1];
        var curr = APP.lastRmsValues[i];
        if ((prev < 0.05 && curr >= 0.05) || (prev >= 0.05 && curr < 0.05)) {
            crossings++;
        }
    }
    // 映射到中文语速范围
    return Math.round(120 + crossings * 10);
}

function calcVariance(arr) {
    if (arr.length < 2) return 0;
    var mean = arr.reduce(function(a,b){return a+b;}, 0) / arr.length;
    var variance = arr.reduce(function(a,b){return a + (b-mean)*(b-mean);}, 0) / arr.length;
    return Math.round(variance);
}

// ===================== UI更新 =====================
function updateEmotionDisplay(data) {
    var label = data.emotion_label || data.dominant_emotion || '--';
    document.getElementById('emotion-tag').textContent = getEmotionEmoji(data.dominant_emotion) + ' ' + label;
    document.getElementById('metric-emotion').textContent = label;

    var att = data.attention_score || 0.5;
    document.getElementById('metric-attention').textContent = Math.round(att * 100) + '%';
    var dot = document.getElementById('attention-dot');
    dot.textContent = Math.round(att * 100);
    dot.className = 'attention-indicator ' + (att >= 0.7 ? 'good' : att >= 0.4 ? 'warn' : 'bad');
}

function updateVoiceDisplay(data) {
    var stress = data.stress_indicator || 0.5;
    document.getElementById('metric-stress').textContent = stress < 0.3 ? '低' : stress < 0.6 ? '中' : '高';
    var wpm = data.speaking_rate_wpm;
    if (wpm) document.getElementById('metric-wpm').textContent = wpm;
}

function updateProgress(current) {
    var pct = Math.round((current / APP.totalQuestions) * 100);
    document.getElementById('progress-bar').style.width = pct + '%';
}

function updateTranscriptLog() {
    var container = document.getElementById('transcript-entries');
    var log = document.getElementById('transcript-log');
    if (!APP.transcript.length) return;
    log.style.display = 'block';
    container.innerHTML = APP.transcript.map(function(entry) {
        var roleClass = entry.role === 'interviewer' ? 'interviewer' : 'candidate';
        var roleLabel = entry.role === 'interviewer' ? '[Bot] AI面试官' : '[Mic] 你';
        var excerpt = entry.content || '';
        return '<div class="transcript-entry"><span class="ts-role ' + roleClass + '">' + roleLabel + '</span>: ' +
            escapeHtml(excerpt.length > 80 ? excerpt.substring(0, 80) + '...' : excerpt) + '</div>';
    }).join('');
    log.scrollTop = log.scrollHeight;
}

function getEmotionEmoji(emotion) {
    var map = {
        'neutral': '[Neutral]', 'happy': '[Happy]', 'sad': '[Sad]', 'angry': '[Angry]',
        'surprise': '[Surprise]', 'fear': '[Fear]', 'disgust': '[Disgust]', 'no_face': '[?]'
    };
    return map[emotion] || '[Neutral]';
}

// ===================== 用户操作 =====================
window.submitAnswer = function() {
    if (APP.submitting) return;  // 防重复提交
    var answer = APP.currentAnswer || document.getElementById('text-answer-input').value.trim();
    if (!answer) { showToast('请先回答问题', 'error'); return; }
    APP.submitting = true;

    APP.transcript.push({role: 'candidate', content: answer});
    updateTranscriptLog();

    if (APP.ws && APP.ws.readyState === WebSocket.OPEN) {
        APP.ws.send(JSON.stringify({
            type: 'answer_text',
            data: {
                text: answer,
                voice_features: APP.voiceFeatures[APP.voiceFeatures.length - 1] || {},
            }
        }));
    }

    document.getElementById('answer-text').textContent = 'AI面试官正在分析...';
    document.getElementById('btn-submit-answer').disabled = true;
    document.getElementById('text-answer-input').value = '';
    stopListening();
};

window.toggleSpeaking = function() {
    if (APP.isSpeaking) {
        stopListening();
        document.getElementById('btn-speak-toggle').textContent = '[Mic] 开始语音输入';
    } else {
        startListening();
        document.getElementById('btn-speak-toggle').textContent = '[Pause] 暂停语音输入';
    }
};

window.toggleTextInput = function() {
    var fallback = document.getElementById('text-fallback');
    if (fallback.classList.contains('show')) {
        fallback.classList.remove('show');
        document.getElementById('btn-text-toggle').textContent = '[Keyboard] 文字输入';
    } else {
        fallback.classList.add('show');
        document.getElementById('btn-text-toggle').textContent = '[Mic] 语音输入';
    }
};

window.endInterview = function() {
    if (!confirm('确定结束面试？')) return;

    stopListening();

    if (APP.ws && APP.ws.readyState === WebSocket.OPEN) {
        APP.ws.send(JSON.stringify({type: 'end_session', data: {}}));
        // 设置超时保护：35 秒（对齐后端 25s 评估超时 + 10s 缓冲）
        APP._endTimeout = setTimeout(function() {
            if (APP.state === 'ACTIVE' || APP.state === 'CONNECTING') {
                showToast('评估响应超时，请稍后在历史记录中查看结果', 'warning');
                APP.state = 'DONE';
                document.getElementById('interview-panel').style.display = 'none';
                document.getElementById('setup-panel').style.display = 'block';
                loadHistory();
            }
        }, 35000);
    } else {
        // WS 未连接或已断开，直接返回设置面板
        APP.state = 'DONE';
        document.getElementById('interview-panel').style.display = 'none';
        document.getElementById('setup-panel').style.display = 'block';
        loadHistory();
    }
};

// ===================== 结果展示 =====================
async function loadResults(sessionId) {
    try {
        var data = await api.get('/interview/detail/' + (sessionId || APP.sessionId));
        data = data || {};
        showResults(data);
    } catch (e) {
        showToast('加载结果失败: ' + e.message, 'error');
    }
}

function showResults(data) {
    document.getElementById('setup-panel').style.display = 'none';
    document.getElementById('interview-panel').style.display = 'none';
    document.getElementById('results-panel').style.display = 'block';

    var score = data.overall_score || 0;
    var ring = document.getElementById('result-ring');
    ring.textContent = score;
    ring.className = 'result-score-ring ' + (score >= 85 ? 'excellent' : score >= 70 ? 'good' : score >= 50 ? 'average' : 'poor');

    var sourceLabel = (data.source === 'deepseek_ai') ? 'DeepSeek AI 综合评估' :
                      (data.source === 'heuristic_fallback') ? '规则引擎评估（AI暂不可用）' :
                      (data.source || 'AI 评估');
    document.getElementById('result-overall').textContent = '综合评分: ' + score + ' 分';
    document.getElementById('result-eval-source').textContent = '评估来源: ' + sourceLabel;
    // 面试时长显示
    if (data.duration_seconds) {
        document.getElementById('result-eval-source').textContent += ' | 时长: ' +
            Math.floor(data.duration_seconds / 60) + '分' + (data.duration_seconds % 60) + '秒';
    }

    // 维度分数条
    var dims = data.dimension_scores || {};
    var dimLabels = {
        'stress_tolerance': '抗压能力',
        'communication': '沟通能力',
        'confidence': '自信度',
        'emotional_stability': '情绪稳定性',
        'professional_fit': '专业匹配度',
    };
    var dimColors = ['#2563EB', '#60A5FA', '#F97316', '#8B5CF6', '#22C55E'];
    var dimIcons = { stress_tolerance: '[Shield]', communication: '[Chat]', confidence: '[Strength]', emotional_stability: '[Calm]', professional_fit: '[Target]' };
    var barsHtml = '';
    var idx = 0;
    Object.keys(dimLabels).forEach(function(key) {
        var val = dims[key] || 50;
        barsHtml += '<div class="dim-bar">' +
            '<span class="dim-label">' + (dimIcons[key] || '') + ' ' + dimLabels[key] + '</span>' +
            '<div class="dim-track"><div class="dim-fill" style="width:' + val + '%;background:' + dimColors[idx] + '"></div></div>' +
            '<span class="dim-score">' + val + '</span>' +
            '</div>';
        idx++;
    });
    document.getElementById('dim-bars-container').innerHTML = barsHtml;

    // 评估报告 — 增强版渲染
    var report = data.evaluation_report || {};
    if (typeof report === 'string') {
        try { report = JSON.parse(report); } catch(e) { report = {}; }
    }
    var html = '';

    // 1. 总体评价
    if (report.overall_assessment) {
        html += '<div style="background:linear-gradient(135deg,#EFF6FF,#FFF7ED);padding:16px 20px;border-radius:12px;margin-bottom:16px;border-left:4px solid #2563EB">' +
            '<h4 style="margin:0 0 6px;color:#2563EB">[List] 总体评价</h4>' +
            '<p style="margin:0;line-height:1.8;color:#344054">' + escapeHtml(report.overall_assessment) + '</p></div>';
    }

    // 2. 优点 + 待改进（双列）
    html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px">';
    if (report.strengths && report.strengths.length) {
        html += '<div style="background:#F0FDF4;padding:14px 16px;border-radius:10px">' +
            '<h4 style="margin:0 0 8px;color:#15803D">[OK] 核心优势</h4>' +
            report.strengths.map(function(s){return '<div style="font-size:0.82rem;margin-bottom:4px;color:#166534">• ' + escapeHtml(s) + '</div>';}).join('') + '</div>';
    }
    if (report.weaknesses && report.weaknesses.length) {
        html += '<div style="background:#FFF7ED;padding:14px 16px;border-radius:10px">' +
            '<h4 style="margin:0 0 8px;color:#C2410C">[WARN] 需要提升</h4>' +
            report.weaknesses.map(function(w){return '<div style="font-size:0.82rem;margin-bottom:4px;color:#9A3412">• ' + escapeHtml(w) + '</div>';}).join('') + '</div>';
    }
    html += '</div>';

    // 3. 分级改进计划
    var plan = report.improvement_plan;
    if (plan) {
        html += '<div style="background:#F8FAFC;padding:16px 20px;border-radius:12px;margin-bottom:16px;border:1px solid #E5EAF3">' +
            '<h4 style="margin:0 0 12px;color:#7C3AED">[Trend] 分级改进计划</h4>';

        if (plan.urgent && plan.urgent.length) {
            html += '<div style="margin-bottom:10px"><span style="background:#FEF2F2;color:#B91C1C;padding:2px 10px;border-radius:4px;font-size:0.75rem;font-weight:600">[Red] 紧急</span>' +
                plan.urgent.map(function(u){return '<div style="font-size:0.82rem;margin:4px 0 0 16px;color:#7F1D1D">• ' + escapeHtml(u) + '</div>';}).join('') + '</div>';
        }
        if (plan.short_term && plan.short_term.length) {
            html += '<div style="margin-bottom:10px"><span style="background:#FFFBEB;color:#B45309;padding:2px 10px;border-radius:4px;font-size:0.75rem;font-weight:600">[Yellow] 短期 (1-2周)</span>' +
                plan.short_term.map(function(s){return '<div style="font-size:0.82rem;margin:4px 0 0 16px;color:#92400E">• ' + escapeHtml(s) + '</div>';}).join('') + '</div>';
        }
        if (plan.long_term && plan.long_term.length) {
            html += '<div><span style="background:#EFF6FF;color:#1D4ED8;padding:2px 10px;border-radius:4px;font-size:0.75rem;font-weight:600">[Blue] 长期发展</span>' +
                plan.long_term.map(function(l){return '<div style="font-size:0.82rem;margin:4px 0 0 16px;color:#1E3A5F">• ' + escapeHtml(l) + '</div>';}).join('') + '</div>';
        }
        html += '</div>';
    }

    // 4. 分析详情（三列）
    html += '<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:16px">';
    if (report.expression_analysis) {
        html += '<div style="background:#F5F3FF;padding:12px;border-radius:8px"><b style="font-size:0.78rem;color:#6D28D9">[Happy] 微表情分析</b><p style="font-size:0.78rem;margin:4px 0 0;color:#4C1D95">' + escapeHtml(report.expression_analysis) + '</p></div>';
    }
    if (report.voice_analysis) {
        html += '<div style="background:#F0FDF4;padding:12px;border-radius:8px"><b style="font-size:0.78rem;color:#15803D">[Mic] 语音分析</b><p style="font-size:0.78rem;margin:4px 0 0;color:#14532D">' + escapeHtml(report.voice_analysis) + '</p></div>';
    }
    if (report.content_quality) {
        html += '<div style="background:#EFF6FF;padding:12px;border-radius:8px"><b style="font-size:0.78rem;color:#1D4ED8">[Doc] 内容质量</b><p style="font-size:0.78rem;margin:4px 0 0;color:#1E3A5F">' + escapeHtml(report.content_quality) + '</p></div>';
    }
    html += '</div>';

    // 5. 关键亮点
    var takeaways = report.key_takeaways || (report.strengths ? report.strengths.slice(0, 3) : null);
    if (takeaways && takeaways.length) {
        html += '<div style="background:#FFFBEB;padding:14px 16px;border-radius:10px;margin-bottom:12px;border:1px solid #FDE68A">' +
            '<h4 style="margin:0 0 6px;color:#B45309">[Star] 面试亮点时刻</h4>' +
            takeaways.map(function(t){return '<div style="font-size:0.82rem;color:#92400E">[Sparkle] ' + escapeHtml(t) + '</div>';}).join('') + '</div>';
    }

    // 6. 匹配度
    if (report.suitability_analysis) {
        var suitScore = report.suitability_score || score;
        html += '<div style="background:#EFF6FF;padding:14px 16px;border-radius:10px;border:1px solid #BFDBFE">' +
            '<h4 style="margin:0 0 4px;color:#1D4ED8">[Search] 岗位匹配度: ' + suitScore + '/100</h4>' +
            '<p style="margin:0;font-size:0.85rem;color:#1E3A5F">' + escapeHtml(report.suitability_analysis) + '</p></div>';
    }

    // 兜底建议（老格式兼容）
    if (report.recommendations && report.recommendations.length && !plan) {
        html += '<p style="margin-top:8px"><b>[Tip] 改进建议：</b></p><ul style="font-size:0.85rem">' +
            report.recommendations.map(function(r){return '<li>'+escapeHtml(r)+'</li>';}).join('') + '</ul>';
    }

    document.getElementById('result-report').innerHTML = html || '<p style="color:var(--text-muted);text-align:center">暂无详细报告</p>';

    // 滚动到顶部查看结果
    window.scrollTo({top: 0, behavior: 'smooth'});
    APP.state = 'DONE';
}

window.restartInterview = function() {
    cleanupMedia();
    APP.state = 'IDLE';
    APP.sessionId = null;
    APP.ws = null;
    APP.transcript = [];
    document.getElementById('results-panel').style.display = 'none';
    document.getElementById('setup-panel').style.display = 'block';
    document.getElementById('setup-position').value = '';
    loadHistory();
};

// ===================== 清理 =====================
function cleanupMedia() {
    stopListening();
    if (APP._endTimeout) { clearTimeout(APP._endTimeout); APP._endTimeout = null; }
    if (APP.stream) {
        APP.stream.getTracks().forEach(function(t) { t.stop(); });
        APP.stream = null;
    }
    if (APP.audioCtx) {
        APP.audioCtx.close().catch(function(){});
        APP.audioCtx = null;
    }
    if (APP.ws) {
        APP.ws.close();
        APP.ws = null;
    }
}

window.addEventListener('beforeunload', function() {
    cleanupMedia();
});

window.addEventListener('load', init);
})();
