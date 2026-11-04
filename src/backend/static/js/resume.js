/**
 * 简历优化 — 前端交互逻辑
 * 上传简历、渲染AI分析结果、历史记录管理
 */
(function () {
    'use strict';

    var currentResumeId = null;

    // ===== DOM 元素 =====
    var dropZone = document.getElementById('drop-zone');
    var fileInput = document.getElementById('file-input');
    var uploadProgress = document.getElementById('upload-progress');
    var progressText = document.getElementById('progress-text');
    var resultSection = document.getElementById('result-section');
    var emptyState = document.getElementById('empty-state');
    var historyList = document.getElementById('history-list');
    var historyCount = document.getElementById('history-count');
    var historyCard = document.getElementById('history-card');

    // ===== 拖拽上传 =====
    dropZone.addEventListener('click', function () { fileInput.click(); });
    dropZone.addEventListener('dragover', function (e) {
        e.preventDefault();
        dropZone.classList.add('drag-over');
    });
    dropZone.addEventListener('dragleave', function () {
        dropZone.classList.remove('drag-over');
    });
    dropZone.addEventListener('drop', function (e) {
        e.preventDefault();
        dropZone.classList.remove('drag-over');
        var files = e.dataTransfer.files;
        if (files.length > 0) handleFile(files[0]);
    });
    fileInput.addEventListener('change', function () {
        if (fileInput.files.length > 0) handleFile(fileInput.files[0]);
    });

    // ===== 文件处理 =====
    function handleFile(file) {
        // 校验文件类型
        var allowed = ['pdf', 'docx', 'doc', 'txt'];
        var ext = file.name.split('.').pop().toLowerCase();
        if (allowed.indexOf(ext) === -1) {
            showToast('不支持的文件格式，请上传 PDF、DOCX 或 TXT 文件', 'error');
            return;
        }
        // 校验大小
        if (file.size > 5 * 1024 * 1024) {
            showToast('文件大小不能超过 5MB', 'error');
            return;
        }
        uploadFile(file);
    }

    async function uploadFile(file) {
        // 显示进度
        dropZone.style.display = 'none';
        uploadProgress.style.display = 'block';
        progressText.textContent = '正在上传并解析文件...';

        var formData = new FormData();
        formData.append('file', file);

        try {
            var resp = await fetch(API_BASE + '/resume/upload', {
                method: 'POST',
                body: formData,
                credentials: 'include'
            });
            var data = await resp.json();
            if (data.code !== 200) throw new Error(data.msg || '上传失败');

            progressText.textContent = 'AI 正在分析您的简历...';

            // 短暂延迟让用户看到分析中状态
            await sleep(600);

            // 渲染结果
            currentResumeId = data.data.id;
            renderResult(data.data);
            showToast('简历分析完成！', 'success');

            // 刷新历史列表
            loadHistory();

        } catch (err) {
            showToast(err.message || '上传失败，请重试', 'error');
        } finally {
            uploadProgress.style.display = 'none';
            dropZone.style.display = 'block';
        }
    }

    // ===== 结果渲染 =====
    function renderResult(item) {
        resultSection.style.display = 'block';
        emptyState.style.display = 'none';

        var result = item.analysis_result;
        if (!result) {
            resultSection.style.display = 'none';
            return;
        }

        // 评分圆环
        var score = result.overall_score || item.score || 0;
        var circumference = 2 * Math.PI * 78; // ~490
        var dashOffset = circumference - (circumference * score / 100);
        var scoreCircle = document.getElementById('score-circle');
        scoreCircle.setAttribute('stroke-dasharray', (circumference * score / 100) + ' ' + circumference);
        // 颜色随分数变化
        var scoreColor = score >= 80 ? '#16A34A' : score >= 60 ? '#F97316' : '#DC2626';
        scoreCircle.setAttribute('stroke', scoreColor);
        document.getElementById('score-value').textContent = score;
        document.getElementById('score-value').style.color = scoreColor;
        document.getElementById('score-source').textContent = result.source || '';

        // 摘要
        document.getElementById('result-summary').textContent = result.summary || '';
        document.getElementById('result-meta').textContent =
            '分析时间: ' + (item.updated_at || item.created_at || '') +
            ' | 文件名: ' + (item.original_filename || '') +
            ' | 来源: ' + (result.source || '');

        // 分段评分
        renderSectionScores(result.section_scores || {});

        // 优点
        var strengthsList = document.getElementById('strengths-list');
        strengthsList.innerHTML = '';
        (result.strengths || []).forEach(function (s) {
            var li = document.createElement('li');
            li.textContent = s;
            strengthsList.appendChild(li);
        });
        if (!result.strengths || result.strengths.length === 0) {
            strengthsList.innerHTML = '<li style="color:var(--text-muted)">暂无</li>';
        }

        // 不足
        var weaknessesList = document.getElementById('weaknesses-list');
        weaknessesList.innerHTML = '';
        (result.weaknesses || []).forEach(function (w) {
            var li = document.createElement('li');
            li.textContent = w;
            weaknessesList.appendChild(li);
        });
        if (!result.weaknesses || result.weaknesses.length === 0) {
            weaknessesList.innerHTML = '<li style="color:var(--text-muted)">暂无</li>';
        }

        // 建议
        var suggestionsList = document.getElementById('suggestions-list');
        suggestionsList.innerHTML = '';
        (result.suggestions || []).forEach(function (sug, idx) {
            var card = document.createElement('div');
            card.className = 'suggestion-card';
            var priorityTag = '';
            if (sug.priority === '高') {
                priorityTag = '<span class="tag tag-red">高优先级</span>';
            } else if (sug.priority === '中') {
                priorityTag = '<span class="tag tag-orange">中优先级</span>';
            } else {
                priorityTag = '<span class="tag tag-gray">低优先级</span>';
            }
            var categoryTag = '<span class="tag tag-blue">' + (sug.category || '其他') + '</span>';
            var exampleHtml = '';
            if (sug.example) {
                exampleHtml = '<div class="sug-example" id="sug-example-' + idx + '"><strong>示例：</strong>' + escapeHtml(sug.example) + '</div>';
            }
            card.innerHTML =
                '<div class="sug-header">' +
                    '<div style="display:flex;align-items:center;gap:8px;">' +
                        '<span class="sug-title">' + escapeHtml(sug.title || '') + '</span>' +
                        categoryTag + priorityTag +
                    '</div>' +
                    (sug.example ? '<button class="btn btn-sm btn-secondary" onclick="document.getElementById(\'sug-example-' + idx + '\').style.display=' +
                     '(document.getElementById(\'sug-example-' + idx + '\').style.display===\'block\'?\'none\':\'block\')">查看示例</button>' : '') +
                '</div>' +
                '<div class="sug-desc">' + escapeHtml(sug.description || '') + '</div>' +
                exampleHtml;
            suggestionsList.appendChild(card);
        });
        if (!result.suggestions || result.suggestions.length === 0) {
            suggestionsList.innerHTML = '<p style="color:var(--text-muted);font-size:0.88rem;">暂无具体建议</p>';
        }

        // 格式问题
        var formatDiv = document.getElementById('format-issues');
        formatDiv.innerHTML = '';
        (result.format_issues || []).forEach(function (f) {
            var p = document.createElement('p');
            p.style.cssText = 'padding:6px 0;font-size:0.86rem;color:var(--text-body);border-bottom:1px solid var(--border-light);';
            p.textContent = '[WARN] ' + f;
            formatDiv.appendChild(p);
        });
        if (!result.format_issues || result.format_issues.length === 0) {
            formatDiv.innerHTML = '<p style="color:var(--text-muted);font-size:0.86rem;">[OK] 未发现明显格式问题</p>';
        }

        // 关键词
        var kwDiv = document.getElementById('keyword-optimization');
        kwDiv.innerHTML = '';
        var kw = result.keyword_optimization || {};
        if (kw.missing_keywords && kw.missing_keywords.length > 0) {
            kwDiv.innerHTML += '<div style="margin-bottom:10px;"><strong style="font-size:0.84rem;color:var(--danger);">缺失的关键词：</strong>' +
                kw.missing_keywords.map(function (k) { return '<span class="tag tag-red" style="margin:2px;">' + escapeHtml(k) + '</span>'; }).join('') + '</div>';
        }
        if (kw.overused_words && kw.overused_words.length > 0) {
            kwDiv.innerHTML += '<div style="margin-bottom:10px;"><strong style="font-size:0.84rem;color:var(--text-secondary);">过度使用的词：</strong>' +
                kw.overused_words.map(function (k) { return '<span class="tag tag-gray" style="margin:2px;">' + escapeHtml(k) + '</span>'; }).join('') + '</div>';
        }
        if (kw.advice) {
            kwDiv.innerHTML += '<p style="font-size:0.84rem;color:var(--text-body);line-height:1.7;margin-top:8px;">[Tip] ' + escapeHtml(kw.advice) + '</p>';
        }
        if (!kw.advice && (!kw.missing_keywords || kw.missing_keywords.length === 0)) {
            kwDiv.innerHTML = '<p style="color:var(--text-muted);font-size:0.86rem;">暂无关键词建议</p>';
        }

        // 结构
        document.getElementById('structure-advice').textContent = result.structure_advice || '暂无结构建议';

        // 改写示例
        renderRewriteExamples(result.rewrite_examples || []);

        // 行业建议
        document.getElementById('industry-advice').textContent = result.industry_advice || '暂无行业建议';

        // 滚动到结果区
        resultSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    // ===== 分段评分渲染 =====
    function renderSectionScores(sectionScores) {
        var container = document.getElementById('section-scores');
        container.innerHTML = '';
        var keys = Object.keys(sectionScores);
        if (keys.length === 0) {
            container.innerHTML = '<p style="color:var(--text-muted);font-size:0.86rem;">暂无评分数据</p>';
            return;
        }
        keys.forEach(function (key) {
            var val = sectionScores[key] || 0;
            var color = val >= 80 ? '#16A34A' : val >= 60 ? '#F97316' : '#DC2626';
            var level = val >= 80 ? '优秀' : val >= 60 ? '一般' : '需提升';
            var item = document.createElement('div');
            item.className = 'section-score-item';
            item.innerHTML =
                '<div style="font-size:0.78rem;color:var(--text-secondary);margin-bottom:2px;">' + escapeHtml(key) + '</div>' +
                '<div style="font-size:1.5rem;font-weight:700;color:' + color + ';">' + val + '</div>' +
                '<div style="font-size:0.7rem;color:' + color + ';">' + level + '</div>' +
                '<div class="section-score-bar"><div class="section-score-fill" style="width:' + val + '%;background:' + color + ';"></div></div>';
            container.appendChild(item);
        });
    }

    // ===== 改写示例渲染 =====
    function renderRewriteExamples(examples) {
        var container = document.getElementById('rewrite-examples');
        container.innerHTML = '';
        if (!examples || examples.length === 0) {
            container.innerHTML = '<p style="color:var(--text-muted);font-size:0.86rem;">暂无改写示例</p>';
            return;
        }
        examples.forEach(function (ex, idx) {
            var block = document.createElement('div');
            block.className = 'rewrite-block';
            block.innerHTML =
                '<div class="rw-header">[Doc] ' + escapeHtml(ex.section || '改写示例 ' + (idx + 1)) + '</div>' +
                '<div class="rw-body">' +
                    '<div class="rw-row">' +
                        '<div class="rw-original">' +
                            '<div class="rw-label">[ERR] 修改前</div>' +
                            '<div class="rw-text">' + escapeHtml(ex.original || '') + '</div>' +
                        '</div>' +
                        '<div class="rw-rewritten">' +
                            '<div class="rw-label">[OK] 修改后</div>' +
                            '<div class="rw-text">' + escapeHtml(ex.rewritten || '') + '</div>' +
                        '</div>' +
                    '</div>' +
                    (ex.why_better ? '<div class="rw-why">[Tip] <strong>为什么更好：</strong>' + escapeHtml(ex.why_better) + '</div>' : '') +
                '</div>';
            container.appendChild(block);
        });
    }

    // ===== 历史记录 =====
    async function loadHistory() {
        try {
            var data = await api.get('/resume/list', { limit: 20 });
            var items = data.items || [];
            historyCount.textContent = '共 ' + (data.total || 0) + ' 条记录';

            historyList.innerHTML = '';
            if (items.length === 0) {
                historyList.innerHTML = '<div style="text-align:center;padding:24px;color:var(--text-muted);">暂无记录</div>';
                return;
            }

            items.forEach(function (item) {
                var div = document.createElement('div');
                div.className = 'history-item';
                if (item.id === currentResumeId) div.classList.add('active');

                var scoreLevel = (item.score || 0) >= 80 ? 'high' : (item.score || 0) >= 60 ? 'mid' : 'low';
                var iconMap = { pdf: '<i data-lucide="file-text"></i>', docx: '<i data-lucide="file-text"></i>', doc: '<i data-lucide="file-text"></i>', txt: '<i data-lucide="file-text"></i>' };
                var icon = '<i data-lucide="file-text"></i>';

                div.innerHTML =
                    '<div class="hi-left">' +
                        '<span class="hi-icon">' + icon + '</span>' +
                        '<div>' +
                            '<div class="hi-name">' + escapeHtml(item.original_filename || '未知文件') + '</div>' +
                            '<div class="hi-meta">' + (item.created_at || '') + ' · ' + (item.file_type || '').toUpperCase() + '</div>' +
                        '</div>' +
                    '</div>' +
                    '<div style="display:flex;align-items:center;gap:12px;">' +
                        '<span class="hi-score ' + scoreLevel + '">' + (item.score || '--') + '分</span>' +
                        '<button class="btn btn-sm btn-danger" onclick="event.stopPropagation();deleteResume(' + item.id + ')" title="删除"><i data-lucide="trash-2"></i></button>' +
                    '</div>';

                div.addEventListener('click', function () {
                    loadDetail(item.id);
                });
                historyList.appendChild(div);
            });
        } catch (err) {
            console.error('Load history error:', err);
        }
    }

    async function loadDetail(id) {
        try {
            var item = await api.get('/resume/detail/' + id);
            currentResumeId = id;
            renderResult(item);
            // 高亮当前项
            document.querySelectorAll('.history-item').forEach(function (el) { el.classList.remove('active'); });
            document.querySelectorAll('.history-item').forEach(function (el) {
                if (el.querySelector('.hi-name') && el.querySelector('.hi-name').textContent === (item.original_filename || '')) {
                    el.classList.add('active');
                }
            });
            loadHistory(); // 刷新高亮
            window.scrollTo({ top: 0, behavior: 'smooth' });
        } catch (err) {
            showToast('加载详情失败: ' + (err.message || '未知错误'), 'error');
        }
    }

    window.deleteResume = async function (id) {
        if (!confirm('确定要删除这条简历记录吗？此操作不可撤销。')) return;
        try {
            var resp = await fetch(API_BASE + '/resume/delete/' + id, { method: 'DELETE', credentials: 'include' });
            var data = await resp.json();
            if (data.code !== 200) throw new Error(data.msg || '删除失败');
            showToast('删除成功', 'success');
            if (currentResumeId === id) {
                currentResumeId = null;
                resultSection.style.display = 'none';
                emptyState.style.display = 'block';
            }
            loadHistory();
        } catch (err) {
            showToast('删除失败: ' + (err.message || '未知错误'), 'error');
        }
    };

    // ===== 工具函数 =====
    function escapeHtml(str) {
        if (!str) return '';
        var div = document.createElement('div');
        div.textContent = str;
        return div.innerHTML;
    }

    function sleep(ms) {
        return new Promise(function (resolve) { setTimeout(resolve, ms); });
    }

    // ===== 初始化 =====
    window.addEventListener('load', async function () {
        var user = await checkAuth();
        if (!user) return;

        await loadHistory();

        // 如果有历史记录但无当前结果，隐藏空状态卡片
        // 始终显示空状态提示用户上传
    });
})();
