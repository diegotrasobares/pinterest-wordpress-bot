"""
Organic Mode v3.0 - Genera pins virales basados en tendencias de Pinterest
Usa la misma logica probada de wordpress_mode.py

Flujo completo:
1. Descarga CSV de Pinterest Trends (arquitectura)
2. Analiza con AI para encontrar keywords ESTABLES (no picos exagerados)
3. Obtiene boards del perfil (mismo metodo que wordpress_mode)
4. Genera: keyword, titulo SEO, descripcion SEO, tags, board, prompt imagen 9:16
5. Genera imagen con Meta.ai (misma logica que wordpress_mode)
6. Sube pin a Pinterest (sin URL - modo organico)
"""

import asyncio
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse

from dotenv import load_dotenv
from openai import OpenAI
from playwright.async_api import async_playwright, Page

# Cargar variables de entorno
load_dotenv()

# Importar de otros modulos
import sys
sys.path.insert(0, str(Path(__file__).parent))
from config import PINTEREST_COOKIES, META_COOKIES, DEEPSEEK_API_KEY, OUTPUT_DIR

# URLs
PINTEREST_TRENDS_URL = "https://trends.pinterest.com/search?country=US&l1InterestIds=918105274631"
PINTEREST_PROFILE = "https://www.pinterest.com/tommycozyhome/_saved/"


class PinterestTrendsDownloader:
    """Descarga el CSV de Pinterest Trends"""
    
    def __init__(self, cookies: List[Dict], headless: bool = True):
        self.cookies = cookies
        self.headless = headless
        self.csv_content = None
    
    async def download_csv(self) -> Optional[str]:
        """Descarga el CSV de tendencias y devuelve el contenido"""
        print("[Trends] Iniciando navegador...")
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=self.headless,
                args=['--disable-blink-features=AutomationControlled']
            )
            context = await browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                accept_downloads=True
            )
            
            if self.cookies:
                await context.add_cookies(self.cookies)
            
            page = await context.new_page()
            
            try:
                print(f"[Trends] Navegando a: {PINTEREST_TRENDS_URL}")
                await page.goto(PINTEREST_TRENDS_URL, wait_until="networkidle", timeout=90000)
                await asyncio.sleep(4)
                
                print("[Trends] Buscando boton Export...")
                
                # Buscar el boton Export con multiples selectores
                export_selectors = [
                    'button:has-text("Export")',
                    'button:has-text("Download")',
                    'button:has-text("CSV")',
                    'a:has-text("Export")',
                    '[data-test-id*="export" i]',
                    '[data-test-id*="download" i]',
                ]
                
                export_btn = None
                for selector in export_selectors:
                    export_btn = await page.query_selector(selector)
                    if export_btn:
                        print(f"[Trends] Boton encontrado: {selector}")
                        break
                
                if not export_btn:
                    print("[Trends] [AVISO] No se encontro boton Export, intentando por texto...")
                    buttons = await page.query_selector_all('button')
                    for btn in buttons:
                        text = await btn.text_content()
                        if text and 'export' in text.lower():
                            export_btn = btn
                            print(f"[Trends] Boton encontrado por texto: {text}")
                            break
                
                if not export_btn:
                    print("[Trends] [ERROR] No se pudo encontrar el boton Export")
                    return None
                
                print("[Trends] Haciendo click en Export...")
                
                async with page.expect_download(timeout=30000) as download_info:
                    await export_btn.click()
                
                download = await download_info.value
                
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                csv_path = OUTPUT_DIR / f"pinterest_trends_{timestamp}.csv"
                await download.save_as(str(csv_path))
                
                self.csv_content = csv_path.read_text(encoding="utf-8", errors="replace")
                
                print(f"[Trends] [OK] CSV descargado: {csv_path}")
                print(f"[Trends] Tamanio: {len(self.csv_content)} caracteres")
                
                return self.csv_content
                
            except Exception as e:
                print(f"[Trends] [ERROR]: {e}")
                import traceback
                traceback.print_exc()
                return None
            finally:
                await browser.close()
    
    def get_csv_summary(self, max_lines: int = 30) -> str:
        """Devuelve un resumen del CSV para el prompt"""
        if not self.csv_content:
            return ""
        
        lines = self.csv_content.strip().split('\n')
        return '\n'.join(lines[:max_lines])
    
    def get_full_csv(self) -> str:
        """Devuelve el CSV completo"""
        return self.csv_content or ""


