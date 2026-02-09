"""
WordPress Scraper - Extrae el ultimo post del blog
"""
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import re


class WordPressScraper:
    def __init__(self, blog_url):
        self.blog_url = blog_url
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
    
    def get_latest_post(self):
        """Obtiene el ultimo post publicado en el blog."""
        try:
            response = self.session.get(self.blog_url)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Buscar el primer articulo/post
            # Ajustar selectores segun el tema de WordPress
            articles = soup.find_all('article') or soup.find_all('div', class_=re.compile('post|entry'))
            
            if not articles:
                # Intentar buscar links de posts
                links = soup.find_all('a', href=re.compile(r'/\d{4}/\d{2}/|/blog/'))
                for link in links:
                    if link.get('href') and link.get('href') != self.blog_url:
                        return self._get_post_details(link['href'])
            else:
                # Tomar el primer articulo
                first_article = articles[0]
                link = first_article.find('a', href=True)
                if link:
                    return self._get_post_details(link['href'])
            
            return None
            
        except Exception as e:
            print(f"Error obteniendo ultimo post: {e}")
            return None
    
    def _get_post_details(self, post_url):
        """Extrae detalles completos del post."""
        try:
            response = self.session.get(post_url)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Titulo
            title = soup.find('h1')
            title_text = title.get_text(strip=True) if title else ""
            
            # Si no hay h1, buscar en el titulo de la pagina
            if not title_text:
                title_tag = soup.find('title')
                if title_tag:
                    title_text = title_tag.get_text(strip=True).split('|')[0].strip()
            
            # Extraer texto del contenido para crear descripcion
            content = soup.find('div', class_=re.compile('entry-content|post-content'))
            if content:
                # Limpiar y obtener primeros parrafos
                paragraphs = content.find_all('p')
                description = " ".join([p.get_text(strip=True) for p in paragraphs[:3]])
                # Limitar a 500 caracteres
                description = description[:497] + "..." if len(description) > 500 else description
            else:
                # Buscar meta description
                meta_desc = soup.find('meta', attrs={'name': 'description'})
                description = meta_desc['content'] if meta_desc else title_text
            
            # Categorias/Tags
            categories = []
            cat_elements = soup.find_all('a', rel='category tag') or soup.find_all('span', class_='cat-links')
            for cat in cat_elements[:5]:
                categories.append(cat.get_text(strip=True))
            
            return {
                "title": title_text,
                "url": post_url,
                "description": description,
                "categories": categories
            }
            
        except Exception as e:
            print(f"Error extrayendo detalles del post: {e}")
            return None
    
    def get_post_for_pinterest(self):
        """Obtiene datos formateados para Pinterest."""
        post = self.get_latest_post()
        
        if not post:
            return None
        
        # Crear titulo SEO optimizado para Pinterest
        pinterest_title = post['title']
        
        # Crear descripcion SEO optimizada
        # Pinterest recomienda 100-500 caracteres
        pinterest_description = post['description']
        
        # Anadir hashtags basados en categorias
        hashtags = []
        for cat in post['categories']:
            # Convertir categoria a hashtag
            hashtag = '#' + cat.lower().replace(' ', '').replace('&', '')
            if hashtag not in hashtags:
                hashtags.append(hashtag)
        
        # Anadir hashtags relevantes por defecto
        default_hashtags = ['#homedecor', '#interiordesign', '#homedesign', '#decorideas']
        for tag in default_hashtags:
            if tag not in hashtags:
                hashtags.append(tag)
        
        # Limitar a 5-8 hashtags
        hashtags = hashtags[:8]
        
        # Crear prompt para Meta.ai basado en el contenido
        prompt = self._generate_image_prompt(post)
        
        return {
            "title": pinterest_title,
            "description": pinterest_description,
            "url": post['url'],
            "hashtags": hashtags,
            "image_prompt": prompt,
            "categories": post['categories']
        }
    
    def _generate_image_prompt(self, post):
        """Genera un prompt optimizado para Meta.ai basado en el post."""
        
        # Prompt base para Pinterest - debe ser hiper realista y llamativo
        base_prompt = """Ultra-photorealistic interior design photograph, professional Pinterest-style image, vertical 9:16 format. 

SCENE: {scene_description}

STYLE: Premium modern {room_type}, architectural photography, magazine quality. Realistic shadows, ultra-detailed textures, natural color grading, professional lighting. Golden hour or soft natural daylight. High-end materials visible.

COMPOSITION: Vertical orientation optimized for Pinterest scroll-stopping impact. Perfect balance and visual hierarchy. Eye-catching focal point.

MOOD: {mood_description}

COLORS: {color_palette}

CRITICAL: No people, no text, no logos, no watermarks. Clean, aspirational, highly shareable image that makes viewers want to save and click."""
        
        # Analizar el titulo para extraer informacion
        title_lower = post['title'].lower()
        
        # Determinar tipo de habitacion
        if 'living room' in title_lower or 'high rise' in title_lower:
            room_type = "living room"
            scene_description = "Luxury high-rise living room with floor-to-ceiling windows showing city skyline. Modern modular sofa in warm neutrals, large textured area rug, designer coffee table, ambient lighting"
            mood_description = "Sophisticated urban luxury, cozy yet elegant, aspirational city living"
            color_palette = "Warm neutrals (creams, beiges, soft grays), black accents, natural wood tones, soft gold touches"
        elif 'bedroom' in title_lower:
            room_type = "bedroom"
            scene_description = "Serene master bedroom with plush bedding, designer headboard, soft textiles, ambient bedside lighting, minimalist decor"
            mood_description = "Peaceful sanctuary, cozy and inviting, restful elegance"
            color_palette = "Soft whites, warm grays, blush tones, natural linen, muted greens"
        elif 'kitchen' in title_lower:
            room_type = "kitchen"
            scene_description = "Modern gourmet kitchen with marble countertops, brass fixtures, open shelving, pendant lighting, fresh herbs"
            mood_description = "Culinary sophistication, warm and welcoming, functional beauty"
            color_palette = "White and gray marble, brass/gold accents, natural wood, black hardware"
        elif 'bathroom' in title_lower:
            room_type = "bathroom"
            scene_description = "Spa-like bathroom with freestanding tub, natural stone, greenery, soft towels, minimalist fixtures"
            mood_description = "Tranquil retreat, luxury spa experience, clean serenity"
            color_palette = "White and soft gray, natural stone, matte black fixtures, green plants"
        elif 'exterior' in title_lower or 'garden' in title_lower or 'outdoor' in title_lower:
            room_type = "outdoor space"
            scene_description = "Beautiful home exterior with manicured landscaping, outdoor seating area, string lights, lush greenery"
            mood_description = "Inviting outdoor living, curb appeal excellence, nature-connected"
            color_palette = "Natural greens, warm wood tones, neutral stonework, blue sky"
        else:
            room_type = "interior space"
            scene_description = "Stunning modern interior with designer furniture, natural light, curated decor, architectural details"
            mood_description = "Contemporary elegance, refined taste, aspirational lifestyle"
            color_palette = "Warm neutrals, natural textures, subtle accents"
        
        # Personalizar basado en descripcion del post si esta disponible
        if 'small' in title_lower or 'apartment' in title_lower:
            scene_description += ". Smart small-space design, multifunctional furniture"
        if 'luxury' in title_lower or 'stunning' in title_lower:
            scene_description += ". High-end finishes, designer pieces, luxury materials"
        
        return base_prompt.format(
            room_type=room_type,
            scene_description=scene_description,
            mood_description=mood_description,
            color_palette=color_palette
        )


if __name__ == "__main__":
    from config import WP_BLOG_URL
    
    scraper = WordPressScraper(WP_BLOG_URL)
    post_data = scraper.get_post_for_pinterest()
    
    if post_data:
        print("=" * 60)
        print("POST ENCONTRADO PARA PINTEREST")
        print("=" * 60)
        print(f"\nTitulo: {post_data['title']}")
        print(f"\nURL: {post_data['url']}")
        print(f"\nDescripcion: {post_data['description'][:100]}...")
        print(f"\nHashtags: {' '.join(post_data['hashtags'])}")
        print(f"\n{'='*60}")
        print("PROMPT PARA META.AI:")
        print("=" * 60)
        print(post_data['image_prompt'])
    else:
        print("No se pudo obtener el post")
