/**
 * Page-Agent 浏览器自动化集成
 * 用于在页面中集成 Page-Agent 实现可视化爬取
 * 基于 Alibaba Page-Agent 理念
 */

class AuditPageAgent {
    constructor(config = {}) {
        this.config = {
            model: config.model || 'qwen3.5-plus',
            baseURL: config.baseURL || 'https://dashscope.aliyuncs.com/compatible-mode/v1',
            apiKey: config.apiKey || '',
            language: config.language || 'zh-CN',
            ...config
        };
        this.isInitialized = false;
        this.isRunning = false;
        this.currentTask = null;
        this.listeners = {};
    }

    /**
     * 初始化 Page-Agent
     */
    async init() {
        if (this.isInitialized) return;
        
        try {
            if (typeof window.PageAgent !== 'undefined') {
                this.agent = new window.PageAgent({
                    model: this.config.model,
                    baseURL: this.config.baseURL,
                    apiKey: this.config.apiKey,
                    language: this.config.language,
                    onStatusChange: (status) => this._handleStatusChange(status)
                });
                this.isInitialized = true;
                console.log('Page-Agent 初始化成功');
                this._emit('init', { success: true });
            } else {
                console.warn('Page-Agent 未加载，使用模拟模式');
                this.isInitialized = true;
                this._emit('init', { success: true, mode: 'simulation' });
            }
        } catch (error) {
            console.error('Page-Agent 初始化失败:', error);
            this._emit('init', { success: false, error: error.message });
        }
    }

    /**
     * 执行自然语言任务
     */
    async execute(task, options = {}) {
        if (!this.isInitialized) {
            await this.init();
        }

        this.isRunning = true;
        this.currentTask = task;
        this._emit('start', { task });

        try {
            if (this.agent && typeof this.agent.execute === 'function') {
                const result = await this.agent.execute(task, {
                    ...options,
                    onStatusChange: (status) => {
                        this._handleStatusChange(status);
                        options.onStatusChange?.(status);
                    }
                });
                this._emit('complete', { result });
                return result;
            } else {
                // 模拟模式
                return await this._simulateExecute(task, options);
            }
        } catch (error) {
            this._emit('error', { error: error.message });
            throw error;
        } finally {
            this.isRunning = false;
        }
    }

    /**
     * 模拟执行 - 用于测试或无 Page-Agent 环境
     */
    async _simulateExecute(task, options = {}) {
        return new Promise((resolve) => {
            this._handleStatusChange({ status: 'thinking', message: '分析任务...' });
            
            setTimeout(() => {
                this._handleStatusChange({ status: 'executing', message: '执行操作...' });
                
                setTimeout(() => {
                    this._handleStatusChange({ status: 'complete', message: '任务完成' });
                    resolve({
                        success: true,
                        task,
                        message: '模拟执行完成 - 请配置有效的 API Key 以启用真实爬取',
                        mode: 'simulation'
                    });
                }, 1000);
            }, 1000);
        });
    }

    /**
     * 处理状态变化
     */
    _handleStatusChange(status) {
        console.log('Page-Agent 状态:', status);
        this._emit('statusChange', status);
    }

    /**
     * 事件监听
     */
    on(event, callback) {
        if (!this.listeners[event]) {
            this.listeners[event] = [];
        }
        this.listeners[event].push(callback);
    }

    /**
     * 触发事件
     */
    _emit(event, data) {
        if (this.listeners[event]) {
            this.listeners[event].forEach(cb => cb(data));
        }
    }

    /**
     * 爬取审计网站
     */
    async scrapeAuditSite(url, options = {}) {
        const task = `访问 ${url}，提取页面中的审计相关信息，包括新闻标题、发布日期、内容摘要等`;
        return await this.execute(task, options);
    }

    /**
     * 搜索并提取内容
     */
    async searchAndExtract(keyword, site, options = {}) {
        const task = `在 ${site} 中搜索"${keyword}"，提取相关搜索结果`;
        return await this.execute(task, options);
    }

