"""
Script wrapper para ejecutar modo Repin con notificaciones
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from pinterest_repinner import run_repin_mode

async def main():
    print("[Repin] Iniciando ejecución automática...")
    
    try:
        result = await run_repin_mode(headless=True)
        
        if result:
            print("[Repin] [OK] Ejecución completada con éxito")
            return 0
        else:
            print("[Repin] [ERROR] Ejecución fallida")
            return 1
            
    except Exception as e:
        print(f"[Repin] [ERROR] Error: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
