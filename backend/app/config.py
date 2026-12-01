import os


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only")

    ES_HOST = os.getenv("ES_HOST", "http://elasticsearch:9200")

    MONGO_HOST = os.getenv("MONGO_HOST", "mongodb")
    MONGO_PORT = 27017
    MONGO_USER = os.getenv("MONGO_USER", "")
    MONGO_PASSWORD = os.getenv("MONGO_PASSWORD", "")
    MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "logpulse")

    REDIS_HOST = os.getenv("REDIS_HOST", "redis")
    REDIS_PORT = 6379
    REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")

    # Upload
    UPLOAD_MAX_MB = int(os.getenv("UPLOAD_MAX_MB", "100"))
    MAX_CONTENT_LENGTH = UPLOAD_MAX_MB * 1024 * 1024
    DATA_DIR = os.getenv("DATA_DIR", "/data")
    PROCESSING_DIR = os.path.join(DATA_DIR, "processing")
    INPUT_DIR = os.path.join(DATA_DIR, "input")