class PinterestBoardsCollector:
    """Obtiene los boards de Pinterest - MISMA LOGICA QUE WORDPRESS_MODE"""
    
    def __init__(self, cookies: List[Dict], headless: bool = True):
        self.cookies = cookies
        self.headless = headless
    
    async def get_boards(self, exclude_all_pins: bool = True) -> List[str]:
        """Obtiene lista de boards del perfil - MISMO METODO QUE WORDPRESS_MODE"""
        boards = []
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=self.headless)
            context = await browser.new_context(viewport={'width': 1920, 'height': 1080})
            
            if self.cookies:
                await context.add_cookies(self.cookies)
            
            page = await context.new_page()
            
            try:
                print("[Boards] Navegando al perfil...")
                await page.goto(PINTEREST_PROFILE, wait_until="networkidle", timeout=60000)
                await asyncio.sleep(3)
                
                # Extraer boards de los elementos visibles
                # Los boards estan en elementos con texto tipo "Edit {board_name}"
                board_elements = await page.query_selector_all('a[href*="/tommycozyhome/"]')
                
                for el in board_elements:
                    try:
                        text = await el.text_content()
                        if text:
                            # Limpiar el texto (quitar "Edit", numeros de pins, etc.)
                            text = text.strip()
                            # Patron: "Edit Board Name , X Pins , tiempo"
                            if 'Edit' in text:
                                # Extraer nombre del board
                                match = re.search(r'Edit\s+(.+?)\s*,', text)
                                if match:
                                    board_name = match.group(1).strip()
                                    if board_name and board_name not in boards:
                                        if not (exclude_all_pins and board_name.lower() == 'all pins'):
                                            boards.append(board_name)
                    except:
                        continue
                
                # Metodo alternativo: buscar en links directos
                if len(boards) < 2:
                    links = await page.query_selector_all('a')
                    for link in links:
                        href = await link.get_attribute('href') or ''
                        if '/tommycozyhome/' in href:
                            parts = href.split('/')
                            if len(parts) >= 3:
                                board_slug = parts[-2] if parts[-1] == '' else parts[-1]
                                if board_slug and board_slug not in ['_saved', '_created', 'tommycozyhome']:
                                    # Convertir slug a nombre legible
                                    board_name = board_slug.replace('-', ' ').title()
                                    if board_name not in boards:
                                        if not (exclude_all_pins and board_name.lower() == 'all pins'):
                                            boards.append(board_name)
                
            except Exception as e:
                print(f"[Boards] ERROR: {e}")
            finally:
                await browser.close()
        
        print(f"[Boards] [OK] Boards encontrados: {len(boards)}")
        for i, board in enumerate(boards[:10], 1):
            print(f"   {i}. {board}")
        
        return boards


