/**
 * 统一API客户端
 * 处理所有后端API调用
 *
 * 注意：此文件中的API路径已与后端实际路由对齐
 */

class ApiClient {
    constructor() {
        this.baseURL = '';
        this.defaultHeaders = {
            'Content-Type': 'application/json',
        };
    }

    async request(url, options = {}) {
        const config = {
            ...options,
            headers: {
                ...this.defaultHeaders,
                ...options.headers,
            },
        };

        try {
            console.log(`[API请求] ${config.method || 'GET'} ${url}`);
            const response = await fetch(url, config);

            const contentType = response.headers.get('content-type');
            if (!contentType || !contentType.includes('application/json')) {
                return response;
            }

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.detail || data.message || `HTTP ${response.status}`);
            }

            return data;
        } catch (error) {
            console.error('[API错误]', error);
            throw error;
        }
    }

    get(url, options = {}) {
        return this.request(url, { ...options, method: 'GET' });
    }

    post(url, data, options = {}) {
        return this.request(url, {
            ...options,
            method: 'POST',
            body: JSON.stringify(data),
        });
    }

    put(url, data, options = {}) {
        return this.request(url, {
            ...options,
            method: 'PUT',
            body: JSON.stringify(data),
        });
    }

    delete(url, options = {}) {
        return this.request(url, { ...options, method: 'DELETE' });
    }
}

const apiClient = new ApiClient();

const AuditAPI = {
    async getProjects() {
        return apiClient.get('/api/v1/audit/projects');
    },

    async createProject(data) {
        return apiClient.post('/api/v1/audit/projects', data);
    },

    async analyzeIssues(data) {
        return apiClient.post('/api/v1/dl/analyze', data);
    },

    async getAnalysisResults(projectId) {
        return apiClient.get(`/api/v1/dl/results/${projectId}`);
    },

    async startProject(projectId) {
        return apiClient.post(`/api/v1/audit/projects/${projectId}/start`);
    },

    async completeProject(projectId) {
        return apiClient.post(`/api/v1/audit/projects/${projectId}/complete`);
    },

    async archiveProject(projectId) {
        return apiClient.post(`/api/v1/audit/projects/${projectId}/archive`);
    },

    async updateProject(projectId, data) {
        return apiClient.put(`/api/v1/audit/projects/${projectId}`, data);
    },

    async generateNotification(projectId) {
        return apiClient.post(`/api/v1/audit/projects/${projectId}/generate-notification`);
    },

    async generatePlan(projectId) {
        return apiClient.post(`/api/v1/audit/projects/${projectId}/generate-plan`);
    },
};

const WorkingPaperAPI = {
    async getWorkingPapers(projectId = null, page = 1, pageSize = 10) {
        const params = new URLSearchParams();
        if (projectId) params.append('project_id', projectId);
        params.append('page', page);
        params.append('page_size', pageSize);
        return apiClient.get(`/api/v1/working-paper/?${params.toString()}`);
    },

    async getWorkingPaper(paperId) {
        return apiClient.get(`/api/v1/working-paper/${paperId}`);
    },

    async generateFromForensics(forensicsId, template = 'standard') {
        return apiClient.post(`/api/v1/working-paper/from-forensics?forensics_id=${forensicsId}&template=${template}`);
    },

    async updateWorkingPaper(paperId, data) {
        return apiClient.put(`/api/v1/working-paper/${paperId}`, data);
    },

    async deleteWorkingPaper(paperId) {
        return apiClient.delete(`/api/v1/working-paper/${paperId}`);
    },

    async getTemplates() {
        return apiClient.get('/api/v1/working-paper/templates');
    },
};

const EvidenceAPI = {
    async getEvidenceForms(projectId = null, page = 1, pageSize = 10) {
        const params = new URLSearchParams();
        if (projectId) params.append('project_id', projectId);
        params.append('page', page);
        params.append('page_size', pageSize);
        return apiClient.get(`/api/v1/evidence/?${params.toString()}`);
    },

    async getEvidenceForm(evidenceId) {
        return apiClient.get(`/api/v1/evidence/${evidenceId}`);
    },

    async generateFromAnalysis(analysisResult, projectId) {
        return apiClient.post(`/api/v1/evidence/generate?project_id=${projectId}`, analysisResult);
    },

    async updateEvidenceForm(evidenceId, data) {
        return apiClient.put(`/api/v1/evidence/${evidenceId}`, data);
    },

    async deleteEvidenceForm(evidenceId) {
        return apiClient.delete(`/api/v1/evidence/${evidenceId}`);
    },
};

