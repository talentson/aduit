/**
 * 导航组件
 * 负责处理系统导航逻辑
 */

class Navigation {
    constructor() {
        this.navLinks = document.querySelectorAll('.nav-link');
        this.init();
    }

    init() {
        this.bindEvents();
    }

    bindEvents() {
        // 导航链接点击事件
        this.navLinks.forEach(link => {
            link.addEventListener('click', (e) => {
                e.preventDefault();
                this.handleNavClick(link);
            });
        });
    }

    handleNavClick(link) {
        // 移除所有活动状态
        this.navLinks.forEach(item => {
            item.classList.remove('active');
        });

        // 添加活动状态
        link.classList.add('active');

        // 获取目标页面
        const target = link.getAttribute('href').substring(1);
        this.loadContent(target);
    }

    loadContent(target) {
        console.log('加载内容:', target);
        // 这里可以添加内容加载逻辑
        // 例如通过AJAX加载不同页面内容
    }
}

// 导出组件
export default Navigation;