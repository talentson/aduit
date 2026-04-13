#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Vectorize regulations script
"""

import asyncio
import sys
import os
from loguru import logger

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.config import settings
from app.database import SessionLocal
from app.services.regulation_vectorization import regulation_vectorization_service


def main():
    """Main function"""
    try:
        # Get database session
        db = SessionLocal()
        try:
            # Vectorize regulations
            logger.info("Starting regulation vectorization...")
            count = asyncio.run(regulation_vectorization_service.vectorize_regulations(db))

            # Get stats
            stats = asyncio.run(regulation_vectorization_service.get_vector_stats())

            logger.success(f"Regulation vectorization completed: {count} regulations vectorized")
            logger.info(f"Vector store stats: {stats}")
        finally:
            db.close()

    except Exception as e:
        logger.error(f"Error vectorizing regulations: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()