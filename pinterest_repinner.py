"""
Repin Mode v2.0 - Guarda pins de "More ideas" de forma completamente natural y aleatoria

Flujo:
1. Obtiene todos los boards del perfil
2. Selecciona uno ALEATORIO
3. Navega a la URL de More ideas (formato específico)
4. Hace scroll humano/natural/randomizado
5. Selecciona ALEATORIAMENTE entre 15-20 pins
6. Guarda cada pin haciendo click en aria-label="Save"
7. Tiempos de espera aleatorios entre acciones
"""

import asyncio
import random
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from playwright.async_api import async_playwright

import sys
sys.path.insert(0, str(Path(__file__).parent))
from config import PINTEREST_COOKIES, OUTPUT_DIR


PINTEREST_PROFILE = "https://www.pinterest.com/tommycozyhome/_saved/"


class PinterestBoardsCollector:
    """Obtiene los boards del perfil - MISMA LOGICA QUE WORDPRESS_MODE"""
    
    def __init__(self, cookies: List[dict], headless: bool = True):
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
                print("[Boards] Navegando al perfil...")
                await page.goto(PINTEREST_PROFILE, wait_until="networkidle", timeout=60000)
                await asyncio.sleep(3)
                
                # Extraer boards de los elementos visibles
                board_elements = await page.query_selector_all('a[href*="/tommycozyhome/"]')
                
                for el in board_elements:
                    try:
                        text = await el.text_content()
                        if text:
                            text = text.strip()
                            # Patron: "Edit Board Name , X Pins , tiempo"
                            if 'Edit' in text:
                                match = re.search(r'Edit\s+(.+?)\s*,', text)
                                if match:
                                    board_name = match.group(1).strip()
                                    if board_name and board_name not in boards:
                                        if not (exclude_all_pins and board_name.lower() == 'all pins'):
                                            boards.append(board_name)
                    except:
                        continue
                
                # Metodo alternativo
                if len(boards) < 2:
                    links = await page.query_selector_all('a')
                    for link in links:
                        href = await link.get_attribute('href') or ''
                        if '/tommycozyhome/' in href:
                            parts = href.split('/')
                            if len(parts) >= 3:
                                board_slug = parts[-2] if parts[-1] == '' else parts[-1]
                                if board_slug and board_slug not in ['_saved', '_created', 'tommycozyhome']:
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


