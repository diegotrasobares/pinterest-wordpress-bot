"""
AI Content Generator - Genera contenido SEO para Pinterest usando DeepSeek AI
"""

import os
import json
import re

# Load .env if present
try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:
    pass

from openai import OpenAI


def generate_viral_pinterest_content(post_title, post_content, post_url=None):
    """Genera contenido viral para Pinterest usando DeepSeek AI"""
    
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        print("[AI] ERROR: No se encontro DEEPSEEK_API_KEY")
        return None
    
    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
    
    system_prompt = """Eres un experto en Pinterest SEO y marketing viral. 
Tu objetivo es crear contenido que maximice:
1. CTR (Click-Through Rate) - Titulos que generen curiosidad
2. Engagement - Descripciones que inciten a guardar
3. Discoverability - Hashtags y keywords optimizadas

Reglas:
- Titulos: 50-100 caracteres, emotivo, especifico, con numeros cuando aplique
- Descripciones: 100-500 caracteres, storytelling breve, llamada a la accion sutil
- Hashtags: 3-5 relevantes, mezcla de populares y nicho
- Keywords para imagen: terminos visuales que describan la escena perfecta"""

    user_prompt = f"""Genera contenido viral para Pinterest basado en este post de blog:

TITULO DEL POST: {post_title}
CONTENIDO: {post_content[:500]}
URL: {post_url or 'No disponible'}

Responde UNICAMENTE en formato JSON valido:
{{
    "seo_title": "Titulo optimizado para Pinterest (50-100 chars)",
    "seo_description": "Descripcion viral con storytelling (100-500 chars)",
    "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4"],
    "image_keywords": ["keyword1", "keyword2", "keyword3"],
    "image_prompt": "Prompt ultra-detallado para generar imagen viral en Pinterest - escena fotorealista, iluminacion profesional, estilo aspiracional"
}}"""

    try:
        print("[AI] Generando contenido viral con DeepSeek...")
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.7,
            max_tokens=1500
        )
        
        content = response.choices[0].message.content
        
        # Extraer JSON
        json_match = re.search(r'\{.*\}', content, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group())
            print("[AI] Contenido generado exitosamente")
            return result
        else:
            print("[AI] ERROR: No se pudo extraer JSON de la respuesta")
            return None
            
    except Exception as e:
        print(f"[AI] ERROR: {e}")
        return None


def generate_fallback_content(post_title, post_content):
    """Genera contenido basico si la API falla"""
    
    # Crear titulo corto y atractivo
    seo_title = post_title[:100] if len(post_title) <= 100 else post_title[:97] + "..."
    
    # Crear descripcion con storytelling
    description = post_content[:400] if len(post_content) <= 400 else post_content[:397] + "..."
    seo_description = f"{description} Descubre ideas increibles para transformar tu espacio. Guarda este pin para mas inspiracion."
    
    return {
        "seo_title": seo_title,
        "seo_description": seo_description,
        "hashtags": ["#homedecor", "#interiordesign", "#homedesign", "#decorideas"],
        "image_keywords": ["home decor", "interior design", "modern home"],
        "image_prompt": """Ultra-photorealistic interior design photograph, professional Pinterest-style image, vertical 9:16 format. Premium modern interior space, architectural photography, magazine quality. Realistic shadows, ultra-detailed textures, natural color grading, professional lighting. Golden hour or soft natural daylight. High-end materials visible. Vertical orientation optimized for Pinterest scroll-stopping impact. No people, no text, no logos, no watermarks. Clean, aspirational, highly shareable image."""
    }


def generate_organic_pin_content(trending_keywords, boards=None):
    """Genera contenido para pin organico basado en tendencias"""
    
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        return None
    
    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
    
    boards_str = ", ".join(boards) if boards else "home decor, interior design"
    keywords_str = ", ".join(trending_keywords[:10])
    
    system_prompt = """Eres un experto en Pinterest Trends y contenido viral.
Analiza las tendencias y crea un pin que tenga maximo potencial de engagement."""

    user_prompt = f"""Basado en estas tendencias de Pinterest: {keywords_str}
Y estos boards disponibles: {boards_str}

Genera contenido para un pin organico viral:

Responde UNICAMENTE en formato JSON:
{{
    "selected_keyword": "La keyword mas prometedora de la lista",
    "seo_title": "Titulo viral optimizado",
    "seo_description": "Descripcion que invite a guardar (100-400 chars)",
    "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4", "#tag5"],
    "image_prompt": "Prompt ultra-detallado para imagen viral",
    "selected_board": "Nombre del board mas apropiado de la lista proporcionada",
    "topics": ["topic1", "topic2", "topic3"]
}}"""

    try:
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.8,
            max_tokens=1500
        )
        
        content = response.choices[0].message.content
        json_match = re.search(r'\{.*\}', content, re.DOTALL)
        if json_match:
            return json.loads(json_match.group())
        return None
        
    except Exception as e:
        print(f"[AI] ERROR generando contenido organico: {e}")
        return None
