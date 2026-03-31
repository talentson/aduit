/**
 * 数据采集模块
 * 收集用户行为数据、使用习惯和业务相关数据
 * 符合数据隐私保护要求
 */
class DataCollector {
    constructor() {
        this.config = {
            // 数据采集开关
            enabled: true,
            // 数据发送间隔（毫秒）
            sendInterval: 30000,
            // 批量发送数据量
            batchSize: 10,
            // 采样率（0-1）
            samplingRate: 1.0,
            // 敏感数据过滤
            sensitiveFields: ['password', 'token', 'api_key', 'secret'],
            // 数据存储键名
            storageKey: 'audit_system_data_collection',
            // API端点
            apiEndpoint: '/api/data_collection',
            // 会话ID
            sessionId: this.generateSessionId()
        };
        
        // 数据队列
        this.dataQueue = [];
        // 发送定时器
        this.sendTimer = null;
        // 页面加载时间
        this.pageLoadTime = Date.now();
        // 事件监听器
        this.eventListeners = [];
        
        // 初始化
        this.init();
    }
    
    /**
     * 生成会话ID
     */
    generateSessionId() {
        return 'session_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
    }
    
    /**
     * 初始化数据采集
     */
    init() {
        if (!this.config.enabled) return;
        
        // 检查浏览器支持
        if (!navigator.sendBeacon && !window.fetch) {
            console.warn('Data collection: Browser does not support sendBeacon or fetch');
            return;
        }
        
        // 加载存储的数据
        this.loadQueuedData();
        
        // 注册事件监听器
        this.registerEventListeners();
        
        // 启动定时发送
        this.startSendTimer();
        
        // 记录页面加载事件
        this.trackPageLoad();
        
        console.log('Data collection initialized');
    }
    
    /**
     * 加载存储的数据队列
     */
    loadQueuedData() {
        try {
            const stored = localStorage.getItem(this.config.storageKey);
            if (stored) {
                this.dataQueue = JSON.parse(stored);
            }
        } catch (e) {
            console.error('Failed to load queued data:', e);
            this.dataQueue = [];
        }
    }
    
    /**
     * 保存数据队列到本地存储
     */
    saveQueuedData() {
        try {
            localStorage.setItem(this.config.storageKey, JSON.stringify(this.dataQueue));
        } catch (e) {
            console.error('Failed to save queued data:', e);
        }
    }
    
    /**
     * 注册事件监听器
     */
    registerEventListeners() {
        // 页面点击事件
        const clickHandler = (e) => {
            this.trackClick(e);
        };
        document.addEventListener('click', clickHandler);
        this.eventListeners.push({ event: 'click', handler: clickHandler });
        
        // 表单提交事件
        const submitHandler = (e) => {
            this.trackFormSubmit(e);
        };
        document.addEventListener('submit', submitHandler);
        this.eventListeners.push({ event: 'submit', handler: submitHandler });
        
        // 页面离开事件
        const beforeUnloadHandler = () => {
            this.trackPageUnload();
            this.flushData();
        };
        window.addEventListener('beforeunload', beforeUnloadHandler);
        this.eventListeners.push({ event: 'beforeunload', handler: beforeUnloadHandler });
        
        // 页面可见性变化
        const visibilityChangeHandler = () => {
            this.trackVisibilityChange();
        };
        document.addEventListener('visibilitychange', visibilityChangeHandler);
        this.eventListeners.push({ event: 'visibilitychange', handler: visibilityChangeHandler });
    }
    
    /**
     * 启动定时发送定时器
     */
    startSendTimer() {
        this.sendTimer = setInterval(() => {
            this.flushData();
        }, this.config.sendInterval);
    }
    
    /**
     * 停止定时发送
     */
    stopSendTimer() {
        if (this.sendTimer) {
            clearInterval(this.sendTimer);
            this.sendTimer = null;
        }
    }
    
    /**
     * 收集数据
     * @param {string} eventType - 事件类型
     * @param {Object} data - 事件数据
     */
    collect(eventType, data = {}) {
        if (!this.config.enabled) return;
        
        // 应用采样率
        if (Math.random() > this.config.samplingRate) return;
        
        const eventData = {
            session_id: this.config.sessionId,
            event_type: eventType,
            timestamp: Date.now(),
            data: this.filterSensitiveData(data),
            user_agent: navigator.userAgent,
            screen_size: `${window.screen.width}x${window.screen.height}`,
            referrer: document.referrer,
            url: window.location.href,
            language: navigator.language
        };
        
        this.dataQueue.push(eventData);
        this.saveQueuedData();
        
        // 如果队列达到阈值，立即发送
        if (this.dataQueue.length >= this.config.batchSize) {
            this.flushData();
        }
    }
    
