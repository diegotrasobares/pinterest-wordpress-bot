"""
WordPress Mode v4.0 - Arreglado y mejorado

Flujo completo:
1. Scrapea el último post del blog WordPress
2. Obtiene boards de Pinterest
3. Usa DeepSeek AI para generar contenido viral + elegir board
4. Genera imagen 9:16 en Meta.ai
5. Sube el pin a Pinterest con todos los metadatos
"""

import asyncio
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, List
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from openai import OpenAI
from playwright.async_api import async_playwright, Page, Browser, BrowserContext

# Cargar variables de entorno
load_dotenv()

# Configuración
BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

WP_BLOG_URL = "https://tommyhomedecor.com/blog/"
PINTEREST_PROFILE = "https://www.pinterest.com/tommycozyhome/_saved/"
PINTEREST_UPLOAD_URL = "https://www.pinterest.com/pin-creation-tool/"
META_AI_URL = "https://www.meta.ai/media"

# API Key de DeepSeek
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")


class WordPressScraper:
    """Scraper robusto para WordPress"""
    
    def __init__(self, blog_url: str):
        self.blog_url = blog_url
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
    
    def get_latest_post(self) -> Optional[Dict]:
        """Obtiene el último post del blog"""
        try:
            print("[WP] Obteniendo posts del blog...")
            response = self.session.get(self.blog_url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Buscar enlaces a posts individuales
            post_links = []
            
            # Método 1: Buscar links "Read more about..." (estructura específica del blog)
            read_more_links = soup.find_all('a', string=re.compile('Read more about'))
            for link in read_more_links:
                href = link.get('href', '')
                if href and href.startswith('http') and 'tommyhomedecor.com' in href:
                    # Verificar que sea un post real, no una categoría
                    if '/category/' not in href and '/page/' not in href:
                        if href not in post_links:
                            post_links.append(href)
            
            # Método 2: Buscar en artículos
            if not post_links:
                articles = soup.find_all('article')
                for article in articles:
                    link = article.find('a', href=True)
                    if link:
                        href = link['href']
                        if href and href.startswith('http') and 'tommyhomedecor.com' in href:
                            if '/category/' not in href and '/page/' not in href:
                                if href not in post_links and href != self.blog_url:
                                    post_links.append(href)
            
            # Método 3: Buscar todos los links que parezcan posts
            if not post_links:
                all_links = soup.find_all('a', href=True)
                for link in all_links:
                    href = link.get('href', '')
                    # Debe ser un post individual
                    if href and href.startswith('http') and 'tommyhomedecor.com' in href:
                        # Ignorar URLs de categorías, páginas, etc.
                        if any(bad in href for bad in ['/category/', '/page/', '/tag/', 'tommyhomedecor.com/blog/$']):
                            continue
                        # Debe tener un slug de post (no ser solo el blog o home)
                        path = href.replace('https://tommyhomedecor.com', '').replace('http://tommyhomedecor.com', '')
                        if len(path) > 10 and href not in post_links and href != self.blog_url:
                            post_links.append(href)
            
            if not post_links:
                print("[WP] ERROR: No se encontraron posts")
                return None
            
            # Tomar el primer post (más reciente)
            latest_post_url = post_links[0]
            print(f"[WP] Post más reciente: {latest_post_url}")
            
            return self._get_post_details(latest_post_url)
            
        except Exception as e:
            print(f"[WP] ERROR: {e}")
            return None
    
    def _get_post_details(self, post_url: str) -> Optional[Dict]:
        """Extrae detalles completos del post"""
        try:
            response = self.session.get(post_url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Título
            title = ""
            h1 = soup.find('h1')
            if h1:
                title = h1.get_text(strip=True)
            else:
                title_tag = soup.find('title')
                if title_tag:
                    title = title_tag.get_text(strip=True).split('|')[0].strip()
            
            # Contenido
            content = ""
            content_div = soup.find('div', class_=re.compile('entry-content|post-content|content'))
            if content_div:
                paragraphs = content_div.find_all('p')
                content = " ".join([p.get_text(strip=True) for p in paragraphs[:5]])
            else:
                # Fallback: buscar meta description
                meta = soup.find('meta', attrs={'name': 'description'})
                if meta:
                    content = meta.get('content', '')
            
            # Categorías
            categories = []
            cat_links = soup.find_all('a', rel='category tag')
            for cat in cat_links[:5]:
                categories.append(cat.get_text(strip=True))
            
            # Imagen destacada
            featured_image = ""
            img = soup.find('img', class_=re.compile('featured|wp-post-image'))
            if img:
                featured_image = img.get('src', '')
            
            return {
                "title": title,
                "url": post_url,
                "content": content[:1000],  # Limitar contenido
                "categories": categories,
                "featured_image": featured_image
            }
            
        except Exception as e:
            print(f"[WP] ERROR extrayendo detalles: {e}")
            return None


class PinterestBoardsCollector:
    """Obtiene los boards de Pinterest usando Playwright"""
    
    def __init__(self, cookies: List[Dict], headless: bool = True):
        self.cookies = cookies
        self.headless = headless
    
    async def get_boards(self, exclude_all_pins: bool = True) -> List[str]:
        """Obtiene lista de boards del perfil"""
        boards = []
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=self.headless)
            context = await browser.new_context(viewport={'width': 1920, 'height': 1080})
            
            if self.cookies:
                await context.add_cookies(self.cookies)
            
            page = await context.new_page()
            
            try:
                print("[Pinterest] Navegando al perfil...")
                await page.goto(PINTEREST_PROFILE, wait_until="networkidle", timeout=60000)
                await asyncio.sleep(3)
                
                # Extraer boards de los elementos visibles
                # Los boards están en elementos con texto tipo "Edit {board_name}"
                board_elements = await page.query_selector_all('a[href*="/tommycozyhome/"]')
                
                for el in board_elements:
                    try:
                        text = await el.text_content()
                        if text:
                            # Limpiar el texto (quitar "Edit", números de pins, etc.)
                            text = text.strip()
                            # Patrón: "Edit Board Name , X Pins , tiempo"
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
                
                # Método alternativo: buscar en links directos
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
                print(f"[Pinterest] ERROR: {e}")
            
            finally:
                await browser.close()
        
        print(f"[Pinterest] Boards encontrados: {boards}")
        return boards


class AIContentGenerator:
    """Genera contenido viral usando DeepSeek AI"""
    
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
    
    def generate_content(self, post_data: Dict, available_boards: List[str], max_retries: int = 3) -> Optional[Dict]:
        """Genera contenido viral para Pinterest con reintentos"""
        
        boards_str = "\n".join([f"  - {b}" for b in available_boards])
        
        system_prompt = """Eres un experto en Pinterest SEO y marketing viral para home decor.
Crea contenido que maximice CTR y engagement.

REGLAS ESTRICTAS:
- Título: 50-100 caracteres, emotivo, específico, con números cuando aplique
- Descripción: 100-500 caracteres, storytelling breve, CTA sutil
- Hashtags: 3-5 relevantes para home decor
- Tags: 3-5 tópicos relevantes para Pinterest
- Board: DEBE ser uno de los boards disponibles proporcionados
- Prompt imagen: Ultra detallado, 9:16 vertical, estilo Pinterest viral, fotorealista

IMPORTANTE: Responde ÚNICAMENTE con el JSON válido, sin markdown, sin explicaciones adicionales."""

        user_prompt = f"""Genera contenido viral para Pinterest basado en este post:

TÍTULO DEL POST: {post_data['title']}
CONTENIDO: {post_data['content'][:800]}
URL: {post_data['url']}
CATEGORÍAS: {', '.join(post_data.get('categories', []))}

BOARDS DISPONIBLES EN MI CUENTA:
{boards_str}

Responde ÚNICAMENTE con este JSON (sin markdown, sin explicaciones):
{{"seo_title": "Título optimizado 50-100 chars", "seo_description": "Descripción viral con storytelling y hashtags al final", "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4", "#tag5"], "tags": ["tag1", "tag2", "tag3", "tag4", "tag5"], "selected_board": "NOMBRE EXACTO del board", "image_prompt": "Prompt ultra-detallado para imagen 9:16 vertical, fotorealista, estilo Pinterest viral"}}"""

        for attempt in range(max_retries):
            try:
                print(f"[AI] Generando contenido viral con DeepSeek (intento {attempt + 1}/{max_retries})...")
                
                response = self.client.chat.completions.create(
                    model="deepseek-chat",
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    temperature=0.7,
                    max_tokens=2000
                )
                
                content = response.choices[0].message.content.strip()
                
                # Debug: mostrar respuesta cruda
                print(f"[AI] Respuesta recibida ({len(content)} chars)")
                
                # Intentar extraer JSON de múltiples formas
                result = self._extract_json(content)
                
                if result:
                    # Validar que tenga todos los campos necesarios
                    required_fields = ['seo_title', 'seo_description', 'hashtags', 'tags', 'selected_board', 'image_prompt']
                    missing_fields = [f for f in required_fields if f not in result]
                    
                    if missing_fields:
                        print(f"[AI] WARNING: Faltan campos: {missing_fields}")
                        if attempt < max_retries - 1:
                            continue
                    else:
                        print("[AI] [OK] Contenido generado exitosamente")
                        print(f"  - Título: {result['seo_title'][:60]}...")
                        print(f"  - Board seleccionado: {result['selected_board']}")
                        return result
                else:
                    print(f"[AI] No se pudo extraer JSON del intento {attempt + 1}")
                    if attempt < max_retries - 1:
                        print("[AI] Reintentando...")
                        time.sleep(1)
                        
            except Exception as e:
                print(f"[AI] ERROR en intento {attempt + 1}: {e}")
                if attempt < max_retries - 1:
                    time.sleep(1)
        
        print("[AI] [ERROR] Todos los intentos fallaron")
        return None
    
    def _extract_json(self, content: str) -> Optional[Dict]:
        """Extrae JSON de la respuesta de múltiples formas"""
        
        # Método 1: Buscar JSON dentro de bloques de código markdown
        markdown_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', content)
        if markdown_match:
            try:
                return json.loads(markdown_match.group(1).strip())
            except:
                pass
        
        # Método 2: Buscar el objeto JSON más grande (entre { y })
        # Usar un contador de llaves para encontrar el JSON completo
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
        
        # Devolver el JSON más largo (más completo)
        if json_candidates:
            json_candidates.sort(reverse=True)  # Ordenar por tamaño descendente
            return json_candidates[0][1]
        
        # Método 3: Buscar con regex básico (fallback)
        json_match = re.search(r'\{[\s\S]*?"seo_title"[\s\S]*?\}', content)
        if json_match:
            try:
                return json.loads(json_match.group())
            except:
                pass
        
        # Método 4: Intentar parsear todo el contenido como JSON
        try:
            return json.loads(content)
        except:
            pass
        
        return None
    
    def generate_fallback_content(self, post_data: Dict, available_boards: List[str]) -> Dict:
        """Genera contenido básico si la API falla"""
        
        title = post_data['title'][:100] if len(post_data['title']) <= 100 else post_data['title'][:97] + "..."
        
        # Elegir board por defecto (filtrar "All Pins" y otros no válidos)
        valid_boards = [b for b in available_boards if b.lower() not in ['all pins', 'pins', '']]
        default_board = valid_boards[0] if valid_boards else "Room ideas"
        
        return {
            "seo_title": title,
            "seo_description": f"{post_data['content'][:300]}... Discover amazing home decor ideas! Save this pin for inspiration. #homedecor #interiordesign #homeinspiration",
            "hashtags": ["#homedecor", "#interiordesign", "#homeinspiration", "#decorideas", "#interiorstyling"],
            "tags": ["home decor", "interior design", "home inspiration"],
            "selected_board": default_board,
            "image_prompt": "Ultra-photorealistic interior design photograph, professional Pinterest-style image, vertical 9:16 format. Premium modern living room with floor-to-ceiling windows, designer furniture, warm natural lighting, architectural photography, magazine quality. No people, no text, no logos. Clean, aspirational, highly shareable image."
        }


class MetaImageGenerator:
    """Genera imágenes usando Meta.ai - Basado en gemini_image_bot.py"""
    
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
            print("[Meta.ai] ADVERTENCIA: No se encontro el input de chat")
        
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
                print("    [!] No se encontro boton 9:16, intentando buscar por texto...")
                # Buscar cualquier boton que contenga 9:16
                buttons = await self.page.query_selector_all('button, [role="button"]')
                for btn in buttons:
                    text = await btn.text_content()
                    if text and "9:16" in text:
                        button_9_16 = btn
                        break
            
            if not button_9_16:
                print("    [X] No se encontro boton 9:16")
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
            print(f"    [X] Error configurando 9:16: {e}")
    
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
                
                # Obtener TODAS las imagenes
                all_images = await self.page.query_selector_all('img[src*="scontent"], img[src*="fbcdn"]')
                
                if not all_images:
                    print(f"    [!] No se encontraron imagenes, reintentando...")
                    await asyncio.sleep(2)
                    continue
                
                target_image = all_images[0]  # Primera imagen (recien generada)
                
                # Intentar hacer clic en la imagen para abrir el modal
                print(f"    Clic en imagen para abrir modal...")
                await target_image.scroll_into_view_if_needed()
                await asyncio.sleep(1)
                
                try:
                    await target_image.click(timeout=10000)
                except Exception as e:
                    print(f"    [!] Error al hacer clic: {e}, intentando doble clic...")
                    try:
                        await target_image.dblclick(timeout=5000)
                    except:
                        pass
                
                await asyncio.sleep(3)  # Esperar a que cargue el modal
                
                # Buscar imagen en el modal con múltiples selectores
                modal_image = None
                image_url = None
                
                # Estrategia 1: Buscar en dialog con img[src*="scontent"]
                try:
                    dialog = await self.page.wait_for_selector('[role="dialog"]', timeout=5000)
                    if dialog:
                        modal_images = await dialog.query_selector_all('img[src*="scontent"], img[src*="fbcdn"]')
                        if modal_images:
                            modal_image = modal_images[0]
                            image_url = await modal_image.get_attribute('src')
                            print(f"    [OK] Imagen encontrada en dialog (estrategia 1)")
                except:
                    pass
                
                # Estrategia 2: Buscar cualquier img grande en la pagina (modal abierto)
                if not image_url:
                    try:
                        all_imgs = await self.page.query_selector_all('img')
                        for img in all_imgs:
                            src = await img.get_attribute('src')
                            if src and ('scontent' in src or 'fbcdn' in src):
                                # Verificar si es grande (modal)
                                box = await img.bounding_box()
                                if box and box['width'] > 300:
                                    image_url = src
                                    print(f"    [OK] Imagen encontrada por tamaño (estrategia 2)")
                                    break
                    except:
                        pass
                
                # Estrategia 3: Obtener URL directamente de la imagen clickeada
                if not image_url:
                    try:
                        image_url = await target_image.get_attribute('src')
                        if image_url:
                            print(f"    [OK] Usando URL de imagen original (estrategia 3)")
                    except:
                        pass
                
                if not image_url:
                    print(f"    [!] No se pudo obtener URL, reintentando...")
                    await self._close_any_modal()
                    await asyncio.sleep(2)
                    continue
                
                print(f"    URL: {image_url[:60]}...")
                
                # Cerrar el modal
                await self._close_any_modal()
                await asyncio.sleep(0.5)
                
                # Descargar la imagen
                result = await self._download_image_from_url(image_url, output_path)
                if result:
                    return result
                else:
                    print(f"    [!] Fallo descarga, reintentando...")
                    continue
                    
            except Exception as e:
                print(f"    [!] Error en intento {attempt + 1}: {e}")
                await self._close_any_modal()
                if attempt < max_retries - 1:
                    await asyncio.sleep(2)
        
        print(f"    [X] Todos los intentos fallaron")
        return None
    
    async def _download_image_from_url(self, image_url: str, output_path: Path) -> Optional[str]:
        """Descarga imagen desde URL a archivo"""
        try:
            # Crear nueva pagina para descargar
            new_page = await self.context.new_page()
            image_body = None
            
            # Capturar respuesta con la imagen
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
            
            # Navegar a la URL de la imagen
            try:
                await new_page.goto(image_url, wait_until="networkidle", timeout=30000)
                await asyncio.sleep(2)
            except:
                pass
            
            # Si no se capturo por response, intentar obtener del DOM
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
                    print(f"    [!] Error obteniendo desde DOM: {e}")
            
            await new_page.close()
            
            if not image_body:
                # Ultimo intento: descargar directamente con urllib
                try:
                    import urllib.request
                    req = urllib.request.Request(image_url, headers={
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                    })
                    with urllib.request.urlopen(req, timeout=30) as response:
                        image_body = response.read()
                        print(f"    [OK] Imagen descargada con urllib ({len(image_body)} bytes)")
                except Exception as e:
                    print(f"    [X] Error con urllib: {e}")
                    return None
            
            # Guardar archivo
            extension = '.jpg'
            if image_body[:8].startswith(b'\x89PNG'):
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
            print(f"    [X] Error descargando: {e}")
            return None
    
    async def generate_image(self, prompt: str, filename: str) -> Optional[str]:
        """Genera imagen 9:16 en Meta.ai con descarga maxima calidad"""
        
        try:
            # Inicializar navegador si no esta inicializado
            if not self.page:
                await self._init_browser()
            
            print(f"[Meta.ai] Prompt: {prompt[:60]}...")
            
            # Recordar cuantas imagenes habia antes
            prev_count = self.total_images_on_page
            
            # Buscar input con multiples selectores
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
                print("[Meta.ai] ERROR: No se encontro el campo de input")
                return None
            
            # Escribir prompt (limpiar primero)
            await input_field.click()
            await asyncio.sleep(0.5)
            await self.page.keyboard.press("Control+a")
            await asyncio.sleep(0.2)
            await self.page.keyboard.type(prompt)
            await asyncio.sleep(1)
            
            # Enviar
            await self.page.keyboard.press("Enter")
            
            # Esperar generacion
            print("[Meta.ai] Esperando generacion...")
            max_wait = 90
            elapsed = 0
            
            while elapsed < max_wait:
                await asyncio.sleep(2)
                elapsed += 2
                
                # Contar imagenes actuales
                current_images = await self.page.query_selector_all('img[src*="scontent"], img[src*="fbcdn"]')
                current_count = len(current_images)
                
                if current_count > prev_count:
                    print(f"[Meta.ai] Imagen generada en {elapsed}s")
                    self.total_images_on_page = current_count
                    break
                
                if elapsed % 10 == 0:
                    print(f"[Meta.ai] Esperando... {elapsed}s")
            else:
                print("[Meta.ai] Timeout: No se genero imagen")
                return None
            
            # Descargar en maxima calidad
            output_path = self.output_dir / filename
            result = await self._download_image_high_quality(output_path)
            
            return result
                
        except Exception as e:
            print(f"[Meta.ai] ERROR: {e}")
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
    """Sube pins a Pinterest"""
    
    def __init__(self, cookies: List[Dict], headless: bool = True, testing_mode: bool = False):
        self.cookies = cookies
        self.headless = headless
        self.testing_mode = testing_mode
    
    async def _select_board(self, page: Page, board_name: str) -> bool:
        """
        Selecciona un board: Abre dropdown -> Escribe -> Espera -> Selecciona
        
        Args:
            page: Página de Playwright
            board_name: Nombre del board a seleccionar
            
        Returns:
            True si se seleccionó correctamente, False en caso contrario
        """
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
                print("      [X] No se pudo abrir el dropdown")
                return False
            
            # PASO 2: Escribir el nombre del board en el input de búsqueda
            print("    [Board] Paso 2: Escribiendo nombre del board...")
            
            # Buscar el input de búsqueda dentro del dropdown
            search_input_selectors = [
                '[aria-label*="Search"][aria-label*="board"]',
                '[aria-label*="Search through your boards"]',
                'input[placeholder*="board" i]',
                'input[placeholder*="Search" i]',
                '[data-test-id*="board-dropdown"] input',
            ]
            
            search_input = None
            for selector in search_input_selectors:
                try:
                    search_input = await page.wait_for_selector(selector, timeout=3000)
                    if search_input:
                        print(f"      [OK] Input encontrado: {selector}")
                        break
                except:
                    continue
            
            if not search_input:
                print("      [X] No se encontró input de búsqueda")
                return False
            
            # Escribir el nombre del board
            await search_input.click()
            await asyncio.sleep(0.5)
            await search_input.fill(board_name)
            print(f"      [OK] Texto escrito: '{board_name}'")
            
            # PASO 3: Esperar 1 segundo
            print("    [Board] Paso 3: Esperando 1 segundo...")
            await asyncio.sleep(1)
            
            # PASO 4: Seleccionar el primer resultado
            print("    [Board] Paso 4: Seleccionando primer resultado...")
            
            # Intentar múltiples selectores para el resultado
            result_selectors = [
                '[data-test-id*="board-selection-item"]',
                '[data-test-id*="board-item"]',
                '[data-test-id*="board-row"]',
                'div[role="list"] > div:first-child',
                'div[role="listbox"] > div[role="option"]:first-child',
                '[data-test-id*="board-dropdown"] div[role="button"]',
                '[data-test-id*="board-dropdown"] [role="list"] > *',
            ]
            
            for selector in result_selectors:
                try:
                    # Intentar hacer click en el primer elemento que coincida
                    elements = await page.query_selector_all(selector)
                    if elements and len(elements) > 0:
                        # Verificar que tenga texto (no sea vacío)
                        text = await elements[0].text_content()
                        await elements[0].click()
                        print(f"      [OK] Seleccionado con: {selector}")
                        print(f"      [OK] Texto: '{text.strip() if text else 'N/A'}'")
                        return True
                except Exception as e:
                    continue
            
            # Fallback: click en cualquier elemento que contenga el texto del board
            try:
                board_option = await page.wait_for_selector(f'text="{board_name}"', timeout=2000)
                if board_option:
                    await board_option.click()
                    print("      [OK] Seleccionado por texto exacto")
                    return True
            except:
                pass
            
            print("      [X] No se pudo seleccionar ningún resultado")
            return False
            
        except Exception as e:
            print(f"    [Board] [X] Error: {e}")
            return False

    async def upload_pin(self, image_path: str, title: str, description: str, 
                        link: str, board_name: str, tags: List[str]) -> Dict:
        """Sube un pin a Pinterest"""
        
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
                print("[Pinterest] Navegando a herramienta de creación...")
                await page.goto(PINTEREST_UPLOAD_URL, wait_until="networkidle", timeout=60000)
                await asyncio.sleep(4)
                
                # Verificar sesión
                current_url = page.url
                if "/login" in current_url:
                    return {"success": False, "error": "Sesión expirada - requiere login"}
                
                print("[Pinterest] Sesión activa")
                
                # 1. Subir imagen
                print("[Pinterest] 1/5 Subiendo imagen...")
                file_input = await page.wait_for_selector('input[type="file"]', timeout=10000)
                await file_input.set_input_files(str(Path(image_path).absolute()))
                await asyncio.sleep(6)  # Esperar a que cargue
                
                # 2. Llenar título
                print("[Pinterest] 2/5 Llenando título...")
                title_input = await page.wait_for_selector('input[placeholder*="title" i], textarea[placeholder*="title" i]', timeout=10000)
                await title_input.click()  # Asegurar que tiene el foco
                await asyncio.sleep(0.3)
                await title_input.fill(title)
                print(f"    [OK] Título: {title[:50]}...")
                
                # 3. Llenar descripción (usando Tab para accesibilidad)
                print("[Pinterest] 3/5 Llenando descripción...")
                await title_input.press("Tab")  # Tab desde el input de título
                await asyncio.sleep(0.5)
                
                # El foco debería estar ahora en el campo de descripción
                # Escribir directamente sin buscar el elemento
                await page.keyboard.type(description, delay=5)
                print(f"    [OK] Descripción: {description[:80]}...")
                
                # 4. Llenar link (usando Tab desde descripción)
                print("[Pinterest] 4/6 Añadiendo link...")
                await page.keyboard.press("Tab")
                await asyncio.sleep(0.3)
                await page.keyboard.type(link, delay=5)
                print(f"    [OK] Link: {link}")
                
                # 5. Añadir tagged topics
                if tags:
                    print("[Pinterest] 5/6 Añadiendo tagged topics...")
                    # Buscar el combobox de tagged topics
                    topics_combobox = await page.query_selector('combobox[placeholder*="tag" i], input[placeholder*="tag" i], [data-test-id="tag-input"]')
                    if topics_combobox:
                        for tag in tags[:5]:  # Máximo 5 tags
                            await topics_combobox.click()
                            await asyncio.sleep(0.3)
                            await topics_combobox.fill(tag)
                            await asyncio.sleep(1)
                            # Seleccionar primera opción o presionar Enter
                            try:
                                first_option = await page.wait_for_selector('[role="option"]', timeout=3000)
                                if first_option:
                                    await first_option.click()
                                    print(f"    [OK] Tag: {tag}")
                                else:
                                    await page.keyboard.press("Enter")
                                    print(f"    [OK] Tag (Enter): {tag}")
                            except:
                                await page.keyboard.press("Enter")
                                print(f"    [OK] Tag (Enter): {tag}")
                            await asyncio.sleep(0.5)
                    else:
                        print("    [!] No se encontró campo de tagged topics")
                
                # 6. Seleccionar board
                print("[Pinterest] 6/6 Seleccionando board...")
                
                board_selected = await self._select_board(page, board_name)
                if not board_selected:
                    print("    [!] No se pudo seleccionar el board específico, continuando...")
                
                # Modo testing: detenerse antes de publicar
                if self.testing_mode:
                    print("\n" + "="*70)
                    print("[TEST] MODO TESTING - PIN LISTO PARA REVISAR")
                    print("="*70)
                    print(f"Título: {title}")
                    print(f"Board: {board_name}")
                    print(f"Link: {link}")
                    print(f"Tags: {', '.join(tags) if tags else 'Ninguno'}")
                    print("\nDetenido antes de publicar")
                    print("="*70)
                    
                    # Screenshot
                    screenshot_path = OUTPUT_DIR / f"pinterest_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                    await page.screenshot(path=str(screenshot_path), full_page=True)
                    print(f"Screenshot guardado: {screenshot_path}")
                    
                    return {
                        "success": True,
                        "pin_url": "testing_mode",
                        "title": title,
                        "board": board_name
                    }
                
                # Publicar
                print("[Pinterest] Publicando pin...")
                publish_btn = await page.wait_for_selector('button:has-text("Publish"), button[type="submit"]', timeout=10000)
                await publish_btn.click()
                
                # Esperar redirección
                await asyncio.sleep(8)
                
                current_url = page.url
                if "/pin/" in current_url:
                    print(f"[Pinterest] [OK] Pin publicado: {current_url}")
                    return {
                        "success": True,
                        "pin_url": current_url,
                        "title": title,
                        "board": board_name
                    }
                else:
                    return {"success": False, "error": "No se confirmó la publicación"}
                
            except Exception as e:
                print(f"[Pinterest] ERROR: {e}")
                import traceback
                traceback.print_exc()
                return {"success": False, "error": str(e)}
            
            finally:
                await browser.close()


class WordPressMode:
    """Orquestador del modo WordPress"""
    
    def __init__(self, pinterest_cookies: List[Dict], meta_cookies: List[Dict], 
                 headless: bool = True, testing_mode: bool = False):
        self.pinterest_cookies = pinterest_cookies
        self.meta_cookies = meta_cookies
        self.headless = headless
        self.testing_mode = testing_mode
        self.ai_generator = AIContentGenerator(DEEPSEEK_API_KEY)
    
    async def run(self, skip_image: bool = False, skip_upload: bool = False):
        """Ejecuta el flujo completo del modo WordPress"""
        
        print("="*70)
        print("[WORDPRESS] MODO WORDPRESS v4.0")
        print("="*70)
        
        # PASO 1: Obtener post de WordPress
        print("\n[PASO 1] PASO 1/6: Obteniendo post de WordPress...")
        scraper = WordPressScraper(WP_BLOG_URL)
        post_data = scraper.get_latest_post()
        
        if not post_data:
            print("[ERROR] ERROR: No se pudo obtener el post")
            return False
        
        print(f"[OK] Post: {post_data['title']}")
        print(f"[OK] URL: {post_data['url']}")
        
        # PASO 2: Obtener boards de Pinterest
        print("\n[PASO 2] PASO 2/6: Obteniendo boards de Pinterest...")
        boards_collector = PinterestBoardsCollector(self.pinterest_cookies, headless=self.headless)
        boards = await boards_collector.get_boards(exclude_all_pins=True)
        
        if not boards:
            print("[WARN] No se encontraron boards, usando valores por defecto")
            boards = ["Room ideas", "Home Decor", "Interior Design"]
        
        print(f"[OK] Boards disponibles: {boards}")
        
        # PASO 3: Generar contenido con AI
        print("\n[AI] PASO 3/6: Generando contenido viral con DeepSeek AI...")
        ai_content = self.ai_generator.generate_content(post_data, boards)
        
        if not ai_content:
            print("[WARN] API falló, usando fallback...")
            ai_content = self.ai_generator.generate_fallback_content(post_data, boards)
        
        print(f"[OK] Título SEO: {ai_content['seo_title']}")
        print(f"[OK] Board elegido: {ai_content['selected_board']}")
        
        # Guardar contenido
        content_file = OUTPUT_DIR / f"wp_content_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(content_file, 'w', encoding='utf-8') as f:
            json.dump({
                "post_data": post_data,
                "ai_content": ai_content
            }, f, indent=2, ensure_ascii=False)
        print(f"[OK] Contenido guardado: {content_file}")
        
        # PASO 4: Generar imagen
        image_path = None
        if not skip_image:
            print("\n[IMAGEN] PASO 4/6: Generando imagen en Meta.ai...")
            
            safe_title = "".join(c for c in post_data['title'][:20] 
                                if c.isalnum() or c in (' ', '-', '_')).rstrip()
            filename = f"pin_wp_{safe_title.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d')}"
            
            image_generator = MetaImageGenerator(self.meta_cookies, headless=self.headless)
            try:
                image_path = await image_generator.generate_image(
                    prompt=ai_content['image_prompt'],
                    filename=filename
                )
                
                if not image_path:
                    print("[ERROR] ERROR: No se pudo generar la imagen")
                    return False
                
                print(f"[OK] Imagen: {image_path}")
            finally:
                # Asegurar que el navegador se cierre
                await image_generator.close()
        
        # PASO 5: Subir a Pinterest
        if not skip_upload and image_path:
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
                link=post_data['url'],
                board_name=ai_content['selected_board'],
                tags=ai_content.get('tags', [])
            )
            
            # PASO 6: Resultado
            print("\n" + "="*70)
            if result.get('success'):
                if result.get('pin_url') == "testing_mode":
                    print("[TEST] MODO TESTING COMPLETADO")
                    print("="*70)
                    print("[OK] Todo el flujo funcionó correctamente")
                    print("[OK] Pin preparado pero NO publicado")
                else:
                    print("[OK] PIN PUBLICADO EXITOSAMENTE")
                    print("="*70)
                    print(f"🔗 URL: {result['pin_url']}")
                    print(f"[INFO] Título: {result['title']}")
                    print(f"[PASO 2] Board: {result['board']}")
            else:
                print("[ERROR] ERROR AL PUBLICAR")
                print("="*70)
                print(f"Error: {result.get('error', 'Desconocido')}")
            print("="*70)
            
            return result.get('success', False)
        
        return True


# Función de conveniencia para ejecutar
async def run_wordpress_mode(pinterest_cookies, meta_cookies, headless=True, testing_mode=False):
    """Ejecuta el modo WordPress"""
    mode = WordPressMode(pinterest_cookies, meta_cookies, headless, testing_mode)
    return await mode.run()


if __name__ == "__main__":
    # Importar cookies desde config
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from config import PINTEREST_COOKIES, META_COOKIES
    
    # Ejecutar
    asyncio.run(run_wordpress_mode(
        pinterest_cookies=PINTEREST_COOKIES,
        meta_cookies=META_COOKIES,
        headless=False,  # Cambiar a True para ejecución sin ventana
        testing_mode=True  # Cambiar a False para publicar realmente
    ))