class PinterestRepinner:
    """Realiza repinning natural de pins de Pinterest"""
    
    def __init__(self, cookies: List[dict], headless: bool = False):
        self.cookies = cookies
        self.headless = headless
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.pins_guardados = 0
        self.target_pins = 0
    
    async def __aenter__(self):
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=self.headless,
            args=['--disable-blink-features=AutomationControlled']
        )
        self.context = await self.browser.new_context(
            viewport={'width': 1920, 'height': 1080}
        )
        await self.context.add_cookies(self.cookies)
        self.page = await self.context.new_page()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
    
    def _get_random_delay(self, min_sec: float = 1.0, max_sec: float = 4.0) -> float:
        """Genera un tiempo de espera aleatorio"""
        return random.uniform(min_sec, max_sec)
    
    async def _click_more_ideas_button(self) -> bool:
        """Intenta hacer click en el boton 'More ideas' desde el board"""
        try:
            print("     Buscando boton 'More ideas'...")
            
            selectores = [
                'button:has-text("More ideas")',
                'a:has-text("More ideas")',
                '[data-test-id="more-ideas-button"]',
                'button[aria-label*="More ideas" i]',
                'text=More ideas',
            ]
            
            for selector in selectores:
                try:
                    btn = await self.page.query_selector(selector)
                    if btn:
                        await btn.click()
                        print(f"     [OK] Click en 'More ideas'")
                        await asyncio.sleep(4)  # Esperar a que cargue
                        return True
                except:
                    continue
            
            return False
        except:
            return False
    
    async def _human_scroll(self):
        """Scroll humano y natural con variaciones aleatorias"""
        # Altura de scroll aleatoria (entre 800 y 2000 pixels)
        scroll_amount = random.randint(800, 2000)
        
        # Scroll en pequeños incrementos para simular humano
        increments = random.randint(3, 6)
        increment_size = scroll_amount // increments
        
        for _ in range(increments):
            await self.page.mouse.wheel(0, increment_size)
            # Pausa aleatoria entre incrementos
            await asyncio.sleep(self._get_random_delay(0.3, 1.2))
        
        # Pausa adicional después del scroll completo
        await asyncio.sleep(self._get_random_delay(1.5, 3.5))
    
    async def _get_available_pins(self) -> List:
        """Obtiene todos los pins disponibles en la vista actual"""
        pin_selectors = [
            '[data-test-id="pin"]',
            'div[data-test-id="pin"]',
            'a[href*="/pin/"]',
            '[data-test-id="pinrep-image"]',
        ]
        
        for selector in pin_selectors:
            pins = await self.page.query_selector_all(selector)
            if pins and len(pins) > 0:
                return pins
        
        return []
    
    async def _save_pin(self, pin_element) -> bool:
        """Guarda un pin haciendo click en el boton Save"""
        try:
            # Scroll al pin para asegurar que esta visible
            await pin_element.scroll_into_view_if_needed()
            await asyncio.sleep(self._get_random_delay(0.5, 1.5))
            
            # Hover sobre el pin para revelar el boton Save
            try:
                await pin_element.hover(timeout=3000)
                await asyncio.sleep(self._get_random_delay(0.5, 1.0))
            except:
                pass
            
            # Buscar el boton Save DENTRO del pin (aria-label="Save")
            save_btn = None
            
            # Estrategia 1: Buscar dentro del elemento pin
            save_btn = await pin_element.query_selector('[aria-label="Save"]')
            
            # Estrategia 2: Buscar button con aria-label Save
            if not save_btn:
                save_btn = await pin_element.query_selector('button[aria-label="Save"]')
            
            # Estrategia 3: Buscar div con aria-label Save
            if not save_btn:
                save_btn = await pin_element.query_selector('div[aria-label="Save"]')
            
            # Estrategia 4: Buscar cualquier elemento con aria-label Save cercano
            if not save_btn:
                # Buscar en la pagina entera pero filtrar por visibilidad
                all_save_buttons = await self.page.query_selector_all('[aria-label="Save"]')
                for btn in all_save_buttons:
                    try:
                        is_visible = await btn.is_visible()
                        if is_visible:
                            # Verificar si esta cerca del pin (misma area)
                            pin_box = await pin_element.bounding_box()
                            btn_box = await btn.bounding_box()
                            if pin_box and btn_box:
                                # Si el boton esta dentro o cerca del area del pin
                                if (abs(pin_box['x'] - btn_box['x']) < 300 and 
                                    abs(pin_box['y'] - btn_box['y']) < 300):
                                    save_btn = btn
                                    break
                    except:
                        continue
            
            # Estrategia 5: Buscar por texto "Save"
            if not save_btn:
                save_btn = await pin_element.query_selector('button:has-text("Save")')
            
            if not save_btn:
                print(f"   [AVISO] No se encontro boton Save para este pin")
                return False
            
            # Hacer click en el boton Save
            await save_btn.click()
            self.pins_guardados += 1
            print(f"   [OK] Pin {self.pins_guardados}/{self.target_pins} guardado")
            
            # Espera aleatoria despues de guardar
            await asyncio.sleep(self._get_random_delay(2.0, 5.0))
            
            return True
            
        except Exception as e:
            print(f"   [AVISO] Error guardando pin: {e}")
            return False
    
    async def repin_from_random_board(self):
        """
        Flujo completo de repinning:
        1. Obtiene todos los boards
        2. Selecciona uno ALEATORIO
        3. Navega a More ideas
        4. Guarda 15-20 pins ALEATORIOS con scroll natural
        """
        try:
            print("="*70)
            print("MODO REPIN v2.0 - Guardando pins de 'More ideas'")
            print("="*70)
            
            # PASO 1: Obtener todos los boards
            print("\n[1/6] Obteniendo lista de boards...")
            boards_collector = PinterestBoardsCollector(self.cookies, headless=self.headless)
            boards = await boards_collector.get_boards(exclude_all_pins=True)
            
            if not boards or len(boards) == 0:
                print("[ERROR] No se encontraron boards")
                return False
            
            # PASO 2: Seleccionar board ALEATORIO
            selected_board = random.choice(boards)
            print(f"\n[2/6] Board seleccionado ALEATORIAMENTE: '{selected_board}'")
            
            # PASO 3: Construir URL de More ideas y navegar
            print(f"\n[3/6] Navegando a 'More ideas'...")
            
            # Convertir nombre del board a slug (igual que Pinterest)
            board_slug = selected_board.lower().replace(' ', '-')
            
            # URL especifica de More ideas
            more_ideas_url = f"https://www.pinterest.com/tommycozyhome/{board_slug}/_tools/more-ideas/?ideas_referrer=23"
            
            print(f"     URL: {more_ideas_url}")
            
            # Navegar con timeout mas largo y sin esperar networkidle completo
            try:
                await self.page.goto(more_ideas_url, wait_until="domcontentloaded", timeout=60000)
                # Esperar a que haya contenido visible, no necesariamente networkidle
                await asyncio.sleep(5)  # Dar tiempo a que cargue el contenido inicial
                
                # Intentar esperar a que aparezcan pins (con timeout corto)
                try:
                    await self.page.wait_for_selector('[data-test-id="pin"], a[href*="/pin/"]', timeout=15000)
                    print("     [OK] Pins cargados")
                except:
                    print("     [AVISO] No se detectaron pins inmediatamente, continuando...")
                    
            except Exception as e:
                print(f"     [AVISO] Timeout en carga, verificando estado...")
                # Verificar si la pagina cargo de alguna forma
                await asyncio.sleep(3)
            
            await asyncio.sleep(self._get_random_delay(2.0, 4.0))
            
            print(f"     URL actual: {self.page.url}")
            
            # Verificar sesion
            if "login" in self.page.url:
                print("[ERROR] Sesion expirada - redirigido a login")
                return False
            
            # Verificar si estamos en More ideas o en el board normal
            if "more-ideas" not in self.page.url:
                print("     [AVISO] No estamos en 'More ideas', intentando navegar desde el board...")
                # Intentar hacer click en More ideas desde el board
                more_ideas_clicked = await self._click_more_ideas_button()
                if not more_ideas_clicked:
                    print("     [AVISO] No se pudo acceder a 'More ideas', trabajando con pins del board...")
            
            # PASO 4: Determinar cantidad ALEATORIA de pins a guardar (15-20)
            self.target_pins = random.randint(15, 20)
            print(f"\n[4/6] Objetivo: Guardar {self.target_pins} pins aleatoriamente")
            
            # PASO 5: Guardar pins con scroll natural
            print(f"\n[5/6] Iniciando scroll y guardado de pins (comportamiento humano)...")
            
            max_scroll_attempts = 25  # Limite de scrolls para evitar loops infinitos
            scroll_attempts = 0
            pins_procesados = set()  # Para evitar procesar el mismo pin dos veces
            
            while self.pins_guardados < self.target_pins and scroll_attempts < max_scroll_attempts:
                # Obtener pins disponibles
                pins = await self._get_available_pins()
                
                if not pins:
                    print(f"   [AVISO] No se encontraron pins, haciendo scroll...")
                    await self._human_scroll()
                    scroll_attempts += 1
                    continue
                
                print(f"   Pins visibles: {len(pins)} | Guardados: {self.pins_guardados}/{self.target_pins}")
                
                # Filtrar pins que ya procesamos (usando una clave unica)
                new_pins = []
                for pin in pins:
                    try:
                        # Crear una clave unica basada en posicion o href
                        pin_href = await pin.get_attribute('href') or ''
                        pin_id = pin_href if pin_href else str(await pin.bounding_box())
                        
                        if pin_id and pin_id not in pins_procesados:
                            pins_procesados.add(pin_id)
                            new_pins.append(pin)
                    except:
                        new_pins.append(pin)  # Si falla, incluirlo de todas formas
                
                if not new_pins:
                    print(f"   Todos los pins visibles ya fueron procesados, haciendo scroll...")
                    await self._human_scroll()
                    scroll_attempts += 1
                    continue
                
                # Mezclar aleatoriamente los pins
                random.shuffle(new_pins)
                
                # Intentar guardar algunos pins de este batch (no todos, para ser natural)
                pins_a_intentar = random.randint(1, min(3, len(new_pins)))
                
                for i, pin in enumerate(new_pins[:pins_a_intentar]):
                    if self.pins_guardados >= self.target_pins:
                        break
                    
                    # Probabilidad aleatoria de guardar (para no guardar TODO, comportamiento humano)
                    if random.random() < 0.7:  # 70% de probabilidad de guardar
                        success = await self._save_pin(pin)
                        if success:
                            # Pausa aleatoria entre pins
                            await asyncio.sleep(self._get_random_delay(1.0, 3.0))
                
                # Scroll para cargar mas pins
                await self._human_scroll()
                scroll_attempts += 1
            
            # PASO 6: Resumen
            print("\n" + "="*70)
            print("[6/6] RESUMEN FINAL")
            print("="*70)
            print(f"Board seleccionado: {selected_board}")
            print(f"Pins guardados: {self.pins_guardados}/{self.target_pins}")
            print(f"Scrolls realizados: {scroll_attempts}")
            print("="*70)
            
            if self.pins_guardados == 0:
                # Screenshot para debug
                try:
                    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
                    screenshot = OUTPUT_DIR / f"repin_debug_{ts}.png"
                    await self.page.screenshot(path=str(screenshot), full_page=True)
                    print(f"[DEBUG] Screenshot guardado: {screenshot}")
                except:
                    pass
                return False
            
            return True
            
        except Exception as e:
            print(f"\n[ERROR CRITICO] {e}")
            import traceback
            traceback.print_exc()
            return False


async def run_repin_mode(headless: bool = False):
    """Funcion principal para ejecutar el modo repin"""
    
    print("="*70)
    print("INICIANDO MODO REPIN")
    print("="*70)
    
    async with PinterestRepinner(PINTEREST_COOKIES, headless=headless) as repinner:
        success = await repinner.repin_from_random_board()
        return success


if __name__ == "__main__":
    # Ejecutar modo repin
    result = asyncio.run(run_repin_mode(
        headless=False  # Cambiar a True para ejecucion sin ventana
    ))
    
    if result:
        print("\n[OK] Modo repin completado exitosamente")
    else:
        print("\n[ERROR] Modo repin fallo")
