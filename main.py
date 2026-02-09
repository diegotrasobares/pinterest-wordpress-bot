"""
Pinterest-WordPress Bot v4.0 - Orquestador Principal

Uso:
  python main.py --mode wordpress                    # Modo WordPress (NUEVO v4)
  python main.py --mode organic                      # Modo Orgánico
  python main.py --mode repin                        # Modo Repin
  python main.py --mode wordpress --testing --headless

Para más información: ver README.md y SETUP.md
"""

import asyncio
import sys
import json
import random
from pathlib import Path
from datetime import datetime

# Load .env early (API keys, provider settings)
try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:
    pass

# Ensure UTF-8 output on Windows terminals to avoid UnicodeEncodeError
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# Añadir directorio padre al path para imports
sys.path.insert(0, str(Path(__file__).parent))

from config import WP_BLOG_URL, PINTEREST_COOKIES, META_COOKIES
from ai_content_generator import generate_viral_pinterest_content, generate_fallback_content
from meta_image_bot import MetaImageBot
from organic_mode import OrganicAIAnalyzer
from pinterest_boards import get_pinterest_boards
from pinterest_repinner import PinterestRepinner
from pinterest_trends import PinterestTrendsAnalyzer
from pinterest_uploader import PinterestUploader
from wordpress_scraper import WordPressScraper

# Importar nuevo modo WordPress v4
from wordpress_mode import WordPressMode as WordPressModeV4


def clean_text(text):
    """Limpia emojis y caracteres especiales para Windows console"""
    if not text:
        return text
    # Reemplazar emojis comunes
    text = text.replace('\u2728', '[STAR]')
    text = text.replace('\U0001F3E0', '[HOME]')
    text = text.replace('\U0001F4CC', '[PIN]')
    text = text.replace('\U0001F4AD', '[HEART]')
    text = text.replace('\U0001F31F', '[SPARKLE]')
    text = text.replace('\U0001F9EA', '[TEST]')
    text = text.replace('\U0001F4A1', '[IDEA]')
    text = text.replace('\U0001F3A8', '[ART]')
    text = text.replace('\U0001F680', '[ROCKET]')
    text = text.replace('\u2764', '[LOVE]')
    text = text.replace('\U0001F49C', '[PURPLE]')
    text = text.replace('\U0001F339', '[ROSE]')
    text = text.replace('\U0001F4AF', '[100]')
    text = text.replace('\u2B50', '[STAR]')
    text = text.replace('\U0001F44D', '[THUMB]')
    text = text.replace('\U0001F44F', '[CLAP]')
    text = text.replace('\U0001F389', '[YAY]')
    text = text.replace('\U0001F381', '[GIFT]')
    text = text.replace('\U0001F48E', '[GEM]')
    return text


class PinterestBotBase:
    """Clase base para ambos modos del bot"""
    
    def __init__(self, headless=False, testing_mode=False):
        self.headless = headless
        self.testing_mode = testing_mode
        self.output_dir = Path(__file__).parent / "output"
        self.output_dir.mkdir(exist_ok=True)
        self.ai_content = None
    
    async def generate_image(self, prompt: str, filename: str) -> str:
        """Genera imagen con Meta.ai"""
        # Use stored Meta cookies when available
        from config import META_COOKIES

        async with MetaImageBot(
            headless=self.headless,
            download_dir=self.output_dir,
            cookies=META_COOKIES,
        ) as bot:
            return await bot.generate_image(prompt=prompt, filename=filename)
    
    async def upload_to_pinterest(self, image_path: str, title: str, description: str, 
                                   link: str, board_name: str = None, tags: list = None) -> dict:
        """Sube el pin a Pinterest"""
        async with PinterestUploader(PINTEREST_COOKIES, headless=self.headless, 
                                     testing_mode=self.testing_mode) as uploader:
            return await uploader.upload_pin(
                image_path=image_path,
                title=title,
                description=description,
                link=link,
                board_name=board_name,
                tags=tags or []
            )
    
    def print_result(self, result: dict, mode_name: str):
        """Imprime el resultado final"""
        if result.get('success'):
            if result.get('pin_url') == "testing_mode":
                print("\n" + "=" * 70)
                print(f"[TESTING] MODO TESTING COMPLETADO - {mode_name}")
                print("=" * 70)
                print("[OK] Todo el flujo se ejecutó correctamente")
                print("[OK] Pin preparado pero NO publicado")
                print("=" * 70)
            else:
                print("\n" + "=" * 70)
                print(f"[OK] PIN PUBLICADO - {mode_name}")
                print("=" * 70)
                print(f"URL: {result['pin_url']}")
                print(f"Titulo: {result['title']}")
                print(f"Board: {result['board']}")
                print("=" * 70)
            return True
        else:
            print(f"\n[ERROR] {result.get('error', 'Error desconocido')}")
            return False