const ReportAPI = {
    async getReports(projectId = null, page = 1, pageSize = 10) {
        const params = new URLSearchParams();
        if (projectId) params.append('project_id', projectId);
        params.append('page', page);
        params.append('page_size', pageSize);
        return apiClient.get(`/api/v1/audit/reports/?${params.toString()}`);
    },

    async getReport(reportId) {
        return apiClient.get(`/api/v1/audit/reports/${reportId}`);
    },

    async generateReport(projectId, reportType = '征求意见稿') {
        return apiClient.post(`/api/v1/audit/reports/generate?project_id=${projectId}&report_type=${reportType}`);
    },

    async updateReport(reportId, data) {
        return apiClient.put(`/api/v1/audit/reports/${reportId}`, data);
    },

    async deleteReport(reportId) {
        return apiClient.delete(`/api/v1/audit/reports/${reportId}`);
    },

    async proofreadReport(reportId) {
        return apiClient.post(`/api/v1/audit/reports/${reportId}/proofread`);
    },

    async formatReport(reportId) {
        return apiClient.post(`/api/v1/audit/reports/${reportId}/format`);
    },
};

const DocumentAPI = {
    async uploadDocument(file, category = null, projectId = null) {
        const formData = new FormData();
        formData.append('file', file);
        const params = new URLSearchParams();
        if (category) params.append('category', category);
        if (projectId) params.append('project_id', projectId);
        const qs = params.toString();
        return apiClient.post(`/api/v1/knowledge/upload${qs ? '?' + qs : ''}`, formData, {
            headers: {},
        });
    },

    async generateReport(data) {
        return apiClient.post('/api/v1/document/generate', data);
    },

    async getDocuments() {
        return apiClient.get('/api/v1/document/list');
    },

    async parseDocument(files) {
        const formData = new FormData();
        for (const file of files) {
            formData.append('files', file);
        }
        return apiClient.post('/api/v1/document/parse', formData, {
            headers: {},
        });
    },
};

const AIAPI = {
    async sendMessage(message, context = {}) {
        return apiClient.post('/api/v1/ai/chat', {
            message,
            context,
        });
    },

    async getRecommendations(projectId) {
        return apiClient.post('/api/v1/ai/assist', {
            query: '',
            context: { project_id: projectId },
        });
    },

    async batchAnalyze(data) {
        return apiClient.post('/api/v1/ai/analyze', data);
    },
};

const BankFlowAPI = {
    async uploadBankFlow(file) {
        const formData = new FormData();
        formData.append('files', file);
        return apiClient.post('/bank-flow/import', formData, {
            headers: {},
        });
    },

    async analyzeBankFlow(data) {
        return apiClient.post('/api/v1/bank-flow/analyze', data);
    },

    async getBankFlowResults(analysisId) {
        return apiClient.get(`/bank-flow/results/${analysisId}`);
    },

    async exportReport(analysisId, format = 'excel') {
        return apiClient.get(`/bank-flow/export/${analysisId}?format=${format}`);
    },
};

const KnowledgeAPI = {
    async search(query, category = '') {
        return apiClient.get(`/api/v1/knowledge/search?q=${encodeURIComponent(query)}&category=${category}`);
    },

    async addKnowledge(data) {
        return apiClient.post('/api/v1/knowledge/add', data);
    },

    async getCategories() {
        return apiClient.get('/api/v1/knowledge/categories');
    },
};

const SelfLearningAPI = {
    async getStats() {
        return apiClient.get('/self-learning/status');
    },

    async triggerActiveLearning() {
        return apiClient.post('/self-learning/start');
    },

    async prioritizeIssues(issues) {
        return apiClient.post('/self-learning/evolution/prioritize', { issues });
    },

    async riskAssessment(issues) {
        return apiClient.post('/self-learning/evolution/risk-assessment', { issues });
    },
};

const DataCollectionAPI = {
    async submitData(data) {
        return apiClient.post('/api/v1/data-collection/collect', data);
    },

    async getStatus() {
        return apiClient.get('/api/v1/data-collection/statistics');
    },
};

const WebSearchAPI = {
    async search(query, options = {}) {
        return apiClient.post('/web-search', { query, ...options });
    },

    async scrape(url) {
        return apiClient.post('/web-scraper/scrape', { url });
    },
};

const BackupAPI = {
    async createBackup() {
        return apiClient.post('/backup/create');
    },

    async restoreBackup(backupId) {
        return apiClient.post(`/backup/restore/${backupId}`);
    },

    async listBackups() {
        return apiClient.get('/backup/list');
    },
};

if (typeof module !== 'undefined' && module.exports) {
    module.exports = {
        apiClient,
        AuditAPI,
        WorkingPaperAPI,
        EvidenceAPI,
        ReportAPI,
        DocumentAPI,
        AIAPI,
        BankFlowAPI,
        KnowledgeAPI,
        SelfLearningAPI,
        DataCollectionAPI,
        WebSearchAPI,
        BackupAPI,
    };
}
