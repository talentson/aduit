/**
 * 审计系统 CSS 模块化架构文档 v1.0
 *
 * 设计原则：
 * 1. 按功能模块划分，单一职责
 * 2. 使用 CSS 变量统一主题
 * 3. 组件化复用，降低冗余
 * 4. 按加载优先级组织
 * 5. 移动端优先，响应式设计
 */

/* ============================================================
   一、CSS 文件结构说明
   ============================================================

├── css/
│   ├── index.css                 # 主入口文件（新增）
│   ├── audit-theme.css          # 主题变量与基础重置
│   ├── main.css                 # 全局样式（待简化）
│   ├── audit-system.css         # 旧版主样式（待迁移）
│   ├── monetization.css         # 付费功能样式（独立）
│   ├── monetization-responsive.css  # 付费功能响应式（独立）
│   │
│   └── components/              # 组件模块
│       ├── _variables.css       # CSS 变量定义（新增）
│       ├── layout.css           # 布局组件
│       ├── navigation.css       # 导航组件
│       ├── cards.css            # 卡片组件
│       ├── forms.css            # 表单组件
│       ├── buttons.css          # 按钮组件
│       ├── tables.css           # 表格组件（新增）
│       ├── alerts.css           # 警告提示（新增）
│       ├── modals.css           # 模态框组件（新增）
│       ├── upload.css           # 上传区域（新增）
│       ├── chat.css             # 聊天组件（新增）
│       ├── statistics.css       # 统计卡片（新增）
│       └── utilities.css         # 工具类（新增）

   ============================================================ */

/* ============================================================
   二、CSS 文件职责说明
   ============================================================ */

/**
 * index.css (主入口)
 * - 汇总所有CSS模块
 * - 定义加载顺序
 * - 处理CSS兼容性
 */

/**
 * audit-theme.css (主题层)
 * - 定义 CSS 变量（颜色、字体、间距等）
 * - 基础样式重置
 * - 全局排版样式
 * - 响应式断点定义
 * 
 * 优先级：最高，必须首先加载
 */

/**
 * main.css (全局层)
 * - 页面布局容器
 * - 页面头部样式
 * - 通用动画定义
 * - 打印样式
 * 
 * 优先级：次高，在主题之后加载
 */

/**
 * components/ (组件层)
 * 所有组件相互独立，可按需加载
 * 
 * 加载顺序建议：
 * 1. layout.css - 基础布局
 * 2. navigation.css - 导航菜单
 * 3. forms.css + buttons.css - 表单控件
 * 4. cards.css - 卡片容器
 * 5. tables.css - 数据表格
 * 6. alerts.css - 提示消息
 * 7. modals.css - 模态框
 * 8. upload.css - 文件上传
 * 9. chat.css - 聊天界面
 * 10. statistics.css - 统计展示
 * 11. utilities.css - 工具类
 */

/**
 * monetization.css + monetization-responsive.css
 * - 付费功能专属样式
 * - 升级弹窗、定价卡片
 * - 独立加载，按需引入
 * 
 * 优先级：按需，功能开关控制
 */

/* ============================================================
   三、CSS 变量系统
   ============================================================ */

/**
 * 颜色系统
 * 使用 HSL 色彩空间，便于主题切换
 */
