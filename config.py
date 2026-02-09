"""
Pinterest-WordPress Bot - Configuración

Para configurar el bot:
1. Copia .env.example a .env
2. Rellena las credenciales en .env
3. Las cookies se cargan automáticamente desde el archivo .env
"""
import os
import json
from pathlib import Path

# Cargar .env si existe
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# API Keys (desde .env)
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_URL = os.getenv("DEEPSEEK_API_URL", "https://api.deepseek.com/v1")

# Directorios
BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

# WordPress
WP_BLOG_URL = os.getenv("WP_BLOG_URL", "https://example.com/blog/")

# Pinterest Cookies (desde .env como JSON)
_pinterest_cookies_json = os.getenv("PINTEREST_COOKIES", "[]")
try:
    PINTEREST_COOKIES = json.loads(_pinterest_cookies_json)
except json.JSONDecodeError:
    PINTEREST_COOKIES = []

# CSRF Token para Pinterest (desde .env)
PINTEREST_CSRF = os.getenv("PINTEREST_CSRF", "")

# Meta.ai Cookies (desde .env como JSON)
_meta_cookies_json = os.getenv("META_COOKIES", "[]")
try:
    META_COOKIES = json.loads(_meta_cookies_json)
except json.JSONDecodeError:
    META_COOKIES = []

# Configuración de imagen para Pinterest (9:16 vertical)
PINTEREST_IMAGE_RATIO = "9:16"  # Vertical
PINTEREST_IMAGE_WIDTH = 1080
PINTEREST_IMAGE_HEIGHT = 1920

# Board de Pinterest donde subir (ajústalo según tu cuenta)
PINTEREST_BOARD = "home-decor-ideas"  # Cambiar por tu board real

# User agent
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