    /**
     * 提取页面数据
     */
    async extractData(selector, options = {}) {
        const task = `提取页面中符合选择器 ${selector} 的所有数据`;
        return await this.execute(task, options);
    }

    /**
     * 导航并提取
     */
    async navigateAndExtract(navigationSteps, options = {}) {
        const task = navigationSteps.join('，然后 ');
        return await this.execute(task, options);
    }

    /**
     * 获取状态
     */
    getStatus() {
        return {
            isInitialized: this.isInitialized,
            isRunning: this.isRunning,
            currentTask: this.currentTask,
            config: {
                model: this.config.model,
                baseURL: this.config.baseURL
            }
        };
    }
}

/**
 * 审计数据采集器
 * 使用 Page-Agent 自动采集审计相关数据
 */
class AuditDataCollector {
    constructor(pageAgent, apiBaseUrl = '') {
        this.pageAgent = pageAgent;
        this.apiBaseUrl = apiBaseUrl || window.location.origin;
        this.collectedData = [];
    }

    /**
     * 采集目标网站数据
     */
    async collectTarget(targetUrl, targetConfig = {}) {
        const results = {
            url: targetUrl,
            timestamp: new Date().toISOString(),
            items: [],
            error: null
        };

        try {
            await this.pageAgent.init();
            
            const result = await this.pageAgent.scrapeAuditSite(targetUrl, {
                selectors: targetConfig.selectors
            });
            
            results.items = this._parseResult(result);
            results.success = true;
        } catch (error) {
            results.error = error.message;
            results.success = false;
        }

        this.collectedData.push(results);
        return results;
    }

    /**
     * 批量采集
     */
    async collectBatch(targets) {
        const results = [];
        
        for (const target of targets) {
            console.log(`采集: ${target.name} - ${target.url}`);
            const result = await this.collectTarget(target.url, target);
            results.push(result);
            
            // 保存到服务器
            await this._saveToServer(result);
            
            // 避免请求过快
            await new Promise(r => setTimeout(r, 2000));
        }
        
        return results;
    }

    /**
     * 解析结果
     */
    _parseResult(result) {
        if (!result) return [];
        
        // 提取数据逻辑
        const items = [];
        
        if (result.data && Array.isArray(result.data)) {
            items.push(...result.data);
        } else if (result.content) {
            items.push({
                content: result.content,
                type: 'text'
            });
        }
        
        return items;
    }

    /**
     * 保存到服务器
     */
    async _saveToServer(data) {
        try {
            const response = await fetch(`${this.apiBaseUrl}/api/web-scraper/save`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(data)
            });
            return await response.json();
        } catch (error) {
            console.error('保存数据失败:', error);
            return { success: false, error: error.message };
        }
    }

    /**
     * 导入到知识库
     */
    async importToKnowledgeBase(data, knowledgeType = 'issues') {
        try {
            const response = await fetch(`${this.apiBaseUrl}/api/v1/knowledge/add`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    data: data,
                    type: knowledgeType
                })
            });
            return await response.json();
        } catch (error) {
            console.error('导入知识库失败:', error);
            return { success: false, error: error.message };
        }
    }

    /**
     * 获取采集的数据
     */
    getCollectedData() {
        return this.collectedData;
    }

    /**
     * 清除采集数据
     */
    clearData() {
        this.collectedData = [];
    }
}

// 全局实例
window.auditPageAgent = null;
window.auditDataCollector = null;

/**
 * 初始化 Page-Agent
 */
async function initPageAgent(config = {}) {
    if (!window.auditPageAgent) {
        window.auditPageAgent = new AuditPageAgent(config);
    }
    await window.auditPageAgent.init();
    return window.auditPageAgent;
}

/**
 * 初始化数据采集器
 */
function initDataCollector(pageAgent, apiBaseUrl) {
    window.auditDataCollector = new AuditDataCollector(pageAgent, apiBaseUrl);
    return window.auditDataCollector;
}

// 导出
if (typeof module !== 'undefined' && module.exports) {
    module.exports = { AuditPageAgent, AuditDataCollector, initPageAgent, initDataCollector };
}
