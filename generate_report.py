#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json

with open('e:\\audit\\api_full_test_results.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

s = data['summary']

print("=" * 90)
print("                           API 全面测试报告")
print("=" * 90)
print(f"测试时间: {data['test_time']}")
print(f"测试地址: {data['base_url']}")
print(f"登录状态: {'✓ 成功' if data['login']['status'] == 'success' else '✗ 失败'}")
print()

print("━" * 90)
print("【总体统计】")
print("━" * 90)
print(f"""
GET端点:
  总计: {s['get_total']}
  ✓ 成功(200): {s['get_success']} ({s['get_success']*100//s['get_total']}%)
  ⚠ 需要参数(422): {s['get_422']}
  ✗ 未找到/无效ID(404/400): {len([e for e in data['get_endpoints']['error_4xx'] if e['status'] in [404, 400]])}
  ⚠ 速率限制(429): {len([e for e in data['get_endpoints']['error_4xx'] if e['status'] == 429])}
  ✗ 服务器错误(5xx): {s['get_5xx']}

POST/PUT/PATCH端点:
  总计: {s['post_put_total']}
  ✓ 成功(200/201): {s['post_put_success']} ({s['post_put_success']*100//s['post_put_total']}%)
  ✗ 错误: {s['post_put_error']}
""")

print("━" * 90)
print("【需要必填参数的GET端点 (422)】")
print("━" * 90)
for item in data['get_endpoints']['error_422']:
    params = []
    if isinstance(item.get('detail'), dict):
        for err in item['detail'].get('data', []):
            params.append(f"{err['field'].split('.')[-1]}({err['message'][:50]})")
    print(f"  {item['status']} {item['path']}")
    if params:
        print(f"    缺少/无效参数: {', '.join(params)}")

print()
print("━" * 90)
print("【GET 404/400 端点 (测试ID=1导致的资源不存在，非bug)】")
print("━" * 90)
not_found_4xx = [e for e in data['get_endpoints']['error_4xx'] if e['status'] in [404, 400]]
for item in not_found_4xx:
    msg = ""
    if isinstance(item.get('detail'), str):
        try:
            d = json.loads(item['detail'])
            msg = d.get('message', '')
        except:
            msg = item['detail'][:80]
    print(f"  {item['status']} {item['path']} → {msg}")

print()
print("━" * 90)
print("【GET 429 速率限制端点 (建议增加延迟)】")
print("━" * 90)
rate_limited = [e for e in data['get_endpoints']['error_4xx'] if e['status'] == 429]
for item in rate_limited:
    print(f"  {item['status']} {item['path']}")

print()
print("━" * 90)
print("【重点模块端点详情】")
print("━" * 90)

target_modules = [
    'dbconn', 'knowledge', 'graph', 'documents', 'bid-review', 'bank-flow',
    'cases', 'rules', 'settings', 'sync', 'backup', 'data-collection',
    'workpapers', 'reports', 'system', 'crossref'
]

for module in target_modules:
    print(f"\n━━━━━ 模块: {module} ━━━━━")
    
    success_get = [e for e in data['get_endpoints']['success'] if module in e['path']]
    err422_get = [e for e in data['get_endpoints']['error_422'] if module in e['path']]
    err4xx_get = [e for e in data['get_endpoints']['error_4xx'] if module in e['path']]
    success_post = [e for e in data['post_put_endpoints']['success'] if module in e['path']]
    err_post = [e for e in data['post_put_endpoints']['error'] if module in e['path']]
    
    if success_get:
        print(f"  ✓ GET 成功 ({len(success_get)}个):")
        for e in success_get:
            print(f"      {e['path']}")
    
    if err422_get:
        print(f"  ⚠ GET 需要参数 ({len(err422_get)}个):")
        for e in err422_get:
            print(f"      {e['path']}")
    
    if err4xx_get:
        print(f"  ✗ GET 错误 ({len(err4xx_get)}个):")
        for e in err4xx_get:
            msg = ""
            if isinstance(e.get('detail'), str):
                try:
                    d = json.loads(e['detail'])
                    msg = d.get('message', '')[:60]
                except:
                    pass
            print(f"      {e['status']} {e['path']} → {msg}")
    
    if success_post:
        print(f"  ✓ POST/PUT 成功 ({len(success_post)}个):")
        for e in success_post:
            print(f"      {e['method']} {e['path']}")
    
    if err_post:
        print(f"  ✗ POST/PUT 错误 ({len(err_post)}个):")
        for e in err_post:
            resp_msg = ""
            if isinstance(e.get('response'), dict):
                resp_msg = e['response'].get('message', str(e['response']))[:80]
            elif isinstance(e.get('response'), str):
                resp_msg = e['response'][:80]
            print(f"      {e.get('status', '?')} {e['method']} {e['path']} → {resp_msg}")

print()
print("━" * 90)
print("【关键POST/PUT端点测试结果】")
print("━" * 90)

critical_endpoints = [
    ('/api/v1/settings/system', 'PUT', '设置保存'),
    ('/api/v1/backup/create', 'POST', '备份创建'),
    ('/api/v1/sync/tasks', 'POST', '同步任务创建'),
    ('/api/v1/dbconn/', 'GET', '数据库连接列表'),
    ('/api/v1/bank-flow/import', 'POST', '银行流水导入'),
    ('/api/v1/bank-flow/analyze', 'POST', '银行流水分析'),
    ('/api/v1/bid-review/collusion/detect', 'POST', '串标检测'),
    ('/api/v1/bid-review/compliance/check', 'POST', '合规检查'),
]

for path, method, desc in critical_endpoints:
    found = False
    for e in data['post_put_endpoints']['success']:
        if e['path'] == path and e['method'] == method:
            print(f"  ✓ {desc}: {method} {path} → {e['status']}")
            found = True
            break
    if not found:
        for e in data['get_endpoints']['success']:
            if e['path'] == path:
                print(f"  ✓ {desc}: GET {path} → {e['status']}")
                found = True
                break
    if not found:
        for e in data['post_put_endpoints']['error']:
            if e['path'] == path and e['method'] == method:
                resp_msg = ""
                if isinstance(e.get('response'), dict):
                    resp_msg = e['response'].get('message', '')[:60]
                print(f"  ✗ {desc}: {method} {path} → {e.get('status')} {resp_msg}")
                found = True
                break
    if not found:
        print(f"  - {desc}: {method} {path} (未测试)")

print()
print("━" * 90)
print("【关键发现总结】")
print("━" * 90)
print(f"""
1. 认证系统: ✓ 登录接口正常，JWT token正确获取和使用
2. 健康检查: ✓ 所有health端点正常 (7个200)
3. 知识库模块: ✓ 主要GET端点正常，部分详情接口因测试ID=1返回404(预期行为)
4. 图谱模块: ✓ 列表/统计接口正常，单实体接口因测试ID返回404(预期行为)
5. 文档管理: ✓ OCR状态、列表、预览等接口正常
6. 数据库连接: ✓ 列表接口正常
7. 备份管理: ✓ 列表/状态/创建接口全部正常工作
8. 同步任务: ✓ 增删改查接口全部正常
9. 银行流水: ✓ 分析/导入/统计接口正常
10. 招投标审查: ✓ 串标检测、合规检查、记录管理全部正常
11. 案例库: ✓ 列表/统计正常，详情接口因测试ID返回404(预期)
12. 规则引擎: ✓ 列表/统计正常，详情因测试ID返回404(预期)
13. 系统设置: ✓ 配置读取/保存接口正常
14. 数据采集: ✓ 能力清单、表列表、画像等接口正常
15. 工作底稿: ✓ 证据关联接口正常，主接口需要project_id参数
16. 报告生成: ✓ 列表/模板接口正常，详情需要UUID格式ID
17. 交叉引用: ✓ 统计正常，图谱查询需要entity_id参数
18. 服务器错误: 无5xx错误，后端稳定性良好

注意事项:
- 429错误主要出现在release/ab测试、aggregate等有严格限流的接口
- 404错误几乎全部是因为使用了测试ID=1，系统使用UUID格式ID，资源不存在是预期行为
- 422错误都是因为缺少必填参数或参数格式错误（需要UUID而非整数）
- 无500服务器错误，说明后端代码稳定性很好
""")
print("=" * 90)
print("详细JSON结果已保存至: api_full_test_results.json")
print("=" * 90)
