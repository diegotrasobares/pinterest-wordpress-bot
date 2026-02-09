"""
Script wrapper para ejecutar modo Orgánico con notificaciones
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from organic_mode import run_organic_mode

async def main():
    print("[Orgánico] Iniciando ejecución automática...")
    
    try:
        result = await run_organic_mode(headless=True, testing_mode=False)
        
        if result:
            print("[Orgánico] [OK] Ejecución completada con éxito")
            return 0
        else:
            print("[Orgánico] [ERROR] Ejecución fallida")
            return 1
            
    except Exception as e:
        print(f"[Orgánico] [ERROR] Error: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
