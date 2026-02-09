"""
Pinterest Trends - Analizador de tendencias
"""

import asyncio
from playwright.async_api import async_playwright
from pathlib import Path


class PinterestTrendsAnalyzer:
    """Analiza tendencias de Pinterest y descarga CSV"""
    
    def __init__(self, cookies, headless=False, download_dir=None):
        self.cookies = cookies
        self.headless = headless
        self.download_dir = Path(download_dir) if download_dir else Path("output")
        self.download_dir.mkdir(exist_ok=True)
        self.csv_content = None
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
            viewport={'width': 1920, 'height': 1080},
            accept_downloads=True,
        )
        if self.cookies:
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
    
    async def download_trends_csv(self):
        """Descarga el CSV de Pinterest Trends.

        Implementación robusta:
        - Usa `expect_download()` para capturar el archivo real.
        - Soporta variaciones de UI (Export / Download / CSV).
        """
        try:
            print("[Trends] Navegando a Pinterest Trends...")
            # Algunas veces el botón de exportación solo aparece en páginas de búsqueda.
            urls = [
                "https://trends.pinterest.com/search/?country=US&l1InterestIds=918105274631",
                "https://trends.pinterest.com/search/?country=US",
                "https://trends.pinterest.com/",
            ]

            last_err = None
            for url in urls:
                try:
                    await self.page.goto(url, wait_until="domcontentloaded", timeout=90000)
                    await self.page.wait_for_load_state("networkidle")
                    await asyncio.sleep(2)
                    last_err = None
                    break
                except Exception as e:
                    last_err = e
            if last_err:
                raise last_err

            # Intentar localizar un botón de exportación/descarga
            print("[Trends] Buscando boton Export/Download...")
            candidates = [
                # Texto directo
                'button:has-text("Export")',
                'button:has-text("Download")',
                'button:has-text("CSV")',
                'a:has-text("Export")',
                'a:has-text("Download")',

                # Variantes comunes en Pinterest
                '[data-test-id*="export" i]',
                '[data-test-id*="download" i]',
                '[aria-label*="export" i]',
                '[aria-label*="download" i]',

                # Botones con icono + texto dentro
                'button:has(svg):has-text("Export")',
                'button:has(svg):has-text("Download")',
            ]

            export_btn = None
            for sel in candidates:
                export_btn = await self.page.query_selector(sel)
                if export_btn:
                    break

            if not export_btn:
                print("[Trends] No se encontro boton Export/Download")
                return None

            print("[Trends] Iniciando descarga...")
            # Capturar descarga real
            async with self.page.expect_download(timeout=90000) as dl_info:
                await export_btn.click()
            download = await dl_info.value

            # Guardar archivo
            from datetime import datetime

            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            suggested = download.suggested_filename or f"pinterest_trends_{ts}.csv"
            if not suggested.lower().endswith(".csv"):
                suggested = f"pinterest_trends_{ts}.csv"
            out_path = self.download_dir / suggested
            await download.save_as(str(out_path))

            self.csv_content = out_path.read_text(encoding="utf-8", errors="replace")
            print(f"[Trends] CSV descargado: {out_path}")
            return str(out_path)

        except Exception as e:
            print(f"[Trends] ERROR: {e}")
            import traceback

            traceback.print_exc()
            return None
    
    def read_csv_content(self):
        """Devuelve el contenido del CSV descargado"""
        return self.csv_content
