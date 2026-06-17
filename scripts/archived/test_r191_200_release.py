"""R191-R200: 灰度发布 + A/B 测试 + 最终验收测试。"""
from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

RESULTS: list[tuple[str, bool, str, float]] = []


def step(name: str, ok: bool, detail: str = "", ms: float = 0.0) -> None:
    sym = "[OK]" if ok else "[FAIL]"
    print(f"  {sym} {name} ({ms:.0f}ms): {detail}")
    RESULTS.append((name, ok, detail, ms))


async def main() -> int:
    print("=" * 70)
    print("R191-R200: 灰度发布 + A/B 测试 + 最终验收")
    print("=" * 70)

    # R191 特性开关
    print("\n[R191] 特性开关 (Feature Flags)")
    t0 = time.perf_counter()
    try:
        from app.core.feature_flag import (
            FeatureFlagManager, FlagStatus, get_feature_flag_manager,
        )
        manager = get_feature_flag_manager()
        manager.register("new_dashboard", status=FlagStatus.ENABLED, description="新仪表盘")
        manager.register("ai_assistant_v2", status=FlagStatus.PERCENTAGE, percentage=25.0)
        manager.register("beta_users", status=FlagStatus.USER_LIST,
                         user_list={"alice", "bob"}, allow=True)
        # 验证
        ok1 = manager.is_enabled("new_dashboard", "u1")
        # 25% 灰度:模拟 1000 个用户
        enabled_count = sum(
            1 for i in range(1000)
            if manager.is_enabled("ai_assistant_v2", f"u{i}")
        )
        ok2 = 200 <= enabled_count <= 300  # 25% ± 5
        # 白名单
        ok3 = manager.is_enabled("beta_users", "alice")
        ok4 = not manager.is_enabled("beta_users", "charlie")
        step("R191 特性开关", ok1 and ok2 and ok3 and ok4,
             f"全量={ok1} 25%={enabled_count}/1000 白名单={ok3} 非白={ok4}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R191 特性开关", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R192 灰度发布
    print("\n[R192] 灰度发布 (Canary)")
    t0 = time.perf_counter()
    try:
        from app.core.canary import (
            CanaryManager, CanaryStatus, get_canary_manager,
        )
        manager = get_canary_manager()
        # 创建灰度
        d = manager.create(
            "report-v2-rollout",
            version_old="1.0",
            version_new="2.0",
            initial_percentage=10.0,
            target_percentage=100.0,
            step_percentage=20.0,
            step_interval_sec=0.1,  # 加速测试
        )
        ok1 = d.status == CanaryStatus.PENDING
        # 启动
        await manager.start("report-v2-rollout")
        # 此时 current = 10%
        await asyncio.sleep(0.05)
        ok2 = d.status == CanaryStatus.RUNNING
        # 检查 1000 个用户:约 10% 命中
        in_canary = sum(
            1 for i in range(1000)
            if manager.in_canary("report-v2-rollout", f"u{i}")
        )
        ok3 = 50 <= in_canary <= 150
        # 回滚
        await manager.rollback("report-v2-rollout", reason="test")
        ok4 = d.status == CanaryStatus.ROLLED_BACK
        ok5 = d.current_percentage == 0.0
        step("R192 灰度发布", ok1 and ok2 and ok3 and ok4 and ok5,
             f"创建={ok1} 运行={ok2} 命中={in_canary}/1000 回滚={ok4}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R192 灰度发布", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R193 灰度发布 API
    print("\n[R193] 灰度发布 API 路由")
    t0 = time.perf_counter()
    try:
        from app.api.release import router as release_router
        routes = [r.path for r in release_router.routes]
        expected_paths = [
            "/api/v1/admin/release/flags",
            "/api/v1/admin/release/canary",
            "/api/v1/admin/release/ab",
        ]
        ok1 = all(any(e in r for r in routes) for e in expected_paths)
        # 路由数
        ok2 = len(routes) >= 15
        step("R193 灰度 API", ok1 and ok2,
             f"路由数={len(routes)} 关键路由={ok1}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R193 灰度 API", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R194 主应用集成
    print("\n[R194] 主应用集成")
    t0 = time.perf_counter()
    try:
        from app.main import app
        all_routes = [getattr(r, "path", "") for r in app.routes]
        release_routes = [r for r in all_routes if "/release" in r]
        ok1 = len(release_routes) >= 15
        step("R194 主应用 release 路由", ok1,
             f"release 路由数={len(release_routes)}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R194 主应用", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R196 A/B 测试基础
    print("\n[R196] A/B 测试")
    t0 = time.perf_counter()
    try:
        from app.core.ab_test import (
            ABTestManager, ExperimentStatus, get_ab_test_manager,
        )
        manager = get_ab_test_manager()
        exp = manager.create(
            "checkout-flow-test",
            variants=[
                {"name": "control", "weight": 1.0, "description": "原版"},
                {"name": "treatment_a", "weight": 1.0, "description": "新按钮"},
                {"name": "treatment_b", "weight": 1.0, "description": "新流程"},
            ],
        )
        manager.start("checkout-flow-test")
        ok1 = exp.status == ExperimentStatus.RUNNING
        # 1000 个用户分配
        assignments: dict[str, int] = {}
        for i in range(1000):
            v = manager.assign("checkout-flow-test", f"u{i}")
            assignments[v] = assignments.get(v, 0) + 1
        # 三组各占 1/3
        ok2 = all(250 < count < 400 for count in assignments.values())
        # 同一用户多次分配到同一变体(稳定)
        v1_first = manager.assign("checkout-flow-test", "stable-user-1")
        v1_second = manager.assign("checkout-flow-test", "stable-user-1")
        ok3 = v1_first == v1_second
        step("R196 A/B 测试", ok1 and ok2 and ok3,
             f"运行={ok1} 分配={dict(assignments)} 稳定={ok3}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R196 A/B 测试", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R197 转化漏斗
    print("\n[R197] 转化漏斗 + 收入")
    t0 = time.perf_counter()
    try:
        from app.core.ab_test import get_ab_test_manager
        manager = get_ab_test_manager()
        # 模拟转化
        for i in range(1000):
            v = manager.assign("checkout-flow-test", f"u{i}")
            # 不同的转化率
            if v == "control":
                if i % 5 == 0:
                    manager.record("checkout-flow-test", f"u{i}", revenue=10.0)
            elif v == "treatment_a":
                if i % 4 == 0:
                    manager.record("checkout-flow-test", f"u{i}", revenue=12.0)
            else:
                if i % 3 == 0:
                    manager.record("checkout-flow-test", f"u{i}", revenue=15.0)
        stats = manager.stats("checkout-flow-test")
        ok1 = stats is not None
        # 验证转化率有差异
        variants = stats["variants"]
        ok2 = variants["treatment_b"]["conversion_rate"] > variants["control"]["conversion_rate"]
        ok3 = variants["treatment_b"]["revenue"] > variants["control"]["revenue"]
        step("R197 转化漏斗", ok1 and ok2 and ok3,
             f"控制转化率={variants['control']['conversion_rate']:.2%} "
             f"B转化率={variants['treatment_b']['conversion_rate']:.2%}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R197 转化漏斗", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R198 统计显著性
    print("\n[R198] Z 检验统计显著性")
    t0 = time.perf_counter()
    try:
        from app.core.ab_test import z_test_proportions
        # 控制组: 1000 曝光, 200 转化 (20%)
        # 实验组: 1000 曝光, 250 转化 (25%)
        result = z_test_proportions(
            p1=0.20, n1=1000,
            p2=0.25, n2=1000,
        )
        ok1 = "z_score" in result
        ok2 = result["p_value"] < 0.05
        ok3 = result["significant"]
        ok4 = abs(result["uplift"] - 0.25) < 0.01
        step("R198 Z 检验", ok1 and ok2 and ok3 and ok4,
             f"z={result['z_score']:.2f} p={result['p_value']:.4f} uplift={result['uplift']:.2%}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R198 Z 检验", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R199 A/B API 集成
    print("\n[R199] A/B API 集成")
    t0 = time.perf_counter()
    try:
        from app.main import app
        all_routes = [getattr(r, "path", "") for r in app.routes]
        ab_routes = [r for r in all_routes if "/release/ab" in r]
        # 验证关键路径
        expected = [
            "/api/v1/admin/release/ab",
            "/api/v1/admin/release/ab/{name}/assign",
            "/api/v1/admin/release/ab/{name}/conversion",
            "/api/v1/admin/release/ab/{name}/significance",
        ]
        ok = all(any(e in r for r in ab_routes) for e in expected)
        step("R199 A/B API 集成", ok,
             f"A/B 路由数={len(ab_routes)}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R199 A/B API 集成", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R200 最终验收: 综合测试
    print("\n[R200] 最终验收")
    t0 = time.perf_counter()
    try:
        # 综合验证: 启动应用 + 加载所有路由
        from app.main import app
        from app.core.feature_flag import get_feature_flag_manager
        from app.core.canary import get_canary_manager
        from app.core.ab_test import get_ab_test_manager

        ff_manager = get_feature_flag_manager()
        canary_manager = get_canary_manager()
        ab_manager = get_ab_test_manager()

        # 验证管理器可用
        ok1 = ff_manager is not None
        ok2 = canary_manager is not None
        ok3 = ab_manager is not None

        # 验证所有路由数量(应有 130+)
        all_routes = [getattr(r, "path", "") for r in app.routes]
        ok4 = len(all_routes) >= 130

        # 验证关键模块存在
        import app.core.feature_flag
        import app.core.canary
        import app.core.ab_test
        import app.core.realtime_perf
        import app.core.task_progress
        ok5 = all([
            app.core.feature_flag,
            app.core.canary,
            app.core.ab_test,
            app.core.realtime_perf,
            app.core.task_progress,
        ])

        # 验证 SDK 文件
        sdk_dir = ROOT / "data" / "frontend_sdk"
        ok6 = (sdk_dir / "client.ts").exists()

        step("R200 最终验收", ok1 and ok2 and ok3 and ok4 and ok5 and ok6,
             f"路由数={len(all_routes)} 模块={ok5} SDK={ok6}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R200 最终验收", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    print("\n" + "=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"R191-R200 总结: {passed}/{total} 通过")
    print("=" * 70)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
