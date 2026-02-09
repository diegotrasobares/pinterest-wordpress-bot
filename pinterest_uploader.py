"""
Pinterest Uploader - VERSION CON SELECTORES EXACTOS
Basado en el analisis real de la pagina de Pinterest
"""
import asyncio
import random
from pathlib import Path
from playwright.async_api import async_playwright


class PinterestUploader:
    """Sube pins usando selectores exactos de la pagina real"""
    
    def __init__(self, cookies, headless=False, testing_mode=False):
        self.cookies = cookies
        self.headless = headless
        self.testing_mode = testing_mode
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
    
    async def __aenter__(self):
        print("[Pinterest] Iniciando navegador...")
        
        self.playwright = await async_playwright().start()
        
        self.browser = await self.playwright.chromium.launch(
            headless=self.headless,
            args=['--disable-blink-features=AutomationControlled']
        )
        
        self.context = await self.browser.new_context(
            viewport={'width': 1920, 'height': 1080}
        )
        
        if self.cookies:
            print(f"[Pinterest] Cargando {len(self.cookies)} cookies...")
            await self.context.add_cookies(self.cookies)
        
        self.page = await self.context.new_page()
        
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
    
    async def upload_pin(self, image_path, title, description, link, board_name=None, tags=None):
        """Sube un pin usando selectores exactos"""
        try:
            print("[Pinterest] Navegando a pin-creation-tool/...")
            
            await self.page.goto("https://www.pinterest.com/pin-creation-tool/", 
                                wait_until="networkidle", timeout=30000)
            await asyncio.sleep(4)
            
            current_url = self.page.url
            print(f"[Pinterest] URL: {current_url}")
            
            if "/login" in current_url:
                return {"success": False, "error": "Not logged in"}
            
            print("[Pinterest] Sesion activa!")
            
            # 1. Subir imagen
            print("[Pinterest] 1. Subiendo imagen...")
            await self._upload_image(image_path)
            
            # 2. Llenar titulo
            print("[Pinterest] 2. Llenando titulo...")
            await self._fill_title_exact(title)
            
            # 3. Llenar descripcion
            print("[Pinterest] 3. Llenando descripcion...")
            await self._fill_description_exact(description)
            
            # 4. Llenar link
            print("[Pinterest] 4. Llenando link...")
            await self._fill_link_exact(link)
            
            # 5. Agregar tagged topics
            if tags:
                print("[Pinterest] 5. Agregando tagged topics...")
                await self._add_tags_exact(tags)
            
            # 6. Seleccionar board
            print("[Pinterest] 6. Seleccionando board...")
            selected_board = await self._select_board_exact(board_name)
            
            # 7. Publicar
            print("[Pinterest] 7. Publicando pin...")
            pin_url = await self._publish_exact()
            
            if pin_url:
                return {"success": True, "pin_url": pin_url, "title": title, "board": selected_board}
            else:
                return {"success": False, "error": "No se pudo confirmar publicacion"}
                
        except Exception as e:
            print(f"[Pinterest] ERROR: {e}")
            import traceback
            traceback.print_exc()
            return {"success": False, "error": str(e)}
    
    async def _upload_image(self, image_path):
        """Sube la imagen"""
        image_path = Path(image_path)
        await asyncio.sleep(2)
        
        # Encontrar input file
        file_input = await self.page.wait_for_selector('input[type="file"]', timeout=10000)
        await file_input.set_input_files(str(image_path.absolute()))
        print("    [OK] Imagen subida")
        
        # Esperar a que cargue y habilite los campos
        await asyncio.sleep(6)
    
    async def _fill_title_exact(self, title):
        """Llena el titulo y presiona TAB para saltar a descripcion"""
        try:
            await asyncio.sleep(1)
            
            # Buscar input por placeholder
            title_input = await self.page.wait_for_selector(
                'input[placeholder="Add a title"]', 
                timeout=10000
            )
            
            await title_input.click()
            await asyncio.sleep(0.5)
            await title_input.fill(title)
            
            print(f"    [OK] Titulo: {title[:50]}...")
            
            # PRESIONAR TAB para saltar a la descripcion
            await self.page.keyboard.press("Tab")
            await asyncio.sleep(0.5)
            print("    [OK] Tab -> descripcion")
            
        except Exception as e:
            print(f"    [X] Error titulo: {e}")
    
    async def _fill_description_exact(self, description):
        """Llena la descripcion - El campo ya esta enfocado por el TAB del titulo"""
        try:
            await asyncio.sleep(0.5)
            
            # El campo ya esta enfocado por el TAB del titulo
            # Simplemente escribir la descripcion
            await self.page.keyboard.type(description, delay=5)
            await asyncio.sleep(0.5)
            
            print(f"    [OK] Descripcion: {description[:80]}...")
            
        except Exception as e:
            print(f"    [X] Error descripcion: {e}")
    
    async def _fill_link_exact(self, link):
        """Llena el link - SELECTOR EXACTO [data-test-id="storyboard-selector-link"]"""
        try:
            await asyncio.sleep(1)
            
            # SELECTOR EXACTO: [data-test-id="storyboard-selector-link"]
            link_container = await self.page.query_selector('[data-test-id="storyboard-selector-link"]')
            
            if link_container:
                # Buscar el input dentro del contenedor
                link_input = await link_container.query_selector('input[type="url"]') or \
                            await link_container.query_selector('input') or \
                            await link_container.query_selector('input[placeholder*="link" i]')
                
                if link_input:
                    await link_input.click()
                    await asyncio.sleep(0.3)
                    await link_input.fill(link)
                    print(f"    [OK] Link: {link}")
                    return
            
            # Fallback: buscar por placeholder directo
            link_input = await self.page.wait_for_selector(
                'input[type="url"][placeholder="Add a link"]',
                timeout=5000
            )
            
            await link_input.click()
            await asyncio.sleep(0.3)
            await link_input.fill(link)
            print(f"    [OK] Link (fallback): {link}")
            
        except Exception as e:
            print(f"    [X] Error link: {e}")
    
    async def _add_tags_exact(self, tags):
        """Agrega tags - SELECTOR EXACTO"""
        try:
            await asyncio.sleep(1)
            
            # Segun el analisis: input con placeholder="Search for a tag"
            tag_input = await self.page.wait_for_selector(
                'input[placeholder="Search for a tag"]',
                timeout=10000
            )
            
            for tag in tags[:5]:
                await tag_input.click()
                await asyncio.sleep(0.5)
                await tag_input.fill(tag)
                print(f"    Escribiendo tag: {tag}")
                
                # Esperar a que aparezca la lista
                await asyncio.sleep(1.5)
                
                # Buscar y seleccionar primera opcion
                try:
                    options = await self.page.query_selector_all('[role="option"]')
                    if options:
                        await options[0].click()
                        print(f"      + Tag seleccionado: {tag}")
                    else:
                        # Si no hay opciones, presionar Enter
                        await self.page.keyboard.press('Enter')
                        print(f"      + Tag (Enter): {tag}")
                except:
                    await self.page.keyboard.press('Enter')
                    print(f"      + Tag (Enter): {tag}")
                
                await asyncio.sleep(1)
            
            print(f"    [OK] Tags agregados")
            
        except Exception as e:
            print(f"    [X] Error tags: {e}")
    
    async def _select_board_exact(self, board_name=None):
        """Selecciona board - USANDO SELECTOR EXACTO data-test-id='board-row-[Nombre]'"""
        try:
            await asyncio.sleep(1)
            
            # Click en el dropdown del board
            board_button = await self.page.query_selector('[data-test-id="board-dropdown-select-button"]')
            if not board_button:
                board_button = await self.page.query_selector('[data-test-id="storyboard-selector-board"]')
            
            if not board_button:
                print("    [AVISO] No se encontro boton de board")
                return None
            
            await board_button.click()
            print("    [OK] Click en board dropdown")
            await asyncio.sleep(3)  # Esperar mas tiempo a que cargue
            
            # ESTRATEGIA 1: Si se especifico board_name, usar selector exacto
            # Formato: data-test-id="board-row-[Nombre]"
            # Ejemplo: "Bathroom Ideas" -> data-test-id="board-row-Bathroom Ideas"
            if board_name:
                exact_selector = f'[data-test-id="board-row-{board_name}"]'
                board_element = await self.page.query_selector(exact_selector)
                
                if board_element:
                    await board_element.scroll_into_view_if_needed()
                    await asyncio.sleep(0.5)
                    await board_element.click()
                    print(f"    [OK] Board seleccionado (selector exacto): {board_name}")
                    await asyncio.sleep(1)
                    return board_name
                else:
                    print(f"    [AVISO] No se encontro selector exacto para: {board_name}")
            
            # ESTRATEGIA 2: Fallback - buscar entre todos los boards disponibles
            # Buscar TODOS los elementos con data-test-id que empiece con "board-row-"
            board_elements = await self.page.query_selector_all('[data-test-id^="board-row-"]')
            
            valid_boards = []
            for el in board_elements:
                try:
                    text = await el.text_content()
                    if text:
                        text_clean = text.strip()
                        # Filtrar solo boards validos
                        if (len(text_clean) > 0 and 
                            len(text_clean) < 60 and
                            'create' not in text_clean.lower() and 
                            'crear' not in text_clean.lower()):
                            
                            # Verificar que el elemento sea realmente clickeable
                            is_visible = await el.is_visible()
                            if is_visible:
                                valid_boards.append((el, text_clean))
                except:
                    continue
            
            print(f"    [DEBUG] Boards validos: {len(valid_boards)}")
            for _, name in valid_boards[:5]:
                print(f"      - {name}")
            
            if valid_boards:
                # Si se especifico board_name, buscar coincidencia
                if board_name:
                    for el, name in valid_boards:
                        if board_name.lower() in name.lower():
                            await el.scroll_into_view_if_needed()
                            await asyncio.sleep(0.5)
                            await el.click()
                            print(f"    [OK] Board seleccionado (match por texto): {name}")
                            await asyncio.sleep(1)
                            return name
                
                # Seleccionar uno aleatorio
                board_el, board_text = random.choice(valid_boards)
                
                # Scroll y click
                await board_el.scroll_into_view_if_needed()
                await asyncio.sleep(0.5)
                await board_el.click()
                print(f"    [OK] Board seleccionado (aleatorio): {board_text}")
                await asyncio.sleep(1)
                return board_text
            else:
                # Si no encontramos, cerrar el dropdown y continuar
                print("    [AVISO] No se encontraron boards, cerrando dropdown")
                await self.page.keyboard.press("Escape")
                return None
                
        except Exception as e:
            print(f"    [AVISO] Error board: {e}")
            return None
    
    async def _publish_exact(self):
        """Publica el pin (o se detiene antes en modo testing)"""
        try:
            await asyncio.sleep(2)
            
            # Boton Publish - segun el analisis es el boton con texto "Publish"
            publish_button = await self.page.wait_for_selector(
                'button:has-text("Publish")',
                timeout=10000
            )
            
            await publish_button.scroll_into_view_if_needed()
            await asyncio.sleep(1)
            
            # MODO TESTING: Detenerse antes de hacer click en Publicar
            if self.testing_mode:
                print("\n" + "="*60)
                print("MODO TESTING ACTIVADO")
                print("="*60)
                print("Se ha completado TODO el proceso excepto publicar:")
                print("   - Navegacion a Pinterest")
                print("   - Subida de imagen")
                print("   - Relleno de titulo")
                print("   - Relleno de descripcion")
                print("   - Relleno de link")
                print("   - Agregado de tags")
                print("   - Seleccion de board")
                print("")
                print("DETENIDO antes de hacer click en 'Publicar'")
                print("="*60)
                
                # Tomar screenshot para revision
                try:
                    from datetime import datetime
                    screenshot_path = f"pinterest_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                    await self.page.screenshot(path=screenshot_path, full_page=True)
                    print(f"Screenshot guardado: {screenshot_path}")
                except Exception as e:
                    print(f"No se pudo guardar screenshot: {e}")
                
                print("")
                print("Puedes:")
                print("   1. Revisar el pin en el navegador")
                print("   2. Editar lo que necesites")
                print("   3. Publicar manualmente O presionar ENTER para cerrar")
                print("")
                input("Presiona ENTER cuando termines de revisar...")
                return "testing_mode"
            
            # MODO PRODUCCION: Publicar realmente
            await publish_button.click()
            
            print("    [OK] Click en Publicar")
            
            # Esperar redireccion
            await asyncio.sleep(8)
            
            # Verificar URL
            current_url = self.page.url
            if '/pin/' in current_url:
                return current_url
            
            return None
            
        except Exception as e:
            print(f"    [X] Error publicando: {e}")
            return None


def upload_pin(image_path, title, description, link, cookies, board_name=None, tags=None, headless=False):
    """Sube un pin de forma sincrona"""
    async def _run():
        async with PinterestUploader(cookies, headless=headless) as uploader:
            return await uploader.upload_pin(image_path, title, description, link, board_name, tags)
    
    return asyncio.run(_run())


if __name__ == "__main__":
    import sys
    sys.path.insert(0, r'C:\Users\traso\Desktop\pinterest-wordpress-bot')
    from config import PINTEREST_COOKIES
    
    result = upload_pin(
        image_path=r"C:\Users\traso\Desktop\pinterest-wordpress-bot\output\test_upload.jpg",
        title="Test Pin",
        description="Test description #homedecor",
        link="https://tommyhomedecor.com",
        cookies=PINTEREST_COOKIES,
        tags=["home decor", "interior design"],
        headless=False
    )
    print(f"Resultado: {result}")
