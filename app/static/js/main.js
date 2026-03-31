// 主应用入口 - 审计工作平台

const API_BASE = '';

// Tab切换
function switchTab(tabName) {
    try {
        // 移除所有tab的active类
        document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
        // 移除所有content的active类
        document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
        
        // 激活当前tab
        const tab = document.querySelector(`.tab[onclick="switchTab('${tabName}')"]`);
        if (tab) {
            tab.classList.add('active');
            // 添加激活动画
            tab.style.transition = 'all 0.3s ease';
        }
        
        // 显示当前content
        const content = document.getElementById(`${tabName}-tab`);
        if (content) {
            content.classList.add('active');
            // 添加显示动画
            content.style.transition = 'all 0.3s ease';
            content.style.opacity = '0';
            content.style.transform = 'translateY(10px)';
            setTimeout(() => {
                content.style.opacity = '1';
                content.style.transform = 'translateY(0)';
            }, 10);
        }
        
        // 记录当前tab到本地存储
        localStorage.setItem('lastTab', tabName);
        console.log(`切换到${tabName}模块`);
    } catch (error) {
        console.error('切换tab失败:', error);
    }
}

// 页面加载时恢复上次的tab
function restoreLastTab() {
    const lastTab = localStorage.getItem('lastTab');
    if (lastTab) {
        switchTab(lastTab);
    }
}

// 文件上传处理
document.addEventListener('DOMContentLoaded', function() {
    setupFileInput('fileInput', 'fileList');
    setupFileInput('genFileInput', 'genFileList');
    setupFileInput('aiFileInput', 'aiFileList');
    // 恢复上次的tab
    restoreLastTab();
});

function setupFileInput(inputId, listId) {
    const input = document.getElementById(inputId);
    if (!input) return;
    
    input.addEventListener('change', function() {
        const list = document.getElementById(listId);
        if (!list) return;
        list.innerHTML = '';
        
        Array.from(this.files).forEach(file => {
            const item = document.createElement('div');
            item.className = 'file-item';
            item.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m2.25 0H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z" /></svg><span>${file.name}</span>`;
            list.appendChild(item);
        });
    });
}

// 分析功能
async function analyze() {
    const projectName = document.getElementById('projectName')?.value;
    const auditTarget = document.getElementById('auditTarget')?.value;
    const auditPeriod = document.getElementById('auditPeriod')?.value;
    
    const loading = document.getElementById('loading');
    const results = document.getElementById('results');
    
    if (loading) loading.style.display = 'block';
    
    try {
        const formData = new FormData();
        const fileInput = document.getElementById('fileInput');
        if (fileInput?.files[0]) {
            formData.append('file', fileInput.files[0]);
        }
        formData.append('project_name', projectName || '');
        formData.append('audit_target', auditTarget || '');
        formData.append('audit_period', auditPeriod || '');
        
        const resp = await fetch('/audit/analyze', {
            method: 'POST',
            body: formData
        });
        
        const data = await resp.json();
        
        if (loading) loading.style.display = 'none';
        if (results) results.style.display = 'block';
        
        const issueList = document.getElementById('issueList');
        const issueCount = document.getElementById('issueCount');
        
        if (issueCount) issueCount.textContent = data.issues?.length || 0;
        
        if (issueList && data.issues) {
            issueList.innerHTML = data.issues.map(issue => `
                <div class="issue-card ${issue.severity === 'major' ? 'major' : issue.severity === 'important' ? 'important' : ''}">
                    <div class="issue-header">
                        <strong>${issue.title || '未命名问题'}</strong>
                        <span class="badge badge-${issue.severity === 'major' ? 'danger' : issue.severity === 'important' ? 'warning' : 'info'}">${issue.severity || 'normal'}</span>
                    </div>
                    <p>${issue.description || ''}</p>
                </div>
            `).join('');
        }
    } catch (err) {
        console.error('分析失败:', err);
        if (loading) loading.style.display = 'none';
        alert('分析失败，请稍后重试');
    }
}

