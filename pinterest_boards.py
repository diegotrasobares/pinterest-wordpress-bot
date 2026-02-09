"""
Pinterest Boards Scraper - Obtiene los boards de la cuenta del usuario
"""

import asyncio
from playwright.async_api import async_playwright


class PinterestBoardsScraper:
    """Scrapea los boards guardados del perfil de Pinterest"""
    
    def __init__(self, cookies, headless=False):
        self.cookies = cookies
        self.headless = headless
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
    
    async def __aenter__(self):
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=self.headless,
            args=['--disable-blink-features=AutomationControlled']
        )
        self.context = await self.browser.new_context(
            viewport={'width': 1920, 'height': 1080}
        )
        
        # Cargar cookies
        if self.cookies:
            print(f"[Boards] Cargando {len(self.cookies)} cookies...")
            await self.context.add_cookies(self.cookies)
        
        self.page = await self.context.new_page()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
    
    async def get_user_boards(self, exclude_all_pins=True):
        """
        Obtiene la lista de boards del perfil del usuario
        
        Args:
            exclude_all_pins: Si es True, excluye el board "All Pins"
            
        Returns:
            Lista de nombres de boards
        """
        print("[Boards] Navegando a perfil de Pinterest...")
        
        # Ir al perfil (URL correcta con /_saved/)
        try:
            await self.page.goto("https://es.pinterest.com/tommycozyhome/_saved/", 
                                wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(5)
        except Exception as e:
            print(f"[Boards] Error navegando: {e}")
            return []
        
        print("[Boards] Extrayendo boards...")
        
        boards = []
        
        # METODO PRINCIPAL: Buscar en todos los <h2> (segun el usuario, ahi estan los boards)
        try:
            print("[Boards] Buscando en elementos h2...")
            h2_elements = await self.page.query_selector_all('h2')
            for h2 in h2_elements:
                text = await h2.text_content()
                if text:
                    text = text.strip()
                    # Excluir "All Pins" y vacios
                    if text and text.lower() != 'all pins' and text not in boards:
                        boards.append(text)
                        print(f"  [Board] {text}")
        except Exception as e:
            print(f"[Boards] Error h2: {e}")
        
        # Metodo alternativo: buscar en links si no se encontraron suficientes
        if len(boards) < 3:
            try:
                print("[Boards] Buscando en links...")
                boards_js = await self.page.evaluate(r"""
                    () => {
                        const boards = [];
                        const links = document.querySelectorAll('a[href*="tommycozyhome"]');
                        links.forEach(link => {
                            const href = link.getAttribute('href') || '';
                            // Extraer nombre del board de URLs como /tommycozyhome/nombre-board/
                            const match = href.match(/tommycozyhome\/([^\/\?]+)/);
                            if (match && match[1]) {
                                const name = match[1].replace(/-/g, ' ').trim();
                                if (name && 
                                    name !== 'tommycozyhome' && 
                                    name !== '_created' &&
                                    name !== '_saved' &&
                                    !name.includes('pin') &&
                                    !boards.includes(name)) {
                                    boards.push(name);
                                }
                            }
                        });
                        return boards;
                    }
                """)
                for board in boards_js:
                    if board not in boards:
                        boards.append(board)
            except Exception as e:
                print(f"[Boards] Error JS: {e}")
        
        # Limpiar y formatear nombres
        cleaned_boards = []
        for board in boards:
            # Decodificar caracteres URL
            try:
                import urllib.parse
                board = urllib.parse.unquote(board)
            except:
                pass
            
            # Limpiar
            board = board.strip()
            
            # Excluir vacios y duplicados
            if board and board not in cleaned_boards:
                # Excluir "All Pins" y variantes
                if exclude_all_pins and board.lower() in ['all pins', 'allpins', 'all', 'todo los pines', 'todos los pines']:
                    continue
                cleaned_boards.append(board)
        
        print(f"[Boards] Encontrados {len(cleaned_boards)} boards:")
        for b in cleaned_boards[:10]:
            print(f"  - {b}")
        if len(cleaned_boards) > 10:
            print(f"  ... y {len(cleaned_boards) - 10} mas")
        
        return cleaned_boards


async def get_pinterest_boards(cookies, headless=False, exclude_all_pins=True):
    """
    Funcion de conveniencia para obtener boards
    
    Returns:
        Lista de nombres de boards
    """
    async with PinterestBoardsScraper(cookies=cookies, headless=headless) as scraper:
        return await scraper.get_user_boards(exclude_all_pins=exclude_all_pins)
