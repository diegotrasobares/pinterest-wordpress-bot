"""
Script maestro de automatización para Pinterest Bot
Ejecuta los modos y envía notificaciones
"""
import asyncio
import subprocess
import sys
import io
import os
from datetime import datetime
from pathlib import Path

# Fix UTF-8 para Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

BASE_DIR = Path("C:/Users/traso/Desktop/pinterest-wordpress-bot")
OUTPUT_DIR = BASE_DIR / "cron_logs"
OUTPUT_DIR.mkdir(exist_ok=True)

# Telegram config
from telegram_config import TELEGRAM_CHAT_ID

async def run_script(script_name: str, mode_name: str) -> dict:
    """Ejecuta un script y captura resultados"""
    
    print(f"[{mode_name}] Iniciando ejecucion...")
    
    log_file = OUTPUT_DIR / f"{script_name.replace('.py', '')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    
    try:
        # Ejecutar script con PYTHONUNBUFFERED para ver output en tiempo real
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        
        process = await asyncio.create_subprocess_exec(
            str(BASE_DIR / "venv" / "Scripts" / "python.exe"),
            str(BASE_DIR / script_name),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(BASE_DIR),
            env=env
        )
        
        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=300  # 5 minutos timeout
        )
        
        # Decodificar output
        stdout_str = stdout.decode('utf-8', errors='replace')
        stderr_str = stderr.decode('utf-8', errors='replace')
        
        # Guardar log
        with open(log_file, 'w', encoding='utf-8') as f:
            f.write(f"=== STDOUT ===\n{stdout_str}\n\n=== STDERR ===\n{stderr_str}\n\n=== EXIT CODE ===\n{process.returncode}")
        
        # Parsear resultado
        success = process.returncode == 0
        
        # Extraer pins subidos del output
        pins_count = 0
        if "subido" in stdout_str.lower() or "publicado" in stdout_str.lower():
            # Intentar extraer número
            import re
            match = re.search(r'(\d+)\s*pin', stdout_str.lower())
            if match:
                pins_count = int(match.group(1))
            else:
                pins_count = 1  # Al menos 1
        
        result = {
            "mode": mode_name,
            "success": success,
            "exit_code": process.returncode,
            "stdout": stdout_str,
            "stderr": stderr_str,
            "log_file": str(log_file),
            "pins_count": pins_count,
            "timestamp": datetime.now().isoformat()
        }
        
        return result
        
    except asyncio.TimeoutError:
        process.kill()
        return {
            "mode": mode_name,
            "success": False,
            "exit_code": -1,
            "error": "Timeout (5 minutos)",
            "log_file": str(log_file),
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        return {
            "mode": mode_name,
            "success": False,
            "exit_code": -1,
            "error": str(e),
            "log_file": str(log_file),
            "timestamp": datetime.now().isoformat()
        }

def format_telegram_message(result: dict) -> str:
    """Formatea el mensaje para Telegram"""
    
    status_emoji = "OK" if result["success"] else "ERROR"
    
    message = f"""[CRON] {result['mode']}
Status: {status_emoji}
Hora: {result['timestamp']}
Exit Code: {result.get('exit_code', 'N/A')}"""
    
    if result.get('pins_count'):
        message += f"\nPins: {result['pins_count']}"
    
    if result.get('error'):
        message += f"\nError: {result['error']}"
    
    # Añadir resumen del output (primeras 5 líneas)
    stdout = result.get('stdout', '')
    if stdout:
        lines = stdout.strip().split('\n')[:5]
        message += "\nResumen:\n" + '\n'.join(lines)
    
    message += f"\nLog: {result.get('log_file', 'N/A')}"
    
    return message

async def main():
    """Función principal"""
    
    # Determinar qué modo ejecutar basado en argumentos
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['wordpress', 'repin', 'organic'])
    args = parser.parse_args()
    
    mode_scripts = {
        'wordpress': ('run_wordpress_auto.py', 'WordPress'),
        'repin': ('run_repin_auto.py', 'Repin'),
        'organic': ('run_organic_auto.py', 'Organico')
    }
    
    script, mode_name = mode_scripts[args.mode]
    
    print(f"="*60)
    print(f"[CRON] Ejecutando modo: {mode_name}")
    print(f"="*60)
    
    # Ejecutar script
    result = await run_script(script, mode_name)
    
    # Imprimir resultado
    print("\n" + "="*60)
    print("RESULTADO:")
    print("="*60)
    print(format_telegram_message(result))
    
    # TODO: Enviar a Telegram cuando tengamos el chatId
    # Guardar resultado para notificación
    result_file = OUTPUT_DIR / f"result_{args.mode}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    import json
    with open(result_file, 'w', encoding='utf-8') as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    
    print(f"\nResultado guardado en: {result_file}")
    
    return 0 if result['success'] else 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