class WordPressMode(PinterestBotBase):
    """Modo WordPress: Crea pin basado en post de WordPress"""
    
    async def run(self, skip_image=False, skip_upload=False):
        """Ejecuta el flujo completo del modo WordPress"""
        print("=" * 70)
        print("MODO WORDPRESS")
        print("=" * 70)
        
        # PASO 1: Scraping del post
        print("\n[1/4] OBTENIENDO POST DE WORDPRESS...")
        print("-" * 70)
        
        scraper = WordPressScraper(WP_BLOG_URL)
        post_data = scraper.get_post_for_pinterest()
        
        if not post_data:
            print("[ERROR] No se pudo obtener el post")
            return False
        
        print(f"[OK] Post: {post_data['title']}")
        print(f"     URL: {post_data['url']}")
        
        # PASO 2: Generar contenido
        print("\n[2/4] GENERANDO CONTENIDO CON AI...")
        print("-" * 70)
        
        self.ai_content = generate_viral_pinterest_content(
            post_title=post_data['title'],
            post_content=post_data['description'],
            post_url=post_data['url']
        )
        
        if not self.ai_content:
            print("[AVISO] API falló, usando fallback...")
            self.ai_content = generate_fallback_content(
                post_title=post_data['title'],
                post_content=post_data['description']
            )
        
        # Mostrar contenido (ASCII-safe)
        print(f"\n  [OK] Título: {self.ai_content['seo_title']}")
        print(f"  [OK] Descripción: {self.ai_content['seo_description'][:80]}...")
        print(f"  [OK] Hashtags: {' '.join(self.ai_content['hashtags'][:4])}")
        
        # Guardar
        content_file = self.output_dir / f"wp_content_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(content_file, 'w', encoding='utf-8') as f:
            json.dump(self.ai_content, f, indent=2, ensure_ascii=False)
        
        # PASO 3: Generar imagen
        image_path = None
        if not skip_image:
            print("\n[3/4] GENERANDO IMAGEN CON META.AI...")
            print("-" * 70)
            
            safe_title = "".join(c for c in post_data['title'][:20] 
                                if c.isalnum() or c in (' ', '-', '_')).rstrip()
            filename = f"pin_wp_{safe_title.replace(' ', '_')}"
            
            image_path = await self.generate_image(
                prompt=self.ai_content['image_prompt'],
                filename=filename
            )
            
            if not image_path:
                print("[ERROR] No se pudo generar la imagen")
                return False
            
            print(f"[OK] Imagen: {image_path}")
        
        # PASO 4: Subir a Pinterest
        if not skip_upload and image_path:
            print("\n[4/4] SUBIENDO A PINTEREST...")
            print("-" * 70)
            
            result = await self.upload_to_pinterest(
                image_path=image_path,
                title=self.ai_content['seo_title'],
                description=self.ai_content['seo_description'],
                link=post_data['url'],
                board_name=None,
                tags=self.ai_content.get('image_tags', [])
            )
            
            return self.print_result(result, "WORDPRESS")
        
        return True


