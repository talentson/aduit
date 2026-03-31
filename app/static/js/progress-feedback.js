/**
 * 进度反馈组件
 *
 * 功能:
 * - 实时进度显示
 * - 预计剩余时间
 * - 可中断/可恢复
 * - 多种进度条样式
 * - 支持上传、下载、计算等场景
 */

class ProgressFeedback {
    /**
     * 构造函数
     * @param {Object} options - 配置选项
     */
    constructor(options = {}) {
        this.progressBars = {};
        this.activeTasks = new Map();
        this.options = {
            showPercentage: true,
            showETA: true,
            showSpeed: false,
            showDetails: false,
            ...options
        };
    }

    /**
     * 创建进度条
     * @param {string} elementId - 容器元素ID
     * @param {Object} options - 配置选项
     * @returns {ProgressFeedback} this
     */
    createProgress(elementId, options = {}) {
        const {
            total = 100,
            current = 0,
            taskName = '处理中',
            color = '#4CAF50',
            showDetails = false,
            cancelable = false
        } = options;

        const container = document.getElementById(elementId);
        if (!container) {
            console.error(`元素 #${elementId} 不存在`);
            return this;
        }

        // 创建进度条HTML
        const progressHtml = `
            <div class="progress-feedback-container" data-task-id="${elementId}">
                <div class="progress-header">
                    <span class="progress-task-name">${taskName}</span>
                    ${this.options.showPercentage ? '<span class="progress-percentage">0%</span>' : ''}
                    ${cancelable ? '<button class="progress-cancel-btn" onclick="progressFeedback.cancelTask(\'' + elementId + '\')">取消</button>' : ''}
                </div>
                <div class="progress-bar">
                    <div class="progress-fill" style="width: 0%; background-color: ${color};"></div>
                </div>
                <div class="progress-info">
                    ${this.options.showETA ? '<span class="progress-eta">预计剩余: 计算中...</span>' : ''}
                    ${this.options.showSpeed ? '<span class="progress-speed">速度: 0 KB/s</span>' : ''}
                </div>
                ${showDetails ? '<div class="progress-details"></div>' : ''}
            </div>
        `;

        container.innerHTML = progressHtml;

        // 保存进度条状态
        this.progressBars[elementId] = {
            total,
            current,
            startTime: Date.now(),
            taskName,
            color,
            canceled: false
        };

        return this;
    }

    /**
     * 更新进度
     * @param {string} elementId - 容器元素ID
     * @param {number} current - 当前进度
     * @param {Object} details - 详细信息
     */
    updateProgress(elementId, current, details = {}) {
        const bar = this.progressBars[elementId];
        if (!bar || bar.canceled) return;

        bar.current = current;
        const percentage = Math.min((current / bar.total) * 100, 100);

        // 更新进度条
        const fill = document.querySelector(`#${elementId} .progress-fill`);
        const percentageEl = document.querySelector(`#${elementId} .progress-percentage`);
        const etaEl = document.querySelector(`#${elementId} .progress-eta`);
        const speedEl = document.querySelector(`#${elementId} .progress-speed`);
        const detailsEl = document.querySelector(`#${elementId} .progress-details`);

        if (fill) {
            fill.style.width = `${percentage}%`;
        }

        if (percentageEl) {
            percentageEl.textContent = `${Math.round(percentage)}%`;
        }

        // 计算预计剩余时间
        if (bar.current > 0 && this.options.showETA) {
            const elapsed = (Date.now() - bar.startTime) / 1000; // 秒
            const rate = bar.current / elapsed; // 每秒处理量
            const remaining = (bar.total - bar.current) / rate;
            const eta = this.formatTime(remaining);

            if (etaEl) {
                etaEl.textContent = `预计剩余: ${eta}`;
            }
        }

        // 计算速度
        if (this.options.showSpeed && details.bytesTransferred) {
            const elapsed = (Date.now() - bar.startTime) / 1000;
            const speed = details.bytesTransferred / elapsed / 1024; // KB/s
            if (speedEl) {
                speedEl.textContent = `速度: ${this.formatSize(speed)}/s`;
            }
        }

        // 显示详细信息
        if (detailsEl && this.options.showDetails) {
            const detailsHtml = this._generateDetailsHtml(details);
            detailsEl.innerHTML = detailsHtml;
        }
    }

    /**
     * 增量更新进度
     * @param {string} elementId - 容器元素ID
     * @param {number} increment - 增量
     */
    incrementProgress(elementId, increment) {
        const bar = this.progressBars[elementId];
        if (!bar) return;

        this.updateProgress(elementId, bar.current + increment);
    }