class OrganicAIAnalyzer:
    """Analiza tendencias con AI - BUSCANDO KEYWORDS ESTABLES"""
    
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
    
    def analyze_and_generate(self, csv_content: str, boards: List[str]) -> Optional[Dict]:
        """Analiza el CSV y genera contenido - BUSCANDO KEYWORDS ESTABLES"""
        
        boards_str = "\n".join([f"  - {b}" for b in boards])
        
        # Prompt ampliado para analisis de keywords estables
        system_prompt = """Eres un experto en Pinterest SEO, marketing viral y analisis de datos de tendencias.
Tu objetivo es analizar datos de Pinterest Trends y crear pins con maximo potencial de viralizacion.

CRITERIOS DE SELECCION DE KEYWORD (MUY IMPORTANTE):
1. Busca keywords ESTABLES - aquellas con crecimiento sostenido, no picos exagerados
2. Evita keywords con crecimiento explosivo (>500% mensual) - suelen ser tendencias fugaces
3. Prefiere keywords con:
   - Volumen de busqueda ALTO (millones de busquedas)
   - Crecimiento mensual MODERADO (10-100%)
   - Tendencia estable durante meses
   - Potencial de posicionamiento a largo plazo
4. Analiza la competencia implicita: keywords mas genericas pero con alto volumen
5. Considera la estacionalidad: evita keywords muy estacionales a menos que estemos en esa epoca

REGLAS DE CONTENIDO:
- Titulo: 50-100 caracteres, emotivo, especifico, con numeros cuando aplique
- Descripcion: 100-500 caracteres, storytelling breve, CTA sutil
- Hashtags: 3-5 relevantes para home decor
- Tags: 3-5 topicos relevantes para Pinterest
- Board: DEBE ser uno de los boards disponibles proporcionados
- Prompt imagen: Ultra detallado, 9:16 vertical, estilo Pinterest viral, fotorealista

IMPORTANTE: Responde UNICAMENTE con el JSON valido, sin markdown, sin explicaciones adicionales."""

        user_prompt = f"""Analiza este CSV COMPLETO de Pinterest Trends (nicho de arquitectura/home decor) y selecciona la MEJOR keyword:

CSV COMPLETO DE TENDENCIAS:
{csv_content[:3000]}

BOARDS DISPONIBLES EN LA CUENTA (DEBES ELEGIR UNO DE ESTOS):
{boards_str}

INSTRUCCIONES DE ANALISIS:
1. Analiza TODAS las keywords del CSV
2. Evalua cada una segun:
   - Volumen total de busquedas (Search volume)
   - Cambio mensual (% Monthly change)
   - Estabilidad de la tendencia (evita picos extremos)
   - Potencial de posicionamiento SEO
3. Selecciona UNA keyword que sea:
   - Estable (sin picos exagerados)
   - Con alto volumen de busqueda
   - Con crecimiento moderado y sostenible
   - Relevante para el nicho home decor/interior design
4. Justifica tu eleccion explicando por que esta keyword es la mejor opcion

Responde UNICAMENTE con este JSON exacto:
{{
    "selected_keyword": "Keyword principal seleccionada de las tendencias",
    "search_volume": "Volumen de busqueda (ej: 10M+)",
    "monthly_change": "Cambio mensual %",
    "selection_reason": "Explicacion detallada de por que esta keyword es la mejor eleccion. Menciona: estabilidad, volumen, competitividad, potencial de posicionamiento",
    "trend_analysis": "Analisis breve de la tendencia: es estable o volatil? Tiene potencial a largo plazo?",
    "seo_title": "Titulo viral optimizado para Pinterest (60-100 caracteres, especifico, con numero si aplica)",
    "seo_description": "Descripcion engaging de 150-400 caracteres que invite a guardar el pin, con storytelling breve y CTA sutil",
    "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4", "#tag5"],
    "tags": ["topic1", "topic2", "topic3", "topic4", "topic5"],
    "selected_board": "NOMBRE EXACTO del board mas apropiado de la lista proporcionada",
    "image_prompt": "Prompt ultra-detallado en ingles para generar imagen fotorealista 9:16 vertical estilo Pinterest viral. Debe incluir: tipo de espacio, estilo de diseno, materiales especificos, iluminacion, paleta de colores, elementos decorativos clave, atmosfera, calidad fotografica. Minimo 100 palabras."
}}"""

        max_retries = 3
        for attempt in range(max_retries):
            try:
                print(f"[AI] Analizando tendencias con DeepSeek (intento {attempt + 1}/{max_retries})...")
                
                response = self.client.chat.completions.create(
                    model="deepseek-chat",
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    temperature=0.7,
                    max_tokens=2500
                )
                
                content = response.choices[0].message.content.strip()
                print(f"[AI] Respuesta recibida ({len(content)} chars)")
                
                result = self._extract_json(content)
                
                if result:
                    print("[AI] [OK] Contenido generado exitosamente")
                    print(f"   Keyword: {result.get('selected_keyword')}")
                    print(f"   Titulo: {result.get('seo_title', '')[:60]}...")
                    print(f"   Board: {result.get('selected_board')}")
                    return result
                else:
                    print(f"[AI] [AVISO] No se pudo extraer JSON, reintentando...")
                    time.sleep(1)
                    
            except Exception as e:
                print(f"[AI] [ERROR] Intento {attempt + 1}: {e}")
                if attempt < max_retries - 1:
                    time.sleep(1)
        
        print("[AI] [ERROR] Todos los intentos fallaron")
        return None
    
    def _extract_json(self, content: str) -> Optional[Dict]:
        """Extrae JSON de la respuesta"""
        # Metodo 1: Buscar en bloques markdown
        markdown_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', content)
        if markdown_match:
            try:
                return json.loads(markdown_match.group(1).strip())
            except:
                pass
        
        # Metodo 2: Buscar objeto JSON entre llaves
        json_candidates = []
        brace_count = 0
        start_idx = -1
        
        for i, char in enumerate(content):
            if char == '{':
                if brace_count == 0:
                    start_idx = i
                brace_count += 1
            elif char == '}':
                brace_count -= 1
                if brace_count == 0 and start_idx != -1:
                    json_str = content[start_idx:i+1]
                    try:
                        parsed = json.loads(json_str)
                        json_candidates.append((len(json_str), parsed))
                    except:
                        pass
                    start_idx = -1
        
        if json_candidates:
            json_candidates.sort(reverse=True)
            return json_candidates[0][1]
        
        # Metodo 3: Intentar parsear todo
        try:
            return json.loads(content)
        except:
            pass
        
        return None