// 生成文书
async function generateDoc(type) {
    const btn = event.target;
    const originalText = btn.textContent;
    btn.textContent = '生成中...';
    btn.disabled = true;
    
    try {
        const resp = await fetch('/generate-document', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                doc_type: type,
                project_name: document.getElementById('projectName')?.value || '',
                audit_target: document.getElementById('auditTarget')?.value || ''
            })
        });
        
        const data = await resp.json();
        
        if (data.success || data.content) {
            alert(`${btn.textContent}完成！`);
            if (data.download_url) {
                window.open(data.download_url, '_blank');
            }
        } else {
            alert('生成失败：' + (data.message || '未知错误'));
        }
    } catch (err) {
        console.error('生成失败:', err);
        alert('生成失败，请稍后重试');
    } finally {
        btn.textContent = originalText;
        btn.disabled = false;
    }
}

// 知识库搜索
async function searchKnowledge() {
    const query = document.getElementById('kbSearch')?.value;
    const type = document.getElementById('kbType')?.value;
    const results = document.getElementById('kbResults');
    
    if (!results) return;
    results.innerHTML = '<div class="loading"><div class="spinner"></div><p>搜索中...</p></div>';
    
    try {
        const resp = await fetch(`/api/v1/knowledge/search?query=${encodeURIComponent(query || '')}&type=${type || 'all'}`);
        const data = await resp.json();
        
        if (data.results?.length) {
            results.innerHTML = data.results.map(item => `
                <div class="kb-card">
                    <h4>${item.title || item.name}</h4>
                    <p>${item.description || item.content?.substring(0, 200) || ''}</p>
                    <div>${(item.tags || []).map(t => `<span class="kb-tag">${t}</span>`).join('')}</div>
                </div>
            `).join('');
        } else {
            results.innerHTML = '<p style="color:var(--color-muted);">未找到相关结果</p>';
        }
    } catch (err) {
        console.error('搜索失败:', err);
        results.innerHTML = '<p style="color:var(--color-danger);">搜索失败，请稍后重试</p>';
    }
}

// 文件夹扫描
async function scanFolder() {
    const path = document.getElementById('folderPath')?.value;
    const ext = document.getElementById('fileExt')?.value;
    
    try {
        const resp = await fetch('/import-folder', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({path, extensions: ext})
        });
        
        const data = await resp.json();
        alert(`扫描完成：找到 ${data.files?.length || 0} 个文件`);
    } catch (err) {
        console.error('扫描失败:', err);
        alert('扫描失败，请检查路径');
    }
}

// 网页抓取
async function fetchWebpage() {
    const url = document.getElementById('webUrl')?.value;
    
    try {
        const resp = await fetch('/importer/fetch-web', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({url})
        });
        
        const data = await resp.json();
        alert('抓取完成！');
    } catch (err) {
        console.error('抓取失败:', err);
        alert('抓取失败，请检查URL');
    }
}

// 列出已导入内容
async function listImported() {
    const list = document.getElementById('importedList');
    if (!list) return;
    
    list.innerHTML = '<div class="loading"><div class="spinner"></div></div>';
    
    try {
        const resp = await fetch('/importer/list');
        const data = await resp.json();
        
        if (data.items?.length) {
            list.innerHTML = data.items.map(item => `
                <div class="kb-card">
                    <h4>${item.name || item.title}</h4>
                    <p style="color:var(--color-muted);font-size:13px;">${item.type || '文件'}</p>
                </div>
            `).join('');
        } else {
            list.innerHTML = '<p style="color:var(--color-muted);">暂无导入内容</p>';
        }
    } catch (err) {
        console.error('获取失败:', err);
        list.innerHTML = '<p style="color:var(--color-danger);">获取失败</p>';
    }
}

// AI模型加载
async function loadModels() {
    const selector = document.getElementById('modelSelector');
    const current = document.getElementById('currentModel');
    
    try {
        const resp = await fetch('/api/v1/ai/models');
        const data = await resp.json();
        
        if (selector && data.models) {
            selector.innerHTML = data.models.map(m => 
                `<option value="${m.id}">${m.name} - ${m.provider}</option>`
            ).join('');
        }
        
        if (current) {
            current.textContent = data.current_model || '默认模型';
        }
    } catch (err) {
        console.error('加载模型失败:', err);
    }
}

