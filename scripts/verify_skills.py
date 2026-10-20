import asyncio
import sys

sys.path.insert(0, r'e:\audit')

from app.skills import SkillContext, create_skill_system

manager, orchestrator = create_skill_system()
skills = manager.list_skills()
print(f'已注册技能总数: {len(skills)}')
print('=' * 70)
for i, s in enumerate(skills, 1):
    print(f'{i:2d}. {s["skill_id"]:35s} - {s["name"]}')

print('\n' + '=' * 70)
print('测试"小金库"匹配:')
results = manager.find_skills('如何审计小金库', top_k=5)
for skill, score in results:
    print(f'  - {skill.skill_id} (score={score:.2f})')

print('\n测试"PPP"匹配:')
results = manager.find_skills('PPP项目审计方法', top_k=5)
for skill, score in results:
    print(f'  - {skill.skill_id} (score={score:.2f})')

print('\n测试"整改"匹配:')
results = manager.find_skills('审计整改闭环', top_k=5)
for skill, score in results:
    print(f'  - {skill.skill_id} (score={score:.2f})')

print('\n测试"建设项目"匹配:')
results = manager.find_skills('建设项目全过程审计', top_k=5)
for skill, score in results:
    print(f'  - {skill.skill_id} (score={score:.2f})')

print('\n测试"财务审计技能"执行:')
ctx = SkillContext(query='如何审计小金库')
best = manager.find_best_skill('如何审计小金库')
if best:
    print(f'最佳匹配: {best.skill_id} - {best.name}')
    result = asyncio.run(best.execute(ctx))
    print('执行结果预览:')
    print(result.response[:500])
