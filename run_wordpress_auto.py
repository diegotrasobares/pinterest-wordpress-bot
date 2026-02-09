"""
Script wrapper para ejecutar modo WordPress con notificaciones Telegram
"""
import asyncio
import sys
import io
from pathlib import Path

# Fix UTF-8 para Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

sys.path.insert(0, str(Path(__file__).parent))

from wordpress_mode import run_wordpress_mode
from config import PINTEREST_COOKIES, META_COOKIES

async def main():
    print("[WordPress] Iniciando ejecucion automatica...")
    
    try:
        result = await run_wordpress_mode(
            PINTEREST_COOKIES, 
            META_COOKIES, 
            headless=True, 
            testing_mode=False
        )
        
        if result:
            print("[WordPress] OK: Ejecucion completada con exito")
            return 0
        else:
            print("[WordPress] ERROR: Ejecucion fallida")
            return 1
            
    except Exception as e:
        print(f"[WordPress] ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
