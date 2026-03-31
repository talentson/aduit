#!/usr/bin/env python3
"""
Test script to diagnose backend issues
"""
import os
import sys
import traceback

# Get project root directory
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
print(f"Project root: {PROJECT_ROOT}")

# Add project root to Python path
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
    print(f"Added project root to path: {PROJECT_ROOT}")

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv()
print("Loaded environment variables from .env file")
print(f"DEBUG_MODE: {os.getenv('DEBUG_MODE')}")
print(f"SECRET_KEY set: {os.getenv('SECRET_KEY') is not None}")

# Test 1: Basic imports
try:
    print("\n=== Test 1: Basic imports ===")
    import app
    print("OK: app module imported successfully")
    
    from app.core.config import settings
    print("OK: app.core.config imported successfully")
    
    from app.core.logger import logger
    print("OK: app.core.logger imported successfully")
    
except Exception as e:
    print(f"ERROR: Basic imports failed: {e}")
    traceback.print_exc()

# Test 2: Database connection
try:
    print("\n=== Test 2: Database connection ===")
    from app.database.init_db import init_database
    print("OK: Database module imported successfully")
    
    # Test database initialization
    result = init_database()
    print(f"OK: Database initialization result: {result}")
    
except Exception as e:
    print(f"ERROR: Database connection failed: {e}")
    traceback.print_exc()

# Test 3: Service registry
try:
    print("\n=== Test 3: Service registry ===")
    from app.core.registry import service_registry
    print("OK: Service registry imported successfully")
    
    services = service_registry.list_services()
    print(f"OK: Registered services: {list(services.keys())}")
    
except Exception as e:
    print(f"ERROR: Service registry failed: {e}")
    traceback.print_exc()

# Test 4: API endpoints
try:
    print("\n=== Test 4: API endpoints ===")
    from app.api.gateway import api_gateway
    print("OK: API gateway imported successfully")
    
    from app.auth.router import router as auth_router
    print("OK: Auth router imported successfully")
    
except Exception as e:
    print(f"ERROR: API endpoints failed: {e}")
    traceback.print_exc()

print("\n=== Diagnosis completed ===")
