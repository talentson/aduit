export interface SubscriptionTier {
  id: string;
  name: string;
  price: number;
  billingCycle: 'monthly' | 'yearly';
  features: string[];
  limits: {
    documentsPerMonth: number;
    analysesPerMonth: number;
    aiQueriesPerDay: number;
    storageGB: number;
  };
  highlight?: boolean;
  badge?: string;
}

export interface UsageMetrics {
  documentsAnalyzed: number;
  aiQueriesUsed: number;
  storageUsed: number;
  revenue: number;
}

export interface MonetizationEvent {
  type: 'view' | 'click' | 'conversion' | 'upgrade' | 'downgrade';
  component: string;
  tier?: string;
  timestamp: Date;
  userId?: string;
  metadata?: Record<string, any>;
}

export interface ABTestVariant {
  id: string;
  name: string;
  config: Record<string, any>;
  traffic: number;
}

export interface ABTest {
  id: string;
  name: string;
  variants: ABTestVariant[];
  startDate: Date;
  endDate?: Date;
  status: 'running' | 'completed' | 'paused';
  metrics: {
    impressions: number;
    clicks: number;
    conversions: number;
    revenue: number;
  };
}

export interface PricingStrategy {
  id: string;
  name: string;
  type: 'subscription' | 'usage' | 'hybrid';
  config: {
    basePrice?: number;
    usagePrice?: number;
    discount?: number;
  };
}

export interface FeatureGate {
  feature: string;
  requiredTier: string[];
  usageLimit?: number;
  currentUsage?: number;
}

export interface PaymentMethod {
  id: string;
  type: 'credit_card' | 'alipay' | 'wechat_pay';
  last4?: string;
  expiryDate?: string;
  isDefault: boolean;
}

export interface Invoice {
  id: string;
  date: Date;
  amount: number;
  status: 'paid' | 'pending' | 'failed';
  tier: string;
  billingPeriod: {
    start: Date;
    end: Date;
  };
}
