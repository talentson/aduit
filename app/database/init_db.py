#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Database initialization script
Initializes the database with all tables and indexes
"""

import asyncio
import logging

from app.database.config import init_db, drop_db, engine
from app.database.models import Base

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def initialize_database():
    """Initialize the database"""
    try:
        logger.info("Starting database initialization...")
        
        # Drop existing tables (optional - uncomment if needed)
        # logger.info("Dropping existing tables...")
        # await drop_db()
        
        # Create tables
        logger.info("Creating database tables...")
        await init_db()
        
        logger.info("Database initialization completed successfully!")
        
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise
    finally:
        # Close the engine
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(initialize_database())
