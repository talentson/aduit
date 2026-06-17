"""后端启动性能分析 - 使用 cProfile 分析各模块导入耗时"""
import cProfile
import pstats
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def profile_startup():
    from app.core.bootstrap import initialize_system
    result = initialize_system()
    print(f"Startup result: {result}")


if __name__ == '__main__':
    profiler = cProfile.Profile()
    profiler.enable()
    profile_startup()
    profiler.disable()

    stats = pstats.Stats(profiler)
    stats.sort_stats('cumulative')
    stats.print_stats(30)

    os.makedirs('reports/baseline', exist_ok=True)
    stats.dump_stats('reports/baseline/startup_profile.prof')
    print("\nProfile saved to reports/baseline/startup_profile.prof")
    print("View with: python -m snakeviz reports/baseline/startup_profile.prof")