import { writeFileSync, mkdirSync, existsSync, readFileSync } from 'fs'
import { execSync } from 'child_process'
import { join } from 'path'

const PAGES = [
  { name: 'dashboard', path: '/dashboard' },
  { name: 'audit-projects', path: '/audit/projects' },
  { name: 'working-paper', path: '/audit/working-paper' },
  { name: 'forensics', path: '/audit/forensics' },
  { name: 'data-collection', path: '/audit/data-collection' },
  { name: 'sync-status', path: '/audit/sync-status' },
  { name: 'compliance', path: '/bid-review/compliance' },
  { name: 'collusion', path: '/bid-review/collusion' },
  { name: 'full-review', path: '/bid-review/full' },
  { name: 'bid-reports', path: '/bid-review/reports' },
  { name: 'knowledge-base', path: '/knowledge/base' },
  { name: 'knowledge-graph', path: '/knowledge/graph' },
  { name: 'documents', path: '/documents' },
  { name: 'data-sync', path: '/data-sync' },
  { name: 'bank-flow', path: '/bank-flow' },
  { name: 'ai-assistant', path: '/ai-assistant' },
  { name: 'settings', path: '/settings' },
]

const BASE_URL = 'http://localhost:8080'
const REPORT_DIR = join(process.cwd(), 'reports', 'baseline')
const DATE = new Date().toISOString().split('T')[0]

if (!existsSync(REPORT_DIR)) {
  mkdirSync(REPORT_DIR, { recursive: true })
}

const results = []

for (const page of PAGES) {
  console.log(`\nTesting ${page.name} (${page.path})...`)
  const url = `${BASE_URL}${page.path}`

  try {
    const cmd = `npx lighthouse ${url} --output=json --output=html --output-path=${REPORT_DIR}/${page.name}-${DATE} --chrome-flags="--headless --no-sandbox" --only-categories=performance,accessibility,best-practices,seo`
    execSync(cmd, { stdio: 'pipe', timeout: 120000 })

    const report = JSON.parse(
      readFileSync(`${REPORT_DIR}/${page.name}-${DATE}.report.json`, 'utf-8')
    )

    results.push({
      page: page.name,
      performance: Math.round(report.categories.performance.score * 100),
      accessibility: Math.round(report.categories.accessibility.score * 100),
      bestPractices: Math.round(report.categories['best-practices'].score * 100),
      seo: Math.round(report.categories.seo.score * 100),
      fcp: report.audits['first-contentful-paint'].numericValue,
      lcp: report.audits['largest-contentful-paint'].numericValue,
      tbt: report.audits['total-blocking-time'].numericValue,
      cls: report.audits['cumulative-layout-shift'].numericValue,
      si: report.audits['speed-index'].numericValue,
    })

    console.log(`  Performance: ${results[results.length - 1].performance}, LCP: ${(results[results.length - 1].lcp / 1000).toFixed(1)}s`)
  } catch (err) {
    console.error(`  FAILED: ${err.message}`)
    results.push({ page: page.name, error: err.message })
  }
}

const summaryPath = join(REPORT_DIR, `summary-${DATE}.json`)
writeFileSync(summaryPath, JSON.stringify({ date: DATE, results }, null, 2))
console.log(`\nBaseline summary saved to ${summaryPath}`)

const avgPerf = results.filter(r => r.performance).reduce((s, r) => s + r.performance, 0) /
  results.filter(r => r.performance).length
console.log(`\nAverage Performance Score: ${Math.round(avgPerf)}`)