class MetaImageGenerator:
    """Genera imagenes usando Meta.ai - MISMA LOGICA EXACTA QUE WORDPRESS_MODE"""
    
    def __init__(self, cookies: List[Dict], headless: bool = True):
        self.cookies = cookies
        self.headless = headless
        self.output_dir = OUTPUT_DIR
        self.browser = None
        self.context = None
        self.page = None
        self.playwright = None
        self.total_images_on_page = 0
    
    async def _init_browser(self):
        """Inicializa el navegador con cookies"""
        self.playwright = await async_playwright().start()
        
        self.browser = await self.playwright.chromium.launch(
            channel="chrome",
            headless=self.headless,
            args=[
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-blink-features=AutomationControlled"
            ]
        )
        
        self.context = await self.browser.new_context(
            viewport={"width": 1920, "height": 953},
            accept_downloads=True
        )
        
        if self.cookies:
            print(f"[Meta.ai] Cargando {len(self.cookies)} cookies...")
            await self.context.add_cookies(self.cookies)
        
        self.page = await self.context.new_page()
        self.page.set_default_timeout(120000)
        
        # Navegar a Meta.ai/media/
        print("[Meta.ai] Navegando a Meta.ai/media/...")
        await self.page.goto("https://www.meta.ai/media/", wait_until="networkidle")
        await asyncio.sleep(5)
        
        current_url = self.page.url
        print(f"[Meta.ai] URL actual: {current_url}")
        
        # Verificar sesion
        try:
            input_selector = '[contenteditable="true"], textarea, input[type="text"]'
            await self.page.wait_for_selector(input_selector, timeout=10000)
            print("[Meta.ai] Sesion activa!")
        except:
            print("[Meta.ai] [AVISO]: No se encontro el input de chat")
        
        # Configurar aspect ratio 9:16
        await self._set_aspect_ratio_9_16()
        
        # Contar imagenes existentes
        await self._update_image_count()
    
    async def _update_image_count(self):
        """Actualizar contador de imagenes en la pagina"""
        try:
            images = await self.page.query_selector_all('img[src*="scontent"], img[src*="fbcdn"]')
            self.total_images_on_page = len(images)
        except:
            self.total_images_on_page = 0
    
    async def _set_aspect_ratio_9_16(self):
        """Seleccionar aspecto 9:16 en Meta.ai/media/"""
        print("[Meta.ai] Configurando aspecto 9:16...")
        
        try:
            await asyncio.sleep(4)
            await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await asyncio.sleep(2)
            
            button_9_16 = None
            
            # Intentar diferentes selectores para 9:16
            selectors = [
                '[aria-label="9:16"][role="button"]',
                '[aria-label="9:16"]',
                'button:has-text("9:16")',
                '[role="button"]:has-text("9:16")'
            ]
            
            for selector in selectors:
                try:
                    button_9_16 = await self.page.wait_for_selector(selector, timeout=5000)
                    if button_9_16:
                        break
                except:
                    continue
            
            if not button_9_16:
                print("    [AVISO] No se encontro boton 9:16, intentando buscar por texto...")
                buttons = await self.page.query_selector_all('button, [role="button"]')
                for btn in buttons:
                    text = await btn.text_content()
                    if text and "9:16" in text:
                        button_9_16 = btn
                        break
            
            if not button_9_16:
                print("    [ERROR] No se encontro boton 9:16")
                return
            
            # Verificar si ya esta seleccionado
            try:
                is_selected = await button_9_16.evaluate('el => el.getAttribute("aria-selected") === "true"')
                if is_selected:
                    print("    [OK] 9:16 ya seleccionado")
                    return
            except:
                pass
            
            await button_9_16.scroll_into_view_if_needed()
            await asyncio.sleep(1)
            await button_9_16.click()
            print("    [OK] 9:16 seleccionado")
            await asyncio.sleep(2)
            
        except Exception as e:
            print(f"    [ERROR] configurando 9:16: {e}")
    
    async def _close_any_modal(self):
        """Cierra cualquier modal o dialogo abierto"""
        try:
            await self.page.keyboard.press("Escape")
            await asyncio.sleep(0.5)
            
            dialog = await self.page.query_selector('[role="dialog"]')
            if dialog:
                close_btn = await dialog.query_selector('[aria-label="Cerrar"], [aria-label="Close"]')
                if close_btn:
                    await close_btn.click()
                    await asyncio.sleep(0.5)
                else:
                    await self.page.mouse.click(100, 100)
                    await asyncio.sleep(0.5)
        except:
            pass
    
    async def _download_image_high_quality(self, output_path: Path, max_retries: int = 3) -> Optional[str]:
        """Descarga la imagen en maxima calidad via modal con reintentos"""
        
        for attempt in range(max_retries):
            try:
                print(f"    [Intento {attempt + 1}/{max_retries}] Descargando imagen...")
                
                await self._close_any_modal()
                await asyncio.sleep(0.5)
                
                all_images = await self.page.query_selector_all('img[src*="scontent"], img[src*="fbcdn"]')
                
                if not all_images:
                    print(f"    [AVISO] No se encontraron imagenes, reintentando...")
                    await asyncio.sleep(2)
                    continue
                
                target_image = all_images[0]
                
                print(f"    Click en imagen para abrir modal...")
                await target_image.scroll_into_view_if_needed()
                await asyncio.sleep(1)
                
                try:
                    await target_image.click(timeout=10000)
                except Exception as e:
                    print(f"    [AVISO] Error al hacer click: {e}, intentando doble click...")
                    try:
                        await target_image.dblclick(timeout=5000)
                    except:
                        pass
                
                await asyncio.sleep(3)
                
                # Buscar imagen en el modal
                image_url = None
                
                # Estrategia 1: Buscar en dialog
                try:
                    dialog = await self.page.wait_for_selector('[role="dialog"]', timeout=5000)
                    if dialog:
                        modal_images = await dialog.query_selector_all('img[src*="scontent"], img[src*="fbcdn"]')
                        if modal_images:
                            image_url = await modal_images[0].get_attribute('src')
                            print(f"    [OK] Imagen encontrada en dialog")
                except:
                    pass
                
                # Estrategia 2: Buscar por tamano
                if not image_url:
                    try:
                        all_imgs = await self.page.query_selector_all('img')
                        for img in all_imgs:
                            src = await img.get_attribute('src')
                            if src and ('scontent' in src or 'fbcdn' in src):
                                box = await img.bounding_box()
                                if box and box['width'] > 300:
                                    image_url = src
                                    print(f"    [OK] Imagen encontrada por tamano")
                                    break
                    except:
                        pass
                
                # Estrategia 3: URL directa
                if not image_url:
                    try:
                        image_url = await target_image.get_attribute('src')
                        if image_url:
                            print(f"    [OK] Usando URL de imagen original")
                    except:
                        pass
                
                if not image_url:
                    print(f"    [AVISO] No se pudo obtener URL, reintentando...")
                    await self._close_any_modal()
                    await asyncio.sleep(2)
                    continue
                
                print(f"    URL: {image_url[:60]}...")
                
                await self._close_any_modal()
                await asyncio.sleep(0.5)
                
                result = await self._download_image_from_url(image_url, output_path)
                if result:
                    return result
                else:
                    print(f"    [AVISO] Fallo descarga, reintentando...")
                    continue
                    
            except Exception as e:
                print(f"    [AVISO] Error en intento {attempt + 1}: {e}")
                await self._close_any_modal()
                if attempt < max_retries - 1:
                    await asyncio.sleep(2)
        
        print(f"    [ERROR] Todos los intentos fallaron")
        return None
    
    async def _download_image_from_url(self, image_url: str, output_path: Path) -> Optional[str]:
        """Descarga imagen desde URL a archivo"""
        try:
            new_page = await self.context.new_page()
            image_body = None
            
            async def handle_response(response):
                nonlocal image_body
                if image_url in response.url and response.status == 200:
                    try:
                        content_type = response.headers.get('content-type', '')
                        if 'image' in content_type:
                            body = await response.body()
                            if body and len(body) > 1000:
                                image_body = body
                                print(f"    [OK] Imagen capturada desde response ({len(body)} bytes)")
                    except:
                        pass
            
            new_page.on("response", handle_response)
            
            try:
                await new_page.goto(image_url, wait_until="networkidle", timeout=30000)
                await asyncio.sleep(2)
            except:
                pass
            
            if not image_body:
                try:
                    image_body = await new_page.evaluate("""
                        async () => {
                            const img = document.querySelector('img');
                            if (img && img.src) {
                                const response = await fetch(img.src, { credentials: 'include' });
                                const blob = await response.blob();
                                const buffer = await blob.arrayBuffer();
                                return Array.from(new Uint8Array(buffer));
                            }
                            return null;
                        }
                    """)
                    if image_body:
                        image_body = bytes(image_body)
                        print(f"    [OK] Imagen obtenida desde DOM")
                except Exception as e:
                    print(f"    [AVISO] obteniendo desde DOM: {e}")
            
            await new_page.close()
            
            if not image_body:
                try:
                    import urllib.request
                    req = urllib.request.Request(image_url, headers={
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                    })
                    with urllib.request.urlopen(req, timeout=30) as response:
                        image_body = response.read()
                        print(f"    [OK] Imagen descargada con urllib ({len(image_body)} bytes)")
                except Exception as e:
                    print(f"    [ERROR] con urllib: {e}")
                    return None
            
            extension = '.jpg'
            if image_body[:8].startswith(b'\\x89PNG'):
                extension = '.png'
            elif image_body[:4] == b'RIFF':
                extension = '.webp'
            
            final_path = output_path.with_suffix(extension)
            
            with open(final_path, 'wb') as f:
                f.write(image_body)
            
            if final_path.exists():
                size_kb = final_path.stat().st_size / 1024
                print(f"    [OK] Guardada: {final_path.name} ({size_kb:.1f} KB)")
                return str(final_path)
            
            return None
            
        except Exception as e:
            print(f"    [ERROR] descargando: {e}")
            return None
    
    async def generate_image(self, prompt: str, filename: str) -> Optional[str]:
        """Genera imagen 9:16 en Meta.ai con descarga maxima calidad - MISMA LOGICA QUE WORDPRESS_MODE"""
        
        try:
            if not self.page:
                await self._init_browser()
            
            print(f"[Meta.ai] Prompt: {prompt[:60]}...")
            
            prev_count = self.total_images_on_page
            
            input_selectors = ['[contenteditable="true"]', 'textarea', 'input[type="text"]']
            input_field = None
            for selector in input_selectors:
                try:
                    input_field = await self.page.wait_for_selector(selector, timeout=5000)
                    if input_field:
                        break
                except:
                    continue

            if not input_field:
                print("[Meta.ai] [ERROR]: No se encontro el campo de input")
                return None
            
            await input_field.click()
            await asyncio.sleep(0.5)
            await self.page.keyboard.press("Control+a")
            await asyncio.sleep(0.2)
            await self.page.keyboard.type(prompt)
            await asyncio.sleep(1)
            
            await self.page.keyboard.press("Enter")
            
            print("[Meta.ai] Esperando generacion...")
            max_wait = 90
            elapsed = 0
            
            while elapsed < max_wait:
                await asyncio.sleep(2)
                elapsed += 2
                
                current_images = await self.page.query_selector_all('img[src*="scontent"], img[src*="fbcdn"]')
                current_count = len(current_images)
                
                if current_count > prev_count:
                    print(f"[Meta.ai] [OK] Imagen generada en {elapsed}s")
                    self.total_images_on_page = current_count
                    break
                
                if elapsed % 10 == 0:
                    print(f"[Meta.ai]   ... esperando ({elapsed}s)")
            else:
                print("[Meta.ai] [ERROR] Timeout: No se genero imagen")
                return None
            
            output_path = self.output_dir / filename
            result = await self._download_image_high_quality(output_path)
            
            return result
                
        except Exception as e:
            print(f"[Meta.ai] [ERROR]: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    async def close(self):
        """Cierra el navegador"""
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()


class PinterestUploader:
    """Sube pins a Pinterest - Modo organico (sin URL)"""
    
    def __init__(self, cookies: List[Dict], headless: bool = True, testing_mode: bool = False):
        self.cookies = cookies
        self.headless = headless
        self.testing_mode = testing_mode
    
    async def _select_board(self, page: Page, board_name: str) -> bool:
        """Selecciona un board: Abre dropdown -> Escribe -> Espera -> Selecciona - MISMA LOGICA QUE WORDPRESS_MODE"""
        
        print(f"    [Board] Intentando seleccionar: '{board_name}'")
        
        try:
            # PASO 1: Abrir el dropdown
            print("    [Board] Paso 1: Abriendo dropdown...")
            dropdown_selectors = [
                '[data-test-id="board-dropdown-select-button"]',
                '[data-test-id="board-dropdown-select"]',
                'button[data-test-id*="board-dropdown"]',
                '[data-test-id*="board-dropdown"]',
            ]
            
            dropdown_opened = False
            for selector in dropdown_selectors:
                try:
                    await page.click(selector, timeout=5000)
                    print(f"      [OK] Dropdown abierto con: {selector}")
                    dropdown_opened = True
                    break
                except:
                    continue
            
            if not dropdown_opened:
                print("      [ERROR] No se pudo abrir el dropdown")
                return False
            
            await asyncio.sleep(2)
            
            # PASO 2: Selector exacto primero
            print("    [Board] Paso 2: Intentando selector exacto...")
            exact_selector = f'[data-test-id="board-row-{board_name}"]'
            board_element = await page.query_selector(exact_selector)
            
            if board_element:
                await board_element.scroll_into_view_if_needed()
                await asyncio.sleep(0.5)
                await board_element.click()
                print(f"      [OK] Board seleccionado (selector exacto): {board_name}")
                return True
            
            # PASO 3: Fallback - buscar por data-test-id que empiece con board-row-
            print("    [Board] Paso 3: Buscando entre todos los boards...")
            board_elements = await page.query_selector_all('[data-test-id^="board-row-"]')
            
            for el in board_elements:
                try:
                    text = await el.text_content()
                    if text and board_name.lower() in text.lower():
                        await el.scroll_into_view_if_needed()
                        await asyncio.sleep(0.5)
                        await el.click()
                        print(f"      [OK] Board seleccionado (match): {text.strip()}")
                        return True
                except:
                    continue
            
            print("      [ERROR] No se pudo seleccionar el board")
            return False
            
        except Exception as e:
            print(f"    [Board] [ERROR]: {e}")
            return False

    async def upload_pin(self, image_path: str, title: str, description: str, 
                        board_name: str, tags: List[str]) -> Dict:
        """Sube un pin organico (sin URL)"""
        
        print("[Pinterest] Iniciando navegador...")
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=self.headless,
                args=['--disable-blink-features=AutomationControlled']
            )
            context = await browser.new_context(viewport={'width': 1920, 'height': 1080})
            
            if self.cookies:
                await context.add_cookies(self.cookies)
            
            page = await context.new_page()
            
            try:
                print("[Pinterest] Navegando a Pin Builder...")
                await page.goto("https://www.pinterest.com/pin-creation-tool/", 
                              wait_until="networkidle", timeout=60000)
                await asyncio.sleep(4)
                
                if "/login" in page.url:
                    return {"success": False, "error": "Sesion expirada"}
                
                print("[Pinterest] [OK] Sesion activa")
                
                # 1. Subir imagen
                print("[Pinterest] 1/5 Subiendo imagen...")
                file_input = await page.wait_for_selector('input[type="file"]', timeout=10000)
                await file_input.set_input_files(str(Path(image_path).absolute()))
                await asyncio.sleep(6)
                print("   [OK] Imagen subida")
                
                # 2. Titulo
                print("[Pinterest] 2/5 Llenando titulo...")
                title_input = await page.wait_for_selector('input[placeholder*="title" i]', timeout=10000)
                await title_input.click()
                await asyncio.sleep(0.3)
                await title_input.fill(title)
                print(f"   [OK] Titulo: {title[:50]}...")
                
                # 3. Descripcion (usando Tab)
                print("[Pinterest] 3/5 Llenando descripcion...")
                await title_input.press("Tab")
                await asyncio.sleep(0.5)
                await page.keyboard.type(description, delay=5)
                print("   [OK] Descripcion agregada")
                
                # 4. Tags/Topics
                if tags:
                    print("[Pinterest] 4/5 Agregando tags...")
                    tag_input = await page.query_selector('input[placeholder*="tag" i], input[placeholder*="topic" i]')
                    if tag_input:
                        for tag in tags[:5]:
                            await tag_input.click()
                            await asyncio.sleep(0.3)
                            await tag_input.fill(tag)
                            await asyncio.sleep(1)
                            try:
                                option = await page.wait_for_selector('[role="option"]', timeout=3000)
                                if option:
                                    await option.click()
                                    print(f"   [OK] Tag: {tag}")
                            except:
                                await page.keyboard.press("Enter")
                                print(f"   [OK] Tag (Enter): {tag}")
                            await asyncio.sleep(0.5)
                
                # 5. Seleccionar board
                print(f"[Pinterest] 5/5 Seleccionando board: {board_name}")
                board_selected = await self._select_board(page, board_name)
                
                if not board_selected:
                    print("   [AVISO] No se pudo seleccionar el board especifico")
                
                await asyncio.sleep(2)
                
                # Modo testing
                if self.testing_mode:
                    print("\n" + "="*70)
                    print("[TEST] MODO TESTING - PIN LISTO")
                    print("="*70)
                    print(f"Titulo: {title}")
                    print(f"Board: {board_name}")
                    print(f"Tags: {', '.join(tags) if tags else 'Ninguno'}")
                    print("\n[OK] Todo listo para publicar (modo testing)")
                    print("="*70)
                    
                    screenshot_path = OUTPUT_DIR / f"organic_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                    await page.screenshot(path=str(screenshot_path), full_page=True)
                    print(f"[SCREENSHOT] {screenshot_path}")
                    
                    return {"success": True, "pin_url": "testing_mode", "title": title, "board": board_name}
                
                # Publicar
                print("[Pinterest] [PUBLICAR] Publicando pin...")
                publish_btn = await page.wait_for_selector('button:has-text("Publish")', timeout=10000)
                await publish_btn.click()
                
                await asyncio.sleep(8)
                
                current_url = page.url
                if "/pin/" in current_url:
                    print(f"[Pinterest] [OK] Pin publicado: {current_url}")
                    return {"success": True, "pin_url": current_url, "title": title, "board": board_name}
                else:
                    return {"success": False, "error": "No se confirmo la publicacion"}
                
            except Exception as e:
                print(f"[Pinterest] [ERROR]: {e}")
                import traceback
                traceback.print_exc()
                return {"success": False, "error": str(e)}
            finally:
                await browser.close()


