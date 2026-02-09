# Pinterest-WordPress Bot

Automated Pinterest bot with 3 operation modes for content creation and engagement.

## Features

| Mode          | Description                                                                   |
| ------------- | ----------------------------------------------------------------------------- |
| **WordPress** | Scrapes blog posts, generates SEO content + AI images, publishes to Pinterest |
| **Organic**   | Analyzes Pinterest trends, creates viral pins without links (pure engagement) |
| **Repin**     | Saves pins from "More ideas" to simulate human activity                       |

## Installation

```bash
# Clone repository
git clone https://github.com/yourusername/pinterest-wordpress-bot.git
cd pinterest-wordpress-bot

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or: .\venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt
playwright install chromium
```

## Configuration

1. Copy `.env.example` to `.env`:

   ```bash
   cp .env.example .env
   ```

2. Edit `.env` with your credentials:
   - `DEEPSEEK_API_KEY` - For AI content generation
   - `WP_BLOG_URL` - Your WordPress blog URL
   - `PINTEREST_COOKIES` - Pinterest session cookies (JSON format)
   - `META_COOKIES` - Meta.ai cookies for image generation

## Usage

### WordPress Mode

```bash
python main.py --mode wordpress
python main.py --mode wordpress --testing --headless
```

### Organic Mode

```bash
python main.py --mode organic
python main.py --mode organic --headless
```

### Repin Mode

```bash
python main.py --mode repin
python main.py --mode repin --board "Room ideas" --min-pins 15 --max-pins 30
```

## Flags

| Flag            | Description                          |
| --------------- | ------------------------------------ |
| `--headless`    | Run without visible browser window   |
| `--testing`     | Prepare everything but don't publish |
| `--skip-image`  | Skip image generation                |
| `--skip-upload` | Skip Pinterest upload                |

## Cron Automation

Use the wrapper scripts for cron jobs:

```bash
# WordPress mode
python run_wordpress_auto.py

# Organic mode
python run_organic_auto.py

# Repin mode
python run_repin_auto.py
```

## Requirements

- Python 3.10+
- Playwright (Chromium)
- DeepSeek API key (or alternative AI provider)
- Pinterest account with session cookies
- Meta.ai access for image generation

## License

MIT