:root {
    /* 主色调 - 蓝色系（审计专业感） */
    --primary-h: 220;
    --primary-s: 60%;
    --primary-l: 45%;
    --primary: hsl(var(--primary-h), var(--primary-s), var(--primary-l));
    --primary-light: hsl(var(--primary-h), var(--primary-s), 60%);
    --primary-dark: hsl(var(--primary-h), var(--primary-s), 35%);

    /* 辅助色 */
    --secondary: hsl(210, 15%, 40%);
    --accent: hsl(280, 60%, 50%);

    /* 功能色 */
    --success: hsl(150, 70%, 35%);
    --warning: hsl(35, 90%, 45%);
    --danger: hsl(0, 80%, 55%);
    --info: hsl(200, 70%, 45%);

    /* 中性色 */
    --gray-50: hsl(210, 20%, 98%);
    --gray-100: hsl(210, 20%, 95%);
    --gray-200: hsl(210, 18%, 90%);
    --gray-300: hsl(210, 16%, 80%);
    --gray-400: hsl(210, 14%, 65%);
    --gray-500: hsl(210, 12%, 50%);
    --gray-600: hsl(210, 10%, 35%);
    --gray-700: hsl(210, 8%, 25%);
    --gray-800: hsl(210, 6%, 18%);
    --gray-900: hsl(210, 4%, 12%);

    /* 映射到语义化变量 */
    --bg-primary: var(--gray-50);
    --bg-secondary: var(--gray-100);
    --bg-tertiary: var(--gray-200);
    --text-primary: var(--gray-800);
    --text-secondary: var(--gray-600);
    --text-muted: var(--gray-400);
    --border-color: var(--gray-300);
    --border-dark: var(--gray-400);

    /* 阴影系统 */
    --shadow-xs: 0 1px 2px 0 rgba(0, 0, 0, 0.05);
    --shadow-sm: 0 1px 3px 0 rgba(0, 0, 0, 0.1), 0 1px 2px 0 rgba(0, 0, 0, 0.06);
    --shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
    --shadow-md: 0 10px 15px -3px rgba(0, 0, 0, 0.1), 0 4px 6px -2px rgba(0, 0, 0, 0.05);
    --shadow-lg: 0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04);
    --shadow-xl: 0 25px 50px -12px rgba(0, 0, 0, 0.25);

    /* 圆角系统 */
    --radius-xs: 2px;
    --radius-sm: 4px;
    --radius: 8px;
    --radius-md: 12px;
    --radius-lg: 16px;
    --radius-xl: 24px;
    --radius-full: 9999px;

    /* 间距系统 */
    --space-0: 0;
    --space-1: 4px;
    --space-2: 8px;
    --space-3: 12px;
    --space-4: 16px;
    --space-5: 20px;
    --space-6: 24px;
    --space-8: 32px;
    --space-10: 40px;
    --space-12: 48px;
    --space-16: 64px;

    /* 字体系统 */
    --font-sans: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC',
                 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
    --font-mono: 'SF Mono', Monaco, 'Cascadia Code', 'Roboto Mono', Consolas, monospace;

    /* 字号系统 */
    --text-xs: 12px;
    --text-sm: 14px;
    --text-base: 16px;
    --text-lg: 18px;
    --text-xl: 20px;
    --text-2xl: 24px;
    --text-3xl: 30px;
    --text-4xl: 36px;

    /* 行高 */
    --leading-none: 1;
    --leading-tight: 1.25;
    --leading-normal: 1.5;
    --leading-relaxed: 1.625;
    --leading-loose: 2;

    /* 过渡动画 */
    --transition-fast: 150ms cubic-bezier(0.4, 0, 0.2, 1);
    --transition-base: 250ms cubic-bezier(0.4, 0, 0.2, 1);
    --transition-slow: 350ms cubic-bezier(0.4, 0, 0.2, 1);

    /* Z-index 层级 */
    --z-dropdown: 1000;
    --z-sticky: 1020;
    --z-fixed: 1030;
    --z-modal-backdrop: 1040;
    --z-modal: 1050;
    --z-popover: 1060;
    --z-tooltip: 1070;

    /* 断点（用于CSS自定义属性和JS） */
    --breakpoint-sm: 640px;
    --breakpoint-md: 768px;
    --breakpoint-lg: 1024px;
    --breakpoint-xl: 1280px;
    --breakpoint-2xl: 1536px;
}

/**
 * 暗色主题（可选扩展）
 */
@media (prefers-color-scheme: dark) {
    :root {
        --bg-primary: var(--gray-900);
        --bg-secondary: var(--gray-800);
        --bg-tertiary: var(--gray-700);
        --text-primary: var(--gray-100);
        --text-secondary: var(--gray-300);
        --text-muted: var(--gray-500);
        --border-color: var(--gray-700);
        --border-dark: var(--gray-600);
    }
}

/* ============================================================
   四、组件分类说明
   ============================================================ */

/**
 * 1. 布局组件 (Layout Components)
 *    - Container（容器）
 *    - Grid（网格）
 *    - Flexbox（弹性盒子）
 *    - Spacing（间距）
 *    文件：layout.css
 */

/**
 * 2. 导航组件 (Navigation Components)
 *    - Main Nav（主导航）
 *    - Tabs（标签页）
 *    - Breadcrumbs（面包屑）
 *    - Pagination（分页）
 *    文件：navigation.css
 */

/**
 * 3. 卡片组件 (Card Components)
 *    - Base Card（基础卡片）
 *    - Stat Card（统计卡片）
 *    - Issue Card（问题卡片）
 *    - Chart Card（图表卡片）
 *    文件：cards.css
 */