class OrganicMode:
    """Orquestador del modo organico"""
    
    def __init__(self, headless: bool = False, testing_mode: bool = False):
        self.headless = headless
        self.testing_mode = testing_mode
        self.pinterest_cookies = PINTEREST_COOKIES
        self.meta_cookies = META_COOKIES
    
    async def run(self):
        """Ejecuta el flujo completo del modo organico"""
        
        print("="*70)
        print("MODO ORGANICO v3.0 - Keywords Estables")
        print("   Basado en tendencias de Pinterest")
        print("="*70)
        
        # PASO 1: Descargar CSV de Trends
        print("\n[TRENDS] PASO 1/6: Descargando CSV de Pinterest Trends...")
        trends_downloader = PinterestTrendsDownloader(self.pinterest_cookies, headless=self.headless)
        csv_content = await trends_downloader.download_csv()
        
        if not csv_content:
            print("[ERROR] No se pudo descargar el CSV")
            return False
        
        csv_full = trends_downloader.get_full_csv()
        
        # PASO 2: Obtener boards del perfil
        print("\n[BOARDS] PASO 2/6: Obteniendo boards del perfil...")
        boards_collector = PinterestBoardsCollector(self.pinterest_cookies, headless=self.headless)
        boards = await boards_collector.get_boards()
        
        if not boards:
            print("[AVISO] No se encontraron boards, usando defaults")
            boards = ["Room ideas", "Home Decor", "Interior Design", "Living Room"]
        
        # PASO 3: Analizar con AI (buscando keywords ESTABLES)
        print("\n[AI] PASO 3/6: Analizando tendencias (buscando keywords ESTABLES)...")
        ai_analyzer = OrganicAIAnalyzer(DEEPSEEK_API_KEY)
        ai_content = ai_analyzer.analyze_and_generate(csv_full, boards)
        
        if not ai_content:
            print("[ERROR] No se pudo generar contenido con AI")
            return False
        
        # Mostrar resultado del analisis
        print("\n" + "-"*70)
        print("[ANALISIS] RESULTADO DEL ANALISIS")
        print("-"*70)
        print(f"Keyword seleccionada: {ai_content.get('selected_keyword')}")
        print(f"Volumen: {ai_content.get('search_volume')}")
        print(f"Cambio mensual: {ai_content.get('monthly_change')}")
        print(f"Analisis de tendencia: {ai_content.get('trend_analysis', 'N/A')}")
        print(f"Razon de seleccion: {ai_content.get('selection_reason')}")
        print("-"*70)
        
        # Guardar contenido
        content_file = OUTPUT_DIR / f"organic_content_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(content_file, 'w', encoding='utf-8') as f:
            json.dump(ai_content, f, indent=2, ensure_ascii=False)
        print(f"\n[SAVE] Contenido guardado: {content_file}")
        
        # PASO 4: Generar imagen
        print("\n[IMAGEN] PASO 4/6: Generando imagen con Meta.ai...")
        
        safe_keyword = "".join(c for c in ai_content['selected_keyword'][:20] 
                               if c.isalnum() or c in (' ', '-', '_')).rstrip()
        filename = f"organic_{safe_keyword.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d')}"
        
        image_generator = MetaImageGenerator(self.meta_cookies, headless=self.headless)
        try:
            image_path = await image_generator.generate_image(
                prompt=ai_content['image_prompt'],
                filename=filename
            )
            
            if not image_path:
                print("[ERROR] No se pudo generar la imagen")
                return False
            
            print(f"[OK] Imagen: {image_path}")
        finally:
            await image_generator.close()
        
        # PASO 5: Subir a Pinterest
        print("\n[UPLOAD] PASO 5/6: Subiendo pin a Pinterest...")
        
        uploader = PinterestUploader(
            self.pinterest_cookies,
            headless=self.headless,
            testing_mode=self.testing_mode
        )
        
        result = await uploader.upload_pin(
            image_path=image_path,
            title=ai_content['seo_title'],
            description=ai_content['seo_description'],
            board_name=ai_content['selected_board'],
            tags=ai_content.get('tags', [])
        )
        
        # PASO 6: Resultado
        print("\n" + "="*70)
        if result.get('success'):
            if result.get('pin_url') == "testing_mode":
                print("[TEST] MODO TESTING COMPLETADO")
                print("="*70)
                print("[OK] Todo el flujo funciono correctamente")
                print("[OK] Pin preparado pero NO publicado")
            else:
                print("[OK] PIN ORGANICO PUBLICADO EXITOSAMENTE")
                print("="*70)
                print(f"[URL] {result['pin_url']}")
                print(f"[TEXTO] Titulo: {result['title']}")
                print(f"[BOARD] Board: {result['board']}")
        else:
            print("[ERROR] ERROR AL PUBLICAR")
            print("="*70)
            print(f"Error: {result.get('error', 'Desconocido')}")
        print("="*70)
        
        return result.get('success', False)


# Funcion de conveniencia
async def run_organic_mode(headless: bool = False, testing_mode: bool = False):
    """Ejecuta el modo organico"""
    mode = OrganicMode(headless=headless, testing_mode=testing_mode)
    return await mode.run()


if __name__ == "__main__":
    # Ejecutar modo organico
    asyncio.run(run_organic_mode(
        headless=False,      # Cambiar a True para ejecucion sin ventana
        testing_mode=True    # Cambiar a False para publicar realmente
    ))
