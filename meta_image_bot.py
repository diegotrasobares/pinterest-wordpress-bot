"""
Meta Image Bot - Genera imagenes usando Meta.ai
"""

import asyncio
import os
import urllib.request
from pathlib import Path
from playwright.async_api import async_playwright


class MetaImageBot:
    """Bot para generar imagenes con Meta.ai"""

    def __init__(self, headless=False, download_dir=None, cookies=None):
        self.headless = headless
        self.download_dir = Path(download_dir) if download_dir else Path("output")
        self.download_dir.mkdir(exist_ok=True)
        self.cookies = cookies or []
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

        if self.cookies:
            try:
                await self.context.add_cookies(self.cookies)
            except Exception:
                pass

        self.page = await self.context.new_page()
        
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
    
    async def generate_image(self, prompt, filename=None):
        """Genera una imagen usando Meta.ai"""
        try:
            print(f"[Meta.ai] Iniciando generacion de imagen...")
            print(f"[Meta.ai] Prompt: {prompt[:100]}...")
            
            # Navegar a Meta.ai
            print("[Meta.ai] Navegando a meta.ai...")
            await self.page.goto("https://meta.ai/", wait_until="networkidle", timeout=60000)
            await asyncio.sleep(3)
            
            # Buscar el textarea de input
            print("[Meta.ai] Buscando campo de input...")
            textarea = await self.page.wait_for_selector(
                'textarea[placeholder*="ask" i], textarea, [role="textbox"]',
                timeout=20000
            )

            # Escribir el prompt con comando de imagen
            image_prompt = f"/imagine {prompt}"
            await textarea.click()
            await textarea.fill(image_prompt)
            print("[Meta.ai] Prompt escrito")

            # Enviar (evitar ElementHandle.press sobre un handle que se puede re-renderizar)
            await self.page.keyboard.press("Enter")
            print("[Meta.ai] Prompt enviado, esperando generacion...")
            
            # Esperar a que aparezca la imagen (puede tardar 30-60 segundos)
            print("[Meta.ai] Esperando generacion de imagen (esto puede tardar 30-60s)...")
            await asyncio.sleep(45)
            
            # Buscar la imagen generada
            image_found = False
            for attempt in range(10):
                try:
                    print(f"[Meta.ai] Intento {attempt + 1}/10 de encontrar imagen...")
                    
                    # Buscar imagen por diferentes selectores
                    image_selectors = [
                        'img[alt*="generated" i]',
                        'img[data-testid*="image" i]',
                        'div[role="img"] img',
                        'img[src*="scontent"]',  # Meta usa scontent para imagenes
                        'img[src*="fbcdn"]',     # O fbcdn
                    ]
                    
                    for selector in image_selectors:
                        image = await self.page.query_selector(selector)
                        if image:
                            src = await image.get_attribute('src')
                            if src and ('http' in src or 'base64' in src):
                                print(f"[Meta.ai] Imagen encontrada con selector: {selector}")
                                image_found = True
                                break
                    
                    if image_found:
                        break
                        
                    await asyncio.sleep(5)
                    
                except Exception as e:
                    print(f"[Meta.ai] Error en intento {attempt + 1}: {e}")
                    await asyncio.sleep(5)
            
            if not image_found:
                print("[Meta.ai] No se pudo encontrar la imagen generada")
                return None
            
            # Descargar la imagen
            filename = filename or f"generated_{int(asyncio.get_event_loop().time())}"
            filepath = self.download_dir / f"{filename}.jpg"
            
            try:
                urllib.request.urlretrieve(src, filepath)
                print(f"[Meta.ai] Imagen descargada: {filepath}")
                return str(filepath)
            except Exception as e:
                print(f"[Meta.ai] Error descargando imagen: {e}")
                return None
            
        except Exception as e:
            print(f"[Meta.ai] ERROR: {e}")
            import traceback
            traceback.print_exc()
            return None