    /**
     * 过滤敏感数据
     * @param {Object} data - 原始数据
     * @returns {Object} 过滤后的数据
     */
    filterSensitiveData(data) {
        if (!data || typeof data !== 'object') return data;
        
        const filtered = {};
        for (const key in data) {
            if (Object.prototype.hasOwnProperty.call(data, key)) {
                const lowerKey = key.toLowerCase();
                if (this.config.sensitiveFields.some(field => lowerKey.includes(field))) {
                    filtered[key] = '[REDACTED]';
                } else if (typeof data[key] === 'object' && data[key] !== null) {
                    filtered[key] = this.filterSensitiveData(data[key]);
                } else {
                    filtered[key] = data[key];
                }
            }
        }
        return filtered;
    }
    
    /**
     * 发送数据到服务器
     * @param {Array} data - 要发送的数据
     */
    async sendData(data) {
        if (!data || data.length === 0) return;
        
        try {
            const response = await fetch(this.config.apiEndpoint, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    events: data
                }),
                credentials: 'same-origin'
            });
            
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            
            return true;
        } catch (error) {
            console.error('Failed to send data:', error);
            // 数据发送失败，保留在队列中
            return false;
        }
    }
    
    /**
     * 发送队列中的数据
     */
    async flushData() {
        if (this.dataQueue.length === 0) return;
        
        const dataToSend = [...this.dataQueue];
        this.dataQueue = [];
        this.saveQueuedData();
        
        const success = await this.sendData(dataToSend);
        
        // 如果发送失败，将数据放回队列
        if (!success) {
            this.dataQueue = [...dataToSend, ...this.dataQueue];
            this.saveQueuedData();
        }
    }
    
    /**
     * 记录页面加载事件
     */
    trackPageLoad() {
        this.collect('page_load', {
            page_title: document.title,
            load_time: Date.now() - this.pageLoadTime
        });
    }
    
    /**
     * 记录页面卸载事件
     */
    trackPageUnload() {
        this.collect('page_unload', {
            time_spent: Date.now() - this.pageLoadTime
        });
    }
    
    /**
     * 记录页面可见性变化
     */
    trackVisibilityChange() {
        this.collect('visibility_change', {
            is_visible: document.visibilityState === 'visible'
        });
    }
    
    /**
     * 记录点击事件
     * @param {Event} e - 点击事件
     */
    trackClick(e) {
        const target = e.target;
        const elementInfo = {
            tag_name: target.tagName,
            class_name: target.className,
            id: target.id,
            text: target.textContent ? target.textContent.substring(0, 100) : '',
            href: target.href || '',
            dataset: target.dataset || {}
        };
        
        this.collect('click', {
            element: elementInfo,
            x: e.clientX,
            y: e.clientY
        });
    }
    
    /**
     * 记录表单提交事件
     * @param {Event} e - 提交事件
     */
    trackFormSubmit(e) {
        const form = e.target;
        if (form.tagName !== 'FORM') return;
        
        const formData = {
            action: form.action,
            method: form.method,
            fields: []
        };
        
        // 收集表单字段信息（不包含值）
        const inputs = form.querySelectorAll('input, select, textarea');
        inputs.forEach(input => {
            formData.fields.push({
                name: input.name,
                type: input.type,
                placeholder: input.placeholder
            });
        });
        
        this.collect('form_submit', formData);
    }
    
    /**
     * 记录审计分析事件
     * @param {Object} data - 分析数据
     */
    trackAnalysis(data) {
        this.collect('audit_analysis', {
            project_name: data.project_name,
            audit_target: data.audit_target,
            file_count: data.file_count,
            issue_count: data.issue_count,
            processing_time: data.processing_time
        });
    }
    
    /**
     * 记录AI助手使用事件
     * @param {string} question - 用户问题
     * @param {string} model - 使用的模型
     */
    trackAIAssistant(question, model) {
        this.collect('ai_assistant', {
            question_length: question.length,
            model: model
        });
    }
    
    /**
     * 记录文档生成事件
     * @param {string} document_type - 文档类型
     * @param {boolean} success - 是否成功
     */
    trackDocumentGeneration(document_type, success) {
        this.collect('document_generation', {
            document_type: document_type,
            success: success
        });
    }
    
    /**
     * 记录错误事件
     * @param {string} error - 错误信息
     * @param {string} context - 错误上下文
     */
    trackError(error, context) {
        this.collect('error', {
            error: error.substring(0, 500),
            context: context
        });
    }
    
    /**
     * 销毁数据采集器
     */
    destroy() {
        // 停止定时器
        this.stopSendTimer();
        
        // 移除事件监听器
        this.eventListeners.forEach(({ event, handler }) => {
            document.removeEventListener(event, handler);
        });
        
        // 发送剩余数据
        this.flushData();
        
        console.log('Data collector destroyed');
    }
}

// 创建全局实例
if (typeof window !== 'undefined') {
    window.dataCollector = new DataCollector();
}

export default DataCollector;