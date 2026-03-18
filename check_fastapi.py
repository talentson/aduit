try:
    import fastapi
    print('FastAPI is installed')
except ImportError:
    print('FastAPI is not installed')
try:
    import uvicorn
    print('Uvicorn is installed')
except ImportError:
    print('Uvicorn is not installed')