/**
 * 4. 表单组件 (Form Components)
 *    - Input（输入框）
 *    - Textarea（文本域）
 *    - Select（选择框）
 *    - Checkbox/Radio（复选/单选）
 *    - Range Slider（滑块）
 *    文件：forms.css
 */

/**
 * 5. 按钮组件 (Button Components)
 *    - Base Button（基础按钮）
 *    - Variants（变体：主要/次要/成功/警告/危险）
 *    - Sizes（尺寸：小/中/大）
 *    - States（状态：禁用/加载）
 *    文件：buttons.css
 */

/**
 * 6. 表格组件 (Table Components)
 *    - Base Table（基础表格）
 *    - Responsive Table（响应式表格）
 *    - Sortable Table（可排序表格）
 *    文件：tables.css
 */

/**
 * 7. 警告提示 (Alert Components)
 *    - Info Alert（信息提示）
 *    - Success Alert（成功提示）
 *    - Warning Alert（警告提示）
 *    - Error Alert（错误提示）
 *    文件：alerts.css
 */

/**
 * 8. 模态框 (Modal Components)
 *    - Base Modal（基础模态框）
 *    - Dialog（对话框）
 *    - Drawer（抽屉）
 *    文件：modals.css
 */

/**
 * 9. 上传区域 (Upload Components)
 *    - Upload Area（上传区域）
 *    - File List（文件列表）
 *    - Progress Bar（进度条）
 *    文件：upload.css
 */

/**
 * 10. 聊天组件 (Chat Components)
 *     - Chat Container（聊天容器）
 *     - Message（消息气泡）
 *     - Input Area（输入区域）
 *     文件：chat.css
 */

/**
 * 11. 统计展示 (Statistics Components)
 *     - Stats Grid（统计网格）
 *     - Progress Bar（进度条）
 *     - Badge（徽章）
 *     - Tag（标签）
 *     文件：statistics.css
 */

/**
 * 12. 工具类 (Utility Classes)
 *     - Text utilities（文本工具类）
 *     - Color utilities（颜色工具类）
 *     - Spacing utilities（间距工具类）
 *     - Display utilities（显示工具类）
 *     文件：utilities.css
 */

/* ============================================================
   五、最佳实践建议
   ============================================================ */

/**
 * 1. 命名规范
 * 
 * 使用 BEM (Block Element Modifier) 命名法：
 * .block { }                  // 块
 * .block__element { }         // 元素
 * .block--modifier { }        // 修饰符
 * 
 * 示例：
 * .card { }
 * .card__header { }
 * .card__body { }
 * .card--highlighted { }
 */

/**
 * 2. 选择器优化
 * 
 * ✅ 好的做法：
 * .nav-item { }
 * .nav-item.active { }
 * 
 * ❌ 避免的做法：
 * .nav ul li a.active { }      // 过深的嵌套
 * div.card { }                  // 标签选择器
 * .nav-item > div > span { }    // 过于具体
 */

/**
 * 3. 属性排序
 * 
 * 按以下顺序组织CSS属性：
 * 1. 定位（position, top, right, bottom, left, z-index）
 * 2. 盒模型（display, flex, grid, width, height, margin, padding）
 * 3. 字体排版（font, font-size, line-height, color, text-align）
 * 4. 视觉效果（background, border, border-radius, box-shadow）
 * 5. 动画（transition, animation）
 * 6. 其他（opacity, cursor, pointer-events）
 */

/**
 * 4. 使用 CSS 变量
 * 
 * ✅ 使用变量：
 * color: var(--primary);
 * padding: var(--space-4);
 * border-radius: var(--radius);
 * 
 * ❌ 硬编码值：
 * color: #1a365d;
 * padding: 16px;
 * border-radius: 8px;
 */

/**
 * 5. 响应式设计
 * 
 * 使用 mobile-first 策略：
 * 
 * // 默认（移动端）
 * .card {
 *   padding: var(--space-4);
 * }
 * 
 * // 平板
 * @media (min-width: 768px) {
 *   .card {
 *     padding: var(--space-6);
 *   }
 * }
 * 
 * // 桌面
 * @media (min-width: 1024px) {
 *   .card {
 *     padding: var(--space-8);
 *   }
 * }
 */

/**
 * 6. 性能优化
 * 
 * - 避免过度嵌套（不超过3层）
 * - 避免使用通配符选择器 *
 * - 避免使用 !important
 * - 使用 transform 和 opacity 做动画（GPU加速）
 * - 合并媒体查询
 * - 移除未使用的CSS（使用 PurgeCSS）
 */

