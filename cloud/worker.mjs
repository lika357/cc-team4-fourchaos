import { guide, assets } from "./content.mjs";

const screens = Object.fromEntries([...guide.matchAll(/<section id="(\w+)"[^>]*>(.*?)<\/section>/gs)].map(([, id, body]) => [id, body]));
const labels = Object.fromEntries([...guide.matchAll(/href="#(\w+)"><strong>(?:<svg[^>]*>.*?<\/svg>)?([^<]+?) ↗/g)].map(([, id, title]) => [id, title]));
const goals = {work:"Поработать или поучиться", walk:"Прогуляться", photo:"Сделать фотографии", meet:"Встретиться", art:"Посетить выставку или событие", family:"Провести время с ребёнком", other:"Другое"};
const day = () => new Intl.DateTimeFormat("sv-SE", {timeZone:"Europe/Moscow"}).format();
const html = (body, headers = {}, status = 200) => new Response(body, {
  status, headers: {"Content-Type":"text/html; charset=utf-8", "Cache-Control":"no-store", ...headers}
});
const frame = body => '<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Искра · ГЭС-2</title><style>body{font:18px system-ui;margin:32px auto;padding:0 20px;max-width:760px;color:#161616}section{border-top:1px solid;padding:16px 0}label{display:inline-block;margin:8px}button,input,select{font:inherit;padding:8px}a{color:#17458b}</style>'+body+'</html>';

async function report(request, env, url) {
  const expected = env.STAFF_PASSWORD && "Basic " + btoa("marketing:" + env.STAFF_PASSWORD);
  if (!expected || request.headers.get("authorization") !== expected) {
    return html(frame("<h1>Панель маркетинга</h1><p>Войдите под именем marketing.</p>"), {"WWW-Authenticate":'Basic realm="Iskra"'}, 401);
  }
  const start = url.searchParams.get("start") ?? day();
  const end = url.searchParams.get("end") ?? day();
  if (![start,end].every(value => /^\d{4}-\d{2}-\d{2}$/.test(value)) || start > end) {
    return html(frame('<p>Выберите корректный период.</p><a href="/staff">К панели</a>'), {}, 400);
  }
  const [totals, outcomes, cards] = await env.DB.batch([
    env.DB.prepare("SELECT COUNT(*) AS visits, COUNT(goal) AS answers FROM visits WHERE day BETWEEN ? AND ?").bind(start,end),
    env.DB.prepare("SELECT goal, COUNT(*) AS n FROM visits WHERE day BETWEEN ? AND ? AND goal IS NOT NULL GROUP BY goal ORDER BY n DESC").bind(start,end),
    env.DB.prepare("SELECT page, COUNT(*) AS n FROM openings JOIN visits ON visits.id=openings.visit WHERE day BETWEEN ? AND ? GROUP BY page ORDER BY n DESC, page LIMIT 5").bind(start,end),
  ]);
  const {visits,answers} = totals.results[0];
  return html(frame(`<h1>Панель маркетинга</h1><form><label>С <input type="date" name="start" value="${start}" required></label><label>По <input type="date" name="end" value="${end}" required></label><button>Показать</button></form>
    <div id="report"><section><strong>${visits}</strong> QR-сессий · <strong>${answers}</strong> ответов · <strong>${visits ? Math.round(100*answers/visits)+"%" : "—"}</strong> отклик</section>
    <section><h2>Зачем пришли</h2>${outcomes.results.map(row => `<p>${goals[row.goal]} · ${row.n}</p>`).join("") || "Пока нет ответов"}</section>
    <section><h2>Популярные карточки</h2>${cards.results.map(row => `<p>${labels[row.page] ?? row.page} · ${row.n}</p>`).join("") || "Пока нет просмотров"}</section></div>
    <script>setInterval(async()=>{if(document.hidden)return;try{const r=await fetch(location.href,{cache:"no-store"});if(r.ok)document.querySelector("#report").innerHTML=new DOMParser().parseFromString(await r.text(),"text/html").querySelector("#report").innerHTML}catch{}},3000)</script>`));
}

export default { async fetch(request, env) {
  const url = new URL(request.url);
  if (url.pathname === "/staff" && request.method === "GET") return report(request,env,url);
  if (Object.hasOwn(assets,url.pathname) && request.method === "GET") {
    return new Response(Uint8Array.from(atob(assets[url.pathname]), char => char.charCodeAt(0)), {
      headers: {"Content-Type":({"webp":"image/webp","png":"image/png","css":"text/css; charset=utf-8","js":"text/javascript; charset=utf-8","svg":"image/svg+xml"})[url.pathname.split(".").pop()],"Cache-Control":"public,max-age=3600"}
    });
  }
  if (!["/","/q","/home","/answer"].includes(url.pathname)) return html(frame("<h1>Страница не найдена</h1>"),{},404);
  if (url.pathname === "/") return Response.redirect(new URL("/q",url),302);
  const cookieName = "iskra_" + day();
  const cookie = request.headers.get("cookie")?.split("; ").find(value => value.startsWith(cookieName+"="))?.slice(cookieName.length+1);
  const sessionId = /^[a-f0-9-]{36}$/.test(cookie ?? "") ? cookie : null;
  if (url.pathname === "/answer") {
    if (request.method !== "POST" || request.headers.get("origin") !== url.origin || !sessionId) return new Response(null,{status:403});
    const form = await request.formData();
    const goal = form.get("goal");
    const page = form.get("page");
    if (!Object.hasOwn(goals,goal) || !Object.hasOwn(screens,page) || screens[page].includes('class="choice"')) return new Response(null,{status:400});
    await env.DB.prepare("UPDATE visits SET goal=? WHERE id=? AND day=?").bind(goal,sessionId,day()).run();
    return Response.redirect(new URL("/q?page="+page+"&saved=1",url),303);
  }
  if (request.method !== "GET") return new Response(null,{status:405});
  const page = url.searchParams.get("page") ?? "walks";
  if (!Object.hasOwn(screens,page)) return html(frame("<h1>Карточка не найдена</h1>"),{},404);
  const track = url.pathname === "/q";
  const id = sessionId || crypto.randomUUID();
  const leaf = !screens[page].includes('class="choice"');
  if (track) {
    const rows = [env.DB.prepare("INSERT OR IGNORE INTO visits VALUES (?,?,NULL)").bind(id,day())];
    if (leaf) rows.push(env.DB.prepare("INSERT OR IGNORE INTO openings VALUES (?,?)").bind(id,page.replace(/^fig/,"")));
    await env.DB.batch(rows);
  }
  const body = screens[page].replace("к воде ↗</strong>", 'к <span class="keep-arrow">воде ↗</span></strong>').replaceAll('src="static/places/', 'src="/static/places/')
    .replace(/href="#(\w+)"/g, (_, target) => 'href="' + url.pathname + '?page=' + target + '"');
  const survey = track && leaf ? (url.searchParams.has("saved") ? "<p>Спасибо, ответ записан.</p>" : `<details><summary>А что привело вас сегодня в ГЭС-2?</summary><form method="post" action="/answer"><input type="hidden" name="page" value="${page}"><label>Цель визита <select required name="goal"><option value="">Выберите цель</option>${Object.entries(goals).map(([key,title])=>`<option value="${key}">${title}</option>`).join("")}</select></label><button>Сохранить</button></form></details>`) : "";
  return html(guide.split("<section",1)[0] + `<section id="${page}">${body}${survey}</section></main></html>`,
    track && !sessionId ? {"Set-Cookie":`${cookieName}=${id}; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=86400`} : {});
}};
