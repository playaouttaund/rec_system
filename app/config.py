import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise ValueError("DATABASE_URL is not set.")

MODEL_PATH = "model_artifacts/"
ALPHA = 0.6
BETA = 0.3
GAMMA = 0.1
