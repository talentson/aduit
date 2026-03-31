class MonetizationManager {
  constructor() {
    this.currentTier = 'free';
    this.usageMetrics = {
      documentsAnalyzed: 0,
      aiQueriesUsed: 0,
      storageUsed: 0,
      revenue: 0
    };
    this.abTests = new Map();
    this.events = [];
    this.init();
  }

  init() {
    this.loadUserTier();
    this.loadUsageMetrics();
    this.initializeABTests();
    this.startTracking();
  }

  loadUserTier() {
    const savedTier = localStorage.getItem('user_tier');
    if (savedTier) {
      this.currentTier = savedTier;
    }
  }

  saveUserTier(tier) {
    this.currentTier = tier;
    localStorage.setItem('user_tier', tier);
    this.trackEvent('upgrade', 'subscription', { tier });
  }

  loadUsageMetrics() {
    const saved = localStorage.getItem('usage_metrics');
    if (saved) {
      this.usageMetrics = JSON.parse(saved);
    }
  }

  saveUsageMetrics() {
    localStorage.setItem('usage_metrics', JSON.stringify(this.usageMetrics));
  }

  getSubscriptionTiers() {
    return [
      {
        id: 'free',
        name: '免费版',
        price: 0,
        billingCycle: 'monthly',
        features: [
          '每月5次审计分析',
          '基础AI助手',
          '最多上传10个文档',
          '基础报告生成',
          '社区支持'
        ],
        limits: {
          documentsPerMonth: 10,
          analysesPerMonth: 5,
          aiQueriesPerDay: 10,
          storageGB: 1
        },
        highlight: false
      },
      {
        id: 'pro',
        name: '专业版',
        price: 299,
        billingCycle: 'monthly',
        features: [
          '无限审计分析',
          '高级AI助手',
          '无限文档上传',
          '高级报告生成',
          '银行流水深度分析',
          '知识库完整访问',
          '优先技术支持',
          'API访问权限'
        ],
        limits: {
          documentsPerMonth: -1,
          analysesPerMonth: -1,
          aiQueriesPerDay: -1,
          storageGB: 50
        },
        highlight: true,
        badge: '最受欢迎'
      },
      {
        id: 'enterprise',
        name: '企业版',
        price: 999,
        billingCycle: 'monthly',
        features: [
          '专业版所有功能',
          '多用户协作',
          '自定义审计规则',
          '私有化部署支持',
          '专属客户经理',
          'SLA保障',
          '数据导出API',
          '定制化开发',
          '培训服务'
        ],
        limits: {
          documentsPerMonth: -1,
          analysesPerMonth: -1,
          aiQueriesPerDay: -1,
          storageGB: 500
        },
        highlight: false,
        badge: '企业首选'
      }
    ];
  }

  getCurrentTier() {
    return this.getSubscriptionTiers().find(t => t.id === this.currentTier);
  }

  canUseFeature(feature) {
    const tier = this.getCurrentTier();
    if (!tier) return false;

    const featureLimits = {
      'audit_analysis': tier.limits.analysesPerMonth,
      'ai_assistant': tier.limits.aiQueriesPerDay,
      'document_upload': tier.limits.documentsPerMonth,
      'bank_flow_analysis': tier.id !== 'free',
      'advanced_reports': tier.id !== 'free',
      'knowledge_base': tier.id !== 'free',
      'api_access': tier.id === 'pro' || tier.id === 'enterprise',
      'custom_rules': tier.id === 'enterprise',
      'multi_user': tier.id === 'enterprise'
    };

    const limit = featureLimits[feature];
    if (limit === undefined) return true;
    if (limit === -1) return true;
    if (typeof limit === 'boolean') return limit;

    const usage = this.getFeatureUsage(feature);
    return usage < limit;
  }

  getFeatureUsage(feature) {
    const usageMap = {
      'audit_analysis': this.usageMetrics.documentsAnalyzed,
      'ai_assistant': this.usageMetrics.aiQueriesUsed,
      'document_upload': this.usageMetrics.documentsAnalyzed
    };
    return usageMap[feature] || 0;
  }

  incrementUsage(feature) {
    if (feature === 'audit_analysis') {
      this.usageMetrics.documentsAnalyzed++;
    } else if (feature === 'ai_assistant') {
      this.usageMetrics.aiQueriesUsed++;
    }
    this.saveUsageMetrics();
    this.checkUsageLimits();
  }

  checkUsageLimits() {
    const tier = this.getCurrentTier();
    if (!tier) return;

    const usagePercentage = this.getUsagePercentage('audit_analysis');
    if (usagePercentage >= 80 && usagePercentage < 100) {
      this.showUpgradePrompt('您已使用80%的月度额度，考虑升级以获得更多资源');
    } else if (usagePercentage >= 100) {
      this.showUpgradePrompt('您已达到月度额度上限，请升级以继续使用');
    }
  }

  getUsagePercentage(feature) {
    const tier = this.getCurrentTier();
    if (!tier) return 0;

    const limit = tier.limits.analysesPerMonth;
    if (limit === -1) return 0;

    const usage = this.getFeatureUsage(feature);
    return (usage / limit) * 100;
  }

  initializeABTests() {
    this.abTests.set('pricing_display', {
      id: 'pricing_display',
      name: '定价展示方式测试',
      variants: [
        {
          id: 'control',
          name: '标准定价',
          config: { showMonthlyPrice: true, highlightSavings: false },
          traffic: 50
        },
        {
          id: 'variant_a',
          name: '突出节省',
          config: { showMonthlyPrice: true, highlightSavings: true, savingsText: '年付省20%' },
          traffic: 50
        }
      ],
      status: 'running',
      metrics: { impressions: 0, clicks: 0, conversions: 0, revenue: 0 }
    });

    this.abTests.set('upgrade_button', {
      id: 'upgrade_button',
      name: '升级按钮文案测试',
      variants: [
        {
          id: 'control',
          name: '立即升级',
          config: { text: '立即升级', color: 'primary' },
          traffic: 33
        },
        {
          id: 'variant_a',
          name: '开始免费试用',
          config: { text: '开始免费试用', color: 'success' },
          traffic: 33
        },
        {
          id: 'variant_b',
          name: '解锁全部功能',
          config: { text: '解锁全部功能', color: 'warning' },
          traffic: 34
        }
      ],
      status: 'running',
      metrics: { impressions: 0, clicks: 0, conversions: 0, revenue: 0 }
    });

    this.abTests.set('pricing_position', {
      id: 'pricing_position',
      name: '定价页面位置测试',
      variants: [
        {
          id: 'control',
          name: '侧边栏',
          config: { position: 'sidebar' },
          traffic: 50
        },
        {
          id: 'variant_a',
          name: '顶部横幅',
          config: { position: 'top-banner' },
          traffic: 50
        }
      ],
      status: 'running',
      metrics: { impressions: 0, clicks: 0, conversions: 0, revenue: 0 }
    });
  }

  getABTestVariant(testId) {
    const test = this.abTests.get(testId);
    if (!test || test.status !== 'running') return null;

    const savedVariant = localStorage.getItem(`ab_test_${testId}`);
    if (savedVariant) {
      return test.variants.find(v => v.id === savedVariant);
    }

    const random = Math.random() * 100;
    let cumulative = 0;
    for (const variant of test.variants) {
      cumulative += variant.traffic;
      if (random <= cumulative) {
        localStorage.setItem(`ab_test_${testId}`, variant.id);
        return variant;
      }
    }

    return test.variants[0];
  }

  trackEvent(type, component, metadata = {}) {
    const event = {
      type,
      component,
      timestamp: new Date(),
      tier: this.currentTier,
      metadata
    };
    this.events.push(event);
    this.saveEvents();

    if (type === 'conversion') {
      this.updateABTestMetrics(component, 'conversions', metadata.revenue || 0);
    } else if (type === 'click') {
      this.updateABTestMetrics(component, 'clicks', 0);
    } else if (type === 'view') {
      this.updateABTestMetrics(component, 'impressions', 0);
    }
  }

  updateABTestMetrics(testId, metric, revenue) {
    const test = this.abTests.get(testId);
    if (test) {
      test.metrics[metric]++;
      if (revenue > 0) {
        test.metrics.revenue += revenue;
      }
    }
  }

  saveEvents() {
    const recentEvents = this.events.slice(-1000);
    localStorage.setItem('monetization_events', JSON.stringify(recentEvents));
  }

  loadEvents() {
    const saved = localStorage.getItem('monetization_events');
    if (saved) {
      this.events = JSON.parse(saved);
    }
  }

  startTracking() {
    this.loadEvents();
    this.trackPageViews();
    this.trackFeatureUsage();
    this.trackUpgradeIntent();
  }

  trackPageViews() {
    document.addEventListener('DOMContentLoaded', () => {
      const page = window.location.pathname;
      this.trackEvent('view', 'page', { page });
    });
  }

  trackFeatureUsage() {
    document.querySelectorAll('[data-feature]').forEach(el => {
      el.addEventListener('click', (e) => {
        const feature = e.target.dataset.feature;
        if (!this.canUseFeature(feature)) {
          e.preventDefault();
          this.showUpgradePrompt(`此功能需要升级到专业版或更高版本`);
          return;
        }
        this.incrementUsage(feature);
        this.trackEvent('click', 'feature', { feature });
      });
    });
  }

  trackUpgradeIntent() {
    document.querySelectorAll('[data-upgrade]').forEach(el => {
      el.addEventListener('click', () => {
        const tier = el.dataset.upgrade;
        this.trackEvent('click', 'upgrade_button', { targetTier: tier });
      });
    });
  }

  showUpgradePrompt(message) {
    const modal = document.createElement('div');
    modal.className = 'upgrade-modal-overlay';
    modal.innerHTML = `
      <div class="upgrade-modal">
        <div class="upgrade-modal-header">
          <h3>升级您的账户</h3>
          <button class="upgrade-modal-close" onclick="this.parentElement.parentElement.parentElement.remove()">×</button>
        </div>
        <div class="upgrade-modal-body">
          <p class="upgrade-message">${message}</p>
          <div class="upgrade-benefits">
            <div class="benefit-item">
              <span class="benefit-icon">✓</span>
              <span>无限审计分析</span>
            </div>
            <div class="benefit-item">
              <span class="benefit-icon">✓</span>
              <span>高级AI助手</span>
            </div>
            <div class="benefit-item">
              <span class="benefit-icon">✓</span>
              <span>优先技术支持</span>
            </div>
            <div class="benefit-item">
              <span class="benefit-icon">✓</span>
              <span>API访问权限</span>
            </div>
          </div>
        </div>
        <div class="upgrade-modal-footer">
          <button class="btn-upgrade-primary" onclick="window.monetizationManager.showPricingPage()">
            查看定价方案
          </button>
          <button class="btn-upgrade-secondary" onclick="this.parentElement.parentElement.parentElement.remove()">
            稍后再说
          </button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    this.trackEvent('view', 'upgrade_modal', { message });
  }

  showPricingPage() {
    const pricingModal = document.createElement('div');
    pricingModal.className = 'pricing-modal-overlay';
    pricingModal.innerHTML = `
      <div class="pricing-modal">
        <div class="pricing-modal-header">
          <h2>选择适合您的方案</h2>
          <button class="pricing-modal-close" onclick="this.parentElement.parentElement.parentElement.remove()">×</button>
        </div>
        <div class="pricing-toggle">
          <button class="pricing-toggle-btn active" data-cycle="monthly">月付</button>
          <button class="pricing-toggle-btn" data-cycle="yearly">年付<span class="savings-badge">省20%</span></button>
        </div>
        <div class="pricing-cards" id="pricingCards">
          ${this.renderPricingCards()}
        </div>
      </div>
    `;
    document.body.appendChild(pricingModal);
    this.trackEvent('view', 'pricing_page', {});
    this.initializePricingInteractions();
  }

  renderPricingCards() {
    const tiers = this.getSubscriptionTiers();
    const abVariant = this.getABTestVariant('pricing_display');
    const showSavings = abVariant?.config?.highlightSavings || false;

    return tiers.map(tier => `
      <div class="pricing-card ${tier.highlight ? 'highlighted' : ''} ${this.currentTier === tier.id ? 'current' : ''}">
        ${tier.badge ? `<div class="pricing-badge">${tier.badge}</div>` : ''}
        <div class="pricing-header">
          <h3 class="pricing-name">${tier.name}</h3>
          <div class="pricing-price">
            <span class="price-amount">¥${tier.price}</span>
            <span class="price-period">/月</span>
            ${showSavings && tier.price > 0 ? `<div class="price-savings">年付省¥${Math.round(tier.price * 12 * 0.2)}</div>` : ''}
          </div>
        </div>
        <ul class="pricing-features">
          ${tier.features.map(f => `<li><span class="feature-check">✓</span>${f}</li>`).join('')}
        </ul>
        <button class="pricing-cta ${tier.id === this.currentTier ? 'current-tier' : ''}" 
                data-tier="${tier.id}"
                ${tier.id === this.currentTier ? 'disabled' : ''}>
          ${tier.id === this.currentTier ? '当前方案' : this.getUpgradeButtonText(tier.id)}
        </button>
      </div>
    `).join('');
  }

  getUpgradeButtonText(tierId) {
    const abVariant = this.getABTestVariant('upgrade_button');
    return abVariant?.config?.text || '立即升级';
  }

  initializePricingInteractions() {
    document.querySelectorAll('.pricing-toggle-btn').forEach(btn => {
      btn.addEventListener('click', (e) => {
        document.querySelectorAll('.pricing-toggle-btn').forEach(b => b.classList.remove('active'));
        e.target.classList.add('active');
        const cycle = e.target.dataset.cycle;
        this.updatePricingDisplay(cycle);
        this.trackEvent('click', 'billing_cycle_toggle', { cycle });
      });
    });

    document.querySelectorAll('.pricing-cta').forEach(btn => {
      btn.addEventListener('click', (e) => {
        const tier = e.target.dataset.tier;
        if (tier && tier !== this.currentTier) {
          this.handleUpgrade(tier);
        }
      });
    });
  }

  updatePricingDisplay(cycle) {
    const cards = document.getElementById('pricingCards');
    if (cards) {
      const tiers = this.getSubscriptionTiers();
      const multiplier = cycle === 'yearly' ? 0.8 : 1;
      
      tiers.forEach((tier, index) => {
        const card = cards.children[index];
        const priceAmount = card.querySelector('.price-amount');
        const adjustedPrice = Math.round(tier.price * multiplier);
        priceAmount.textContent = `¥${adjustedPrice}`;
      });
    }
  }

  handleUpgrade(tierId) {
    this.trackEvent('click', 'upgrade_cta', { targetTier: tierId });
    
    const tier = this.getSubscriptionTiers().find(t => t.id === tierId);
    if (!tier) return;

    if (tier.price === 0) {
      this.saveUserTier(tierId);
      this.showSuccessMessage('已切换到免费版');
      return;
    }

    this.showPaymentModal(tier);
  }

  showPaymentModal(tier) {
    const modal = document.createElement('div');
    modal.className = 'payment-modal-overlay';
    modal.innerHTML = `
      <div class="payment-modal">
        <div class="payment-header">
          <h3>完成支付</h3>
          <button class="payment-close" onclick="this.parentElement.parentElement.parentElement.remove()">×</button>
        </div>
        <div class="payment-body">
          <div class="payment-summary">
            <div class="summary-item">
              <span>方案</span>
              <span>${tier.name}</span>
            </div>
            <div class="summary-item">
              <span>价格</span>
              <span class="summary-price">¥${tier.price}/月</span>
            </div>
          </div>
          <div class="payment-methods">
            <h4>选择支付方式</h4>
            <div class="payment-options">
              <label class="payment-option">
                <input type="radio" name="payment" value="alipay" checked>
                <span class="payment-label">
                  <span class="payment-icon">💳</span>
                  支付宝
                </span>
              </label>
              <label class="payment-option">
                <input type="radio" name="payment" value="wechat">
                <span class="payment-label">
                  <span class="payment-icon">💚</span>
                  微信支付
                </span>
              </label>
              <label class="payment-option">
                <input type="radio" name="payment" value="credit_card">
                <span class="payment-label">
                  <span class="payment-icon">💳</span>
                  银行卡
                </span>
              </label>
            </div>
          </div>
        </div>
        <div class="payment-footer">
          <button class="btn-pay" onclick="window.monetizationManager.processPayment('${tier.id}')">
            确认支付 ¥${tier.price}
          </button>
          <p class="payment-secure">🔒 安全支付 · 7天无理由退款</p>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    this.trackEvent('view', 'payment_modal', { tier: tier.id });
  }

  processPayment(tierId) {
    const tier = this.getSubscriptionTiers().find(t => t.id === tierId);
    if (!tier) return;

    this.trackEvent('conversion', 'payment', { 
      tier: tierId, 
      revenue: tier.price,
      paymentMethod: document.querySelector('input[name="payment"]:checked')?.value
    });

    this.usageMetrics.revenue += tier.price;
    this.saveUsageMetrics();
    this.saveUserTier(tierId);

    document.querySelector('.payment-modal-overlay')?.remove();
    this.showSuccessMessage('升级成功！您现在可以使用所有专业版功能');
    
    setTimeout(() => {
      window.location.reload();
    }, 2000);
  }

  showSuccessMessage(message) {
    const toast = document.createElement('div');
    toast.className = 'success-toast';
    toast.innerHTML = `
      <span class="toast-icon">✓</span>
      <span class="toast-message">${message}</span>
    `;
    document.body.appendChild(toast);
    
    setTimeout(() => {
      toast.classList.add('show');
    }, 100);

    setTimeout(() => {
      toast.classList.remove('show');
      setTimeout(() => toast.remove(), 300);
    }, 3000);
  }

  getAnalytics() {
    const conversionRate = this.events.filter(e => e.type === 'conversion').length / 
                          Math.max(this.events.filter(e => e.type === 'view').length, 1);
    
    const clickThroughRate = this.events.filter(e => e.type === 'click').length / 
                            Math.max(this.events.filter(e => e.type === 'view').length, 1);

    return {
      totalEvents: this.events.length,
      conversions: this.events.filter(e => e.type === 'conversion').length,
      revenue: this.usageMetrics.revenue,
      conversionRate: (conversionRate * 100).toFixed(2),
      clickThroughRate: (clickThroughRate * 100).toFixed(2),
      abTestsResults: Array.from(this.abTests.entries()).map(([id, test]) => ({
        id,
        name: test.name,
        metrics: test.metrics,
        conversionRate: (test.metrics.conversions / Math.max(test.metrics.impressions, 1) * 100).toFixed(2)
      }))
    };
  }
}

window.monetizationManager = new MonetizationManager();
