TEMPLATES = {
    'en': 'BrownIn: feeder stress event in ~30 min. Reply SKIP to opt out. Your battery may be used briefly.',
    'hi': 'BrownIn: lagbhag 30 minute mein feeder stress event. Opt out ke liye SKIP reply karein.',
}
def render(lang='en'): return TEMPLATES.get(lang, TEMPLATES['en'])
def send_log(home_id, lang='en', path='notify.log'):
    with open(path, 'a') as f: f.write(f"home={home_id} lang={lang} msg={render(lang)}\n")