function changeModel() {
    const selector = document.getElementById('modelSelector');
    const current = document.getElementById('currentModel');
    if (selector && current) {
        current.textContent = selector.options[selector.selectedIndex].text;
    }
}

// AI分析
async function aiAnalyze() {
    const text = document.getElementById('aiText')?.value;
    const analysisType = document.getElementById('aiAnalysisType')?.value || 'comprehensive';
    const results = document.getElementById('aiResults');
    
    if (!text) {
        alert('请输入要分析的文本');
        return;
    }
    
    if (results) {
        results.innerHTML = '<div class="loading"><div class="spinner"></div><p>AI分析中...</p></div>';
    }
    
    try {
        const resp = await fetch('/api/v1/ai/analyze', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({text, analysis_type: analysisType})
        });
        
        const data = await resp.json();
        
        if (results) {
            if (data.success) {
                results.innerHTML = `
                    <div class="kb-card">
                        <h4>AI分析结果</h4>
                        <p>${data.analysis || data.result || '分析完成'}</p>
                    </div>
                `;
            } else {
                results.innerHTML = `<p style="color:var(--color-danger);">分析失败: ${data.error || '未知错误'}</p>`;
            }
        }
    } catch (err) {
        console.error('AI分析失败:', err);
        if (results) {
            results.innerHTML = '<p style="color:var(--color-danger);">分析失败，请稍后重试</p>';
        }
    }
}

// 对话助手
async function sendChat() {
    const input = document.getElementById('chatInput');
    const box = document.getElementById('chatBox');
    const message = input?.value;
    
    if (!message) return;
    
    if (box) {
        box.innerHTML += `<div class="chat-msg user">${message}</div>`;
    }
    
    input.value = '';
    
    try {
        const resp = await fetch('/api/v1/ai/chat', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({message})
        });
        
        const data = await resp.json();
        
        if (box) {
            box.innerHTML += `<div class="chat-msg assistant">${data.response || data.message || '...'}</div>`;
            box.scrollTop = box.scrollHeight;
        }
    } catch (err) {
        console.error('发送失败:', err);
        if (box) {
            box.innerHTML += `<div class="chat-msg assistant">发送失败，请稍后重试</div>`;
        }
    }
}

// 文书助手
async function sendDocChat() {
    const input = document.getElementById('docChatInput');
    const box = document.getElementById('docChatBox');
    const docType = document.getElementById('docType')?.value || 'audit_report';
    const message = input?.value;
    
    if (!message) return;
    
    if (box) {
        box.innerHTML += `<div class="chat-msg user">${message}</div>`;
    }
    
    input.value = '';
    
    try {
        const resp = await fetch('/api/v1/ai/chat', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({message, document_type: docType})
        });
        
        const data = await resp.json();
        
        if (box) {
            box.innerHTML += `<div class="chat-msg assistant">${data.response || data.message || '...'}</div>`;
            box.scrollTop = box.scrollHeight;
        }
    } catch (err) {
        console.error('发送失败:', err);
        if (box) {
            box.innerHTML += `<div class="chat-msg assistant">发送失败，请稍后重试</div>`;
        }
    }
}

async function generateFullDoc() {
    const docType = document.getElementById('fullDocType')?.value || 'audit_report';
    const projectName = document.getElementById('projectName')?.value;
    const auditTarget = document.getElementById('auditTarget')?.value;
    
    try {
        const resp = await fetch('/api/v1/ai/generate', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                doc_type: docType,
                project_name: projectName,
                audit_target: auditTarget
            })
        });
        
        const data = await resp.json();
        
        if (data.success) {
            alert('文书生成成功！');
            if (data.download_url) {
                window.open(data.download_url, '_blank');
            }
        } else {
            alert('生成失败：' + (data.error || '未知错误'));
        }
    } catch (err) {
        console.error('生成失败:', err);
        alert('生成失败，请稍后重试');
    }
}