class OrganicMode(PinterestBotBase):
    """Modo Organico: Crea pin viral basado en tendencias via CSV Export"""
    
    async def run(self, skip_image=False, skip_upload=False, max_trends: int = 10):
        """Ejecuta el flujo completo del modo Organico con CSV Export"""
        print("=" * 70)
        print("MODO ORGANICO - PIN VIRAL POR TENDENCIAS (CSV EXPORT)")
        print("=" * 70)
        
        # PASO 0: Obtener boards reales de la cuenta
        print("\n[0/5] OBTENIENDO BOARDS DE LA CUENTA...")
        print("-" * 70)
        
        real_boards = await get_pinterest_boards(
            cookies=PINTEREST_COOKIES,
            headless=self.headless,
            exclude_all_pins=True
        )
        
        if not real_boards:
            print("[AVISO] No se pudieron obtener boards, usando lista por defecto")
            real_boards = get_saved_boards()
        
        # PASO 1: Descargar CSV de Pinterest Trends
        print("\n[1/5] DESCARGANDO CSV DE PINTEREST TRENDS...")
        print("-" * 70)
        
        csv_content = None
        async with PinterestTrendsAnalyzer(headless=self.headless, cookies=PINTEREST_COOKIES, 
                                           download_dir=str(self.output_dir)) as analyzer:
            csv_path = await analyzer.download_trends_csv()
            
            if not csv_path:
                print("[ERROR] No se pudo descargar el CSV")
                return False
            
            # Leer el contenido del CSV
            csv_content = analyzer.read_csv_content()
            if not csv_content:
                print("[ERROR] No se pudo leer el CSV descargado")
                return False
            
            # Mostrar preview
            lines = csv_content.strip().split('\n')
            print(f"[OK] CSV descargado: {len(lines)} filas")
            print(f"[OK] Preview del CSV:")
            for line in lines[:6]:  # Header + 5 filas
                print(f"   {line[:80]}...")
        
        # PASO 2: Analizar CSV con AI y generar contenido (USANDO BOARDS REALES)
        print("\n[2/5] ANALIZANDO CSV CON DEEPSEEK AI...")
        print("-" * 70)
        print(f"Pasando {len(real_boards)} boards reales a la AI...")
        
        generator = OrganicAIAnalyzer()
        
        print("Enviando CSV y boards a DeepSeek AI para analisis completo...")
        self.ai_content = generator.analyze_csv_and_generate_content(
            csv_content=csv_content,
            saved_boards=real_boards
        )
        
        if not self.ai_content:
            print("[AVISO] API fallo, usando fallback...")
            self.ai_content = generator.generate_fallback_from_csv(csv_content)
        
        print(f"\n  [OK] Keyword seleccionada: {self.ai_content['selected_keyword']}")
        print(f"  [OK] Volumen: {self.ai_content.get('search_volume', 'N/A')}")
        print(f"  [OK] Cambio mensual: {self.ai_content.get('monthly_change', 'N/A')}")
        print(f"  [OK] Razon: {clean_text(self.ai_content['selection_reason'][:80])}...")
        print(f"  [OK] Board sugerido: {self.ai_content['selected_board']}")
        print(f"  [OK] Titulo: {clean_text(self.ai_content['seo_title'])}")
        
        # Guardar
        content_file = self.output_dir / f"organic_content_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(content_file, 'w', encoding='utf-8') as f:
            json.dump(self.ai_content, f, indent=2, ensure_ascii=False)
        
        # PASO 3: Generar imagen
        image_path = None
        if not skip_image:
            print("\n[3/5] GENERANDO IMAGEN VIRAL CON META.AI...")
            print("-" * 70)
            
            safe_kw = "".join(c for c in self.ai_content['selected_keyword'][:20] 
                             if c.isalnum() or c in (' ', '-', '_')).rstrip()
            filename = f"pin_organic_{safe_kw.replace(' ', '_')}"
            
            image_path = await self.generate_image(
                prompt=self.ai_content['image_prompt'],
                filename=filename
            )
            
            if not image_path:
                print("[ERROR] No se pudo generar la imagen")
                return False
            
            print(f"[OK] Imagen viral generada: {image_path}")
        
        # PASO 4: Preparar descripción con hashtags
        print("\n[4/5] PREPARANDO CONTENIDO...")
        print("-" * 70)
        
        # Combinar descripción + hashtags
        full_description = f"{self.ai_content['seo_description']}\n\n"
        full_description += " ".join(self.ai_content['hashtags'])
        
        print(f"[OK] Descripción preparada ({len(full_description)} caracteres)")
        
        # PASO 5: Subir a Pinterest (sin link - pin orgánico)
        if not skip_upload and image_path:
            print("\n[5/5] SUBIENDO PIN ORGÁNICO A PINTEREST...")
            print("-" * 70)
            print("Nota: Este es un pin orgánico SIN URL de destino")
            print()
            
            result = await self.upload_to_pinterest(
                image_path=image_path,
                title=self.ai_content['seo_title'],
                description=full_description,
                link="",  # Sin link - pin orgánico
                board_name=self.ai_content.get('selected_board'),
                tags=self.ai_content.get('topics', [])
            )
            
            return self.print_result(result, "ORGÁNICO")
        
        return True