    /**
     * 完成进度
     * @param {string} elementId - 容器元素ID
     * @param {string} message - 完成消息
     */
    completeProgress(elementId, message = '完成!') {
        const bar = this.progressBars[elementId];
        if (!bar) return;

        this.updateProgress(elementId, bar.total);

        // 显示完成状态
        const container = document.querySelector(`#${elementId} .progress-feedback-container`);
        if (container) {
            container.classList.add('completed');
            container.innerHTML = `
                <div class="progress-complete">
                    <div class="progress-complete-icon">✓</div>
                    <div class="progress-complete-message">${message}</div>
                </div>
            `;
        }

        // 3秒后自动移除
        setTimeout(() => {
            const el = document.getElementById(elementId);
            if (el) el.innerHTML = '';
        }, 3000);
    }

    /**
     * 失败进度
     * @param {string} elementId - 容器元素ID
     * @param {string} error - 错误信息
     */
    failProgress(elementId, error = '失败') {
        const bar = this.progressBars[elementId];
        if (!bar) return;

        // 显示失败状态
        const container = document.querySelector(`#${elementId} .progress-feedback-container`);
        if (container) {
            container.classList.add('failed');
            container.innerHTML = `
                <div class="progress-failed">
                    <div class="progress-failed-icon">✗</div>
                    <div class="progress-failed-message">${error}</div>
                    <button class="progress-retry-btn" onclick="progressFeedback.retryTask('${elementId}')">重试</button>
                </div>
            `;
        }
    }

    /**
     * 取消任务
     * @param {string} elementId - 容器元素ID
     */
    cancelTask(elementId) {
        const bar = this.progressBars[elementId];
        if (!bar) return;

        bar.canceled = true;

        const container = document.querySelector(`#${elementId} .progress-feedback-container`);
        if (container) {
            container.classList.add('canceled');
            container.innerHTML = `
                <div class="progress-canceled">
                    <div class="progress-canceled-icon">⚠</div>
                    <div class="progress-canceled-message">任务已取消</div>
                </div>
            `;
        }

        // 触发取消事件
        const event = new CustomEvent('progress-canceled', { detail: { taskId: elementId } });
        document.dispatchEvent(event);
    }

    /**
     * 重试任务
     * @param {string} elementId - 容器元素ID
     */
    retryTask(elementId) {
        // 重置进度条状态
        const bar = this.progressBars[elementId];
        if (!bar) return;

        bar.current = 0;
        bar.startTime = Date.now();
        bar.canceled = false;

        // 恢复进度条显示
        this.createProgress(elementId, {
            total: bar.total,
            taskName: bar.taskName,
            color: bar.color
        });

        // 触发重试事件
        const event = new CustomEvent('progress-retry', { detail: { taskId: elementId } });
        document.dispatchEvent(event);
    }

    /**
     * 创建全局加载遮罩
     * @param {string} text - 加载文本
     */
    showGlobalLoading(text = '处理中,请稍候...') {
        this._ensureGlobalOverlay();

        const overlay = document.getElementById('global-loading-overlay');
        if (overlay) {
            overlay.querySelector('.loading-text').textContent = text;
            overlay.style.display = 'flex';
        }
    }

    /**
     * 隐藏全局加载遮罩
     */
    hideGlobalLoading() {
        const overlay = document.getElementById('global-loading-overlay');
        if (overlay) {
            overlay.style.display = 'none';
        }
    }

    /**
     * 更新全局加载文本
     * @param {string} text - 加载文本
     */
    updateGlobalLoading(text) {
        const overlay = document.getElementById('global-loading-overlay');
        if (overlay) {
            overlay.querySelector('.loading-text').textContent = text;
        }
    }

    /**
     * 确保全局遮罩存在
     */
    _ensureGlobalOverlay() {
        if (!document.getElementById('global-loading-overlay')) {
            const overlay = document.createElement('div');
            overlay.id = 'global-loading-overlay';
            overlay.className = 'global-loading-overlay';
            overlay.innerHTML = `
                <div class="loading-spinner"></div>
                <div class="loading-text">处理中,请稍候...</div>
            `;
            overlay.style.cssText = `
                position: fixed;
                top: 0;
                left: 0;
                right: 0;
                bottom: 0;
                background: rgba(0, 0, 0, 0.7);
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                z-index: 9999;
                color: white;
                font-size: 18px;
            `;
            document.body.appendChild(overlay);
        }
    }

