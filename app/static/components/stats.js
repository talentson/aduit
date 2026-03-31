/**
 * 统计卡片组件
 * 负责处理系统统计数据展示
 */

class Stats {
    constructor() {
        this.statsData = {
            activeProjects: 12,
            pendingProjects: 5,
            completedProjects: 45,
            newProjects: 8
        };
        this.init();
    }

    init() {
        this.updateStats();
        this.bindEvents();
    }

    updateStats() {
        // 更新统计数据
        document.querySelector('.stat-card:nth-child(1) .stat-number').textContent = this.statsData.activeProjects;
        document.querySelector('.stat-card:nth-child(2) .stat-number').textContent = this.statsData.pendingProjects;
        document.querySelector('.stat-card:nth-child(3) .stat-number').textContent = this.statsData.completedProjects;
        document.querySelector('.stat-card:nth-child(4) .stat-number').textContent = this.statsData.newProjects;
    }

    bindEvents() {
        // 为统计卡片添加点击事件
        const statCards = document.querySelectorAll('.stat-card');
        statCards.forEach(card => {
            card.addEventListener('click', () => {
                this.handleCardClick(card);
            });
        });
    }

    handleCardClick(card) {
        // 处理统计卡片点击事件
        const label = card.querySelector('.stat-label').textContent;
        console.log('点击统计卡片:', label);
        // 这里可以添加相应的操作逻辑
    }

    updateData(data) {
        // 更新统计数据
        this.statsData = {
            ...this.statsData,
            ...data
        };
        this.updateStats();
    }
}

// 导出组件
export default Stats;