// 全网搜索
async function webSearch() {
    const query = document.getElementById('webSearchInput')?.value;
    const results = document.getElementById('webSearchResults');
    
    if (!results) return;
    results.innerHTML = '<div class="loading"><div class="spinner"></div><p>搜索中...</p></div>';
    
    try {
        const resp = await fetch('/search', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({query})
        });
        
        const data = await resp.json();
        
        if (data.results?.length) {
            results.innerHTML = data.results.map(item => `
                <div class="kb-card">
                    <h4><a href="${item.url}" target="_blank">${item.title}</a></h4>
                    <p>${item.snippet || ''}</p>
                </div>
            `).join('');
        } else {
            results.innerHTML = '<p style="color:var(--color-muted);">未找到结果</p>';
        }
    } catch (err) {
        console.error('搜索失败:', err);
        results.innerHTML = '<p style="color:var(--color-danger);">搜索失败</p>';
    }
}

// 一键生成功能
async function extractEvidence() {
    const projectName = document.getElementById('projectName')?.value;
    const auditTarget = document.getElementById('auditTarget')?.value;
    
    try {
        const resp = await fetch('/api/v1/ai/assist', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                query: '提取审计证据',
                context: {project_name: projectName, audit_target: auditTarget}
            })
        });
        
        const data = await resp.json();
        
        if (data.success) {
            alert('证据提取成功！');
        } else {
            alert('提取失败：' + (data.error || '未知错误'));
        }
    } catch (err) {
        console.error('提取失败:', err);
        alert('提取失败，请稍后重试');
    }
}
async function generateEvidenceDoc() {
    const projectName = document.getElementById('projectName')?.value;
    const auditTarget = document.getElementById('auditTarget')?.value;
    
    try {
        const resp = await fetch('/api/v1/ai/generate', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                doc_type: 'evidence_form',
                project_name: projectName,
                audit_target: auditTarget
            })
        });
        
        const data = await resp.json();
        
        if (data.success) {
            alert('取证单生成成功！');
            if (data.download_url) {
                window.open(data.download_url, '_blank');
            }
        } else {
            alert('生成失败：' + (data.error || '未知错误'));
        }
    } catch (err) {
        console.error('生成失败:', err);
        alert('生成失败，请稍后重试');
    }
}
async function generateWorkingPapers() {
    const projectName = document.getElementById('projectName')?.value;
    const auditTarget = document.getElementById('auditTarget')?.value;
    
    try {
        const resp = await fetch('/api/v1/working-paper/', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                project_name: projectName,
                audit_target: auditTarget,
                paper_type: 'audit_working_paper'
            })
        });
        
        const data = await resp.json();
        
        if (data.success) {
            alert('工作底稿生成成功！');
            if (data.download_url) {
                window.open(data.download_url, '_blank');
            }
        } else {
            alert('生成失败：' + (data.error || '未知错误'));
        }
    } catch (err) {
        console.error('生成失败:', err);
        alert('生成失败，请稍后重试');
    }
}
async function generateReport() {
    const projectName = document.getElementById('projectName')?.value;
    const auditTarget = document.getElementById('auditTarget')?.value;
    const auditPeriod = document.getElementById('auditPeriod')?.value;
    
    try {
        const resp = await fetch('/api/v1/enhanced-audit/generate-report', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                project_name: projectName,
                audit_target: auditTarget,
                audit_period: auditPeriod
            })
        });
        
        const data = await resp.json();
        
        if (data.success) {
            alert('报告生成成功！');
            if (data.download_url) {
                window.open(data.download_url, '_blank');
            }
        } else {
            alert('生成失败：' + (data.error || '未知错误'));
        }
    } catch (err) {
        console.error('生成失败:', err);
        alert('生成失败，请稍后重试');
    }
}

// 页面初始化
document.addEventListener('DOMContentLoaded', function() {
    loadModels();
    console.log('审计工作平台已加载');
});