    /**
     * 生成详细信息HTML
     * @param {Object} details - 详细信息
     * @returns {string} HTML字符串
     */
    _generateDetailsHtml(details) {
        const items = [];

        if (details.currentFile) {
            items.push(`<div>当前文件: ${details.currentFile}</div>`);
        }
        if (details.fileCount) {
            items.push(`<div>文件数: ${details.fileCount}</div>`);
        }
        if (details.totalSize) {
            items.push(`<div>总大小: ${this.formatSize(details.totalSize)}</div>`);
        }
        if (details.processedSize) {
            items.push(`<div>已处理: ${this.formatSize(details.processedSize)}</div>`);
        }

        return items.length > 0 ? `<div class="progress-details-items">${items.join('')}</div>` : '';
    }

    /**
     * 格式化时间
     * @param {number} seconds - 秒数
     * @returns {string} 格式化的时间字符串
     */
    formatTime(seconds) {
        if (seconds < 60) {
            return `${Math.round(seconds)}秒`;
        } else if (seconds < 3600) {
            const minutes = Math.floor(seconds / 60);
            const secs = Math.round(seconds % 60);
            return `${minutes}分${secs}秒`;
        } else {
            const hours = Math.floor(seconds / 3600);
            const minutes = Math.floor((seconds % 3600) / 60);
            return `${hours}小时${minutes}分`;
        }
    }

    /**
     * 格式化大小
     * @param {number} bytes - 字节数
     * @returns {string} 格式化的大小字符串
     */
    formatSize(bytes) {
        const units = ['B', 'KB', 'MB', 'GB', 'TB'];
        let size = bytes;
        let unitIndex = 0;

        while (size >= 1024 && unitIndex < units.length - 1) {
            size /= 1024;
            unitIndex++;
        }

        return `${size.toFixed(2)} ${units[unitIndex]}`;
    }

    /**
     * 创建文件上传进度跟踪
     * @param {string} elementId - 容器元素ID
     * @param {File} file - 上传的文件
     * @returns {Object} 上传控制器
     */
    trackFileUpload(elementId, file) {
        this.createProgress(elementId, {
            total: file.size,
            taskName: `上传: ${file.name}`,
            showDetails: true,
            cancelable: true
        });

        return {
            update: (loaded) => {
                this.updateProgress(elementId, loaded, {
                    currentFile: file.name,
                    fileCount: 1,
                    totalSize: file.size,
                    processedSize: loaded,
                    bytesTransferred: loaded
                });
            },
            complete: () => {
                this.completeProgress(elementId, `上传完成: ${file.name}`);
            },
            fail: (error) => {
                this.failProgress(elementId, `上传失败: ${error}`);
            }
        };
    }

    /**
     * 创建批量操作进度跟踪
     * @param {string} elementId - 容器元素ID
     * @param {Array} items - 操作项目列表
     * @param {string} operation - 操作名称
     * @returns {Object} 批量操作控制器
     */
    trackBatchOperation(elementId, items, operation = '处理') {
        this.createProgress(elementId, {
            total: items.length,
            taskName: `${operation} ${items.length} 个项目`,
            showDetails: true,
            cancelable: true
        });

        return {
            update: (currentIndex, currentItem) => {
                this.updateProgress(elementId, currentIndex, {
                    currentFile: currentItem,
                    fileCount: items.length
                });
            },
            complete: () => {
                this.completeProgress(elementId, `${operation}完成`);
            },
            fail: (error) => {
                this.failProgress(elementId, `${operation}失败: ${error}`);
            }
        };
    }
}

// 全局实例
const progressFeedback = new ProgressFeedback({
    showPercentage: true,
    showETA: true,
    showSpeed: false,
    showDetails: false
});

