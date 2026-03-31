/**
 * 项目列表组件
 * 负责处理项目列表展示和交互
 */

class Projects {
    constructor() {
        this.projects = [
            {
                id: 1,
                name: 'XX市2023年度财政预算执行审计',
                organization: 'XX市财政局',
                period: '2023年1月-12月',
                status: 'active'
            },
            {
                id: 2,
                name: 'XX县2023年度保障性住房审计',
                organization: 'XX县住建局',
                period: '2023年1月-12月',
                status: 'pending'
            },
            {
                id: 3,
                name: 'XX医院2023年度财务审计',
                organization: 'XX医院',
                period: '2023年1月-12月',
                status: 'completed'
            }
        ];
        this.init();
    }

    init() {
        this.renderProjects();
        this.bindEvents();
    }

    renderProjects() {
        const projectList = document.querySelector('.project-list');
        projectList.innerHTML = '';

        this.projects.forEach(project => {
            const projectItem = this.createProjectItem(project);
            projectList.appendChild(projectItem);
        });
    }

    createProjectItem(project) {
        const item = document.createElement('div');
        item.className = 'project-item';
        item.dataset.id = project.id;

        const statusClass = {
            'active': 'status-active',
            'pending': 'status-pending',
            'completed': 'status-completed'
        }[project.status] || 'status-active';

        const statusText = {
            'active': '进行中',
            'pending': '待审核',
            'completed': '已完成'
        }[project.status] || '进行中';

        item.innerHTML = `
            <div class="project-icon">🏢</div>
            <div class="project-info">
                <div class="project-name">${project.name}</div>
                <div class="project-meta">被审计单位: ${project.organization} | 审计期间: ${project.period}</div>
            </div>
            <span class="project-status ${statusClass}">${statusText}</span>
        `;

        return item;
    }

    bindEvents() {
        // 为项目项添加点击事件
        const projectItems = document.querySelectorAll('.project-item');
        projectItems.forEach(item => {
            item.addEventListener('click', () => {
                this.handleProjectClick(item);
            });
        });
    }

    handleProjectClick(item) {
        // 处理项目点击事件
        const projectId = item.dataset.id;
        const project = this.projects.find(p => p.id == projectId);
        if (project) {
            console.log('点击项目:', project.name);
            // 这里可以添加项目详情页面跳转逻辑
        }
    }

    addProject(project) {
        // 添加新项目
        this.projects.push(project);
        this.renderProjects();
        this.bindEvents();
    }

    updateProject(id, updates) {
        // 更新项目
        const index = this.projects.findIndex(p => p.id == id);
        if (index !== -1) {
            this.projects[index] = {
                ...this.projects[index],
                ...updates
            };
            this.renderProjects();
            this.bindEvents();
        }
    }

    deleteProject(id) {
        // 删除项目
        this.projects = this.projects.filter(p => p.id != id);
        this.renderProjects();
        this.bindEvents();
    }
}

// 导出组件
export default Projects;