"""Автономный кликабельный макет для просмотра без Flask."""
from pathlib import Path
from html import escape
from guide import OPTIONS, PLACES, QUESTIONS, GALLERY

def link(target, label):
    return f'<a class="rowlink" href="#{target}">{label}</a>'

sections = {}
sections["start"] = "<h1>Искра</h1>" + link("foyer","Я в ГЭС-2 →") + link("home","Планирую визит →")
for channel in ("home","foyer"):
    sections[channel] = link("start","← Ко входам") + "<h1>Чем вам помочь?</h1>"
    for goal, labels in OPTIONS.items():
        page = channel+"-"+goal
        sections[channel] += link(page,QUESTIONS[goal])
        sections[page] = link(channel,"← К вопросам")+f"<h1>{QUESTIONS[goal]}</h1>"
        for key in labels:
            name,summary,direction,source,img = PLACES[key]
            dest=page+"-"+key
            pictures=GALLERY.get(key, [])
            photo=(f'<img loading="lazy" alt="{name}" style="width:100%;max-height:220px;object-fit:cover" src="{pictures[0]}">' if pictures else "")
            sections[page]+=link(dest,photo+name+" ↗")
            sections[dest]=link(page,"← К вариантам")+f"<h1>{name}</h1><p>{summary}</p><h2>Как найти</h2><p>{direction}</p><a href='https://ges-2.org/{source}'>Страница ГЭС-2 ↗</a>"
            sections[dest]+='<div class="photos">'+''.join(f'<a href="{url}"><img loading="lazy" alt="{name}, ракурс {i}" src="{url}"></a>' for i,url in enumerate(pictures,1))+'</div>'
            if key=="stairs":
                sections[dest]+='<small>Лестницы в архитектуре ГЭС-2 · <a href="https://www.behance.net/gallery/141521331/GES-2-Moscow">GES-2 Moscow</a> и <a href="https://style.rbc.ru/impressions/61a9dc689a7947b981d12f58">РБК Стиль</a></small>'
css=Path("static/style.css").read_text(encoding="utf8")
html='<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Искра · макет</title><style>'+css+'</style><header>ИСКРА · ГЭС-2 <small>Кликабельный макет</small></header><main class="guide">'
for key,body in sections.items():
    html+=f'<section id="{key}" hidden>{body}</section>'
html+="</main><script>function show(){const sections=document.querySelectorAll('main section');const current=document.getElementById(location.hash.slice(1))||sections[0];for(const section of sections)section.hidden=section!==current;window.scrollTo(0,0)}onhashchange=show;show()</script></html>"
Path("prototype.html").write_text(html,encoding="utf8")