/**
 * 7. 注释规范
 * 
 * 文件头部注释：
 * /**
 *  * 组件名称
 *  * 功能描述
 *  * 作者：xxx
 *  * 日期：2024-01-01
 *  *\/
 * 
 * 区域注释：
 * /* ==================== 区域名称 ==================== */
 * 
 * 单行注释（解释复杂逻辑）：
 * /* 使用 flexbox 实现水平居中 */
 */

/**
 * 8. 维护性
 * 
 * - 每个CSS文件专注单一职责
 * - 相关样式放在一起
 * - 添加版本号（便于缓存管理）
 * - 使用语义化的类名
 * - 定期重构和清理
 */

/* ============================================================
   六、迁移计划
   ============================================================ */

/**
 * 阶段 1：清理和整理（已完成）
 * ✅ 创建 components/ 目录
 * ✅ 创建基础组件文件
 * ✅ 建立变量系统
 */

/**
 * 阶段 2：拆分和模块化（进行中）
 * ⏳ 从 main.css 提取表格样式 → tables.css
 * ⏳ 从 main.css 提取警告样式 → alerts.css
 * ⏳ 从 main.css 提取模态框样式 → modals.css
 * ⏳ 从 audit-system.css 提取上传样式 → upload.css
 * ⏳ 从 audit-system.css 提取聊天样式 → chat.css
 * ⏳ 从 audit-system.css 提取统计样式 → statistics.css
 * ⏳ 提取工具类 → utilities.css
 */

/**
 * 阶段 3：优化和精简（待执行）
 * ⏳ 合并 main.css 和 audit-theme.css 的重复部分
 * ⏳ 移除 audit-system.css 中的冗余代码
 * ⏳ 创建 index.css 统一入口
 * ⏳ 优化加载顺序
 */

/**
 * 阶段 4：测试和验证（待执行）
 * ⏳ 测试所有功能模块样式
 * ⏳ 验证响应式设计
 * ⏳ 检查跨浏览器兼容性
 * ⏳ 性能测试
 */

/* ============================================================
   七、使用示例
   ============================================================ */

/**
 * HTML 引入顺序：
 *
 * <link rel="stylesheet" href="/static/css/audit-theme.css?v=1.0.0">
 * <link rel="stylesheet" href="/static/css/index.css?v=1.0.0">
 * 
 * 或者按需引入：
 * <link rel="stylesheet" href="/static/css/audit-theme.css">
 * <link rel="stylesheet" href="/static/css/components/layout.css">
 * <link rel="stylesheet" href="/static/css/components/navigation.css">
 * <link rel="stylesheet" href="/static/css/components/forms.css">
 * ...
 */

/**
 * JavaScript 动态加载：
 * 
 * function loadCSS(href) {
 *   const link = document.createElement('link');
 *   link.rel = 'stylesheet';
 *   link.href = href;
 *   document.head.appendChild(link);
 * }
 * 
 * // 按需加载聊天组件样式
 * if (needChat) {
 *   loadCSS('/static/css/components/chat.css');
 * }
 */

/* ============================================================
   八、问题与解决方案
   ============================================================ */

/**
 * 问题 1：CSS 文件过大，加载慢
 * 解决：
 * - 使用 CSS 模块化，按需加载
 * - 开启 gzip/brotli 压缩
 * - 使用 CDN 加速
 * - 内联关键 CSS（首屏渲染）
 */

/**
 * 问题 2：样式冲突
 * 解决：
 * - 使用 BEM 命名法
 * - 使用 CSS 作用域
 * - 避免使用过泛的选择器
 * - 使用 CSS 变量减少重复
 */

/**
 * 问题 3：维护困难
 * 解决：
 * - 模块化组织
 * - 添加详细注释
 * - 统一代码规范
 * - 定期重构
 */

/**
 * 问题 4：响应式适配复杂
 * 解决：
 * - 使用移动端优先策略
 * - 统一断点变量
 * - 使用相对单位（rem, %, vw, vh）
 * - 测试多种设备
 */

/* ============================================================
   九、参考资料
   ============================================================ */

/**
 * - BEM 命名法：http://getbem.com/
 * - CSS 变量：https://developer.mozilla.org/zh-CN/docs/Web/CSS/Using_CSS_custom_properties
 * - Flexbox：https://css-tricks.com/snippets/css/a-guide-to-flexbox/
 * - Grid Layout：https://css-tricks.com/snippets/css/complete-guide-grid/
 * - 最佳实践：https://github.com/AllThingsSmitty/css-protips
 */

/* ============================================================
   结束
   ============================================================ */