class RepinMode:
    """Modo Repin: Guarda pins de 'More ideas' de forma natural"""
    
    def __init__(self, headless=False, save_probability: float = None):
        self.headless = headless
        self.save_probability = save_probability  # None = aleatorio 5%-50%
    
    async def run(self, board_name: str = None, min_pins: int = 10, max_pins: int = 20):
        """
        Ejecuta el repinning de pins de forma natural
        
        Args:
            board_name: Board específico (None = aleatorio)
            min_pins: Mínimo de pins a guardar
            max_pins: Máximo de pins a guardar
        """
        print("=" * 70)
        print("MODO REPIN - GUARDANDO PINS DE 'MORE IDEAS'")
        print("=" * 70)
        prob_text = (
            f"{self.save_probability*100}%" if self.save_probability is not None else "aleatorio 5%-50%"
        )
        print(f"\nConfiguración:")
        print(f"  - Board: {'Aleatorio' if not board_name else board_name}")
        print(f"  - Pins objetivo: entre {min_pins} y {max_pins}")
        print(f"  - Probabilidad por pin: {prob_text}")
        print(f"  - Comportamiento: Humano (pausas aleatorias)")
        print("=" * 70)
        
        async with PinterestRepinner(cookies=PINTEREST_COOKIES, headless=self.headless) as repinner:
            success = await repinner.repin_from_board(
                board_name=board_name,
                min_pins=min_pins,
                max_pins=max_pins,
                save_probability=self.save_probability
            )
            
            if success:
                print("\n" + "=" * 70)
                print("[OK] REPIN COMPLETADO")
                print("=" * 70)
                print(f"Pins guardados: {repinner.pins_guardados}")
                print("=" * 70)
                return True
            else:
                print("\n[ERROR] No se completó el repinning")
                return False


async def main():
    """Función principal con selección de modo"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Pinterest Bot v3.0 - WordPress, Organic & Repin Modes',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  # Modo WordPress (default)
  python main.py --mode wordpress
  
  # Modo Orgánico (basado en tendencias)
  python main.py --mode organic
  
  # Modo Repin (guardar pins de More ideas)
  python main.py --mode repin
  python main.py --mode repin --board "Room ideas" --min-pins 15 --max-pins 25
  python main.py --mode repin --save-prob 0.30  # 30% de probabilidad por pin
  
  # Modo Orgánico con testing
  python main.py --mode organic --testing
        """
    )
    
    parser.add_argument('--mode', choices=['wordpress', 'organic', 'repin'], default='wordpress',
                       help='Modo de operación: wordpress, organic o repin (default: wordpress)')
    parser.add_argument('--headless', action='store_true', 
                       help='Ejecutar sin ventana visible')
    parser.add_argument('--skip-image', action='store_true',
                       help='Saltar generación de imagen')
    parser.add_argument('--skip-upload', action='store_true',
                       help='Saltar subida a Pinterest')
    parser.add_argument('--testing', action='store_true',
                       help='Modo testing: hace TODO excepto click en Publicar')
    parser.add_argument('--max-trends', type=int, default=10,
                       help='Número máximo de tendencias a analizar (default: 10)')
    
    # Argumentos específicos para modo repin
    parser.add_argument('--board', type=str, default=None,
                       help='Nombre del board específico para repin (modo repin)')
    parser.add_argument('--min-pins', type=int, default=10,
                       help='Mínimo de pins a guardar en modo repin (default: 10)')
    parser.add_argument('--max-pins', type=int, default=20,
                       help='Máximo de pins a guardar en modo repin (default: 20)')
    parser.add_argument('--save-prob', type=float, default=None,
                       help='Probabilidad fija de guardar cada pin (ej: 0.20 = 20%%). Por defecto: aleatorio 5%%-50%%')
    
    args = parser.parse_args()
    
    # Ejecutar modo seleccionado
    if args.mode == 'wordpress':
        # Usar nuevo modo WordPress v4 con boards reales y Meta.ai
        bot = WordPressModeV4(
            pinterest_cookies=PINTEREST_COOKIES,
            meta_cookies=META_COOKIES,
            headless=args.headless,
            testing_mode=args.testing
        )
        success = await bot.run(
            skip_image=args.skip_image,
            skip_upload=args.skip_upload
        )
    
    elif args.mode == 'organic':
        bot = OrganicMode(headless=args.headless, testing_mode=args.testing)
        success = await bot.run(
            skip_image=args.skip_image,
            skip_upload=args.skip_upload,
            max_trends=args.max_trends
        )
    
    elif args.mode == 'repin':
        bot = RepinMode(headless=args.headless, save_probability=args.save_prob)
        success = await bot.run(
            board_name=args.board,
            min_pins=args.min_pins,
            max_pins=args.max_pins
        )
    
    else:
        print(f"[ERROR] Modo desconocido: {args.mode}")
        success = False
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())
