#!/usr/bin/env python
"""Reset admin password"""
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app.auth.jwt import get_password_hash
from app.database import SessionLocal
from app.database.models import User

def reset_admin_password():
    """Reset admin password to admin123456"""
    db = SessionLocal()
    try:
        new_password = "admin123456"
        hashed = get_password_hash(new_password)
        
        result = db.query(User).filter(User.username == "admin").update(
            {User.hashed_password: hashed}
        )
        db.commit()
        
        if result > 0:
            print(f"[SUCCESS] admin password has been reset to: {new_password}")
        else:
            print("[ERROR] admin user not found")
    except Exception as e:
        print(f"[ERROR] {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    reset_admin_password()
