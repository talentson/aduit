"""
Cleanup helper: log prefixed enhanced_/unified_/optimized_ files for cleanup.
"""
import os

def main():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    for dirpath, dirnames, filenames in os.walk(root):
        for fname in filenames:
            if fname.startswith(("enhanced_", "unified_", "optimized_")):
                print("Prefixed:", os.path.join(dirpath, fname))

if __name__ == "__main__":
    main()