// 添加样式
(function addProgressStyles() {
    const style = document.createElement('style');
    style.textContent = `
        /* 进度条容器 */
        .progress-feedback-container {
            background: #f5f5f5;
            border-radius: 8px;
            padding: 20px;
            margin: 10px 0;
        }

        /* 进度条头部 */
        .progress-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
            font-size: 14px;
            color: #333;
        }

        .progress-task-name {
            font-weight: 600;
        }

        .progress-percentage {
            color: #666;
            font-weight: bold;
        }

        .progress-cancel-btn {
            background: #f44336;
            color: white;
            border: none;
            padding: 4px 12px;
            border-radius: 4px;
            cursor: pointer;
            font-size: 12px;
        }

        .progress-cancel-btn:hover {
            background: #d32f2f;
        }

        /* 进度条 */
        .progress-bar {
            height: 8px;
            background: #e0e0e0;
            border-radius: 4px;
            overflow: hidden;
            margin-bottom: 10px;
        }

        .progress-fill {
            height: 100%;
            transition: width 0.3s ease;
            border-radius: 4px;
        }

        /* 进度信息 */
        .progress-info {
            display: flex;
            justify-content: space-between;
            font-size: 12px;
            color: #999;
        }

        .progress-details {
            margin-top: 10px;
            padding-top: 10px;
            border-top: 1px solid #e0e0e0;
            font-size: 12px;
            color: #666;
        }

        .progress-details-items > div {
            margin: 4px 0;
        }

        /* 完成状态 */
        .progress-complete {
            text-align: center;
            padding: 20px;
        }

        .progress-complete-icon {
            font-size: 48px;
            color: #4CAF50;
            margin-bottom: 10px;
        }

        .progress-complete-message {
            color: #4CAF50;
            font-size: 16px;
            font-weight: 600;
        }

        /* 失败状态 */
        .progress-failed {
            text-align: center;
            padding: 20px;
        }

        .progress-failed-icon {
            font-size: 48px;
            color: #f44336;
            margin-bottom: 10px;
        }

        .progress-failed-message {
            color: #f44336;
            font-size: 16px;
            font-weight: 600;
            margin-bottom: 10px;
        }

        .progress-retry-btn {
            background: #2196F3;
            color: white;
            border: none;
            padding: 8px 20px;
            border-radius: 4px;
            cursor: pointer;
            font-size: 14px;
        }

        .progress-retry-btn:hover {
            background: #1976D2;
        }

        /* 取消状态 */
        .progress-canceled {
            text-align: center;
            padding: 20px;
        }

        .progress-canceled-icon {
            font-size: 48px;
            color: #FF9800;
            margin-bottom: 10px;
        }

        .progress-canceled-message {
            color: #FF9800;
            font-size: 16px;
            font-weight: 600;
        }

        /* 全局加载遮罩 */
        .loading-spinner {
            width: 50px;
            height: 50px;
            border: 4px solid rgba(255, 255, 255, 0.3);
            border-top-color: white;
            border-radius: 50%;
            animation: spin 1s linear infinite;
        }

        @keyframes spin {
            to { transform: rotate(360deg); }
        }

        .loading-text {
            margin-top: 20px;
            font-size: 18px;
        }
    `;
    document.head.appendChild(style);
})();

        // 导出
if (typeof module !== 'undefined' && module.exports) {
    module.exports = { ProgressFeedback, progressFeedback };
}

/**
 * SSE流式进度监听器
 * 用于监听服务器发送的SSE事件并更新进度条
 */
class SSEProgressListener {
    constructor() {
        this.activeConnections = new Map();
    }

    /**
     * 监听SSE进度更新
     * @param {string} elementId - 进度条元素ID
     * @param {string} sessionId - 会话ID
     * @param {string} endpoint - SSE端点URL
     */
    listen(elementId, sessionId, endpoint) {
        if (this.activeConnections.has(elementId)) {
            this.disconnect(elementId);
        }

        const url = `${endpoint}/${sessionId}/stream`;
        const eventSource = new EventSource(url);

        eventSource.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data);
                const progress = data.processed_files || 0;
                const total = data.total_files || 100;
                const current = (progress / total) * 100;
                progressFeedback.updateProgress(elementId, progress, {
                    total: total,
                    message: data.current_file || ''
                });

                if (progress >= total || data.completed) {
                    this.disconnect(elementId);
                    progressFeedback.completeTask(elementId);
                }
            } catch (e) {
                console.error('SSE数据解析失败:', e);
            }
        };

        eventSource.onerror = (error) => {
            console.error('SSE连接错误:', error);
            this.disconnect(elementId);
        };

        this.activeConnections.set(elementId, eventSource);
    }

    /**
     * 断开SSE连接
     * @param {string} elementId - 进度条元素ID
     */
    disconnect(elementId) {
        const eventSource = this.activeConnections.get(elementId);
        if (eventSource) {
            eventSource.close();
            this.activeConnections.delete(elementId);
        }
    }

    /**
     * 断开所有连接
     */
    disconnectAll() {
        for (const elementId of this.activeConnections.keys()) {
            this.disconnect(elementId);
        }
    }
}

const sseListener = new SSEProgressListener();
