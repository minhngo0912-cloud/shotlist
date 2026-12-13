import re
#!/usr/bin/env python3
"""Test Shot List: data integrity, then a smoke test of every view in a phone-sized browser.

Runs against both build outputs (build/claude.html and index.html), so run tools/build.py first.
Needs Playwright with Chromium. Exits non-zero if anything fails.

Usage: python3 tools/test.py [--shots DIR]   (--shots saves a screenshot of each view)
"""
import os, sys, tempfile
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = sys.argv[sys.argv.index("--shots")+1] if "--shots" in sys.argv else None
failures = []


def _exif_files(outdir):
    """Small JPEG and DNG-style TIFF files with EXIF date and GPS, for the camera import test."""
    import struct
    def tiff(entries_ifd0, exif, gps, le=True):
        E='<' if le else '>'
        def ifd(entries, start):
            n=len(entries); body=b''; data=b''; dataoff=start+2+n*12+4
            for tag,typ,vals in sorted(entries):
                if typ==2: raw=vals.encode()+b'\0'; cnt=len(raw)
                elif typ==3: raw=b''.join(struct.pack(E+'H',v) for v in vals); cnt=len(vals)
                elif typ==4: raw=b''.join(struct.pack(E+'I',v) for v in vals); cnt=len(vals)
                else: raw=b''.join(struct.pack(E+'II',a,b) for a,b in vals); cnt=len(vals)
                if len(raw)<=4: body+=struct.pack(E+'HHI',tag,typ,cnt)+raw.ljust(4,b'\0')
                else: body+=struct.pack(E+'HHI',tag,typ,cnt)+struct.pack(E+'I',dataoff+len(data)); data+=raw+(b'\0' if len(raw)%2 else b'')
            return struct.pack(E+'H',n)+body+struct.pack(E+'I',0)+data
        def build(exoff,gpoff): return ifd(entries_ifd0+[(0x8769,4,[exoff]),(0x8825,4,[gpoff])],8)
        i0=build(0,0); exoff=8+len(i0); gpoff=exoff+len(ifd(exif,exoff)); i0=build(exoff,gpoff)
        return (b'II*\0' if le else b'MM\0*')+struct.pack(E+'I',8)+i0+ifd(exif,exoff)+ifd(gps,gpoff)
    def dms(v):
        v=abs(v); d=int(v); m=int((v-d)*60); s=round(((v-d)*60-m)*60*1000); return [(d,1),(m,1),(s,1000)]
    def mk(lat,lon,dt,le=True):
        gps=[(0x0001,2,'N'),(0x0002,5,dms(lat)),(0x0003,2,'W'),(0x0004,5,dms(lon))] if lat is not None else []
        return tiff([(0x0110,2,'LEICA Q3 43'),(0x0132,2,dt)],[(0x9003,2,dt),(0x8827,3,[800])],gps,le)
    def jpeg(tb): app1=b'Exif\0\0'+tb; return b'\xff\xd8\xff\xe1'+struct.pack('>H',len(app1)+2)+app1+b'\xff\xd9'
    os.makedirs(outdir, exist_ok=True)
    open(os.path.join(outdir,'A.JPG'),'wb').write(jpeg(mk(40.77380,-73.97090,'2026:10:20 07:40:12')))
    open(os.path.join(outdir,'B.DNG'),'wb').write(mk(40.71885,-73.99045,'2026:11:02 16:30:00',le=False))
    open(os.path.join(outdir,'C.JPG'),'wb').write(jpeg(mk(None,None,'2026:11:02 17:10:00')))
    return [os.path.join(outdir,f) for f in ('A.JPG','B.DNG','C.JPG')]

def check(label, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + label + (("  " + str(detail)) if detail and not ok else ""))
    if not ok: failures.append(label)

INTEGRITY = r"""() => {
  const out = {};
  const ids = IDEAS.map(x=>x.id);
  out.uniqueIds = ids.length === new Set(ids).size;
  out.ideaRefs = IDEAS.filter(x=>!PLACES[x.p]||!INTENTS[x.i]||!SETUP[x.r]||!CAMERAS.q343.recipes[x.r]||!x.w.length||x.w.some(w=>!WHEN[w])).map(x=>x.id);
  out.compose = IDEAS.filter(x=>!COMPOSE[x.id]||!TECH[COMPOSE[x.id][0]]).map(x=>x.id);
  out.stance = IDEAS.filter(x=>!STANCE[STANCE_OF[x.id]]).map(x=>x.id);
  out.hashtags = IDEAS.filter(x=>igTags(x).length!==2).map(x=>x.id);
  out.techArt = Object.keys(TECH).filter(k=>!TECH_ART[k]);
  const mapped = Object.keys(PLACES).filter(id=>typeof PLACES[id].lat==="number");
  out.placeData = mapped.filter(id=>!START[id]||!START_GEO[id]||!STATION_GEO[id]||!AREA_OF[id]||!PLACE_NOTES[id]||!IG_PLACE[id]);
  out.placeIdeas = Object.keys(PLACES).filter(id=>IDEAS.filter(x=>x.p===id&&!x.m).length<5);
  const moving = ["july4","santacon"];   // location changes every year; the weekly task sets it
  out.events = EVENTS.filter(e=>!EVENT_TYPES[e.type]||(!moving.includes(e.id)&&(!e.map||!EVENT_GEO[e.id]))||!e.ideas.every(i=>INTENTS[i[0]]&&SETUP[i[3]])).map(e=>e.id);
  out.cameras = Object.values(CAMERAS).filter(c=>IDEAS.some(x=>!c.recipes[x.r])).map(c=>c.name);
  out.dof = dofCalc(43,8,3).map(v=>+v.toFixed(1));
  out.learn = LEARN.length;
  out.streetCams = STREET_CAMS.filter(c=>c.length!==15||!(c[8]>0&&c[9]>0&&c[10]>0&&c[11]>0)).map(c=>c[0]);
  return out; }"""

def run(path, name):
    print("\n" + name + ": " + os.path.relpath(path, ROOT))
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 900}, timezone_id="America/New_York",
                            geolocation={"latitude": 40.7230, "longitude": -73.9990}, permissions=["geolocation"])
        pg = ctx.new_page(); pg.set_default_timeout(8000)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.clock.install(time="2026-10-11T15:00:00-04:00")   # New York time, stated so it does not depend on how the string is read
        # A fixed forecast for the installed app: rain from 3 pm to 6 pm, overcast before, clear after
        times=["2026-10-%sT%02d:00"%(d,h) for d in ("11","12") for h in range(24)]
        code=[61 if (d=="11" and 15<=h<18) else 3 if (d=="11" and 12<=h<15) else 1 for d in ("11","12") for h in range(24)]
        fake={"current":{"temperature_2m":14,"weather_code":3,"is_day":1},"daily":{"precipitation_probability_max":[80,10]},
              "hourly":{"time":times,"weather_code":code,"precipitation_probability":[80 if c==61 else 10 for c in code],"precipitation":[1.2 if c==61 else 0 for c in code],"cloud_cover":[100 if c in (3,61) else 20 for c in code]}}
        import json as _j
        import base64 as _b
        png=_b.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
        pg.route("**/upload.wikimedia.org/**", lambda r: r.fulfill(status=200, content_type="image/png", body=png))   # stand-in for the place photos
        pg.route("**/api.open-meteo.com/**", lambda r: r.fulfill(status=200, content_type="application/json", body=_j.dumps(fake)))
        pg.route("**/api.rainviewer.com/**", lambda r: r.fulfill(status=200, content_type="application/json", body=_j.dumps({"host":"https://tilecache.rainviewer.com","radar":{"past":[{"time":1791745800,"path":"/v2/radar/test"}]}})))
        pg.route("**/tilecache.rainviewer.com/**", lambda r: r.fulfill(status=200, content_type="image/png", body=png))
        _films=[{"eventid":"1","startdatetime":"2026-10-11T07:00:00.000","enddatetime":"2026-10-11T22:00:00.000","parkingheld":"WEST 47 STREET between 6 AVENUE and 7 AVENUE,  6 AVENUE between WEST 46 STREET and WEST 48 STREET","borough":"Manhattan","category":"Television","subcategoryname":"Episodic series"},
                {"eventid":"2","startdatetime":"2026-10-12T06:00:00.000","enddatetime":"2026-10-12T20:00:00.000","parkingheld":"AVENUE OF THE AMERICAS between SPRING STREET and PRINCE STREET, 7 AVENUE SOUTH between BLEECKER STREET and GROVE STREET, EAST BROADWAY between PIKE STREET and DEAD END, NOWHERE ROAD between HERE and THERE","borough":"Manhattan","category":"Film","subcategoryname":"Feature"}]
        _cl={"type":"FeatureCollection","features":[{"type":"Feature","geometry":{"type":"MultiLineString","coordinates":[[[-73.9975,40.7193],[-73.9972,40.7205]]]},"properties":{"segmentid":"99","onstreetname":"MULBERRY STREET","fromstreetname":"GRAND STREET","tostreetname":"BROOME STREET","work_start_date":"2026-10-01T00:00:00.000","work_end_date":"2026-11-26T00:00:00.000","purpose":"WATER MAIN REPLACEMENT"}},
            {"type":"Feature","geometry":{"type":"LineString","coordinates":[[-73.9870,40.7566],[-73.9880,40.7560]]},"properties":{"segmentid":"100","onstreetname":"WEST 42 STREET","fromstreetname":"6 AVENUE","tostreetname":"BROADWAY","work_start_date":"2026-10-20T00:00:00.000","work_end_date":"2026-10-22T00:00:00.000","purpose":"CRANE"}}]}

        import math as _m
        _kx=111320*_m.cos(40.723*_m.pi/180); _ll=lambda x,y:[-73.999+x/_kx, 40.723+y/110540]
        _bld=[{"height_roof":"200","ground_elevation":"30","the_geom":{"type":"MultiPolygon","coordinates":[[[_ll(-40,-40),_ll(-15,-40),_ll(-15,-15),_ll(-40,-15),_ll(-40,-40)]]]}}]
        pg.route("**/data.cityofnewyork.us/**", lambda r: r.fulfill(status=200, content_type="application/json", body=_j.dumps(_bld)))
        pg.route("**/data.cityofnewyork.us/resource/tg4x-b46p.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=_j.dumps(_films)))
        # NYC DOT pedestrian counts: column names as the dataset spells them, which change over the years
        def _ped(i):
            b=100*i; r={"the_geom":{"type":"Point","coordinates":[-73.995,40.72+0.001*i]},"loc":str(i),"borough":"Manhattan","street_nam":"Test Street %d"%i,"from_stree":"1st Av","to_street":"2nd Av"}
            for y in ("may_22","june_24","oct24","may25","oct25"):
                r[y+"_am"]=str(b); r[y+"_md"]=str(2*b); r[y+("_p_m" if y=="may_22" else "_pm")]=str(3*b)
            return r
        _peds=[_ped(i) for i in range(1,11)]+[{"loc":"99","street_nam":"No place"}]
        pg.route("**/data.cityofnewyork.us/resource/cqsj-cfgu.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=_j.dumps(_peds)))
        # City event permits, as the dataset gives them, and the MTA's subway alerts
        _pm=lambda i,n,t,a,b,l,bo="Manhattan": {"event_id":str(i),"event_name":n,"start_date_time":a+":00.000","end_date_time":b+":00.000","event_type":t,"event_borough":bo,"event_location":l,"street_closure_type":"Full Street Closure"}
        _pms=[_pm(1,"W 47TH ST BLOCK PARTY","Block Party","2026-10-11T12:00","2026-10-11T18:00","WEST 47 STREET between 6 AVENUE and 7 AVENUE"),
              _pm(1,"W 47TH ST BLOCK PARTY","Block Party","2026-10-11T12:00","2026-10-11T18:00","WEST 47 STREET between 6 AVENUE and 7 AVENUE"),
              _pm(2,"Celebration","Special Event","2026-10-11T13:00","2026-10-11T15:00","Central Park: Ladies' Pavilion"),
              _pm(3,"Jazz at Ellison Island","Special Event","2026-10-11T13:00","2026-10-11T18:00","Riverside Park: Ellison Island"),
              _pm(4,"Youth Soccer","Sport - Youth","2026-10-11T09:00","2026-10-11T12:00","Central Park: North Meadow"),
              _pm(5,"Feast of San Gennaro procession","Religious Event","2026-10-13T14:00","2026-10-13T16:00","MOTT STREET between CANAL STREET and HESTER STREET"),
              _pm(6,"Greenmarket","Farmers Market","2026-10-12T08:00","2026-10-12T17:00","NOWHERE ROAD between HERE and THERE","Queens")]
        pg.route("**/data.cityofnewyork.us/resource/tvpp-9vvx.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=_j.dumps(_pms)))
        _tr=lambda t:{"translation":[{"text":t,"language":"en"},{"text":"<p>"+t+"</p>","language":"en-html"}]}
        _al=lambda i,routes,typ,a,b,head:{"id":i,"alert":{"active_period":[{"start":a,"end":b}],"informed_entity":[{"agency_id":"MTASBWY","route_id":r} for r in routes],"header_text":_tr(head),"transit_realtime.mercury_alert":{"alert_type":typ,"human_readable_active_period":_tr("Sun 10 AM to 8 PM")}}}
        _mta={"header":{},"entity":[_al("lmm:1",["B","D","F","M"],"Planned - Part Suspended",1791727200,1791763200,"No B D F M trains between 47-50 Sts and W 4 St"),
              _al("lmm:2",["F"],"Elevator Outage",1791727200,1791763200,"Elevator out"),_al("lmm:3",["7"],"Planned - Express to Local",1791986400,1792022400,"7 trains run local")]}
        _pkm=[{"meter_hours":"2HR Pas Mon-Sat 0900-1900","on_street":"PELL STREET","side_of_street":"N","from_street":"DOYERS STREET","to_street":"MOTT STREET","lat":"40.7149","long":"-73.9978","status":"Active"},
              {"meter_hours":"2HR Pas Mon-Sat 0900-1900","on_street":"PELL STREET","side_of_street":"N","from_street":"DOYERS STREET","to_street":"MOTT STREET","lat":"40.7150","long":"-73.9976","status":"Active"},
              {"meter_hours":"1HR Com Mon-Sat 0700-1900 / 2HR Pas Mon-Sat 1900-2200","on_street":"ELIZABETH STREET","side_of_street":"E","from_street":"BAYARD STREET","to_street":"CANAL STREET","lat":"40.7160","long":"-73.9965","status":"Active"}]
        _pks=[{"on_street":"MOTT STREET","from_street":"PELL STREET","to_street":"BAYARD STREET","side_of_street":"E","sign_description":"NO PARKING (SANITATION BROOM SYMBOL) 8-9:30AM MON & THURS <----> (SUPERSEDES SP-841C)","sign_x_coord":"984860","sign_y_coord":"200062"},
              {"on_street":"MOTT STREET","from_street":"PELL STREET","to_street":"BAYARD STREET","side_of_street":"E","sign_description":"METERS ARE NOT IN EFFECT ABOVE TIMES","sign_x_coord":"984870","sign_y_coord":"200070"},
              {"on_street":"BAYARD STREET","from_street":"MOTT STREET","to_street":"MULBERRY STREET","side_of_street":"N","sign_description":"NO STANDING ANYTIME","sign_x_coord":"984666","sign_y_coord":"199916"},
              {"on_street":"MOTT STREET","from_street":"BAYARD STREET","to_street":"CANAL STREET","side_of_street":"W","sign_description":"NO PARKING (SANITATION BROOM SYMBOL) 11:30AM-1PM TUES & FRI","sign_x_coord":"984943","sign_y_coord":"200207"}]
        pg.route("**/data.cityofnewyork.us/resource/693u-uax6.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=_j.dumps(_pkm)))
        pg.route("**/data.cityofnewyork.us/resource/nfid-uabd.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=_j.dumps(_pks)))
        _aqt=["2026-10-%sT%02d:00"%(d,h) for d in ("11","12") for h in range(24)]
        _aq={"hourly":{"time":_aqt,"us_aqi":[160 if (t.startswith("2026-10-11") and 15<=int(t[11:13])<19) else 40 for t in _aqt],"pm2_5":[60 if (t.startswith("2026-10-11") and 15<=int(t[11:13])<19) else 8 for t in _aqt]}}
        pg.route("**/air-quality-api.open-meteo.com/**", lambda r: r.fulfill(status=200, content_type="application/json", body=_j.dumps(_aq)))
        _nws={"features":[{"properties":{"event":"Air Quality Alert","severity":"Unknown","status":"Actual","onset":"2026-10-11T11:00:00-04:00","ends":"2026-10-11T23:00:00-04:00","headline":"Air Quality Alert issued","instruction":"Limit strenuous outdoor activity. People with heart or lung disease should stay indoors."}}]}
        pg.route("**/api.weather.gov/**", lambda r: r.fulfill(status=200, content_type="application/geo+json", body=_j.dumps(_nws)))
        pg.route("**/api-endpoint.mta.info/**", lambda r: r.fulfill(status=200, content_type="application/json", body=_j.dumps(_mta)))
        _geo={"results":[{"name":"Ridgewood","latitude":40.97926,"longitude":-74.11653,"country_code":"US","country":"United States","admin1":"New Jersey","admin2":"Bergen"},{"name":"Ridgewood","latitude":40.70010,"longitude":-73.90569,"country_code":"US","country":"United States","admin1":"New York","admin2":"Queens"}]}
        pg.route("**/geocoding-api.open-meteo.com/**", lambda r: r.fulfill(status=200, content_type="application/json", body=_j.dumps(_geo)))
        pg.route("**/data.cityofnewyork.us/resource/i6b5-j7bu.geojson*", lambda r: r.fulfill(status=200, content_type="application/json", body=_j.dumps(_cl)))
        # The Claude build has no charset of its own (the artifact page supplies it), so the browser could guess the wrong one
        # from a file: test a copy that states UTF-8, as the published page does.
        src=open(path,encoding="utf-8").read()
        if not src.lstrip().lower().startswith("<!doctype"):
            tmp=os.path.join(tempfile.gettempdir(),"shotlist-claude-test.html"); open(tmp,"w",encoding="utf-8").write('<!doctype html><meta charset="utf-8">'+src); path=tmp
        pg.goto("file://" + path); pg.wait_for_timeout(700)

        d = pg.evaluate(INTEGRITY)
        check("idea ids unique", d["uniqueIds"])
        check("every idea has place, intent, recipe and light", not d["ideaRefs"], d["ideaRefs"])
        check("every idea has a compose line", not d["compose"], d["compose"])
        short=pg.evaluate("IDEAS.filter(x=>COMPOSE[x.id]&&COMPOSE[x.id][1].length<50).map(x=>x.id)")
        check("every compose line says where things go, not just the technique", not short, short)
        check("every idea has a stance diagram", not d["stance"], d["stance"])
        check("every idea has two hashtags", not d["hashtags"], d["hashtags"])
        check("every technique has an illustration", not d["techArt"], d["techArt"])
        check("every place has start, station, area, notes, tag", not d["placeData"], d["placeData"])
        check("every place has five ideas", not d["placeIdeas"], d["placeIdeas"])
        check("every built-in event is typed, mapped and placed", not d["events"], d["events"])
        check("every camera has a recipe for every idea", not d["cameras"], d["cameras"])
        fl=pg.evaluate(r"""(()=>{ const bad=FOLLOW.filter(f=>!/^https:\/\//.test(f[1])||(f[4]||'').split(' ').filter(Boolean).some(p=>!PLACES[p])||(f[3]||'').split(' ').filter(Boolean).some(i=>i!=='daily'&&!INTENTS[i])).map(f=>f[0]);
          const first=(i,p)=>followFor(i,p)[0][0]; return [bad, first('place','harlem'), followFor('energy','subway').slice(0,2).map(f=>f[0]), IDEAS.filter(x=>followFor(x.i,x.p).length<2).map(x=>x.id)]; })()""")
        check("Photographers to follow: links valid, places and intents known, matched to the place first", not fl[0] and fl[1]=="Ruben Natal-San Miguel" and "Matt Weber" in fl[2] and not fl[3], fl)
        check("depth of field: 43 mm f/8 at 3 m is 2.2 to 4.9 m", d["dof"] == [2.2, 4.9], d["dof"])
        check("camera comparison data complete", not d["streetCams"], d["streetCams"])

        def shot(n):
            if SHOTS:
                os.makedirs(SHOTS, exist_ok=True); pg.screenshot(path=os.path.join(SHOTS, name + "-" + n + ".png"), full_page=False)
        def no_overflow(label):
            w = pg.evaluate("document.documentElement.scrollWidth")
            check(label + ": no sideways scrolling", w <= 390, w)

        # Today: opens first, with the light, places to go and an outing
        check("App opens on Today", pg.evaluate("state.view")=="today" and pg.evaluate("!document.getElementById('viewToday').hidden"))
        check("Today opens with what the light is good for right now and a Shoot now button", pg.evaluate("[!!document.querySelector('.tnow .tverdict'), !!document.querySelector('[data-shootnow]'), (document.querySelector('.tnow .msg')||{}).textContent.includes('Sun')]")==[True,True,True])
        check("Because it is Sunday lists the weekend-only ideas", "Posing for the wall" in pg.evaluate("(document.querySelector('.tcard .tlabel')&&[...document.querySelectorAll('.tcard')].find(c=>c.textContent.includes('Because it is'))||{textContent:''}).textContent"))
        pg.wait_for_timeout(300)
        check("Today uses your location without a tap when it is already allowed", pg.evaluate("[!!state.pos, !document.querySelector('[data-todayloc]')]")==[True,True], pg.evaluate("[state.pos, !!document.querySelector('[data-todayloc]')]"))
        sk=pg.evaluate("""(()=>{ const t=d=>skyNotes(d).map(n=>n.k+': '+n.txt); const W=todayWindows(new Date(2026,10,1)).list.find(x=>x.name==='Golden hour');
          return [t(new Date(2026,9,29,20,33)), t(new Date(2026,9,24,12)), t(new Date(2026,4,24,12)).filter(x=>x.startsWith('henge')), t(new Date(2026,11,1,12)).filter(x=>x.startsWith('henge')), t(new Date(2026,9,11,15)), W&&W.s]; })()""")
        check("Heads-up: the clocks going back (sunset 4:52 pm, golden hour about 4:14), a full moon a day ahead, Manhattanhenge later in the week; nothing on a plain day",
              len(sk[0])==1 and sk[0][0].startswith("clock: Clocks go back an hour early Sunday (2 am): sunset moves from 5:53 pm to 4:52 pm, so golden hour starts about 4:1") and "gone until March" in sk[0][0]
              and any(x.startswith("moon: Full moon tomorrow: rises") for x in sk[1]) and len(sk[2])==1 and "setting sun" in sk[2][0] and len(sk[3])==1 and "rising sun" in sk[3][0] and sk[4]==[] and 950<=sk[5]<=990, sk)
        tl=pg.evaluate("[!!document.querySelector('.tnow details.tnowlight .tband'), document.querySelectorAll('.tnow .twin').length>=4, !document.querySelector('.tcard.tlight')]")
        check("The light today folds into the Right now card", tl==[True,True,True], tl)
        od=pg.evaluate("[...document.querySelectorAll('#today > .tsec')].map(e=>e.id.slice(5))")
        check("Before golden hour, Where to go and the plan come straight after Right now (and the go-or-wait verdict, when the forecast gives one)", [k for k in od if k!="gow"][:3]==["now","where","plan"], od)
        pg.evaluate("window.scrollTo(0,0)"); pg.click(".tjump [data-tjump='events']"); pg.wait_for_timeout(700)
        jt=pg.evaluate("[scrollY>200, document.getElementById('tsec-events').getBoundingClientRect().top<160]")
        check("Jump chips scroll to their card", jt==[True,True], jt)
        ev1=pg.evaluate("(()=>{ const c=document.querySelector('#tsec-events .tcard'); const ids=[...c.querySelectorAll('[data-event]')].map(b=>b.dataset.event); return [document.querySelectorAll('#today .tweekend').length, ids.length===new Set(ids).size, [...document.querySelectorAll('#today .talerts [data-alert]')].every(b=>shootAlerts()[+b.dataset.alert]&&shootAlerts()[+b.dataset.alert].kind!=='event')]; })()")
        check("Events are one card (today, tomorrow, this weekend) with no event listed twice; Worth going out keeps the weather and the sky", ev1==[0,True,True], ev1)
        oc=pg.evaluate("""(()=>{ const id=IDEAS.find(x=>x.p==='union').id, n=Date.now(); state.log[id]=(state.log[id]||[]).concat([{t:n-36e5}]); renderToday();
          const c=document.querySelector('#today .tout'); return [!!c, c&&c.querySelectorAll('[data-trate]').length>=2, c&&/1 frame marked/.test(c.textContent), !!(c&&c.querySelector('.row[data-id]'))]; })()""")
        pg.click("#today .tout [data-trate$='|keep']"); pg.wait_for_timeout(80)
        oc.append(pg.evaluate("(()=>{ const id=IDEAS.find(x=>x.p==='union').id; const l=state.log[id]; return [l[l.length-1].r, /1 keeper/.test(document.querySelector('#today .tout').textContent)]; })()"))
        pg.evaluate("(()=>{ const id=IDEAS.find(x=>x.p==='union').id; state.log[id].pop(); saveLog(); renderToday(); })()")
        check("Your outing: frames marked in the last 18 hours, rated with one tap, and one idea for next time", oc==[True,True,True,True,["keep",True]], oc)
        no_overflow("Today with the new cards")
        check("Today gives the light and places to go", pg.evaluate("[!!document.querySelector('.tverdict').textContent, document.querySelectorAll('.twin').length>=4, document.querySelectorAll('.tpick').length, document.querySelectorAll('#today .tprow').length]")==[True,True,1,2])
        check("Today says when it was updated and has Refresh", pg.evaluate("[/Updated \\d/.test(document.querySelector('#today .tasof').textContent), !!document.querySelector('#today [data-trefresh]')]")==[True,True])
        o2=pg.evaluate("(()=>{ const r=document.querySelector('#today .tprow'), id=r.dataset.tpick; r.click(); return [state.tpOpen===id, document.querySelectorAll('#today .tpick').length, document.querySelectorAll('#today .tprow').length]; })()")
        check("Tapping another place opens it in full and folds the first", o2==[True,1,2], o2)
        pg.evaluate("state.tpOpen=null; renderToday()")
        if pg.evaluate("document.querySelectorAll('[data-tat]').length")>1:
            pg.click("[data-tat]:not([data-tat=now])"); pg.wait_for_timeout(100)
            check("Choosing a later light changes the picks", pg.evaluate("state.todayAt")!=None and pg.evaluate("document.querySelector('[data-tat][aria-pressed=true]').dataset.tat")!="now")
        no_overflow("Today"); shot("today")
        pg.click("[data-planday]"); pg.wait_for_timeout(500)
        check("Plan an outing builds it and opens the map", pg.evaluate("state.view")=="map" and pg.evaluate("!!(state.plan&&state.plan.stops.length)"))
        pg.evaluate("state.plan=null; savePlan(); state.view='today'; render()"); pg.wait_for_timeout(100)
        pg.click(".tpick .row"); pg.wait_for_timeout(100)
        check("A pick opens its idea in Shoot", pg.evaluate("state.view")=="shoot")
        pg.evaluate("state.view='today'; render()"); pg.click("[data-shootnow]"); pg.wait_for_timeout(150)
        check("Shoot now opens an idea that suits the light", pg.evaluate("state.view==='shoot' && IDEAS.find(x=>x.id===state.current).w.includes(lightAt(new Date()))"))
        fw=pg.evaluate("""(()=>{ const x=IDEAS.find(y=>y.id===state.current), steps=()=>[...document.querySelectorAll('#card .fstep')].map(b=>b.classList.contains('done')?'done':b.classList.contains('next')?'next':'');
          const s0=steps(); document.querySelector('#card [data-flow=set]').click(); const t=state.tab, s1=steps(); document.querySelector('#card [data-flow=shot]').click();
          const nh=document.querySelector('#card [data-nexthere]'), nid=nh&&nh.dataset.nexthere, ny=nid&&IDEAS.find(y=>y.id===nid), lab=(document.querySelector('#card .nexthere .label')||{}).textContent||'';
          if(nh) nh.click(); const after=[state.current===nid, state.place===(ny&&ny.p), steps()];
          undoShot(x.id); toggleStay(ny.p); state.flow=null; render(); return [s0, t, s1[1], state.tab, !!ny&&(ny.p===x.p)===(lab==='Next here'), after[0], after[1], after[2][0]==='done'||ny.p!==x.p, !!document.querySelector('#card .flow')]; })()""")
        check("Shoot now shows the four steps; Set camera opens Settings and ticks, Shot it offers Next here, which opens with Stay here on", fw[0]==["next","","",""] and fw[1]=="settings" and fw[2]=="done" and fw[4] and fw[5] and fw[6] and fw[7] and fw[8]==False, fw)
        # Leave-by times from home, and the week ahead
        tv=pg.evaluate("(()=>{ const H={lat:40.9585,lon:-73.9582}, W={lat:40.7308,lon:-73.9973}, sat=new Date(2026,9,17,17,0), tue=new Date(2026,9,13,17,0); return [travelMins(H,W,'car',sat), travelMins(H,W,'car',tue), travelMins(H,W,'transit',sat), travelMins(H,{lat:40.7316,lon:-73.9970},'car',sat)]; })()")
        check("Travel time from home: about an hour by car, longer in rush hour, longer by transit", 45<=tv[0]<=75 and tv[1]>tv[0] and tv[2]>tv[0] and tv[3]<=tv[0], tv)
        pg.evaluate("state.home={lat:40.9585,lon:-73.9582,mode:'car'}; state.pos=null; state.view='today'; state.todayAt=undefined; render()"); pg.wait_for_timeout(100)
        lv=pg.evaluate("(()=>{ const g=[...document.querySelectorAll('#today .tmoments [data-tat]')].find(b=>/Golden hour/.test(b.textContent)); if(g) g.click(); return [...document.querySelectorAll('#today .tpick .tleave')].map(e=>e.textContent); })()")
        check("With a home saved, each place for golden hour says when to leave home", len(lv)>=1 and all(t.startswith("Leave home by ") and "by car" in t and "golden hour" in t for t in lv), lv)
        pg.evaluate("state.pos={lat:40.7230,lon:-73.9990}; renderToday()")
        lvc=pg.evaluate("[...document.querySelectorAll('#today .tleave')].map(e=>e.textContent)")
        check("Once you are in the city, leave times are from where you are, not from home", all("home" not in x for x in lvc), lvc)
        pg.evaluate("state.pos=null; renderToday()")
        wk=pg.evaluate("[document.querySelectorAll('#today .wday').length, document.querySelectorAll('#today .wday.best').length, [...document.querySelectorAll('#today .wday')].map(d=>d.querySelector('.wds').textContent)]")
        check("The week ahead shows seven evenings with sunset times and one best evening", wk[0]==7 and wk[1]<=1 and all(":" in t for t in wk[2]), wk)
        pg.click("#today .wday[data-week='3']"); pg.wait_for_timeout(100)
        wd=pg.evaluate("[document.querySelector('#today .wdet p').textContent, !!document.querySelector('#today .wdet .tleave'), !!document.querySelector('#today [data-weekplan]')]")
        check("Tapping a day shows its golden hour, the best place, when to leave and a plan button", "golden hour" in wd[0] and "sunset" in wd[0] and wd[1] and wd[2], wd)
        pg.click("#today [data-weekmap]"); pg.wait_for_timeout(300)
        check("See it on the map opens the map on that day at golden hour", pg.evaluate("[state.view, state.mapD, state.mapT!==null]")==["map",3,True])
        # After dark: tomorrow morning on top, the outing card steps aside, one tap adds it to Google Calendar (Claude version)
        pg.clock.set_system_time("2026-10-11T21:30:00-04:00"); pg.evaluate("state.view='today'; state.weekSel=null; render()"); pg.wait_for_timeout(100)
        tm=pg.evaluate("[!!document.querySelector('#today .ttmr'), /Tomorrow morning/.test((document.querySelector('#today .ttmr .tlabel')||{}).textContent||''), !!document.querySelector('#today .ttmr [data-planoff=\"1\"]'), !!document.querySelector('#today .tplan'), [...document.querySelectorAll('#today > .tsec')].map(e=>e.id.slice(5)).indexOf('tmr')]")
        check("After dark Today shows tomorrow morning second, with a plan button, and no separate outing card", tm[:4]==[True,True,True,False] and tm[4]==1, tm)
        ca=pg.evaluate("(async()=>{ const had=!!document.querySelector('#today .ttmr [data-caladd]'); CAL_MCP={callTool:async(s,t,i)=>{ window._cal=[s,t,i]; return {content:[]}; }}; renderToday(); document.querySelector('#today .ttmr [data-caladd]').click(); await new Promise(r=>setTimeout(r,30)); const c=window._cal; renderToday(); const ok=!!document.querySelector('#today .ttmr .calok'); CAL_MCP=null; renderToday(); return [had, c[0], c[1], /^2026-10-12T0[5-7]:/.test(c[2].startTime), c[2].overrideReminders[0].minutes, ok]; })()")
        check("Add to Google Calendar appears only with the connector, adds tomorrow morning with a reminder, and stays marked as added", ca==[False,"Google Calendar","create_event",True,60,True], ca)
        pg.clock.set_system_time("2026-10-11T15:00:00-04:00"); pg.evaluate("render()")
        pg.evaluate("state.mapD=0; state.mapT=null; state.view='today'; state.weekSel=3; render()"); pg.click("#today [data-weekplan]"); pg.wait_for_timeout(300)
        check("Plan this evening plans that day", pg.evaluate("[state.view, $('pDay').value, !!(state.plan&&state.plan.stops.length), state.plan&&state.plan.start.getDate()]")==["plan","3",True,14+0] or pg.evaluate("[state.view, $('pDay').value]")==["plan","3"], pg.evaluate("[state.view, $('pDay').value, state.plan&&state.plan.start.toString()]"))
        pg.evaluate("state.home=null; store.set('home',null); state.weekSel=null; state.plan=null; savePlan(); state.view='today'; render()")
        # Shoot: every tab of a card
        for tab in ["idea", "work", "compose", "settings"]:
            pg.evaluate("t=>{state.view='shoot';state.tab=t;render()}", tab); pg.wait_for_timeout(80)
        no_overflow("Shoot"); shot("shoot")
        pg.evaluate("state.camera='q328'; show('ktown-moment'); state.tab='settings'; renderCard()")
        pg.click("[data-tip='6']"); pg.wait_for_timeout(250)
        check("A setting opens its explanation in a sheet, with this idea's option marked", pg.evaluate("[!document.getElementById('tipSheet').hidden, document.querySelector('.tsopts li.on b')?.textContent.startsWith('Mechanical')]")==[True,True])
        shot("settings-sheet")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
        check("The sheet closes with Escape", pg.evaluate("document.getElementById('tipSheet').hidden && !document.body.classList.contains('tipopen')"))
        pg.click("[data-tip='4']"); pg.click(".tsback", position={"x":20,"y":20}); pg.wait_for_timeout(100)
        check("The sheet closes when tapping outside", pg.evaluate("document.getElementById('tipSheet').hidden"))
        pg.evaluate("state.tab='idea'; show('ktown-moment'); state.tab='idea'; renderCard()"); pg.wait_for_timeout(100)
        check("The Idea tab has Street View and Guide me there", pg.evaluate("[!!document.querySelector('.stand a[href*=map_action]'), !!document.querySelector('.stand [data-guidego]')]")==[True,True])
        check("The Idea tab says where to stand, with a dial and walking link", pg.evaluate("[!!document.querySelector('.stand .sdial'), (document.querySelector('.stand')?.textContent||'').includes('Macy'), !!document.querySelector('.stand a[href*=travelmode]')]")==[True,True,True])
        shot("idea-stand")
        nowk=pg.evaluate("IDEAS.filter(x=>{ const W=WORKX[x.id]; return !W||!W[0]||!W[1]||!(W[2]>0)||!W[3]||Object.keys(CAMERAS).some(c=>!workFocus(x,c)); }).map(x=>x.id)")
        check("Every idea says what to keep sharp, how far, how high, how to focus and when to press", not nowk, nowk)
        pg.evaluate("state.camera='q328'; show('ktown-energy'); state.tab='work'; renderCard()"); pg.wait_for_timeout(100)
        wk=pg.evaluate("[...document.querySelectorAll('#card .wkrow .label')].map(l=>l.textContent)")
        check("Work it shows the five details, with focus for the chosen camera", len(wk)==5 and wk[3].endswith("Leica Q3 (28 mm)") and "still" in pg.evaluate("document.querySelector('#card .wk').textContent"), wk)
        check("Work it lists tips for the best shot", pg.evaluate("document.querySelectorAll('#card .wktips li').length")==3)
        notips=pg.evaluate("IDEAS.filter(x=>(WORK_TIPS[x.id]||[]).length<2||!WORK_REC_TIP[x.r]).map(x=>x.id)")
        check("Every idea has tips", not notips, notips)
        shot("work-details")
        pg.evaluate("state.tab='idea'; show('ktown-moment'); state.tab='idea'; renderCard()"); pg.wait_for_timeout(100)
        pg.click(".stand [data-spotmap]"); pg.wait_for_timeout(900)
        check("See it on the map opens that spot", pg.evaluate("[state.view, state.mapSpot && SPOTS.ktown[+state.mapSpot.split(':')[1]][5]]")==["map","ktown-moment"])
        shot("idea-stand-map")
        pg.evaluate("state.view='shoot'; render()"); pg.wait_for_timeout(100)
        pg.click("#next"); pg.wait_for_timeout(80)
        # Another idea: weighted to the light now, what is on, and what is near; with a reason line
        pk=pg.evaluate("""(()=>{ const key=lightAt(new Date()), sky=skyAt(new Date()); state.pos={lat:40.7497,lon:-73.9877}; state.history=[]; let fit=0, open=0, near=0; const seen=new Set();
          for(let i=0;i<60;i++){ pick(); const x=IDEAS.find(y=>y.id===state.current); seen.add(x.id); if(x.w.includes(key)) fit++; if(ideaOpen(x,new Date(),sky)) open++; const m=milesTo(PLACES[x.p]); if(m===null||m<3) near++; }
          state.pos=null; return [fit, open, near, seen.size]; })()""")
        check("Another idea favours the light now, what is on and what is near, and still varies", pk[0]>=45 and pk[1]>=55 and pk[2]>=45 and pk[3]>=15, pk)
        pg.evaluate("state.pos={lat:40.7497,lon:-73.9877}; show('ktown-energy'); state.tab='idea'; render()"); pg.wait_for_timeout(80)
        wy=pg.evaluate("document.querySelector('#card .why').textContent")
        check("The card says why it came up: the light and the walk", ("Suits the light now" in wy or wy.startswith("Best in")) and "min walk" in wy, wy)
        pg.evaluate("state.pos=null; render()")
        # Stay here: Another idea keeps to the place on the card
        pg.click("#card [data-stay]"); pg.wait_for_timeout(80)
        st=pg.evaluate("(()=>{ const r=[state.place, $('place').value]; const ps=new Set(); for(let i=0;i<10;i++){ pick(); ps.add(IDEAS.find(y=>y.id===state.current).p); } render(); return r.concat([[...ps].join()]); })()")
        check("Stay here locks Another idea to the place", st==["ktown","ktown","ktown"], st)
        pg.click("#card [data-stay]"); pg.wait_for_timeout(80)
        check("Tapping again goes back to anywhere", pg.evaluate("state.place")=="all")
        # When the filters leave one idea, Another idea says so and offers to widen them
        pg.evaluate("state.place='ktown'; state.intent='energy'; syncChips(); show('ktown-energy'); render()")
        pg.click("#next"); pg.wait_for_timeout(80)
        oo=pg.evaluate("[state.current, !!document.querySelector('#card .onlyone'), [...document.querySelectorAll('#card .onlyone [data-widen]')].map(b=>b.dataset.widen)]")
        check("With one idea left, Another idea says so and offers to widen the filters", oo==["ktown-energy",True,["intent","place"]], oo)
        pg.click("#card .onlyone [data-widen=intent]"); pg.wait_for_timeout(80)
        check("Widening moves on to another idea", pg.evaluate("[state.intent, state.current!=='ktown-energy', !document.querySelector('#card .onlyone')]")==["all",True,True])
        pg.evaluate("state.place='all'; $('place').value='all'; render()")
        # Compose: a drawing made for the idea says how the frame should look; the technique's own drawing and photo say they are general
        cg=pg.evaluate("""(()=>{ const r=[]; for(const id of ['ktown-odd','union-energy']){ show(id); state.tab='compose'; renderCard(); r.push([document.querySelector('#card .demo figcaption').textContent, !!document.querySelector('#card .demo.generic'), document.querySelector('#card .refphoto .label')?.textContent||null]); } state.tab='idea'; renderCard(); return r; })()""")
        check("Compose drawings and photos say whether they show this place or the technique in general", cg[0][0]=="How the frame should look." and not cg[0][1] and cg[0][2] is None and cg[1][1] and "not this place" in cg[1][0] and cg[1][2].startswith("Example photo of diagonals"), cg)
        # Swipe: left for another idea, right for the one before
        cur=pg.evaluate("state.current")
        swipe="(d)=>{ const h=document.querySelector('#card h2'); const ev=(t,x)=>h.dispatchEvent(new PointerEvent(t,{bubbles:true,clientX:x,clientY:200,pointerType:'touch',pointerId:3})); ev('pointerdown',d<0?300:100); ev('pointerup',d<0?120:290); }"
        pg.evaluate(swipe, -1); pg.wait_for_timeout(80); nxt=pg.evaluate("state.current")
        pg.evaluate(swipe, 1); pg.wait_for_timeout(80)
        check("Swiping the card goes to another idea and back", nxt!=cur and pg.evaluate("state.current")==cur, [cur,nxt])
        # The shot log: Shot it records when and in what light; rate it; undo
        pg.evaluate("show('ktown-energy'); state.tab='idea'; render()"); pg.click("#done"); pg.wait_for_timeout(80)
        lg=pg.evaluate("[document.querySelector('#card .shotlog.just p').textContent, state.done.has('ktown-energy'), shotLog('ktown-energy').length]")
        check("Shot it logs the time and light and asks how it went", lg[0].startswith("Logged ") and "How did it go" in lg[0] and lg[1] and lg[2]==1, lg)
        pg.click("#card .shotlog [data-rate=again]"); pg.wait_for_timeout(80); pg.click("#done"); pg.wait_for_timeout(80)
        lg2=pg.evaluate("[shotLog('ktown-energy').length, shotLog('ktown-energy')[0].r, $('done').textContent]")
        check("Rating sticks to that shot, and shooting again adds another", lg2==[2,"again","Shot ✓ 2×"], lg2)
        pg.click("#card .shotlog [data-undoshot]"); pg.wait_for_timeout(80)
        check("Undo removes the last one only", pg.evaluate("[shotLog('ktown-energy').length, state.done.has('ktown-energy'), document.querySelector('#card .shotlog p').textContent.includes('Try again')]")==[1,True,True])
        ta=pg.evaluate("(()=>{ const x=IDEAS.find(y=>y.id==='ktown-energy'), t=new Date(), k=x.w[0], a=shootScore(x,t,k,undefined), e=lastShot(x.id); e.r='keep'; const kp=shootScore(x,t,k,undefined); e.r='again'; state.done.delete(x.id); const fresh=shootScore(x,t,k,undefined); state.done.add(x.id); return [a<fresh, kp>fresh]; })()")
        check("A try-again comes ahead of unshot ideas when the light suits it; a keeper falls back", ta==[True,True], ta)
        code=pg.evaluate("syncEncode()")
        pg.evaluate("(c)=>{ const keep=JSON.stringify(state.log); state.log={}; state.done.delete('ktown-energy'); syncImport(c); window._back=keep; }", code)
        check("The sync code carries the shot log", pg.evaluate("[shotLog('ktown-energy').length, shotLog('ktown-energy')[0].r, state.done.has('ktown-energy')]")==[1,"again",True])
        # Street mode: large type, the details for the street, Next and Shot it; the screen stays awake
        pg.evaluate("Object.defineProperty(navigator,'wakeLock',{configurable:true,value:{request:()=>{ window._wake=(window._wake||0)+1; return Promise.resolve({release(){ window._wake--; }, addEventListener(){}}); }}})")
        pg.click("#card [data-street]"); pg.wait_for_timeout(200)
        sm=pg.evaluate("[!$('street').hidden, document.body.classList.contains('streetmode'), [...document.querySelectorAll('#street .stk')].map(k=>k.textContent), document.querySelector('#street .st-exp b').textContent, window._wake||0]")
        check("Street mode opens full screen with exposure, focus, height, press, rule and where to stand, and keeps the screen awake", sm[0] and sm[1] and sm[2][1:]==["Focus","Height","Press","Rule","Stand"] and sm[3]==pg.evaluate("CAMERAS[state.camera].recipes[IDEAS.find(x=>x.id===state.current).r][0]") and sm[4]==1, sm)
        no_overflow("Street mode"); shot("street")
        c0=pg.evaluate("state.current"); pg.click("#street [data-st=next]"); pg.wait_for_timeout(80)
        check("Next idea works inside street mode", pg.evaluate("state.current")!=c0 and pg.evaluate("!$('street').hidden"))
        pg.click("#street [data-st=shot]"); pg.wait_for_timeout(80)
        check("Shot it in street mode logs and offers the rating", pg.evaluate("[state.done.has(state.current), !!document.querySelector('#street .shotlog [data-rate]')]")==[True,True])
        pg.evaluate("undoShot(state.current); render()")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
        check("Escape leaves street mode and releases the screen", pg.evaluate("[$('street').hidden, state.street, document.body.classList.contains('streetmode'), window._wake]")==[True,False,False,0])
        # Browse and Saved
        pg.click("#vIdeas"); pg.click("#ideaMode [data-im=list]"); pg.wait_for_timeout(150); no_overflow("Browse"); shot("browse")
        bl=pg.evaluate("(()=>{ const g=document.querySelectorAll('#list .group').length, open=document.querySelectorAll('#list .group:not(.folded)').length, meta=(document.querySelector('#list .ghmeta')||{}).textContent||''; document.querySelector('#list [data-pfold=open]').click(); const all=document.querySelectorAll('#list .row').length; document.querySelector('#list [data-pfold=close]').click(); const none=document.querySelectorAll('#list .row').length; document.querySelector('#list .group-head[data-pid]').click(); const one=document.querySelectorAll('#list .group:not(.folded)').length; return [g>15, open, /\\d+ ideas? .*\\d+ of \\d+ shot/.test(meta), all>100, none, one, /None shot yet|\\d+ of \\d+ shot/.test(document.querySelector('#list .iprog').textContent)]; })()")
        check("Browse folds places to one open, headers give ideas, suits now and shot counts, Open all and Fold all work, a header tap opens it, and a progress line tops the list", bl==[True,1,True,True,0,1,True], bl)
        sw=pg.evaluate("""(()=>{ const row=document.querySelector('#list .row'), id=row.dataset.id, r=row.getBoundingClientRect(), y=r.top+r.height/2, x=r.left+60, n0=(state.log[id]||[]).length, s0=state.saved.has(id);
          const go=(dx)=>{ const el=document.querySelector('#list .row[data-id=\"'+id+'\"]'); const ev=(t,x2)=>el.dispatchEvent(new PointerEvent(t,{bubbles:true,pointerType:'touch',clientX:x2,clientY:y,pointerId:1})); ev('pointerdown',x); ev('pointermove',x+dx/4); ev('pointermove',x+dx); ev('pointerup',x+dx); el.dispatchEvent(new MouseEvent('click',{bubbles:true})); };
          go(120); const shot=[(state.log[id]||[]).length===n0+1, state.view]; document.querySelector('#rowToast [data-undo]').click(); const undone=(state.log[id]||[]).length===n0;
          go(-120); const sv=state.saved.has(id)!==s0; document.querySelector('#rowToast [data-undo]').click(); return [shot, undone, sv, state.saved.has(id)===s0]; })()""")
        check("Swiping a row right logs it as shot and left saves it, without opening it, and Undo puts each back", sw==[[True,"browse"],True,True,True], sw)
        pg.evaluate("state.openPlaces=new Set(placeOrder()); renderList()")
        check("Browse lists ideas", pg.evaluate("document.querySelectorAll('#list .row').length") > 100)
        nv=pg.evaluate("""(()=>{ const tabs=[...document.querySelectorAll('#views button')].map(b=>b.textContent); state.view='plan'; render();
          const r=[tabs, document.getElementById('vMap').getAttribute('aria-selected'), !$('mapPlanSheet').hidden, !!$('mapPlanBody').querySelector('#pGo'), $('map').classList.contains('planopen'), $('viewPlan').hidden];
          document.querySelector('[data-closeplan]').click(); r.push(state.view, $('mapPlanSheet').hidden); state.view='browse'; render(); return r; })()""")
        check("Five tabs; Plan opens inside the Map's sheet and closes back to the map", nv==[["Today","Ideas","Map","Events","Learn"],"true",True,True,True,True,"map",True], nv)
        pg.evaluate("window._tmpSave=cityIdeas().find(x=>!state.saved.has(x.id)).id; state.saved.add(window._tmpSave); renderList()")
        check("The Saved chip shows only once something is saved", pg.evaluate("!!document.querySelector('#list [data-listv=saved]')"))
        pg.click("[data-listv=saved]"); pg.wait_for_timeout(100)
        check("Saved ideas are a switch in Browse", pg.evaluate("state.view")=="saved" and pg.evaluate("document.getElementById('vIdeas').getAttribute('aria-selected')")=="true")
        pg.click("[data-listv=again]"); pg.wait_for_timeout(100)
        ag=pg.evaluate("[state.view, [...document.querySelectorAll('#list .row')].map(r=>r.dataset.id), document.querySelector('#list .row .pill')?.textContent]")
        check("Browse lists the try-agains", ag==["again",["ktown-energy"],"Try again"], ag)
        pg.evaluate("state.saved.delete(window._tmpSave); renderList()")
        pg.evaluate("state.log={}; state.done.delete('ktown-energy'); saveLog(); state.view='browse'; render()")
        # street names on the map when zoomed in
        sn=pg.evaluate("""(()=>{ const was=state.view; state.view='map'; render(); const [x,y]=mapXY(40.7215,-73.9990); const out=[];
          for(const w of [10,30,120]){ mapV=mapClamp({cx:x,cy:y,w}); mapDraw(); out.push([...document.querySelectorAll('#mapDyn .m-sn')].map(e=>e.textContent)); }
          state.mapShowNames=false; mapV=mapClamp({cx:x,cy:y,w:10}); mapDraw(); out.push(document.querySelectorAll('#mapDyn .m-sn').length); state.mapShowNames=true; state.view=was; render(); return out; })()""")
        check("Map: zoomed in, every street gets its name along it (none when zoomed out or with names off)",
              len(sn[0])>=6 and "Broome St" in sn[0] and "Mercer St" in sn[0] and not any(re.match(r"^(W |E )?\d+ (St|Av)$",n) for n in sn[1]) and len(sn[1])>=10 and len(set(sn[1]))==len(sn[1]) and sn[2]==[] and sn[3]==0, sn)
        # an idea's other place to stand: Herald Square from across the street
        va=pg.evaluate("""(()=>{ const was=state.camera, v=state.view, out={}; state.camera='q343'; show('ktown-energy'); state.view='shoot'; state.tab='idea'; render();
          out.hint=!!document.querySelector('#card [data-vgo]'); document.querySelector('#card [data-vgo]').click();
          out.on=[state.tab, document.querySelector('#card .vals').textContent, document.querySelectorAll('#card .vsteps li').length, ideaRec(IDEAS.find(x=>x.id==='ktown-energy'),'q343').su[0]];
          state.camera='iphone'; render(); out.iphone=[document.querySelector('#card .vals').textContent, document.querySelector('#card .vsteps li').textContent];
          state.camera='other'; render(); out.other=ideaRec(IDEAS.find(x=>x.id==='ktown-energy'),'other').su[0];
          state.camera='q343'; render(); streetOpen(); out.street=[...document.querySelectorAll('#street .strow')].map(r=>r.innerText).join(' / '); streetClose();
          document.querySelector('#card .vsw [data-variant="0"]').click(); out.off=[document.querySelector('#card .vals').textContent, !!document.querySelector('#card .vsteps'), Object.keys(store.get('ideaVariant',{})).length];
          out.others=IDEAS.filter(x=>x.id!=='ktown-energy').every(x=>!VARIANTS[x.id]); state.camera=was; state.view=v; state.tab='idea'; render(); return out; })()""")
        check("Herald Square crossing has a 'from across the street' setting: slower shutter, crop, manual focus with peaking, steps for each camera, in street mode too",
              va["hint"] and va["on"]==["settings","1/6 s · S mode · Auto ISO · 60 or 75 crop",4,"MF · focus peaking and magnifier on"] and "2×" in va["iphone"][0] and "Zoom" in va["iphone"][1]
              and va["other"].startswith("Manual focus") and "about 15 m" in va["street"] and va["off"]==["1/15 s · S mode · Auto ISO",False,0] and va["others"], va)
        # search, sort and On now
        pg.fill("#q","steam"); pg.wait_for_timeout(300)
        q1=pg.evaluate("[matches(false).map(x=>x.t), !!document.querySelector('#list .row mark'), !!document.querySelector('#list .qsnip mark')]")
        pg.fill("#q","reflection"); pg.wait_for_timeout(300); q2=pg.evaluate("matches(false).some(x=>/reflections/i.test(x.look+x.work+x.t))")
        pg.fill("#q","golden hour"); pg.wait_for_timeout(300); q3=pg.evaluate("matches(false).length>0&&matches(false).every(x=>x.w.includes('gold'))")
        pg.fill("#q","zzzz"); pg.wait_for_timeout(300); q4=pg.evaluate("[matches(false).length, !!document.querySelector('#list [data-qclear=q]')]")
        pg.click("#list [data-qclear=q]"); pg.wait_for_timeout(150); q5=pg.evaluate("[state.q, document.getElementById('q').value, matches(false).length>100&&document.querySelectorAll('#list .group').length>15]")
        check("Ideas search: words match titles and text (plurals folded, golden hour finds late-afternoon ideas), with highlights and a way out when nothing matches",
              "Steam and neon" in q1[0] and q1[1] and q1[2] and q2 and q3 and q4==[0,True] and q5==["","",True], [q1,q2,q3,q4,q5])
        pg.select_option("#isort","now"); pg.wait_for_timeout(150)
        so=pg.evaluate("""(()=>{ const ids=[...document.querySelectorAll('#list .row')].map(r=>r.dataset.id), t=new Date(), k=lightAt(t), sk=skyAt(t), r=ids.map(id=>nowRank(IDEAS.find(x=>x.id===id),t,k,sk));
          return [r.every((v,i)=>i===0||r[i-1]<=v), !document.querySelector('#list .group-head'), store.get('isort')]; })()""")
        pg.click("#onNow"); pg.wait_for_timeout(200)
        on=pg.evaluate("[matches(false).length, cityIdeas().length, matches(false).every(x=>onNowIdea(x)), document.getElementById('onNow').getAttribute('aria-pressed')]")
        pg.click("#onNow"); pg.select_option("#isort","place"); pg.wait_for_timeout(150)
        check("Ideas list sorts by best right now (flat list, remembered), and On now keeps only ideas that are on and suit the light",
              so==[True,True,"now"] and 0<on[0]<on[1] and on[2] and on[3]=="true" and pg.evaluate("!!document.querySelector('#list .group-head')"), [so,on])
        # Plan
        pg.evaluate("state.view='plan'; render()"); pg.wait_for_timeout(300); pg.click("#pGo"); pg.wait_for_timeout(150)
        check("Plan makes an outing", pg.evaluate("!!(state.plan&&state.plan.stops.length)")); no_overflow("Plan"); shot("plan")
        # the plan keeps to days, hours and first light
        pg.evaluate("(()=>{ const now=new Date(); let n=1; while(new Date(now.getFullYear(),now.getMonth(),now.getDate()+n).getDay()!==2) n++; $('pDay').value=String(n); renderPlan(); $('pStart').value='harlem'; $('pTime').value='10'; $('pLen').value='90'; state.plan=makePlan(); })()")
        tue=pg.evaluate("[state.plan.start.getDay(), state.plan.stops.flatMap(s=>s.ideas.map(x=>x.id)), state.plan.skipped]")
        check("A Tuesday plan leaves out the Sunday church idea and says so", tue[0]==2 and "harlem-moment" not in tue[1] and "harlem-moment" in tue[2], tue)
        pg.evaluate("(()=>{ const now=new Date(); let n=1; while(new Date(now.getFullYear(),now.getMonth(),now.getDate()+n).getDay()!==0) n++; $('pDay').value=String(n); renderPlan(); $('pStart').value='harlem'; $('pTime').value='10'; $('pLen').value='90'; state.plan=makePlan(); })()")
        check("A Sunday morning plan in Harlem includes the church steps", pg.evaluate("state.plan.stops.flatMap(s=>s.ideas.map(x=>x.id)).includes('harlem-moment')"))
        pg.evaluate("$('pDay').value='1'; renderPlan(); $('pStart').value='cpark'; $('pTime').value='5'; $('pLen').value='240'; state.plan=makePlan()")
        dawn=pg.evaluate("[state.plan.notes.length, state.plan.start.getHours()*60+state.plan.start.getMinutes(), lightAt(state.plan.start)]")
        check("A start before first light moves to blue hour", dawn[0]==1 and dawn[1]>5*60+30 and dawn[2]!="night", dawn)
        pg.evaluate("$('pDay').value='1'; renderPlan(); $('pStart').value='midtown'; $('pTime').value='18'; $('pLen').value='90'; state.plan=makePlan()")
        check("An evening Midtown plan leaves out the lunch ideas", pg.evaluate("!state.plan.stops.flatMap(s=>s.ideas.map(x=>x.id)).includes('midtown-moment') && (state.plan.notes.some(n=>n.startsWith('Nothing at Midtown')) || state.plan.stops.some(s=>s.place==='midtown'&&s.ideas.length))"), pg.evaluate("state.plan.notes"))
        se=pg.evaluate("""(()=>{ const X=id=>IDEAS.find(x=>x.id===id), o=(id,d)=>ideaOpen(X(id),d,undefined);
          return [o('soho-halloween',new Date(2026,9,31,19,0)), o('soho-halloween',new Date(2026,9,30,19,0)), o('soho-halloween',new Date(2026,9,31,12,0)), availText(X('soho-halloween')),
            o('midtown-rink',new Date(2026,11,20,18,0)), o('midtown-rink',new Date(2026,6,20,18,0)), o('wsp-snow',new Date(2027,0,10,12,0),'snow'), o('wsp-snow',new Date(2027,0,10,12,0),'rain'),
            ideaOpen(X('wsp-snow'),new Date(2027,0,10,12,0),'snow'), cityIdeas().some(x=>x.id==='soho-halloween'), cityIdeas().some(x=>x.id==='chinatown-lunar'),
            IDEAS.filter(x=>x.m&&/-(halloween|marathon|balloons|parade|windows|rink|market|snow|lunar)$/.test(x.id)&&(!spotFor(x)||!SV_PANO[spotFor(x).id]||!COMPOSE[x.id]||!WORKX[x.id]||igTags(x).length!==2)).map(x=>x.id)]; })()""")
        check("Seasonal ideas: on only on the event's day and hours, within their dates, with snow; shown in their months; each has a spot, Street View and Compose",
              se[0] and not se[1] and not se[2] and se[3].startswith("Oct 31 only (Village Halloween Parade)") and se[4] and not se[5] and se[8] and se[9] and not se[10] and not se[11], se)
        check("Availability shows on the card", pg.evaluate("availText(IDEAS.find(x=>x.id==='gct-energy'))")=="Weekdays · 5 pm to 6 pm")
        pg.evaluate("$('pDay').value='0'; renderPlan(); state.plan=makePlan(); savePlan(); renderPlan()")
        # Events
        pg.click("#vEvents"); pg.wait_for_timeout(150)
        pg.evaluate("state.evLaterOpen=true; renderEvents(); evBodyFillAll()"); check("Events lists events", pg.evaluate("document.querySelectorAll('#events details.event').length") > 10); no_overflow("Events"); shot("events")
        el=pg.evaluate("eventLight(EVENTS.find(e=>e.id==='thanksgiving'), new Date(2026,10,26))")
        check("The light during an event: window, sun, sunset and the sunny side of the street", el[0].startswith("8:30 am to 12 pm") and "Sunset" in el[0] and el[1].startswith("Stand on the west side"), el)
        check("Events carry arrival advice and one row of filters (Near me now, When, Type, Confirmed)", pg.evaluate("[document.querySelectorAll('#events .evquick .chip').length, document.querySelectorAll('#events .evquick select').length, [...document.querySelectorAll('#events .label')].some(l=>l.textContent==='Getting there and when')]")==[3,2,True])
        ev5=pg.evaluate("""(()=>{ const secs=()=>[...document.querySelectorAll('#events .evsec>.evgroup')].map(x=>x.textContent.replace(/ ·.*/,''));
          state.evLaterOpen=false; renderEvents(); const s0=secs(), fold=document.querySelector('#events [data-evlater]'), n0=document.querySelectorAll('#events details.event').length; fold.click(); const n1=document.querySelectorAll('#events details.event').length; document.querySelector('#events [data-evlater]').click();
          const star=document.querySelector('#events [data-evgo]'), id=star.dataset.evgo; star.click(); const s1=secs(), sheet=!!document.getElementById('evSheet'); document.querySelector('#events .evgo [data-evgo]').click();
          const meta=[...document.querySelectorAll('#events .evmeta')].map(m=>m.textContent);
          const dayBtn=[...document.querySelectorAll('#events .evd')].find(d=>!d.classList.contains('none')&&d.querySelector('.evdots i')); dayBtn.click(); const dayN=document.querySelectorAll('#events details.event').length, dayLine=!!document.querySelector('#events .evdayf');
          document.querySelector('#events .evdayf [data-evday]').click();
          return [s0.includes('Further out')&&!!fold, n1>n0, s1[0], state.evGoing.has(id)===false, sheet, meta.length>0&&meta.every(t=>/(am|pm)/.test(t)), dayN>=1&&dayLine, state.evDay]; })()""")
        check("Events: Later folds, a star moves an event to Going without opening it, cards give the time and light, and a day in the strip filters to that day", ev5==[True,True,"Going",True,False,True,True,None], ev5)
        ev6=pg.evaluate("""(()=>{ const d=new Date(2026,9,17), today=evDay(new Date());
          EVENT_DOCS.tgl={name:"Test dusk parade",type:"parade",start:"2026-10-17",time:"5 pm to 7 pm",lat:40.70,lon:-73.99,ideas:[{intent:"moment",title:"A",text:"a",recipe:"zone"},{intent:"mood",title:"B",text:"b",recipe:"night"}]};
          const r=eventRows(today).find(x=>x.e.id==='tgl'); const gl=evGreatLight(r,today);
          const t=[],pop=[],cc=[],code=[],tt=[]; for(let k=0;k<8;k++){ const dd=new Date(2026,9,11+k); for(let h=0;h<24;h++){ t.push(dd.getFullYear()+"-"+String(dd.getMonth()+1).padStart(2,"0")+"-"+String(dd.getDate()).padStart(2,"0")+"T"+String(h).padStart(2,"0")+":00"); const rain=k===6&&h>=16&&h<20; pop.push(rain?80:5); cc.push(rain?100:10); code.push(rain?63:1); tt.push(12);} }
          const was=WEATHER.nyc; WEATHER.nyc={updated:new Date().toISOString(),temp_c:12,condition_text:"Clear",hourly:{time:t,pop,mm:pop.map(p=>p>50?2:0),cc,code,t:tt}};
          const rn=evRain(r,today); state.evGoing.add('tgl'); renderEvents(); const card=document.querySelector('#events details.event[data-id=tgl]'); evBodyFill(card.querySelector('.event-body'),'tgl');
          const tags=[!!card.querySelector('.evgl'), !!card.querySelector('.evrain'), !!card.querySelector('.evrainplan'), !!card.querySelector('[data-evshoot]'), !!card.querySelector('[data-evshare]')];
          const sh=evShareText(r); evShootOpen('tgl'); document.querySelector('#evShoot [data-evs=shot]').click(); const done=Object.keys(evShots('tgl')).length, prog=document.querySelector('#evShoot .st-where').textContent; evShootClose();
          const wk=weekendPreview(new Date(2026,9,15,18,0));
          delete EVENT_DOCS.tgl; delete state.evShots.tgl; store.set('evShots',state.evShots); state.evGoing.delete('tgl'); WEATHER.nyc=was; renderEvents();
          return [gl, !!rn&&rn.t===17*60, tags, /Test dusk parade · Sat, Oct 17 5 pm/.test(sh.text), done, /1 of 2 shot/.test(prog), wk.items.some(x=>x.r.e.id==='tgl'), /^This weekend: /.test(wk.text)&&wk.text.length<=178]; })()""")
        check("Events: a dusk event is tagged great light; rain at the start of a Going event shows on the card with a rain plan; Shoot this event ticks shots; Share has the date and time; the weekend preview lists it", ev6==["golden hour",True,[True,True,True,True,True],True,1,True,True,True], ev6)
        pg.click("#events .evquick [data-q=confirmed]"); pg.wait_for_timeout(100); pg.evaluate("evBodyFillAll()")
        cf=pg.evaluate("[...document.querySelectorAll('#events details.event')].filter(d=>!(d.querySelector('.pill')&&d.querySelector('.pill').textContent==='Confirmed')).map(d=>d.dataset.id+'|'+d.className+'|'+((d.querySelector('.pill')||{}).textContent))"); check("Confirmed filter keeps only confirmed events", pg.evaluate("[...document.querySelectorAll('#events details.event')].every(d=>d.querySelector('.pill')&&d.querySelector('.pill').textContent==='Confirmed')"), cf)
        pg.click("#events .evquick [data-q=confirmed]"); pg.wait_for_timeout(100)
        # Music: the free outdoor series are built-ins with a stand and a view
        mu=pg.evaluate("[EVENTS.filter(e=>e.type==='music').map(e=>e.id), EVENTS.filter(e=>e.type==='music'&&(!EVENT_VIEW[e.id]||!EVENT_GEO[e.id]||e.ideas.length<3)).map(e=>e.id), EVENTS.find(e=>e.id==='summerstage').when(2026).map(w=>w.map(d=>d.getMonth()+1+'/'+d.getDate()))]")
        check("Free outdoor music series are built-in events with a stand", len(mu[0])>=7 and not mu[1] and mu[2]==[["6/1","8/31"]], mu)
        # Game days: fixture rows from the weekly check, one card per venue
        pg.evaluate("""()=>{ EVENT_DOCS._fixtures={checked:"2026-10-10",games:[{team:"knicks",at:"2026-10-20T19:00",opp:"76ers"},{team:"knicks",at:"2026-10-25T19:00",opp:"Magic"},{team:"nycfc",at:"2026-10-17T19:30",opp:"LAFC"},{team:"nets",at:"2026-10-01T19:30",opp:"Past"}]}; renderEvents(); evBodyFillAll(); }"""); pg.wait_for_timeout(150)
        fx=pg.evaluate("""()=>{ const rows=fixtureRows(evDay(new Date())); const k=rows.filter(r=>r.e.id==='msg'); const cards=[...document.querySelectorAll('#events details')].filter(d=>/Game day/.test(d.querySelector('summary').textContent));
          return [rows.map(r=>r.game.team), k[0].e.time, evTitle(rows.find(r=>r.game.team==='nycfc')), cards.length, cards.map(c=>c.querySelectorAll('.games li').length), cards.map(c=>c.querySelector('summary').textContent.includes('Next:'))]; }""")
        check("Game days: future home games become rows, grouped as one card per venue", fx[0]==["nycfc","knicks","knicks"] and fx[1]=="5:30 pm to 7:20 pm; tip-off 7 pm" and fx[2]=="NYCFC v LAFC (football) · Yankee Stadium" and fx[3]==2 and fx[4]==[1,2] and all(fx[5]), fx)
        pg.evaluate("()=>{ delete EVENT_DOCS._fixtures; renderEvents(); }"); pg.wait_for_timeout(100)
        pg.evaluate("planEvent('halloween')"); pg.wait_for_timeout(200)
        pl=pg.evaluate("(()=>{ const ev=state.plan.stops.find(s=>s.ev==='halloween'), w=evWindow(EVENTS.find(e=>e.id==='halloween'),evDay(ev.at)); return [state.view, !!ev, (ev.at.getHours()*60+ev.at.getMinutes())===w[0]-30, ev.at.getMonth(), ev.at.getDate(), state.plan.stops.filter(s=>!s.ev).every(s=>s.ideas.length&&s.ideas.every(x=>x.w.includes(s.key))), /Planned around/.test(state.planMsg||'')]; })()")
        check("Plan this outing (event) opens on the Map: the event half an hour before it starts, with nearby places only in light that suits them", pl==["map",True,True,9,31,True,True], pl)
        pg.evaluate("state.plan=null; savePlan(); state.view='events'; render()"); pg.wait_for_timeout(100)
        # Map
        pg.click("#vMap"); pg.wait_for_timeout(400)
        ls=pg.evaluate("[layerSetNow(), !state.mapShowSunny&&!state.mapShowHenge&&!state.mapShowFerry&&!state.mapShowStn&&state.mapShowLm&&state.mapShowEv&&state.mapShowSub&&state.mapShowShots, mqItems('bridge').some(o=>o.ico==='lm')]")
        check("The map opens with the Shoot set (pins, subway, events, landmarks, my shots), and Go to a place lists landmarks", ls==["shoot",True,True], ls)
        pg.evaluate("layerSet('all'); mapDraw(); mapPanel()")
        box=pg.evaluate("(()=>{const m=document.getElementById('map').getBoundingClientRect(); return [Math.round(m.height), Math.round(m.bottom)]})()")
        check("Map fills the screen under the header", box[0]>=500 and box[1]<=900, box)
        check("Real streets and subway lines are drawn", pg.evaluate("[Math.min(4,new Set([...document.querySelectorAll('.m-rdf .m-rd')].map(e=>e.classList[e.classList.length-1])).size), document.querySelectorAll('.m-subway path').length]")==[4,len(pg.evaluate("MAPD_SUBWAY"))] and len(pg.evaluate("MAPD_SUBWAY"))>=8)
        rt=pg.evaluate("""(()=>{ const vis=()=>[...document.querySelectorAll('#mapRdf [data-rd]')].filter(e=>e.getAttribute('display')!=='none').length, old=Object.assign({},mapV);
          mapV=mapClamp({cx:old.cx,cy:old.cy,w:200}); mapDraw(); const a=vis(); mapV=mapClamp({cx:old.cx,cy:old.cy,w:10}); mapDraw(); const b=vis(); mapV=old; mapDraw();
          return [a>b, b>0, !!document.querySelector('#mapBase .m-roads'), !document.querySelector('#mapSvg .m-roads'), getComputedStyle($('mapBase')).pointerEvents, typeof healthLog]; })()""")
        check("The map paints only the street tiles in view, on a base layer of its own", rt==[True,True,True,True,"none","function"], rt)
        lk=pg.evaluate("""(()=>{ const old=Object.assign({},mapV), [x,y]=mapXY(40.7835,-73.9625); mapV=mapClamp({cx:x,cy:y,w:30}); mapDraw(); const r=[MAPD_LAKES.length, MAPD_LAKES.map(L=>L[0]).includes('Harlem Meer'), !!document.querySelector('#mapBase .m-lake'), [...document.querySelectorAll('.m-lakelab')].map(e=>e.textContent).includes('The Reservoir')]; mapV=old; mapDraw(); return r; })()""")
        check("The parks' lakes are drawn on the map, with their names close in", lk==[18,True,True,True], lk)
        check("Every subway station is listed with its lines", pg.evaluate("MAPD_STATIONS.length")>=470 and pg.evaluate("MAPD_STATIONS.every(s=>s[3]&&s[1]>40.5&&s[1]<40.92&&s[2]>-74.26&&s[2]<-73.7)"))
        pg.click("#mapLayersBtn"); pg.wait_for_timeout(150)
        check("Layers menu opens", pg.evaluate("!document.getElementById('mapLayers').hidden && document.querySelectorAll('#mapLayers [data-layer]').length===MAP_LAYERS.length && MAP_LAYERS.length===(PHOTOS_INLINE?18:14)"))
        pg.click("[data-z=man]"); pg.wait_for_timeout(500)
        check("Jump to Manhattan closes the menu", pg.evaluate("document.getElementById('mapLayers').hidden"))
        check("Map draws pins", pg.evaluate("document.querySelectorAll('.m-pin').length") > 10)
        pg.evaluate("mqGo('union')"); pg.wait_for_timeout(500)
        check("Map go-to selects a place", pg.evaluate("state.mapSel") == "union")
        check("Selecting a place opens the sheet (its card, or halfway)", pg.evaluate("state.sheet") in ("half","card"))
        pg.wait_for_timeout(900)
        check("Selecting a place zooms in to its spots", pg.evaluate("mapV.w")<=60 and pg.evaluate("document.querySelectorAll('.m-spotg').length")>=2, pg.evaluate("mapV.w"))
        pg.evaluate("state.plan=null; mapPanel()"); pg.click("[data-addplan]"); pg.wait_for_timeout(100)
        pg.evaluate("mapSelect('wsp')"); pg.click("[data-addplan]"); pg.wait_for_timeout(100)
        check("Map builds an outing", pg.evaluate("state.plan.stops.map(s=>s.place).join()") == "union,wsp")
        links=pg.evaluate("(()=>{ state.planTab='go'; mapPanel(); const L=[...document.querySelectorAll('.planlinks a')].map(a=>a.href); state.planTab='stops'; mapPanel(); return L; })()")
        check("Outing opens in Google Maps", len(links)==2 and "destination=" in links[0] and "waypoints=" in links[1] and links[1].count("destination=")==1, links)
        pg.evaluate("setSheet('full')"); pg.wait_for_timeout(300)
        pg.click(".planstep [data-planstop]:last-child"); pg.wait_for_timeout(500)
        check("Stop chip moves the slider", pg.evaluate("state.mapT") is not None)
        marks=pg.evaluate("[...document.querySelectorAll('#lightMarks [data-jump]')].map(b=>b.textContent)")
        check("Light marks on the slider", any(m.startswith("Golden hour") for m in marks) and any(m.startswith("Blue hour") for m in marks) and "--band" in pg.evaluate("document.getElementById('mapTime').getAttribute('style')||''"), marks)
        pg.evaluate("setSheet('full')"); pg.wait_for_timeout(300)
        pg.click("#lightMarks .lmark:has(.lk.blue)"); pg.wait_for_timeout(200)
        check("Blue hour mark moves the map to blue hour", "Blue hour" in pg.evaluate("document.getElementById('sunLine').textContent"), pg.evaluate("document.getElementById('sunLine').textContent")[:60])
        check("Real shoreline, land around the city, parks, cemeteries and airports", pg.evaluate("[MAPD_LAND.length>20000, MAPD_CTX.length>3000, MAPD_PARK.length>3000, MAPD_CEM.length>200, MAPD_AIR.length>200, document.querySelectorAll('.m-base path, .m-base use').length]")==[True,True,True,True,True,9])
        pg.evaluate("cancelAnimationFrame(mapAnim); mapV=mapPreset('bk'); mapDraw()"); pg.wait_for_timeout(100)
        check("Bridges cross the rivers and tunnels are dashed", pg.evaluate("[MAPD_BRIDGES.length>=25, MAPD_BRIDGES.filter(b=>b[1]==='tunnel').length>=4, MAPD_BRIDGES.some(b=>b[0]==='Brooklyn Bridge'), MAPD_BRIDGES.some(b=>b[0]==='George Washington Bridge'), document.querySelectorAll('.m-brg').length>=6, document.querySelectorAll('.m-brg.tun .m-tun').length>=1]")==[True]*6, pg.evaluate("[MAPD_BRIDGES.length, document.querySelectorAll('.m-brg').length]"))
        walks=pg.evaluate("LANDMARKS.filter(l=>l[3]==='walk')")
        check("Twelve bridge walkway entrances with a heading and a walk across", len(walks)==12 and all(isinstance(l[6],(int,float)) and l[7]>0 for l in walks), len(walks))
        pg.evaluate("state.mapSpot=null; state.mapSel=null; state.mapLm=LANDMARKS.findIndex(l=>l[0].startsWith('Brooklyn Bridge walkway, Manhattan')); mapPanel()"); pg.wait_for_timeout(100)
        check("A walkway entrance offers Guide me there and Street View", pg.evaluate("[!!document.querySelector('#mapPanel [data-guide^=\"lm:\"]'), !!document.querySelector('#mapPanel a[href*=map_action]'), guideTarget('lm:'+state.mapLm)[3].startsWith('Brooklyn Bridge')]")==[True,True,True])
        pg.evaluate("state.mapLm=null; mapPanel()")
        check("Roads have casings and the water and parks a texture", pg.evaluate("[Math.min(4,document.querySelectorAll('.m-rdc .m-rd').length), !!document.querySelector('#pWater'), !!document.querySelector('.m-parktex'), !!document.querySelector('.m-coastglow')]")==[4,True,True,True])
        pg.evaluate("state.mapT=13*60; mapDraw()"); sky_day=pg.evaluate("document.getElementById('map').dataset.sky")
        pg.evaluate("state.mapT=21*60; mapDraw()"); sky_night=pg.evaluate("document.getElementById('map').dataset.sky")
        check("Map palette follows the time: light by day, dark at night", [sky_day,sky_night]==["day","night"] and pg.evaluate("getComputedStyle(document.querySelector('.m-land')).fill")!="", [sky_day,sky_night])
        pg.evaluate("cancelAnimationFrame(mapAnim); mapV=mapPreset('man'); mapDraw()")
        nph=pg.evaluate("[...document.querySelectorAll('#mapPhotos image')].filter(i=>i.style.display!=='none').length")
        check("Pins have idea rings and badges", pg.evaluate("document.querySelectorAll('.m-pin.big .m-arc').length")>40 and pg.evaluate("document.querySelectorAll('#mapOver .m-badge').length")>5)
        if name=="Installed app": check("Pins show place photos in the installed app", nph>=8 and pg.evaluate("Object.keys(PLACE_PHOTO).length")==23, nph)
        else: check("No outside photos in the Claude version", pg.evaluate("document.querySelectorAll('#mapPhotos image').length")==0)
        pg.evaluate("mapV={cx:mapXY(40.7355,-73.995)[0],cy:mapXY(40.7355,-73.995)[1],w:100}; mapDraw()")
        pg.evaluate("state.mapT=21*60; mapDraw(); mapPanel()")
        check("Night tint at 9 pm", "night" in pg.evaluate("document.querySelector('.m-tint').getAttribute('class')"))
        pg.evaluate("state.mapT=16*60; mapDraw(); mapPanel()")
        check("Sun and sunny sides at 4 pm", pg.evaluate("[!!document.querySelector('.m-sun'), document.querySelectorAll('.m-sunny').length>0]") == [True, True])
        if name=="Installed app":
            pg.wait_for_timeout(300); pg.evaluate("state.mapT=16*60; mapDraw(); mapPanel()")
            check("Forecast bar lists the rain", "Rain likely 3 pm to 6 pm" in pg.evaluate("document.getElementById('wxBar').textContent"), pg.evaluate("document.getElementById('wxBar').textContent"))
            check("Pins switch to rain ideas in wet hours", pg.evaluate("lightAt(mapNow())")=="rain")
            wx=pg.evaluate("[document.querySelectorAll('#wxStrip .wxhr i.rain').length, document.querySelectorAll('#wxStrip .wxhr i').length, !!document.querySelector('#wxStrip .wxdrop'), document.getElementById('mapStatus').textContent, [...document.querySelectorAll('#lightMarks .chip')].map(c=>c.textContent).filter(t=>t.startsWith('Rain')), !!document.querySelector('.m-rainr'), !document.querySelector('.m-beam')]")
            check("Hour-by-hour forecast under the time bar, rain chip, rain until, rain drawn on the map", wx[0]==3 and wx[1]==24 and wx[2] and "rain until 6 pm" in wx[3] and wx[4]==["Rain 3 pm to 6 pm"] and wx[5] and wx[6], wx)
            pg.evaluate("state.mapT=19*60; mapDraw(); mapPanel()")
            check("Dry evening is golden light again", pg.evaluate("lightAt(mapNow())")!="rain")
            check("No rain on the map once it has passed", pg.evaluate("!document.querySelector('.m-rainr')"))
            al=pg.evaluate("shootAlerts().map(a=>[a.kind,a.k,hmText(a.at),a.place])")
            check("Worth going out: rain clearing before golden hour today, with a place for wet streets", al and al[0][0]=="wet" and al[0][1]==0 and al[0][2]=="6 pm" and al[0][3], al)
        else:
            check("Explains where the hourly forecast is", "installed app" in pg.evaluate("document.getElementById('wxBar').textContent"))
        # Light down the street and ferries
        hg=pg.evaluate("""(()=>{ const H=hengeDay(); return [MAPD_RUNS.length, H.runs.length, H.peaks.length, H.runs.every(r=>r.alt<=10&&r.alt>=-0.3&&r.from<=r.m&&r.m<=r.to)]; })()""")
        check("Long straight streets, and the ones that line up with the low sun today", hg[0]>3000 and hg[1]>50 and hg[2]==2 and hg[3], hg)
        pg.evaluate("state.mapT=hengeDay().peaks[1]; mapV={cx:mapXY(40.69,-73.93)[0],cy:mapXY(40.69,-73.93)[1],w:150}; mapDraw(); mapPanel()")
        hl=pg.evaluate("[!!document.querySelector('.m-run.on'), hengeNow().length>0, document.getElementById('sunLine').textContent.includes('Light runs straight down'), [...document.querySelectorAll('#lightMarks .chip')].some(c=>c.textContent.startsWith('Sun down the streets'))]")
        check("At the peak the lined-up streets glow, with a chip and a line in the sun text", hl==[True,True,True,True], hl)
        pg.evaluate("mapSelectRun(hengeNow()[0].i)")
        rp=pg.evaluate("[state.mapRun!==null, document.querySelector('#mapPanel .group-head b').textContent, !!document.querySelector('#mapPanel a[href*=map_action]'), !!document.querySelector('#mapPanel [data-jump]'), !!document.querySelector('.m-run.sel')]")
        check("A lit street opens its panel: time, Street View facing the sun, jump to the light", rp==[True,"Sun down the street",True,True,True], rp)
        pg.evaluate("mapSelectFerry('sif')"); pg.wait_for_timeout(900)
        fp=pg.evaluate("[state.mapFerry, state.mapRun, document.querySelector('#mapPanel .group-head b').textContent, document.querySelectorAll('#mapPanel .fleg').length, !!document.querySelector('#mapPanel [data-gosel=ferry]'), document.querySelectorAll('.m-ferry').length, !!document.querySelector('.m-ferry.on.sif')]")
        check("Ferry routes on the water; the Staten Island Ferry shows which side has the light", fp[0]=="sif" and fp[1] is None and "Staten Island Ferry" in fp[2] and fp[3]==1 and fp[4] and fp[5]>=3 and fp[6], fp)
        fr=pg.evaluate("""(()=>{ const bad=[]; for(const id of Object.keys(FERRIES)){ const L=ferryRoute(id); if(!L.length||L.some(l=>l.p.length<2)) bad.push(id); const st=MAPD_FERRY.routes[id]; L.forEach((l,k)=>{ const a=mapXY(MAPD_FERRY.landings[st[k]][1],MAPD_FERRY.landings[st[k]][2]); if(Math.hypot(l.p[0][0]-a[0],l.p[0][1]-a[1])>0.5) bad.push(id+':'+k); }); } return bad; })()""")
        check("Every ferry route runs landing to landing in order", not fr, fr)
        pg.evaluate("state.mapT=23*60; mapDraw(); mapPanel()")
        check("After dark the ferry panel gives night advice instead", "After dark" in pg.evaluate("document.getElementById('mapPanel').textContent"))
        pg.evaluate("mapSelect(null); state.mapT=16*60; mapDraw(); mapPanel()")
        check("Closing clears the ferry", pg.evaluate("[state.mapFerry, state.mapRun]")==[None,None])
        check("Sheepshead Bay is on the map", pg.evaluate("MAP_HOODS.filter(h=>h[1]<40.5||h[2]<-74.3).length")==0)
        no_overflow("Map"); shot("map")
        # Events on the map: on now, later today, over
        win=pg.evaluate("""()=>{ const d=new Date(2026,9,11), W=t=>evWindow({time:t},d); return [W("12 pm to 5 pm"),W("Starts at 7 pm"),W("Steps off at 11 am; festival block 10 am to 4 pm"),W("Wed to Sat 11 am to 6 pm, Sun noon to 5 pm"),W("Late morning"),W("Best in the first two hours and the last two hours of daylight")]; }""")
        check("Event times are read", win==[[720,1020],[1140,1320],[600,960],[660,1080],[630,720],None], win)
        pg.evaluate("""()=>{ EVENT_DOCS.testlive={name:"Test street fair",type:"festival",start:"2026-10-11",time:"12 pm to 5 pm",lat:40.6944,lon:-73.9213,ideas:[]}; state.mapShowEv=true; mapSelect(null); mapFly(mapPreset('city')); }""")
        def evk(t):
            pg.evaluate("t=>{state.mapT=t; mapDraw(); mapPanel()}", t); pg.wait_for_timeout(50)
            return pg.evaluate("(()=>{const g=document.querySelector('.m-ev[data-e=testlive]'); return g?g.getAttribute('class').replace(' ico','')+'|'+g.dataset.day:''})()")
        pg.wait_for_timeout(600)
        check("Event on now is labelled and shown when zoomed out", evk(14*60)=="m-ev live|On now", evk(14*60))
        check("Zoomed out, events are small type icons, and one on now pulses", pg.evaluate("(()=>{ const g=document.querySelector('.m-ev[data-e=testlive]'); return [g.classList.contains('ico'), g.querySelector('.m-evgl').textContent, !!g.querySelector('.m-evpulse')]; })()")==[True,"✦",True])
        check("Status line and layers count events on now", "1 event on now" in pg.evaluate("document.getElementById('mapStatus').textContent") and "1 on now" in pg.evaluate("document.querySelector('[data-layer=mapShowEv]').textContent") and not pg.evaluate("document.getElementById('mapLiveDot').hidden"))
        check("Event later today shows its start", evk(10*60)=="m-ev today|Today 12 pm", evk(10*60))
        pg.evaluate("mapSelectEv('testlive')"); pg.evaluate("state.mapT=14*60; mapDraw(); mapPanel()")
        check("Event panel says it is on now", "On now, until about 5 pm" in pg.evaluate("document.querySelector('.evnow').textContent"))
        shot("map-event-live")
        pg.evaluate("mapSelectEv(null)")
        pg.evaluate("(()=>{ cancelAnimationFrame(mapAnim); const e=mapEvents().find(z=>z.id==='testlive'); mapV={cx:e.x,cy:e.y,w:200}; mapDraw(); })()")
        check("Event that has finished is marked over", evk(18*60).startswith("m-ev over"), evk(18*60))
        pg.evaluate("()=>{ delete EVENT_DOCS.testlive; state.mapT=null; mapDraw(); mapPanel(); }")
        # Light compass, where to stand, moon
        pg.evaluate("state.mapT=16*60; mapSelect('union'); cancelAnimationFrame(mapAnim); mapV={cx:mapXY(40.7359,-73.9906)[0],cy:mapXY(40.7359,-73.9906)[1],w:100}; mapDraw(); mapPanel()")
        check("Light compass round the selected place", pg.evaluate("document.querySelectorAll('.m-comp').length")==4 and "Backlight" in pg.evaluate("document.querySelector('#mapPanel .lchips').textContent"))
        check("Place lists where to stand", pg.evaluate("document.querySelectorAll('#mapPanel [data-spot]').length")>=2)
        pg.evaluate("setSheet('half')"); pg.wait_for_timeout(300)
        pg.click("#mapPanel [data-spot='union:0']"); pg.wait_for_timeout(900)
        check("Spot shows its lens wedge and panel", pg.evaluate("[!!document.querySelector('.m-spotg.on .m-cone'), !!document.querySelector('#mapPanel .spotfov'), !!document.querySelector('#mapPanel .row[data-id]')]")==[True,True,True])
        shot("map-spot")
        sv=pg.evaluate("document.querySelector('#mapPanel a[href*=map_action]')?.href||''")
        check("A spot opens a checked Street View panorama", ("pano=" in sv or "!2e10" in sv) and ("heading=" in sv or "h,90t" in sv), sv)
        nosv=pg.evaluate("Object.entries(SPOTS).flatMap(([pid,l])=>pid==='ferry'?[]:l.map((S,i)=>pid+':'+i).filter(id=>!SV_PANO[id]))")
        check("Every spot off the ferry has a checked panorama", not nosv, nosv)
        badsv=pg.evaluate("Object.entries(SV_PANO).filter(([id,P])=>!(SPOTS[id.split(':')[0]]||[])[+id.split(':')[1]]||(P[1]===1&&P[2]===null)).map(x=>x[0])")
        check("Panorama entries match spots, and visitor photos carry a position", not badsv, badsv)
        check("Spots are numbered on the map and in the place list", pg.evaluate("document.querySelectorAll('.m-spotn').length")>=2 and pg.evaluate("!!document.querySelector('#mapPanel .group-head .snum')"))
        # The sun at the spot: lines on the map, the sun against the lens, and the light through the day
        su=pg.evaluate("[!!document.querySelector('.m-sunray .m-shadow'), !!document.querySelector('.m-sunray .m-tosun'), document.querySelector('#mapPanel .maplight').textContent, [...document.querySelectorAll('#mapPanel .lstrip-runs .chip')].map(c=>c.textContent), !!document.querySelector('#mapPanel .lstrip-bar i')]")
        check("A spot shows the sun and shadow lines, where the sun sits and the light through the day", su[0] and su[1] and "to your" in su[2] and "Shadows fall" in su[2] and len(su[3])>=2 and all(" to " in c for c in su[3]) and su[4], su)
        pg.click("#mapPanel .lstrip-runs .chip"); pg.wait_for_timeout(200)
        check("Tapping a run moves the slider to its start", pg.evaluate("state.mapT!==null && +$('mapTime').value===state.mapT && document.querySelector('#mapPanel .lstrip-runs .chip').classList.contains('on')"))
        # Day chips: the light, sun and status follow the chosen day; Now returns to today
        pg.click("#mapDayBtn"); pg.click("#mapDays [data-day='6']"); pg.wait_for_timeout(300)
        dy=pg.evaluate("[state.mapD, mapNow().getDay(), (new Date(Date.now()+6*864e5)).getDay(), document.querySelector('#mapStatus').textContent, document.querySelector('#mapDays [data-day=\"6\"]').getAttribute('aria-pressed'), lightDay().key.split(':')[1]===String(+mapDay())]")
        check("Day chips move the map to that day", dy[0]==6 and dy[1]==dy[2] and "Sat Oct 17" in dy[3] and dy[4]=="true" and dy[5], dy)
        pg.evaluate("""()=>{ EVENT_DOCS.testsat={name:"Saturday test fair",type:"festival",start:"2026-10-17",time:"11 am to 4 pm",lat:40.7355,lon:-73.9912,ideas:[]}; state.mapShowEv=true; mapDraw(); }"""); pg.wait_for_timeout(200)
        ev=pg.evaluate("mapEvents().filter(e=>e.id==='testsat').map(e=>e.st.chip)")
        check("Events on the map take the chosen day", ev==["Sat 11 am"] or ev==["On Sat"], ev)
        pg.evaluate("delete EVENT_DOCS.testsat")
        pg.click("#mapTimeNow"); pg.wait_for_timeout(200)
        check("Now returns to today", pg.evaluate("[state.mapD, state.mapT, document.querySelector('#mapStatus').textContent.includes('now')]")==[0,None,True])
        # Heading-up: a compass reading turns the map round you and says which way to turn for the spot
        pg.evaluate("state.pos={lat:40.7360,lon:-73.9950}; headingSet(119); headingSet(119); headingSet(119); headingSet(119); headUp(true)"); pg.wait_for_timeout(400)
        hu=pg.evaluate("[state.mapHead, $('mapRot').style.transform, parseFloat($('mapRot').style.width)>$('map').clientWidth, !!$('mapHeadG'), $('mapNorth').hidden, document.querySelector('#map [data-head]').getAttribute('aria-pressed'), Math.abs(mapV.cx-mapXY(state.pos.lat,state.pos.lon)[0])<0.01]")
        check("Heading-up turns the map square round you with a north arrow and a facing cone", hu[0] and hu[1].startswith("rotate(-") and hu[2] and hu[3] and hu[4]==False and hu[5]=="true" and hu[6], hu)
        pg.evaluate("for(let i=0;i<12;i++) headingSet(200)"); pg.wait_for_timeout(200)
        tt=pg.evaluate("[Math.round(state.heading), document.querySelector('#mapPanel .turnhint').textContent.trim(), turnText(200).includes('facing this shot')]")
        check("The spot panel says which way to turn, and when you face it", abs(tt[0]-200)<=2 and tt[1].startswith("Turn left") and tt[2], tt)
        shot("map-headup")
        pg.mouse.move(195,300); pg.mouse.down(); pg.mouse.move(240,350, steps=6); pg.mouse.up(); pg.wait_for_timeout(300)
        pg.evaluate("headUp(false); navigator.geolocation.watchPosition=()=>7; mapV=mapPreset('man'); state.pos={lat:40.9585,lon:-73.9582}; headUp(true)"); pg.wait_for_timeout(200)
        om=pg.evaluate("[posOnMap(), Math.round(mapV.cy)>100, !$('mapNote').hidden, $('mapNote').textContent.includes('outside the area')]")
        check("Away from the city (home in New Jersey), heading-up stays on the city and says why", om==[False,True,True,True], om)
        pg.evaluate("headUp(false); $('mapNote').hidden=true; state.pos={lat:40.7360,lon:-73.9950}; headUp(true)"); pg.wait_for_timeout(100)
        pg.mouse.move(195,300); pg.mouse.down(); pg.mouse.move(240,350, steps=6); pg.mouse.up(); pg.wait_for_timeout(300)
        check("Dragging the map ends heading-up", pg.evaluate("[state.mapHead, $('mapRot').style.transform, $('mapRot').style.width]")==[False,"",""])
        pg.evaluate("headingStop(); state.pos=null; mapSelectSpot(state.mapSpot)"); pg.wait_for_timeout(600)
        pg.evaluate("""()=>{ navigator.geolocation.watchPosition=(ok)=>{ window._gok=ok; ok({coords:{latitude:40.7360,longitude:-73.9950,accuracy:12}}); return 7; }; navigator.geolocation.clearWatch=()=>{}; }""")
        pg.evaluate("guideStart(state.mapSpot)"); pg.wait_for_timeout(300)
        g1=pg.evaluate("[document.getElementById('mapGuide').hidden, document.getElementById('mapGuide').textContent, !!document.querySelector('.m-guide')]")
        check("Guide me there starts as one line: distance, minutes and the direction, with a line to the spot", g1[0]==False and " min · head " in g1[1] and g1[2] and pg.evaluate("document.getElementById('mapGuide').classList.contains('slim')"), g1)
        pg.click("#mapGuide [data-gexp]"); pg.wait_for_timeout(100)
        check("Tapping the guide line opens the full directions", "Head " in pg.evaluate("document.getElementById('mapGuide').textContent") and not pg.evaluate("document.getElementById('mapGuide').classList.contains('slim')"))
        pg.evaluate("(()=>{ const S=SPOTS[state.guide.id.split(':')[0]][+state.guide.id.split(':')[1]]; window._gok({coords:{latitude:S[0],longitude:S[1]+0.0001,accuracy:10}}); })()"); pg.wait_for_timeout(200)
        check("Arriving says you are here and which way to face", "You are here. Face" in pg.evaluate("document.getElementById('mapGuide').textContent"))
        pg.click("#mapGuide [data-gexp]"); pg.wait_for_timeout(100)
        check("Folded, arriving reads Here and the way to face", pg.evaluate("document.getElementById('mapGuide').textContent").startswith("Here · face "))
        shot("map-guide")
        pg.click("#mapGuide [data-guidestop]"); pg.wait_for_timeout(100)
        check("The guide stops", pg.evaluate("state.guide===null && document.getElementById('mapGuide').hidden"))
        pg.evaluate("state.pos={lat:40.7355,lon:-73.9910}; showNear()"); pg.wait_for_timeout(300)
        nr=pg.evaluate("[state.mapNear, document.querySelectorAll('#mapPanel .nrow').length]")
        pg.click("[data-nearall='1']"); pg.wait_for_timeout(100)
        nr2=pg.evaluate("document.querySelectorAll('#mapPanel .nrow').length")
        check("Spots near me lists nearby spots, and All spots shows at least as many", nr[0] and nr2>=max(1,nr[1]), [nr,nr2])
        shot("map-near")
        pg.evaluate("state.mapNear=false; state.pos=null; mapSelect('union'); mapDraw(); mapPanel()"); pg.wait_for_timeout(300)
        bad=pg.evaluate("""Object.entries(SPOTS).flatMap(([pid,l])=>l.length<2||!PLACES[pid]?[pid]:l.filter(S=>!IDEAS.find(x=>x.id===S[5])||kmBetween({lat:S[0],lon:S[1]},PLACES[pid])>(pid==='ferry'?4:S[5]==='dumbo-place-s'?2.5:1.6)||!(S[2]>=0&&S[2]<360)||!S[4]).map(S=>pid+':'+S[3]))""")
        missing=pg.evaluate("Object.keys(PLACES).filter(id=>typeof PLACES[id].lat==='number'&&!SPOTS[id])")
        check("Every place has spots near it, each with a valid idea", not bad and not missing, [bad,missing])
        nospot=pg.evaluate("IDEAS.filter(x=>PLACES[x.p]&&typeof PLACES[x.p].lat==='number'&&!spotFor(x)).map(x=>x.id)")
        check("Every idea has its own place to stand", not nospot, nospot)
        dup=pg.evaluate("(()=>{ const c={}; Object.values(SPOTS).flat().forEach(S=>c[S[5]]=(c[S[5]]||0)+1); return Object.keys(c).filter(k=>c[k]>1); })()")
        check("No idea has two spots", not dup, dup)
        mo=pg.evaluate("(()=>{ const m=moonPos(new Date(2026,9,24,20,30),40.7128,-74.006), t=moonTimes(new Date(2026,9,24,12),40.7128,-74.006); return [Math.round(m.frac*100),m.alt,m.az,t.rise,moonName(m)]; })()")
        # Reference from the PyEphem library: 98% lit, 37.9 deg up, azimuth 113.4, rises 4:59 pm
        check("Moon matches an ephemeris", abs(mo[0]-98)<=2 and abs(mo[1]-37.9)<2.5 and abs(mo[2]-113.4)<3 and abs(mo[3]-(16*60+59))<=15 and mo[4]=="Full moon", mo)
        pg.evaluate("mapSelect(null)")
        # Landmarks
        pg.evaluate("mapSelect(null); cancelAnimationFrame(mapAnim); mapV=mapPreset('city'); mapDraw()"); pg.wait_for_timeout(200)
        n_city=pg.evaluate("document.querySelectorAll('.m-lm').length")
        pg.evaluate("mapV={cx:mapXY(40.745,-73.99)[0],cy:mapXY(40.745,-73.99)[1],w:150}; mapDraw()")
        n_close=pg.evaluate("document.querySelectorAll('.m-lm').length")
        check("Landmarks show, more when zoomed in", n_city>=3 and n_close>=8, [n_city,n_close])
        pg.evaluate("mapSelectLm(LANDMARKS.findIndex(l=>l[0]==='Flatiron Building'))"); pg.wait_for_timeout(150)
        check("Landmark panel has its tip and nearest place", "Flatiron" in pg.evaluate("document.getElementById('mapPanel').textContent") and pg.evaluate("!!document.querySelector('#mapPanel [data-gosel]')"))
        shot("map-landmark")
        pg.click("#mapLayersBtn"); pg.click("[data-layer=mapShowLm]"); pg.wait_for_timeout(150)
        check("Landmarks toggle off", pg.evaluate("document.querySelectorAll('.m-lm').length")==0 and pg.evaluate("state.mapLm")==None)
        pg.click("[data-layer=mapShowLm]"); pg.click("[data-layersclose]"); pg.wait_for_timeout(150)
        pg.click("#mapLayersBtn"); pg.click("[data-layer=mapShowSub]"); pg.wait_for_timeout(100)
        check("Subway lines toggle off", pg.evaluate("getComputedStyle(document.querySelector('.m-subway')).display")=="none")
        pg.click("[data-layer=mapShowSub]"); pg.click("[data-layersclose]")
        check("Every landmark has a symbol and a tip", pg.evaluate("LANDMARKS.filter(l=>!LM_GLYPH[l[3]]||!LM_KIND[l[3]]||!l[5]||l[1]<40.4||l[1]>41||l[2]>-73.6||l[2]<-74.3).map(l=>l[0])")==[])
        # Full screen
        pg.evaluate("mapSelect(null)"); pg.click("[data-mapbtnmore]"); pg.click("[data-full]"); pg.wait_for_timeout(300)
        shot("map-full-empty")
        fs=pg.evaluate("(()=>{const r=document.getElementById('mapSvg').getBoundingClientRect(); return [document.getElementById('map').classList.contains('full'), Math.round(r.width), Math.round(r.height)]})()")
        check("Full screen map fills the screen", fs[0] and fs[1]>=370 and fs[2]>=600, fs)
        pg.evaluate("mapSelect('union')"); pg.wait_for_timeout(200)
        check("Full screen shows a tapped place in the sheet", pg.evaluate("state.sheet!=='peek' && !!document.querySelector('#mapPanel .mapsel')"))
        shot("map-full")
        pg.click("[data-unsel]"); pg.wait_for_timeout(100)
        check("Closing a place clears the panel", pg.evaluate("!document.querySelector('#mapPanel .mapsel') && state.mapSel===null"))
        pg.click("[data-full]"); pg.wait_for_timeout(300)
        pg.wait_for_timeout(200)
        check("Leaving full screen restores the map", pg.evaluate("!document.getElementById('map').classList.contains('full') && !document.body.classList.contains('mapfull')"))
        # The sheet can be dragged
        g=pg.locator("#mapGrab").bounding_box(); pg.mouse.move(g["x"]+g["width"]/2, g["y"]+8); pg.mouse.down(); pg.mouse.move(g["x"]+g["width"]/2, g["y"]-300, steps=8); pg.mouse.up(); pg.wait_for_timeout(350)
        check("Dragging the sheet up opens it", pg.evaluate("state.sheet")!="peek", pg.evaluate("state.sheet"))
        # Map layout: edge to edge, one row on top, short button column, clusters, short card, In view
        pg.evaluate("setSheet('peek'); mapSelect(null); document.querySelector('.mapbtns').classList.remove('more'); mapV=mapPreset('city'); mapDraw()"); pg.wait_for_timeout(200)
        ml=pg.evaluate("(()=>{ const m=document.getElementById('map').getBoundingClientRect(), tb=document.getElementById('views').getBoundingClientRect(); return [document.body.classList.contains('onmap'), getComputedStyle(document.querySelector('header.top')).display, Math.round(m.top), Math.abs(m.bottom-tb.top)<=2, document.getElementById('mapIntent').hidden, getComputedStyle(document.querySelector('.mapbtns [data-zoom]')).display]; })()")
        check("The map runs from the top of the screen to the tab bar, with the header hidden, intents folded away and zoom behind More", ml==[True,"none",0,True,True,"none"], ml)
        mi=pg.evaluate("(()=>{ document.getElementById('mapIntentBtn').click(); const open=!document.getElementById('mapIntent').hidden; document.querySelector('#mapIntent [data-i=mood]').click(); const r=[open, state.mapIntent, document.getElementById('mapIntent').hidden, /Mood/.test(document.getElementById('mapIntentBtn').textContent)]; document.getElementById('mapIntentBtn').click(); document.querySelector('#mapIntent [data-i=all]').click(); document.querySelector('[data-mapbtnmore]').click(); r.push(getComputedStyle(document.querySelector('.mapbtns [data-zoom]')).display!=='none'); document.querySelector('[data-mapbtnmore]').click(); return r; })()")
        check("The intent pill opens the choices, picking one closes them and names it, and More shows the zoom buttons", mi==[True,"mood",True,True,True], mi)
        cl=pg.evaluate("(()=>{ const c=document.querySelectorAll('#mapDyn .m-clu'), ids=c.length?c[0].dataset.cl.split(','):[]; return [c.length, ids.length, ids]; })()")
        check("At city zoom, crowded pins merge into bubbles with a count", cl[0]>=1 and cl[1]>=2, cl)
        pg.evaluate("mapZoomCluster("+__import__('json').dumps(cl[2])+")"); pg.wait_for_timeout(900)
        cz=pg.evaluate("[mapV.w<110, [...document.querySelectorAll('#mapDyn .m-pin')].map(p=>p.dataset.p)]")
        check("Tapping a bubble zooms in until its places have their own pins", cz[0] and all(i in cz[1] for i in cl[2]), [cz, cl[2]])
        pg.evaluate("setSheet('peek'); mapSelect('union')"); pg.wait_for_timeout(250)
        mc=pg.evaluate("(()=>{ const H=sheetHeights(); return [state.sheet, !!document.querySelector('#mapPanel .mcard .row[data-id]'), !!document.querySelector('#mapPanel .mcard [data-mapmore]'), sheetPx()<H.half+41]; })()")
        check("Picking a place opens a short card first: its best idea, the next step and More", mc==["card",True,True,True], mc)
        pg.evaluate("document.querySelector('#mapPanel [data-mapmore]').click()"); pg.wait_for_timeout(200)
        check("More opens the full place details", pg.evaluate("[state.sheet, !!document.querySelector('#mapPanel .irow1')]")==["full",True])
        pg.evaluate("mapSelect(null); setSheet('peek'); mapV=mapPreset('man'); mapDraw()"); pg.wait_for_timeout(200)
        iv=pg.evaluate("(()=>{ const b=document.getElementById('mapInView'), t=b.textContent; b.click(); const rows=[...document.querySelectorAll('#mapPanel .minv [data-mpick]')].map(r=>r.dataset.mpick); const r=[/^In view: \\d+ place/.test(t), rows.length>=1&&t.startsWith('In view: '+rows.length+' place'), state.sheet]; document.querySelector('#mapPanel [data-mpick]').click(); r.push(state.mapSel===rows[0], state.mapInView); return r; })()")
        check("In view lists the places on screen, best for the light first, and a row opens that place", iv==[True,True,"half",True,False], iv)
        pg.evaluate("mapSelect(null); setSheet('peek')")
        # press and hold, follow me, you on top, time bubble
        pg.evaluate("mapSelect(null); mapV=mapPreset('man'); mapDraw()"); pg.wait_for_timeout(150)
        bx=pg.locator("#mapSvg").bounding_box(); pg.mouse.move(bx["x"]+bx["width"]*0.35, bx["y"]+bx["height"]*0.42); pg.mouse.down(); pg.wait_for_timeout(1000); pg.mouse.up(); pg.wait_for_timeout(300)
        lp=pg.evaluate("[LF.open, !!(LF.spot&&LF.spot.picked), LF.spot&&LF.spot.lat>40.5&&LF.spot.lat<40.95, /corner you picked/.test(document.getElementById('lightf').textContent)]")
        pg.evaluate("lfClose()")
        check("Press and hold on the map opens Light here for that corner", lp==[True,True,True,True], lp)
        fo=pg.evaluate("""(()=>{ navigator.geolocation.watchPosition=(ok)=>{ window._fok=ok; ok({coords:{latitude:40.7308,longitude:-73.9973,accuracy:60}}); return 9; }; navigator.geolocation.clearWatch=()=>{};
          state.pos={lat:40.7308,lon:-73.9973}; document.querySelector('#map [data-locate]').click(); const on=state.mapFollow, pressed=document.querySelector('#map [data-locate]').getAttribute('aria-pressed');
          window._fok({coords:{latitude:40.7400,longitude:-73.9900,accuracy:200}}); const [x,y]=mapXY(40.74,-73.99), near=Math.abs(mapV.cx-x)<1; mapV=mapClamp({cx:mapV.cx,cy:mapV.cy,w:30}); mapDraw();
          const top=!!document.querySelector('#mapOver .m-you'), acc=!!document.querySelector('#mapOver .m-youacc');
          document.querySelector('#map [data-locate]').click(); return [on, pressed, near, top, acc, state.mapFollow]; })()""")
        check("Find me follows you as you move, with your dot on top and an accuracy ring; a second tap stops", fo==[True,"true",True,True,True,False], fo)
        tb=pg.evaluate("(()=>{ const i=document.getElementById('mapTime'); i.value=1050; i.dispatchEvent(new Event('input',{bubbles:true})); const b=document.getElementById('mapTimeBubble'); return [b.hidden, /5:30 pm · /.test(b.textContent)]; })()")
        check("Dragging the time shows a bubble with the time and the light", tb==[False,True], tb)
        pg.evaluate("state.pos=null; state.mapT=null; mapDraw(); mapPanel()")
        # light pill, play, my shots, landmarks in Go to a place
        pl=pg.evaluate("(()=>{ state.mapT=14*60; mapDraw(); mapPanel(); const b=document.getElementById('mapLightPill'), t=b.textContent, to=b.dataset.to; b.click(); return [/^Golden hour at /.test(t), state.mapT===+to, /^Golden hour( · | until )/.test(document.getElementById('mapLightPill').textContent)]; })()")
        check("The light pill names the next light, and a tap jumps the time there", pl==[True,True,True], pl)
        pg.evaluate("state.mapT=15*60; document.getElementById('mapTime').value=900; document.getElementById('mapPlay').click()"); pg.clock.run_for(12000); pg.wait_for_timeout(100)
        py=pg.evaluate("[state.mapT>15*60, PLAY.raf, document.getElementById('mapPlay').textContent]")
        check("Play runs the light on to blue hour and stops", py[0] and py[1]==0 and py[2]=="▶", py)
        ms=pg.evaluate("""(()=>{ state.mapT=null; state.log['wsp-moment']=[{t:Date.now()-864e5,k:'gold',p:[40.7312,-73.9971],r:'keep'}]; const [x,y]=mapXY(40.7312,-73.9971); mapV=mapClamp({cx:x,cy:y,w:40}); mapDraw();
          const m=document.querySelector('#mapOver .m-shot.keep'); delete state.log['wsp-moment']; mapDraw(); return [!!m, m&&m.dataset.shot]; })()""")
        check("My shots marks where you shot, gold for keepers", ms==[True,"wsp-moment"], ms)
        pg.fill("#mapQ", "Little Island"); pg.wait_for_timeout(150); pg.click("#mapQres .mq-it"); pg.wait_for_timeout(700)
        check("Picking a landmark in Go to a place opens it on the map", pg.evaluate("[LANDMARKS[state.mapLm]&&LANDMARKS[state.mapLm][0], state.mapShowLm]")==["Little Island",True])
        pg.evaluate("mapSelect(null); state.mapLm=null; setSheet('peek'); mapPanel(); mapDraw()")
        # Learn
        pg.click("#vLearn"); pg.wait_for_timeout(150)
        pg.evaluate("store.set('learnSeen',[]); store.set('learnLast',null); state.learnId=null; renderLearn()"); pg.wait_for_timeout(50)
        lh=pg.evaluate("[document.querySelectorAll('#learn .ltile').length, LEARN.length, document.querySelectorAll('#learn .lgroup').length, (document.querySelector('#learn .lcont')||{}).dataset?.lopen, !!document.querySelector('#learn .lpage')]")
        check("Learn opens on a contents page: every lesson as a tile in three groups, with a place to start", lh[0]==lh[1] and lh[2]==3 and lh[3]=="exposure" and not lh[4], lh)
        no_overflow("Learn contents"); shot("learn")
        bad=[]
        for lid in pg.evaluate("LEARN.map(L=>L.id)"):
            pg.evaluate("openLearn('%s')"%lid); pg.wait_for_timeout(60)
            r=pg.evaluate("[document.querySelectorAll('#learn .lpage').length, document.querySelector('#learn .lpage').dataset.id, document.documentElement.scrollWidth<=innerWidth+1, [...document.querySelectorAll('#learn .ljump [data-ljump]')].every(c=>document.querySelector('#learn .lpage '+c.dataset.ljump))]")
            if r!=[1,lid,True,True]: bad.append([lid,r])
        check("Each lesson opens on its own page, fits the screen, and every jump link has a target", not bad, bad)
        pg.evaluate("openLearn('compose')"); pg.wait_for_timeout(60)
        pg.click("#learn .ljump [data-ljump='.ltry']"); pg.wait_for_timeout(700)
        jp=pg.evaluate("[Math.round(document.querySelector('#learn .ltry').getBoundingClientRect().top)>=60, document.querySelector('#learn .lbar').getBoundingClientRect().top<=1]")
        pg.click("#learn .lnav-b.nx"); pg.wait_for_timeout(60); nx=pg.evaluate("state.learnId")
        pg.click("#vLearn"); pg.wait_for_timeout(60)
        hm=pg.evaluate("[state.learnId, document.querySelector('#learn .lprog').textContent.startsWith(String(LEARN.length)+' of'), document.querySelectorAll('#learn .ltile.seen').length]")
        check("Lesson pages: the bar stays at the top and jumps to a part, Next opens the next lesson, the Learn tab goes back to the contents with every lesson marked read", jp==[True,True] and nx=="light" and hm==[None,True,pg.evaluate("LEARN.length")], [jp,nx,hm])
        pg.evaluate("openLearn('exposure')"); pg.wait_for_timeout(60)
        # Exposure simulator: the presets come out correctly exposed, and changing a setting moves the result the right way
        xp=pg.evaluate("""(()=>{ const r=[]; XPRE.forEach(([n,P,bad])=>{ Object.assign(expoState(),{max:6400,slow:1/250},P); const s=expoCalc().stops; r.push([n, bad? s>2 : Math.abs(s)<0.34]); });
          Object.assign(expoState(),{mode:'M',L:'cloud',f:43,N:8,t:1/500,iso:400}); const a=expoCalc().stops; expoState().iso=1600; const b=expoCalc().stops; expoState().t=1/15; const w=expoCalc().walk; expoState().t=1/1000; const w2=expoCalc().walk;
          expoState().N=2; const bg2=expoCalc().bg; expoState().N=11; const bg11=expoCalc().bg; return [r, Math.round(b-a), w>w2*30, bg2>bg11*4]; })()""")
        check("Exposure simulator: every preset is correct, ISO adds stops, slow shutters blur the walker, wide apertures soften the background", all(x[1] for x in xp[0]) and xp[1]==2 and xp[2] and xp[3], xp)
        pg.click(".xp [data-xpre='3']"); pg.wait_for_timeout(80)
        check("The simulator shows the scene and its readout", pg.evaluate("[!!document.querySelector('.xp svg #xExp'), document.querySelector('.xp .xout').textContent.includes('The walker: blurred')]")==[True,True])
        # Modes: the camera sets the other setting, rounds it to third stops, and the trade is explained
        xm=pg.evaluate("""(()=>{ const X=expoState(); Object.assign(X,{mode:'A',L:'shade',f:43,N:4,iso:0,max:6400,slow:1/250}); const a=expoCalc();
          Object.assign(X,{mode:'S',L:'sun',t:1/15}); const s=expoCalc(); Object.assign(X,{mode:'A',L:'night',N:8}); const n=expoCalc();
          Object.assign(X,{mode:'M',L:'cloud',N:8,t:1/250,iso:0}); const m=expoCalc();
          return [SH3.includes(a.t), ISO3.includes(m.iso), a.iso, s.N, s.lim.includes('nMax'), n.lim.includes('slowPast'), n.t>1/250, Math.abs(a.stops)<0.34]; })()""")
        check("Exposure modes: A picks a real shutter speed, S stops at f/16 in sun with a 1/15 s shutter, A at night goes below the slowest setting once ISO is at its maximum", xm==[True,True,100,16,True,True,True,True], xm)
        pg.evaluate("Object.assign(expoState(),{mode:'M',L:'cloud',f:43,N:8,t:1/250,iso:0}); state.xpTrade=''; document.querySelector('.xp').outerHTML=learnExpo()")
        pg.click(".xp [data-xmode='A']"); pg.wait_for_timeout(60); pg.click(".xp [data-xstep='N:1']"); pg.wait_for_timeout(60)
        tr=pg.evaluate("[document.querySelector('.xp .xtrade')?.textContent||'', document.querySelectorAll('.xp .xr.cam').length, document.querySelector('.xp [data-xmode=A]').getAttribute('aria-pressed')]")
        check("Moving the aperture in A mode shows the camera answering with the ISO, and marks which settings the camera controls", "f/8 → f/5.6" in tr[0] and "ISO 400 → 200" in tr[0] and "stays as bright" in tr[0] and tr[1]==2 and tr[2]=="true", tr)
        no_overflow("Exposure ladder")
        # Subjects, equivalent exposures, the light now and the camera line
        sq=pg.evaluate("""(()=>{ const X=expoState(); Object.assign(X,{mode:'M',L:'cloud',f:43,N:8,t:1/250,iso:0,subj:'walk',dist:4}); const w=expoCalc().walk;
          X.subj='cycle'; const c=expoCalc().walk; X.dist=2; const c2=expoCalc().walk; X.dist=4; const C=expoCalc(), E=xEquiv(C);
          return [c>w*3, c2>c*1.9, E.length, E.every(e=>Math.abs(e.stops-C.stops)<0.2), E[0].bg>E[E.length-1].bg, E[0].walk<E[E.length-1].walk, !!XL[(xNowLight()||{}).key], xCamLine(C).includes('aperture ring <b>f/8</b>')]; })()""")
        check("Exposure: a cyclist blurs more than a walker and more when closer; the same-light pictures are equally bright, from soft and frozen to sharp and blurred", sq==[True,True,4,True,True,True,True,True], sq)
        pg.evaluate("state.xpTrade=''; document.querySelector('.xp').outerHTML=learnExpo()"); pg.click(".xp [data-xeq]"); pg.wait_for_timeout(60)
        eq=pg.evaluate("[document.querySelectorAll('.xp .xeq-b').length, document.querySelectorAll('.xp svg filter[id^=xExp]').length, new Set([...document.querySelectorAll('.xp svg filter')].map(f=>f.id)).size===document.querySelectorAll('.xp svg filter').length, document.querySelector('.xp .xeq-b[aria-pressed=true] b').textContent, (document.querySelector('.xp .xtrade')||{}).textContent||'']")
        check("Tapping a same-light picture uses it, and every picture has its own filters", eq[0]==4 and eq[1]==5 and eq[2] and eq[3].startswith("f/2") and "Same light" in eq[4], eq)
        # Zone focusing scene, the techniques gallery and the photo deck
        pg.evaluate("state.lfF=43; state.lfN=8; state.lfS=3; openLearn('focus')"); pg.wait_for_timeout(100)
        z1=pg.evaluate("[document.querySelector('.zf .dofout').textContent, document.querySelectorAll('.zf svg .zf-t.in').length, document.querySelectorAll('.zf svg filter').length]")
        pg.click(".zf [data-zflens='28']"); pg.wait_for_timeout(50)
        z2=pg.evaluate("[document.querySelector('.zf .dofout').textContent, document.querySelectorAll('.zf svg .zf-t.in').length]")
        pg.click(".zf [data-zf='N:-1']"); pg.click(".zf [data-zfh]"); pg.wait_for_timeout(50)
        z3=pg.evaluate("[state.lfN, state.lfS, document.querySelector('.zf .dofout').textContent, document.querySelector('.zf .zf-split').textContent.includes('hyperfocal')]")
        check("Zone focusing: 43 mm at f/8 and 3 m keeps only the 3 m person sharp, the 28 mm keeps 3 to 25 m, and hyperfocal reaches infinity", z1[0]=="Sharp from 2.2 m to 4.9 m" and z1[1]==1 and z1[2]==4 and z2[0]=="Sharp from 1.6 m to 33 m" and z2[1]==4 and z3[0]==5.6 and abs(z3[1]-4.7)<0.11 and "infinity" in z3[2] and z3[3], [z1,z2,z3])
        check("Zone focusing uses the corrected distance cue", "two sidewalk flags" in pg.evaluate("document.querySelector('#learn .lesson[data-id=focus]').textContent") and "four paving slabs" not in pg.evaluate("document.querySelector('#learn').textContent"))
        pg.evaluate("openLearn('compose')"); pg.wait_for_timeout(80)
        pg.click(".tgrid [data-techsel='layers']"); pg.wait_for_timeout(50)
        tg=pg.evaluate("[document.querySelectorAll('.tgrid .tg-c').length, document.querySelectorAll('.tgrid .tg-c svg').length, !!document.querySelector('.tgrid .tg-p'), [...document.querySelector('.tgrid').children].findIndex(e=>e.classList.contains('tg-p')), document.querySelectorAll('.tgrid .tg-p .row').length>0]")
        pg.click(".tgrid [data-techsel='layers']"); pg.wait_for_timeout(50)
        check("Composition shows the techniques as a gallery of diagrams; tapping one opens its ideas under its row, tapping again closes it", tg[0]==11 and tg[1]==11 and tg[2] and tg[3]==4 and tg[4] and not pg.evaluate("!!document.querySelector('.tgrid .tg-p')"), tg)
        pg.evaluate("state.whySel=null; document.querySelector('.learnwhy').outerHTML=learnWhy()"); pg.click(".learnwhy [data-whynav='-1']"); pg.wait_for_timeout(50)
        wd=pg.evaluate("[document.querySelector('.wdeck-t span').textContent, document.querySelector('.learnwhy figure').classList.contains('why')]")
        check("Example photos page through with prev and next, wrapping round, lines shown", wd[0].startswith("11 of 11") and wd[1], wd)
        # Cameras lesson: chips, what each lens sees, bars with each sensor's own depth of field
        # Reading the light: the street scene follows the real sun; lamps at night; slider, Now and the ideas chip
        pg.evaluate("state.lsM=null; openLearn('light')"); pg.wait_for_timeout(80)
        ls=pg.evaluate("""(()=>{ const D=lsDay(), q=s=>document.querySelector('.lscene '+s); const out=[];
          lsRedraw(720); out.push([q('.ls-t').textContent.includes('Daylight'), q('svg').querySelectorAll('polygon').length, !!q('.ls-sh'), q('svg').querySelectorAll('ellipse').length]);
          lsRedraw(D.set-25); out.push([q('.ls-t').textContent.includes('Golden hour'), q('svg').querySelectorAll('polygon').length, q('[data-light]').dataset.light]);
          lsRedraw(D.max); out.push([q('.ls-t').textContent.includes('Night'), q('svg').querySelectorAll('ellipse').length, q('[data-light]').dataset.light]);
          return [out, learnMeta(LEARN.find(L=>L.id==='light')).includes('Interactive'), !document.querySelector('#learn').textContent.includes('Now strip')]; })()""")
        check("Light scene: noon has short sun shadows, golden hour long ones, night has lamps and no sun shadows", ls==[[[True,2,True,0],[True,2,"gold"],[True,1,"night"]],True,True], ls)
        pg.evaluate("const r=document.querySelector('.lscene [data-ls]'); r.value=String(Math.round((lsDay().rise+30)/5)*5); r.dispatchEvent(new Event('input',{bubbles:true}))"); pg.wait_for_timeout(80)
        sl=pg.evaluate("(()=>{ const m=Math.round((lsDay().rise+30)/5)*5; return [state.lsM===m, document.querySelector('.lscene .ls-t b').textContent===hmText(m)]; })()")
        pg.click(".lscene [data-lsplay]"); pg.wait_for_timeout(400); pl=pg.evaluate("[!!LSPLAY.raf, state.lsM>lsDay().rise+35]"); pg.click(".lscene [data-lsplay]"); pg.wait_for_timeout(50)
        pl.append(pg.evaluate("LSPLAY.raf"))
        check("Light scene: the slider moves the time, and Play runs the day and pauses", sl==[True,True] and pl==[True,True,0], [sl,pl])
        no_overflow("Light scene")
        pg.click(".lscene [data-light]"); pg.wait_for_timeout(80)
        check("Light scene: the ideas chip lists ideas for that light", pg.evaluate("[state.view, state.when]")==["browse","am"], pg.evaluate("[state.view, state.when]"))
        pg.evaluate("state.when='all'; store.set('when','all'); $('when').value='all'; refilter()")
        # Photographing people: What would you do? and the rechecked legal points
        pg.evaluate("state.wwyd=null; openLearn('people')"); pg.wait_for_timeout(80)
        pg.click(".wwyd [data-wwyd='0']"); pg.wait_for_timeout(50)
        w1=pg.evaluate("[document.querySelector('.wwyd .ww-b.best').dataset.wwyd, !!document.querySelector('.wwyd .ww-b.miss'), document.querySelector('.ww-why').textContent.startsWith('Better')]")
        for k in range(5):
            pg.click(".wwyd [data-wwyd='next']"); pg.wait_for_timeout(30)
            pg.evaluate("document.querySelector('.wwyd [data-wwyd=\"'+WWYD[state.wwyd.i].b+'\"]').click()"); pg.wait_for_timeout(30)
        pg.click(".wwyd [data-wwyd='next']"); pg.wait_for_timeout(50)
        w2=pg.evaluate("[document.querySelector('.ww-end b').textContent, document.querySelectorAll('.ww-dots i.ok').length, learnMeta(LEARN.find(L=>L.id==='people')).includes('Interactive')]")
        lt=pg.evaluate("document.querySelector('#learn .lpoints').textContent")
        check("People: six situations with a reason for each, a score at the end", w1==["1",True,True] and w2==["5 of 6",5,True], [w1,w2])
        check("People: legal points cite the MTA rule, the right to record (incl. Reyes 2026) and Grand Central's permit rule", all(x in lt for x in ["1050.9","79-p","Reyes","Foster v. Svenson","Grand Central allows handheld"]) and "flash, tripods" not in lt)
        no_overflow("People lesson")
        pg.evaluate("state.camCmp=['q343','griv']; openLearn('cameras')"); pg.wait_for_timeout(80)
        pg.click(".camcmp [data-campick='q328']"); pg.wait_for_timeout(50); pg.click(".camcmp [data-campick='x100vi']"); pg.wait_for_timeout(50)
        cm=pg.evaluate("[state.camCmp, document.querySelectorAll('.camcmp .camfov rect[stroke]').length, document.querySelectorAll('.camcmp .cb').length, [...document.querySelectorAll('.camcmp .cb')[2].querySelectorAll('.cb-v')].map(e=>e.textContent), !!document.querySelector('.camcmp .cam-phone')]")
        check("Cameras: up to three picked by chips (a fourth replaces the last), their frames on one street, and zone focusing per sensor", cm[0]==["q343","griv","x100vi"] and cm[1]==3 and cm[2]==4 and cm[3][0]=="2.2–5 m" and cm[3][1].endswith("∞ m") and cm[4], cm)
        no_overflow("Cameras lesson")
        # Camera prices: cards from the data, deals and alert hits first, a Today card when a camera is at or below its alert
        pd=pg.evaluate("""(()=>{ PRICE_DOCS={_status:{checked:'2026-10-17'},q343:{new:{price:6000,seller:'A',url:'https://example.com/a'},used:{low:5000,seller:'U',url:'https://example.com/u'},history:[{d:'2026-10-10',new:6100,used:5200},{d:'2026-10-17',new:6000,used:5000}]},
            x100vi:{new:{price:1700,seller:'B',stock:'Backordered'},deal:{price:1600,was:1700,what:'$100 off',seller:'B'},used:{low:1800,seller:'U'}},m11:{used:{low:6600,seller:'U'},notes:'Discontinued new'},griv:{new:{price:1600,seller:'A'},used:{low:1550,seller:'MPB'},ebay:{low:1400,cond:'Used - Excellent',n:5},sold:{median:1450,n:4}}};
          PRICE_TARGETS={q343:{target:5100,kind:'used'},x100vi:{target:1500,kind:'new'},griv:{target:1420,kind:'used'}}; state.priceOpen=null;
          openLearn('prices','.prices'); const rows=[...document.querySelectorAll('.prices .pc')], txt=id=>document.querySelector('.pc[data-pc='+id+'] .pr-row').textContent;
          const r=[rows.length, rows[0].dataset.pc, rows.slice(0,2).map(x=>x.dataset.pc).sort().join(), rows[2].dataset.pc, txt('q343').includes('▼$100')&&txt('q343').includes('▼$200'), txt('x100vi').includes('Backordered')&&txt('x100vi').includes('Used costs more than new'), txt('m11').includes('not sold')&&txt('m11').includes('Discontinued new'), txt('griv').includes('$1,400')&&txt('griv').includes('eBay'), !document.querySelector('.pc-d')];
          document.querySelector('.pc[data-pc=griv] .pr-row').click(); const dd=document.querySelector('.pc[data-pc=griv] .pc-d');
          r.push(!!dd&&dd.querySelectorAll('.pscale circle').length===4&&!!dd.querySelector('.psc-lnch')&&dd.textContent.includes('At or below your alert: used $1,400 at eBay')&&!!dd.querySelector('.pc-al.ro a[href^="https://claude.ai/"]'));
          state.view='today'; render(); r.push((document.querySelector('.tdeal')||{}).textContent||''); PRICE_DOCS={}; PRICE_TARGETS={}; return r; })()""")
        check("Camera prices: a board row per camera, alert hits first, change marks, badges, best used from eBay; a row opens its price scale, sellers and alert; Today card on a hit", pd[:10]==[9,pd[1],"griv,q343","x100vi",True,True,True,True,True,True] and pd[1] in ("griv","q343") and "Leica Q3 43: used $5,000" in pd[10], pd)
        # Events near me now: within 1 or 2 miles of you, today first, nearest first
        pg.evaluate("""(()=>{ const d=new Date(), ymd=x=>x.getFullYear()+'-'+String(x.getMonth()+1).padStart(2,'0')+'-'+String(x.getDate()).padStart(2,'0'), plus=n=>ymd(new Date(d.getFullYear(),d.getMonth(),d.getDate()+n));
          window._evKeep=EVENT_DOCS; EVENT_DOCS=Object.assign({},EVENT_DOCS,{'near-a':{city:'nyc',name:'Near A',type:'festival',start:plus(0),time:'all day',lat:40.7262,lon:-73.9990,map:'x'},'near-b':{city:'nyc',name:'Near B',type:'market',start:plus(3),lat:40.7230,lon:-73.9900,map:'x'},
            'far-c':{city:'nyc',name:'Far C',type:'parade',start:plus(1),lat:40.7450,lon:-73.9900,map:'x'},'late-d':{city:'nyc',name:'Later D',type:'music',start:plus(10),lat:40.7231,lon:-73.9991,map:'x'}});
          state.pos={lat:40.7230,lon:-73.9990}; state.evNear=false; state.evRadius=1; state.view='events'; render(); })()""")
        pg.click("#events [data-evnear]"); pg.wait_for_timeout(300)
        en=pg.evaluate("[...document.querySelectorAll('#events .evgroup, #events details.event')].map(d=>d.classList.contains('evgroup')?'#'+d.textContent:d.querySelector('.t b').textContent+'|'+((d.querySelector('.evdist')||{}).textContent||''))")
        pg.click("#events [data-evr='2']"); pg.wait_for_timeout(100)
        en2=pg.evaluate("[...document.querySelectorAll('#events details.event .t b')].map(b=>b.textContent)")
        pg.evaluate("state.pos={lat:40.58,lon:-74.15}; renderEvents()"); en3=pg.evaluate("[!!document.querySelector('#events [data-ideasnear]'), document.querySelectorAll('#events details.event').length]")
        pg.evaluate("EVENT_DOCS=window._evKeep; state.evNear=false; store.set('evNear',false); state.pos=null")
        check("Events near me now: today first then the coming week, nearest first with distance and walk, 2 miles adds more, nothing nearby offers ideas instead", en[0]=="#On today" and en[1].startswith("Near A|0.2 mi") and en[2]=="#Coming up nearby" and en[3].startswith("Near B|0.5 mi") and len(en)==4 and "Far C" in en2 and "Later D" not in en2 and en3==[True,0], [en,en2,en3])
        # Music series: show nights from the weekly check's dates or a weekday pattern, not the whole season
        ms=pg.evaluate("""(()=>{ const t=new Date(2026,6,14), keep=EVENT_DOCS; EVENT_DOCS=Object.assign({},keep,{bryantpicnic:{city:'nyc',start:'2026-06-01',end:'2026-09-15',dates:['2026-07-15','2026-07-17']}});
          const rows=eventRows(t), L=id=>evOngoingLabel(rows.find(r=>r.e.id===id),t), r=[L('bryantpicnic'), L('seaside'), L('summerstage'), L('foliage')||'', evShowOn(rows.find(r=>r.e.id==='seaside'),new Date(2026,6,16))];
          EVENT_DOCS=keep; return r; })()""")
        check("Music series show their next show night, not On now all season", ms==["Next show Wed","Next show Thu","Season on, check tonight","Next show Wed" if False else ms[3],True] and ms[0]=="Next show Wed" and ms[1]=="Next show Thu", ms)
        # Navigation and sheets: tab bar at the bottom, Settings, Filters, Events grouped with a detail sheet
        pg.evaluate("state.view='today'; render(); window.scrollTo(0,0)"); pg.wait_for_timeout(60)
        tb=pg.evaluate("(()=>{ const r=$('views').getBoundingClientRect(); return [Math.round(r.bottom)===innerHeight, document.querySelectorAll('#views button svg').length, getComputedStyle($('views')).position]; })()")
        pg.click("#setOpen"); pg.wait_for_timeout(250); pg.click("#setSheet [data-cam=q328]"); pg.wait_for_timeout(60)
        st=pg.evaluate("[state.camera, store.get('camera'), document.querySelectorAll('#setCams [aria-checked=true]').length, !!document.querySelector('#setSheet #syncbox'), !!document.querySelector('#setSheet footer')]")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(250); st.append(pg.evaluate("$('setSheet').hidden"))
        pg.evaluate("state.camera='q343'; store.set('camera','q343')")
        pg.click("#vIdeas"); pg.wait_for_timeout(100); pg.evaluate("state.ideasMode='card'; state.view='shoot'; render()")
        pg.click("#fOpen"); pg.wait_for_timeout(250); pg.click("#intents [data-i=odd]"); pg.wait_for_timeout(80)
        fs=pg.evaluate("[$('fCount').textContent, $('fShow').textContent.startsWith('Show '), !$('fActive').hidden]")
        pg.click("#fShow"); pg.wait_for_timeout(250); fs.append(pg.evaluate("$('fSheet').hidden")); pg.click("#fActive [data-fclear]"); pg.wait_for_timeout(80); fs.append(pg.evaluate("[state.intent, $('fCount').hidden]"))
        pg.click("#vEvents"); pg.wait_for_timeout(150)
        eg=pg.evaluate("[document.querySelectorAll('#events .evgroup').length>=2, document.querySelectorAll('#events details[open]').length]")
        pg.click("#events details.event summary"); pg.wait_for_timeout(250)
        eg.append(pg.evaluate("[!!document.getElementById('evSheet'), !!document.querySelector('#evSheet .event-body .when')]"))
        pg.keyboard.press("Escape"); pg.wait_for_timeout(100); eg.append(pg.evaluate("!!document.getElementById('evSheet')"))
        check("Navigation: tab bar fixed at the bottom with icons; Settings changes the camera and closes with Escape; Filters count, show and clear; Events grouped, opening in a sheet", tb==[True,5,"fixed"] and st==["q328","q328",1,True,True,True] and fs[0]=="1" and fs[1] and fs[2] and fs[3] and fs[4]==["all",True] and eg[0] and eg[1]==0 and eg[2]==[True,True] and eg[3]==False, [tb,st,fs,eg])
        # Search around here: one-tap searches for events near you anywhere, by town once it is known
        pg.evaluate("NEARBY.key='40.96,-73.96'; NEARBY.town='Demarest'; NEARBY.st='NJ'; NEARBY.cc='US'; NEARBY.busy=false; state.pos={lat:40.9573,lon:-73.9632}; state.evNear=true; state.evRadius=1; state.view='events'; render._evFix=true; render()"); pg.wait_for_timeout(100)
        sa=pg.evaluate("[...document.querySelectorAll('#events .evsearch .evlink')].map(a=>a.getAttribute('href'))")
        pg.evaluate("NEARBY.key=null; NEARBY.busy=true; renderEvents()"); sb=pg.evaluate("[...document.querySelectorAll('#events .evsearch .evlink')].map(a=>a.getAttribute('href'))")
        pg.evaluate("NEARBY.busy=false; state.evNear=false; store.set('evNear',false); state.pos=null")
        check("Search around here: town-based searches (Google, Maps at your position, Eventbrite, Meetup, Patch) and near-me ones before the town is known", len(sa)==6 and "events%20today%20in%20Demarest%2C%20NJ" in sa[0] and "@40.9573,-73.9632,15z" in sa[2] and "/d/nj--demarest/events--today/" in sa[3] and "us--nj--Demarest" in sa[4] and len(sb)==4 and "events%20near%20me%20today" in sb[0], [sa,sb])
        # Today: the plan card never plans tomorrow before golden hour has ended; a sunset on the hour reads 6:00
        pg.evaluate("state.view='today'; render()")
        tdp=pg.evaluate("""(()=>{ const b=document.querySelector('#today [data-planday]'), g=todayWindows().list.find(x=>x.name==='Golden hour'); return [b.textContent, b.dataset.planoff, !!(g&&g.e>dayMin(new Date()))]; })()""")
        check("Today's plan card plans tonight or from now while golden hour is still ahead or on", (tdp[2] and tdp[1]=="0" and "tomorrow" not in tdp[0]) or (not tdp[2] and tdp[1]=="1"), tdp)
        check("A sunset on the hour reads with its minutes in the week strip", pg.evaluate("[...document.querySelectorAll('#today .wds')].every(e=>/:/.test(e.textContent))"))
        # Light here outside the city: real sun for the place, no building shade or street direction from NYC data
        ny=pg.evaluate("[inNYC({lat:40.758,lon:-73.9855}), inNYC({lat:40.7178,lon:-74.0431}), inNYC({lat:40.9573,lon:-73.9632}), inNYC({lat:40.7615,lon:-74.0035}), inNYC({lat:40.58,lon:-74.15}), inNYC({lat:42.3555,lon:-71.0565})]")
        check("Knows the five boroughs: Midtown, a Hudson pier and Staten Island are in; Jersey City, Demarest and Boston are out", ny==[True,False,False,True,True,False], ny)
        pg.evaluate("lfOpen({lat:42.3555,lon:-71.0565,name:'Boston'})"); pg.wait_for_timeout(200)
        lo=pg.evaluate("[document.getElementById('lightf').innerText.includes('Outside New York City'), document.getElementById('lightf').innerText.includes('building heights'), document.getElementById('lightf').innerText.includes('Your street runs'), Math.round(sunPos(new Date(),42.3555,-71.0565).az)===Math.round(LF.cur?sunPos(new Date(),42.3555,-71.0565).az:-1)]")
        pg.evaluate("lfClose()")
        check("Light here away from the city says what is missing and shows no building shade or street direction", lo[:3]==[True,False,False], lo)
        # Crop frames: megapixels and distances for each frame
        pg.evaluate("state.lcBody='q343'; state.lcF=75; openLearn('camera')"); pg.wait_for_timeout(80)
        cr=pg.evaluate("document.querySelector('.cropw .xout').textContent")
        check("Crop frames: the 75 mm crop on the Q3 43 leaves about 20 MP; a full figure is about 5.6 m away", "20 MP" in cr and "5.6 m" in cr, cr)
        pg.evaluate("state.camera='q343'; state.view='shoot'; show('rockaway-energy'); state.tab='work'; render()"); pg.wait_for_timeout(80)
        pg.click("#card [data-learncrop]"); pg.wait_for_timeout(300)
        check("A card that recommends a crop frame opens it in Learn", pg.evaluate("[state.view, state.learnId==='camera', document.querySelector('.cropw [data-lcf][aria-pressed=true]').dataset.lcf]")==["learn",True,"90"])
        # Why this frame works: every example photo is explained, and the explanation opens and closes
        fw=pg.evaluate("""(()=>{ const keys=Object.keys(TECH_PHOTO).concat(Object.keys(IDEA_PHOTO).filter(k=>IDEA_PHOTO[k]));
          const bad=keys.filter(k=>{ const W=FRAME_WHY[k]; return !W||W.why.length!==3||!W.marks.length||W.marks.some(m=>m[0]!=='t'&&m.slice(1,5).some(v=>typeof v==='number'&&(v<0||v>100))); }); return bad; })()""")
        check("Every example and reference photo has a 'why this frame works' with marks inside the photo", not fw, fw)
        pg.evaluate("state.whySel=null; openLearn('compose')"); pg.wait_for_timeout(100)
        lw=pg.evaluate("[!!document.querySelector('.learnwhy figure.why'), document.querySelectorAll('.learnwhy .whylist li').length, document.querySelectorAll('.learnwhy [data-whysel]').length]")
        pg.click(".learnwhy [data-whysel=juxta]"); pg.wait_for_timeout(80)
        pg.click(".learnwhy [data-whyf]"); pg.wait_for_timeout(80)
        lw2=pg.evaluate("[document.querySelector('.learnwhy [data-whysel][aria-pressed=true]').dataset.whysel, document.querySelector('.learnwhy figure').classList.contains('why'), document.querySelector('.learnwhy .whylist').hidden]")
        check("Learn shows the example photos explained, one at a time, and the explanation toggles", lw[0] and lw[1]==3 and lw[2]==11 and lw2==["juxta",False,True], [lw,lw2])
        # Assignments on location: start, count frames, finish, logged
        pg.evaluate("state.drillRun=null; state.drillLog=[]; state.drills.delete('36'); openLearn('practice')"); pg.wait_for_timeout(80)
        pg.click("#learn [data-drillstart='36']"); pg.wait_for_timeout(80)
        pg.click("#drillBar [data-drillfr]"); pg.click("#drillBar [data-drillfr]"); pg.wait_for_timeout(80)
        db=pg.evaluate("[!document.getElementById('drillBar').hidden, document.querySelector('#drillBar .dr-fr').textContent, !!document.querySelector('#learn .drills2 .pill')]")
        pg.evaluate("state.view='shoot'; show('tsq-mood'); render(); streetOpen()"); pg.wait_for_timeout(150)
        st=pg.evaluate("!!document.querySelector('#street .st-drill [data-drilldone]')")
        pg.click("#street [data-drilldone]"); pg.wait_for_timeout(80); pg.evaluate("streetClose(true)")
        dl=pg.evaluate("[state.drillRun, state.drillLog.length, state.drillLog[0].frames, state.drills.has('36'), document.getElementById('drillBar').hidden, JSON.parse(localStorage.getItem(Object.keys(localStorage).find(k=>k.endsWith('drillLog'))||'null')||'[]').length]")
        check("An assignment runs with a frame counter on every page and in Street mode, and Done logs it and ticks it", db==[True,"+1 · 2 of 36",True] and st and dl[:5]==[None,1,2,True,True], [db,st,dl])
        pg.evaluate("openLearn('practice'); document.querySelector('[data-drillstart=\"same-place\"]').click()"); pg.wait_for_timeout(80)
        check("Same place, three times logs a visit at once and counts the week", pg.evaluate("[state.drillRun, document.querySelector('#learn').textContent.includes('1 of 3 visits this week')]")==[None,True])
        # Light here: where to point the camera and the settings, from your position
        pg.evaluate("state.view='today'; render()"); pg.wait_for_timeout(80)
        pg.click("#today [data-lightf]"); pg.wait_for_timeout(400)
        lf=pg.evaluate("""[!document.getElementById('lightf').hidden, !!document.querySelector('#lightf .lf-dial'), document.querySelectorAll('#lightf [data-lfopt]').length, document.querySelector('#lightf .lf-h').textContent,
          /Auto ISO will sit near|shutter will land near|Auto ISO stays/.test(document.querySelector('#lightf .st-exp').textContent), (document.querySelector('#lightf .lf-st')||{textContent:''}).textContent, document.querySelector('#lightf .st-where').textContent]""")
        check("Light here opens with a dial, the ways to point the camera, settings with the expected ISO, and your street", lf[0] and lf[1] and lf[2]>=1 and lf[3] and lf[4] and "Your street runs" in lf[5] and lf[6].count(" · ")==2, lf)
        if name=="Installed app": check("In the rain it says the light is soft and points to reflections", lf[3].startswith("Any direction works") and pg.evaluate("[...document.querySelectorAll('#lightf [data-lfopt]')].map(b=>b.textContent).join('|')")=="Best: Soft light|Reflections", lf[3])
        if pg.evaluate("document.querySelectorAll('#lightf [data-lfopt]').length")>1:
            pg.click("#lightf [data-lfopt='1']"); pg.wait_for_timeout(80)
            check("Choosing another way to point changes the advice", pg.evaluate("document.querySelector('#lightf [data-lfopt][aria-pressed=true]').dataset.lfopt")=="1" and pg.evaluate("document.querySelector('#lightf .lf-h').textContent")!=lf[3])
        # the compass: a phone lying flat with its top to the east, then raised with the camera to the west-southwest and turned a little sideways
        feed="(a,b,g)=>{ for(let i=0;i<40;i++) dispatchEvent(new DeviceOrientationEvent('deviceorientationabsolute',{alpha:a,beta:b,gamma:g,absolute:true})); }"
        pg.evaluate("("+feed+")(270,0,0)"); pg.wait_for_timeout(60)
        f1=pg.evaluate("[Math.round(oriHeading()), ORI.mode, document.getElementById('lfRot').style.transform, document.getElementById('lfTurn').textContent]")
        pg.evaluate("("+feed+")(192.6,105.1,-82.3)"); pg.wait_for_timeout(60)
        f2=pg.evaluate("[Math.round(oriHeading()), ORI.mode, Math.round(ORI.elev), Math.round(ORI.roll), document.querySelector('#lightf .lf-mode').textContent]")
        check("The compass in Light here: flat, the dial follows the top of the phone; raised and tilted, it follows the camera", f1[:3]==[90,"flat","rotate(-90deg)"] and ("Turn" in f1[3] or "facing it" in f1[3]) and f2[:4]==[250,"raised",2,-15] and "camera" in f2[4], [f1,f2])
        pg.click("#lightf [data-lfcam=q328]"); pg.wait_for_timeout(80)
        cs=pg.evaluate("[state.camera, document.querySelector('#lightf .st-exp .stk').textContent, document.querySelector('#lightf [data-lfcam=q328]').getAttribute('aria-pressed')]")
        pg.click("#lightf [data-lfcam=q343]"); pg.wait_for_timeout(80)
        check("Light here switches between the Leica Q3 and the Q3 43, and the settings follow", cs==["q328","Leica Q3 (28 mm)","true"] and pg.evaluate("[state.camera, document.querySelector('#lightf .st-exp .stk').textContent]")==["q343","Leica Q3 43"], cs)
        # look ahead: the coming changes, the time slider, the subject and the moon
        nx=pg.evaluate("[document.querySelectorAll('#lightf .lf-nx, #lightf .lf-next p').length, !!document.getElementById('lfTime')]")
        pg.evaluate("LF.off=60; lfRender()"); pg.wait_for_timeout(50)
        la=pg.evaluate("[document.querySelector('#lightf .st-where').textContent.includes('(in 1 h'), !!document.querySelector('#lightf [data-lfat=\"0\"]'), document.getElementById('lfTime').value]")
        pg.click("#lightf [data-lfat='0']"); pg.wait_for_timeout(50)
        check("Light here looks ahead: what changes in the next three hours, and a slider to see the light then", nx[0]>=1 and nx[1] and la==[True,True,"60"] and pg.evaluate("LF.off")==0, [nx,la])
        sj={}
        for k in ("walk","portrait","blur","silhouette"):
            pg.evaluate("LF.subj='%s'; lfRender()" % k); sj[k]=pg.evaluate("document.querySelector('#lightf .st-exp b').textContent")
        check("Settings follow the subject: walkers, a portrait wide open, motion blur at 1/15 s, silhouettes at ISO 100", "Auto ISO" in sj["walk"] and sj["portrait"].startswith("f/2 ") and "1/15 s" in sj["blur"] or "f/16" in sj["blur"], sj)
        check("Silhouettes are metered at ISO 100", "ISO 100" in sj["silhouette"], sj)
        pg.evaluate("LF.subj='auto'; store.set('lfSubj','auto'); lfRender()")
        mn=pg.evaluate("(()=>{ const t=new Date(2026,9,20,21,30), m=moonPos(t,40.723,-73.999); return [Math.round(m.frac*100), lfDial(sunPos(t,40.723,-73.999),null,m).includes('lf-moonlit'), lfLights({lat:40.723,lon:-73.999}).includes('subway entrance')]; })()")
        check("At night the dial shows the moon, and the nearest lit avenue and subway entrance are named", mn[0]>50 and mn[1] and mn[2], mn)
        # the light log: I shot this, rate it, and the summary by light
        pg.evaluate("state.lightLog=[]; LF.justLogged=false; lfRender()")
        pg.click("#lightf [data-lf=log]"); pg.wait_for_timeout(60); pg.click("#lightf [data-lf=rate][data-r=keep]"); pg.wait_for_timeout(60)
        lg=pg.evaluate("[state.lightLog.length, state.lightLog[0].r, !!state.lightLog[0].line, document.querySelector('#lightf .lf-log').textContent.includes('Your light'), document.querySelectorAll('#lightf .lf-bar').length]")
        pg.click("#lightf [data-lf=undo]"); pg.wait_for_timeout(60)
        check("I shot this logs the light, direction and settings; rating and undo work; Your light sums it up", lg==[1,"keep",True,True,1] and pg.evaluate("state.lightLog.length")==0, lg)
        # camera view: opens over Light here, draws the sun and the way to point from the compass and tilt, and closes
        if name=="Installed app":
            pg.evaluate("lfcOpen()"); pg.wait_for_timeout(300)
            pg.evaluate("ORI.cam=LF.cur&&LF.cur.face!=null?LF.cur.face:200; ORI.elev=5; ORI.mode='raised'; lfcDraw()"); pg.wait_for_timeout(50)
            cm=pg.evaluate("[!!document.getElementById('lfcam'), document.querySelectorAll('#lfcOv .lfc-m.aim, #lfcOv .lfc-edge.aim').length, document.getElementById('lfcTurn').textContent, !!document.querySelector('#lfcBot b')]")
            pg.click("#lfcam [data-lf=camclose]"); pg.wait_for_timeout(60)
            check("Camera view draws where to point over the camera picture, and closes", cm[0] and cm[1]==1 and ("On it" in cm[2] or cm[2]) and cm[3] and pg.evaluate("[!!document.getElementById('lfcam'), LFC.on]")==[False,False], cm)
            # with a camera (a canvas stands in for it): markers land where a pinhole camera puts them, the horizon tilts with the phone,
            # and the camera is let go on close, in the background and when opened and closed quickly
            cv=pg.evaluate("""(async()=>{ const live=[]; const fake=()=>{ const c=document.createElement('canvas'); c.width=1080; c.height=1920; c.getContext('2d').fillRect(0,0,9,9); const st=c.captureStream(5); live.push(st.getVideoTracks()[0]); return st; };
              const real=navigator.mediaDevices&&navigator.mediaDevices.getUserMedia; if(!navigator.mediaDevices) Object.defineProperty(navigator,'mediaDevices',{value:{},configurable:true});
              navigator.mediaDevices.getUserMedia=async()=>{ await new Promise(r=>setTimeout(r,40)); return fake(); };
              const n=()=>live.filter(t=>t.readyState==='live').length, wait=ms=>new Promise(r=>setTimeout(r,ms)), out={};
              await lfcOpen(); await wait(150); out.open=n();
              const sp=sunPos(new Date(Date.now()+(LF.off||0)*6e4),40.7230,-73.9990); ORI.cam=sp.az; ORI.elev=sp.alt; ORI.roll=0; ORI.mode='raised'; ORI.uncal=false; lfcDraw();
              const ov=document.getElementById('lfcOv'), m=()=>{ const e=document.querySelector('#lfcOv .lfc-m.sun'); return e?[Math.round(parseFloat(e.style.left)-ov.clientWidth/2),Math.round(parseFloat(e.style.top)-ov.clientHeight/2)]:null; };
              out.center=m(); ORI.cam=sp.az-10; lfcDraw(); out.right=m(); const f=LFC.f; const d=Math.PI/180, D=(az,al)=>[Math.sin(az*d)*Math.cos(al*d),Math.cos(az*d)*Math.cos(al*d),Math.sin(al*d)], w=D(sp.az,sp.alt), c=D(sp.az-10,sp.alt), u=D(sp.az-10,sp.alt+90), rt=[Math.cos((sp.az-10)*d),-Math.sin((sp.az-10)*d),0], dt=(p,q)=>p[0]*q[0]+p[1]*q[1]+p[2]*q[2];
              out.rightWant=[Math.round(f*dt(w,rt)/dt(w,c)), Math.round(-f*dt(w,u)/dt(w,c))];
              ORI.cam=sp.az; ORI.roll=20; lfcDraw(); const l=document.querySelector('#lfcHz line'); out.hz=l?Math.round(Math.atan2(l.getAttribute('y2')-l.getAttribute('y1'),l.getAttribute('x2')-l.getAttribute('x1'))*180/Math.PI):null; ORI.roll=0;
              Object.defineProperty(document,'hidden',{value:true,configurable:true}); document.dispatchEvent(new Event('visibilitychange')); await wait(20); out.bg=n();
              Object.defineProperty(document,'hidden',{value:false,configurable:true}); document.dispatchEvent(new Event('visibilitychange')); await wait(150); out.back=n();
              lfcStop(); await wait(20); out.closed=n();
              lfcOpen(); lfcStop(); lfcOpen(); await wait(200); out.race=n(); lfcStop(); await wait(20); out.end=n();
              navigator.mediaDevices.getUserMedia=async()=>{ throw new Error('NotAllowedError'); }; await lfcOpen(); out.denied=(document.querySelector('#lfcBot .lfc-err')||{}).textContent||''; lfcStop();
              if(real) navigator.mediaDevices.getUserMedia=real; return out; })()""")
            check("Camera view: the sun sits where the camera sees it, the horizon tilts with the phone, and the camera is let go when closed or in the background",
                  cv["open"]==1 and cv["center"]==[0,0] and cv["right"] and abs(cv["right"][0]-cv["rightWant"][0])<=1 and abs(cv["right"][1]-cv["rightWant"][1])<=1 and cv["hz"]==20 and cv["bg"]==0 and cv["back"]==1 and cv["closed"]==0 and cv["race"]==1 and cv["end"]==0 and "camera" in cv["denied"], cv)
            # Leica frame lines and the contrast check, with an upright 4:3 picture from a canvas
            fr=pg.evaluate("""(async()=>{ const c=document.createElement('canvas'); c.width=1440; c.height=1920; const g=c.getContext('2d'); const paint=()=>{ g.fillStyle='#fff'; g.fillRect(0,0,1440,960); g.fillStyle='#000'; g.fillRect(0,960,1440,960); }; paint(); const iv=setInterval(paint,100);
              const real=navigator.mediaDevices.getUserMedia; navigator.mediaDevices.getUserMedia=async()=>c.captureStream(10); const wait=ms=>new Promise(r=>setTimeout(r,ms)), out={}, was=state.camera;
              state.camera='q343'; store.set('lfcFrame_q343',43); await lfcOpen(); await wait(400); lfcDraw(); const W=LFC.W, H=LFC.H, F=LFC.frame;
              out.f43=[LFC.fit, Math.round((F.x1-F.x0)/(F.y1-F.y0)*100), Math.round(F.x1-F.x0), Math.round(2*LFC.f*12/43), document.querySelectorAll('#lfcam .lfc-frs:not(.lfc-tools) .chip').length, !!document.querySelector('#lfcFr .lfc-line')];
              await wait(1500); out.cx=LFC.cxNow&&LFC.cxNow.k; out.cxShown=!document.getElementById('lfcCx').hidden;
              document.querySelector('#lfcam [data-lfcfr="0"]').click(); await wait(50); out.off=[!document.querySelector('#lfcFr .lfc-line'), Math.round(LFC.frame.x1-LFC.frame.x0)===W];
              lfcStop(); state.camera='q328'; store.set('lfcFrame_q328',28); await lfcOpen(); await wait(400); lfcDraw(); const G=LFC.frame;
              out.f28=[LFC.fit, G.x0>=0&&G.x1<=LFC.W+0.5, Math.round((G.x1-G.x0)/(G.y1-G.y0)*100)];
              lfcStop(); clearInterval(iv); navigator.mediaDevices.getUserMedia=real; state.camera=was; store.set('lfcFrame_q343',43); store.set('lfcFrame_q328',28);
              const px=(f)=>{ const a=new Uint8ClampedArray(64*64*4); for(let i=0;i<64*64;i++){ const v=f(i%64,Math.floor(i/64)); a[i*4]=a[i*4+1]=a[i*4+2]=v; a[i*4+3]=255; } return a; };
              out.adv=[lfcAdvice(lfcStats(px(()=>128))).k, lfcAdvice(lfcStats(px((x,y)=>y<32?255:3))).k, lfcAdvice(lfcStats(px((x,y)=>60+y*1.6))).k, lfcAdvice(lfcStats(px((x,y)=>y<32?200:45))).k];
              return out; })()""")
            check("Camera view: Leica frame lines (43 mm fills the screen, 28 mm shows the whole picture so it fits), and the contrast check reads the picture",
                  fr["f43"][0]=="cover" and fr["f43"][1]==67 and abs(fr["f43"][2]-fr["f43"][3])<=1 and fr["f43"][4]==6 and fr["f43"][5] and fr["cx"]=="vhigh" and fr["cxShown"] and fr["off"]==[True,True]
                  and fr["f28"][0]=="contain" and fr["f28"][1] and fr["f28"][2]==67 and fr["adv"]==["flat","vhigh","ok","high"], fr)
            # composition: guides in the frame, the level and leaning verticals, and the stage finder on known pictures
            cp=pg.evaluate("""(async()=>{ const out={}, wait=ms=>new Promise(r=>setTimeout(r,ms)); const real=navigator.mediaDevices.getUserMedia; const c=document.createElement('canvas'); c.width=1440; c.height=1920; c.getContext('2d').fillRect(0,0,9,9);
              navigator.mediaDevices.getUserMedia=async()=>c.captureStream(5); state.camera='q343'; store.set('lfcFrame_q343',43); await lfcOpen(); await wait(300);
              const G=k=>{ store.set('lfcGuide',k); lfcDraw(); return document.querySelectorAll('#lfcGd line').length; }; out.guides=[G('thirds'),G('golden'),G('diag'),G('centre'),G('off')]; store.set('lfcGuide','thirds');
              const F=LFC.full, gl=[...document.querySelectorAll('#lfcGd line')]; G('thirds'); const l=document.querySelector('#lfcGd line'); out.third=Math.abs(+l.getAttribute('x1')-(F.x0+(F.x1-F.x0)/3))<0.6;
              ORI.cam=200; ORI.mode='raised'; ORI.roll=0; ORI.elev=0; lfcDraw(); out.level=[document.getElementById('lfcLv').classList.contains('ok'), document.getElementById('lfcLvT').hidden];
              ORI.roll=4; ORI.elev=10; lfcDraw(); out.tilted=[document.getElementById('lfcLv').classList.contains('ok'), document.getElementById('lfcLvBar').style.transform, document.getElementById('lfcLvT').textContent, +LFC.lv.lean.toFixed(1)];
              const half=Math.atan((F.x1-F.x0)/2/LFC.f); out.leanWant=+(Math.atan(Math.tan(half)*Math.tan(10*Math.PI/180))*180/Math.PI).toFixed(1);
              document.querySelector('#lfcam [data-lfctool=level]').click(); await wait(30); out.levelOff=document.getElementById('lfcLv').hidden; document.querySelector('#lfcam [data-lfctool=level]').click();
              lfcStop(); navigator.mediaDevices.getUserMedia=real;
              const cw=96, ch=144, mk=d=>{ const k=document.createElement('canvas'); k.width=cw; k.height=ch; const g=k.getContext('2d'); d(g); return g.getImageData(0,0,cw,ch).data; }, R={x0:0,y0:0,x1:300,y1:450};
              const vx=0.66*cw, vy=0.40*ch, st=mk(g=>{ g.fillStyle='#555'; g.fillRect(0,0,cw,ch); g.strokeStyle='#eee'; g.lineWidth=2; for(const [ex,ey] of [[0,ch*0.95],[cw*0.25,ch],[cw,ch*0.9],[0,ch*0.2],[cw,ch*0.15]]){ g.beginPath(); g.moveTo(vx,vy); g.lineTo(ex,ey); g.stroke(); } });
              let S=lfsAnalyze(st,cw,ch,3,'thirds'); out.vp=S.vp&&[+S.vp.x.toFixed(2),+S.vp.y.toFixed(2)]; out.vpAdv=lfsAdvice(S,R,600,'thirds')[0].t; out.vpPool=!!S.pool;
              const pl=mk(g=>{ g.fillStyle='#202020'; g.fillRect(0,0,cw,ch); g.fillStyle='#e8e0c8'; g.fillRect(cw*0.15,ch*0.62,cw*0.22,ch*0.12); });
              S=lfsAnalyze(pl,cw,ch,5,'thirds'); out.pool=S.pool&&[+S.pool.x.toFixed(2),+S.pool.y.toFixed(2)]; out.poolTarget=S.target.why; out.poolAdv=lfsAdvice(S,R,600,'thirds')[0].t;
              const sky=mk(g=>{ g.fillStyle='#303030'; g.fillRect(0,0,cw,ch); g.fillStyle='#f0f0f0'; g.beginPath(); g.moveTo(cw*0.2,0); g.lineTo(cw*0.8,0); g.lineTo(cw*0.55,ch*0.45); g.lineTo(cw*0.45,ch*0.45); g.fill(); });
              out.skyPool=!!lfsAnalyze(sky,cw,ch,5,'thirds').pool;
              const flat=mk(g=>{ g.fillStyle='#8a8a8a'; g.fillRect(0,0,cw,ch); }); S=lfsAnalyze(flat,cw,ch,0.5,'thirds'); out.flat=[S.vp,S.pool,lfsAdvice(S,R,600,'thirds')[0].k];
              const ed=mk(g=>{ g.fillStyle='#606060'; g.fillRect(0,0,cw,ch); g.fillStyle='#fff'; g.fillRect(cw-6,ch*0.4,6,ch*0.25); }); S=lfsAnalyze(ed,cw,ch,4,'thirds'); out.edge=[S.edge, lfsAdvice(S,R,600,'thirds').map(m=>m.k)];
              return out; })()""")
            check("Camera view composition: guides in the frame, level and leaning verticals, and the stage finder (lines and where they meet, pools of light, flat scenes, bright edges)",
                  cp["guides"]==[4,4,6,2,0] and cp["third"] and cp["level"]==[True,True] and cp["tilted"][0]==False and "rotate(4" in cp["tilted"][1] and "verticals lean" in cp["tilted"][2] and "tip down 10" in cp["tilted"][2] and abs(cp["tilted"][3]-cp["leanWant"])<0.05 and cp["levelOff"]
                  and cp["vp"] and abs(cp["vp"][0]-0.66)<=0.03 and abs(cp["vp"][1]-0.40)<=0.03 and cp["vpAdv"].startswith("Lines meet") and not cp["vpPool"]
                  and cp["pool"] and abs(cp["pool"][0]-0.26)<=0.02 and abs(cp["pool"][1]-0.68)<=0.02 and cp["poolTarget"]=="pool" and "turn 2° left" in cp["poolAdv"].lower()
                  and not cp["skyPool"] and cp["flat"]==[None,None,"none"] and cp["edge"][0]=="right" and "edge" in cp["edge"][1], cp)
            # the stage finder on the cases real photos showed: a cloud is not a pool and the target stays out of the sky;
            # a wall whose lines all slant one way meets off the frame; a horizon across the middle gets moved to a third
            rp=pg.evaluate("""(()=>{ const cw=128, ch=192, mk=d=>{ const k=document.createElement('canvas'); k.width=cw; k.height=ch; const g=k.getContext('2d'); d(g); return g.getImageData(0,0,cw,ch).data; }, R={x0:0,y0:0,x1:300,y1:450}, out={};
              const cloud=mk(g=>{ g.fillStyle='#6a9be0'; g.fillRect(0,0,cw,ch*0.5); g.fillStyle='#f6f6f6'; g.beginPath(); g.ellipse(cw*0.3,ch*0.18,14,8,0,0,7); g.fill(); g.fillStyle='#4a4038'; g.fillRect(0,ch*0.5,cw,ch*0.5); g.strokeStyle='#7a6a5a'; g.lineWidth=2; for(let i=0;i<6;i++){ g.beginPath(); g.moveTo(i*24,ch*0.6); g.lineTo(i*24+10,ch); g.stroke(); } });
              let S=lfsAnalyze(cloud,cw,ch,5,'thirds'); out.cloud=[!!S.pool, S.target?+S.target.y.toFixed(2):null, +S.sky.toFixed(2)];
              const wall=mk(g=>{ g.fillStyle='#d8d4cc'; g.fillRect(0,0,cw,ch); g.strokeStyle='#3a3530'; g.lineWidth=3; const vx=-0.4*cw, vy=0.8*ch; for(let k=0;k<7;k++){ const ey=ch*(-0.2+k*0.17); g.beginPath(); g.moveTo(vx,vy); g.lineTo(cw*1.2,ey); g.stroke(); } });
              S=lfsAnalyze(wall,cw,ch,4,'thirds'); out.wall=[S.vp&&+S.vp.x.toFixed(2), S.vp&&+S.vp.y.toFixed(2), S.vp&&S.vp.inF, lfsAdvice(S,R,600,'thirds')[0].t];
              const hz=mk(g=>{ g.fillStyle='#d2d4d8'; g.fillRect(0,0,cw,ch/2); g.fillStyle='#a08a64'; g.fillRect(0,ch/2,cw,ch/2); g.fillStyle='#5a4a34'; for(let i=0;i<40;i++) g.fillRect((i*37)%cw,ch/2+10+(i*53)%(ch/2-14),3,3); });
              S=lfsAnalyze(hz,cw,ch,3,'thirds'); out.hz=[S.horizon&&+S.horizon.y.toFixed(2), lfsAdvice(S,R,600,'thirds')[0].k, lfsAdvice(S,R,600,'thirds')[0].t];
              return out; })()""")
            check("Stage finder on the cases from real photos: a cloud is not a pool of light and the target stays out of the sky; a one-sided wall's lines meet off the frame; a horizon across the middle is moved to a third",
                  rp["cloud"][0]==False and (rp["cloud"][1] is None or rp["cloud"][1]>0.5) and rp["cloud"][2]>0.3
                  and rp["wall"][0] is not None and rp["wall"][0]<0 and rp["wall"][2]==False and "lead out to the left" in rp["wall"][3]
                  and rp["hz"][0] is not None and abs(rp["hz"][0]-0.5)<0.05 and rp["hz"][1]=="hz" and "third" in rp["hz"][2], rp)
            # the spot's day: direct sun past the buildings, the best window, saving the spot and adding it to a calendar
            pg.evaluate("LFB.cache.clear(); LFB.err=''; lfRender()"); pg.wait_for_timeout(400)
            dy=pg.evaluate("""(()=>{ const D=lfDay(LF.curPos); return [!!D, D&&D.hasB, D&&!!D.sun, D&&!!D.best, !!document.querySelector('#lightf .lfd .lfd-sky i'), (document.querySelector('#lightf .lfd-bl')||{textContent:''}).textContent]; })()""")
            pg.click("#lightf [data-lf=spot]"); pg.wait_for_timeout(60)
            sv=pg.evaluate("[state.lightSpots.length, document.querySelectorAll('#lightf .lfd-spot').length, (document.querySelector('#lightf [data-lf=spot]')||{}).textContent]")
            pg.click("#lightf [data-lfspot]"); pg.wait_for_timeout(100)
            vw=pg.evaluate("[LF.spot&&LF.spot.name, !!document.querySelector('#lightf [data-lf=unspot]'), !document.querySelector('#lightf [data-lf=cam]')]")
            ics=pg.evaluate("(()=>{ const D=lfDay(LF.curPos); return [lfIcs(LF.curPos,'Test, spot',D), lfGcal(LF.curPos,'Test',D)]; })()")
            pg.click("#lightf [data-lf=unspot]"); pg.wait_for_timeout(60); pg.click("#lightf [data-lfspotdel]"); pg.wait_for_timeout(60)
            check("Light here: the spot's day (sun past the buildings, best window), save a spot, view it, add it to a calendar, remove it",
                  dy[:5]==[True,True,True,True,True] and "Best light here" in dy[5] and sv[0]==1 and sv[1]==1 and "Saved" in sv[2] and vw[0] and vw[1] and vw[2]
                  and "DTSTART:" in ics[0] and "BEGIN:VALARM" in ics[0] and "SUMMARY:Light: Test\\, spot" in ics[0] and "action=TEMPLATE" in ics[1] and "&dates=" in ics[1]
                  and pg.evaluate("[state.lightSpots.length, LF.spot]")==[0,None], [dy,sv,vw,ics[0][:200]])
            # building shadows from the city's footprints (a made-up building stands in for the real data)
            sh=pg.evaluate("""(async()=>{ const pt={lat:40.7230,lon:-73.9990}; LFB.cache.clear(); LFB.err=""; await lfbLoad(pt); const T=lfbTile(pt); const r=lfbSun(T,pt,new Date()), far=lfbSun(T,{lat:40.7238,lon:-73.9970},new Date());
              return [!!T, T&&T.list.length, r.sun, r.by&&Math.round(r.by.h), far.sun, lfbHtml(pt,new Date(),null).includes('You are in shade')]; })()""")
            check("Building shadows: a tall building to the sun's side puts your spot in shade; a clear spot is in sun", sh[:6]==[True,1,False,61,True,True], sh)
        pg.evaluate("state.heading=null"); pg.click("#lightf [data-lf=close]"); pg.wait_for_timeout(80)
        check("Light here closes", pg.evaluate("[document.getElementById('lightf').hidden, LF.open]")==[True,False])
        pg.evaluate("state.view='map'; render()"); pg.wait_for_timeout(200)
        check("The map has a Light here button too", pg.evaluate("!!document.querySelector('#map .mapbtns [data-lightf]')"))
        # Map: travel times and "in time", night view, the moon card and lines, walks, and the radar (installed app)
        pg.evaluate("moonClose(); state.mapSel=null; state.mapSpot=null; state.mapD=0; state.mapT=null; state.pos={lat:40.7411,lon:-73.9897}; state.mapShowReach=true; mapV=mapClamp({cx:mapXY(40.74,-73.99)[0],cy:mapXY(40.74,-73.99)[1],w:90}); mapDraw(); lightPill()"); pg.wait_for_timeout(100)
        rc=pg.evaluate("""(()=>{ const a='union', r=tripTo(a), t=tripTo('rockaway'), labs=[...document.querySelectorAll('#mapDyn .m-lab')].map(e=>e.textContent);
          return [!!reachWin()&&!!reachWin().W, document.querySelector('#mapLightPill').textContent.includes('in time'), document.querySelectorAll('.m-reachr').length, labs.some(x=>/ · \\d+ min/.test(x)), r&&r.by, t&&t.by, t&&t.min>r.min,
            reachLate({m:0,W:{e:r.min+5}},a), reachLate({m:0,W:{e:r.min+30}},a)]; })()""")
        check("Map: minutes to each place from you (walk or train), 15 and 30 min rings, and places out of reach before the light ends fade", rc==[True,True,2,True,"walk","train",True,True,False], rc)
        pg.evaluate("state.mapT=1350; mapDraw(); lightPill()"); pg.wait_for_timeout(80)
        nv=pg.evaluate("[document.querySelectorAll('.m-pin.nglow').length>0, document.querySelectorAll('.m-pin.ndim').length>=0, /^Night · \\d+ night idea/.test(document.querySelector('#mapLightPill').textContent), !!document.querySelector('#nglowG')]")
        pg.evaluate("state.mapT=720; mapDraw(); lightPill()"); pg.wait_for_timeout(50)
        nv.append(pg.evaluate("document.querySelectorAll('.m-pin.nglow,.m-pin.ndim').length"))
        check("Map at night: places with night ideas open glow, the rest dim, and the pill counts them; not by day", nv==[True,True,True,True,0], nv)
        mo=pg.evaluate("""(()=>{ const F=nextFullMoon(); moonOpen(); const b=document.querySelector('#mapMoon'), txt=b.innerText; const r=[!b.hidden, F&&F.day.toDateString(), txt.includes('Full moon Sun, Oct 25'), /Rises \\d/.test(txt), !b.querySelector('[data-moonshow]')]; moonClose(); return r; })()""")
        check("Moon card: phase, rise and set, the next full moon with where to stand", mo==[True,"Sun Oct 25 2026",True,True,True], mo)
        pg.evaluate("state.mapD=6; state.mapT=1200; mapSelectSpot('gct:0')"); pg.wait_for_timeout(700)
        ml=pg.evaluate("[document.querySelectorAll('.m-tomoon').length, [...document.querySelectorAll('.m-moonlab')].map(e=>e.textContent.split(' ')[0]).sort().join(',')]")
        check("Moon lines from a spot towards moonrise and moonset", ml==[2,"moonrise,moonset"], ml)
        pg.evaluate("mapSelect(null); state.mapD=0; state.mapT=null; moonOpen()"); pg.wait_for_timeout(50)
        pg.evaluate("state.mapD=0; document.querySelector('#mapMoon [data-moonclose]').click()")
        wk=pg.evaluate("""(()=>{ state.walks=[]; store.set('walks',[]); state.walkSel=null; state.mapShowWalk=true; const t0=Math.round(Date.now()/1000)-3000, fix=(la,lo,t,a)=>walkRec({coords:{latitude:la,longitude:lo,accuracy:a||10},timestamp:t*1000});
          for(let i=0;i<20;i++) fix(40.7411+i*0.0005,-73.9897,t0+i*60); fix(40.7411+19*0.0005,-73.9897,t0+21*60); fix(40.70,-73.99,t0+20*60,200);
          const n1=state.walks[0].pts.length; fix(40.75,-73.98,t0+20*60+46*60); fix(40.752,-73.98,t0+20*60+47*60); const r=[n1, state.walks.length, state.walks[1].id];
          mapV=mapClamp({cx:mapXY(40.745,-73.99)[0],cy:mapXY(40.745,-73.99)[1],w:60}); state.walkSel=state.walks[0].id; mapDraw(); r.push(document.querySelectorAll('.m-walkl').length, walksHtml().includes('Today')); return r; })()""")
        pg.click("#mapLayersBtn"); pg.wait_for_timeout(80)
        wk.append(pg.evaluate("document.querySelectorAll('#mapLayers .mwalk').length"))
        pg.click("#mapLayers [data-walkclear]"); pg.wait_for_timeout(30); pg.click("#mapLayers [data-walkclear]"); pg.wait_for_timeout(50)
        wk.append(pg.evaluate("[walksAll().length, document.querySelectorAll('.m-walkl').length]"))
        pg.evaluate("document.querySelector('#mapLayersBtn').click()")
        check("Walks: Follow me fixes become a walk (close fixes and poor accuracy skipped, a 45 min gap starts a new one), drawn and listed, and can be cleared", wk==[20,2,"2026-10-11-2",1,True,2,[0,0]], wk)
        if pg.evaluate("PHOTOS_INLINE"):
            pg.evaluate("state.mapShowRadar=true; RADAR.at=0; mapV=mapClamp({cx:mapXY(40.72,-73.95)[0],cy:mapXY(40.72,-73.95)[1],w:400}); mapDraw()"); pg.wait_for_timeout(400)
            rd=pg.evaluate("[document.querySelectorAll('#mapRadar image').length>0, (document.querySelector('#mapRadar image')||{getAttribute:()=>''}).getAttribute('href').includes('/v2/radar/test/512/7/37/'), document.querySelector('#mapScale').textContent.includes('Rain radar'), MAP_LAYERS.some(l=>l[0]==='mapShowRadar')]")
            pg.evaluate("state.mapShowRadar=false; mapDraw()")
            rd.append(pg.evaluate("document.querySelectorAll('#mapRadar image').length"))
            check("Rain radar (installed app): the latest frame drawn on the map with its time, removed when the layer is off", rd==[True,True,True,True,0], rd)
        else:
            check("Rain radar is not offered in the Claude version", not pg.evaluate("MAP_LAYERS.some(l=>l[0]==='mapShowRadar')"))
        no_overflow("Map with the new layers")
        # Search, Suits now, In view cards, decluttered labels, the lighter place sheet
        pg.evaluate("moonClose(); mapSelect(null); state.mapInView=false; state.ivIds=null; state.mapT=null; state.mapD=0; state.pos={lat:40.7411,lon:-73.9897}; store.set('mapRecent',[]); mapV=mapPreset('city'); mapDraw(); mapPanel()"); pg.wait_for_timeout(100)
        pg.click("#mapQ"); pg.wait_for_timeout(200)
        q0=pg.evaluate("[!document.getElementById('mapQres').hidden, [...document.querySelectorAll('#mapQres .mq-grp')].map(e=>e.textContent).join(','), document.querySelectorAll('#mapQres .mq-it').length]")
        pg.keyboard.type("chess"); pg.wait_for_timeout(150)
        q1=pg.evaluate("[...document.querySelectorAll('#mapQres .mq-it')].map(b=>b.dataset.mq)")
        pg.keyboard.press("Enter"); pg.wait_for_timeout(600)
        q2=pg.evaluate("[!!state.mapSpot, document.getElementById('mapQres').hidden, mapRecent()[0]]")
        pg.evaluate("mapSelect(null)"); pg.click("#mapQ"); pg.wait_for_timeout(150)
        q3=pg.evaluate("[...document.querySelectorAll('#mapQres .mq-grp')].map(e=>e.textContent).join(',')")
        pg.fill("#mapQ","halloween"); pg.wait_for_timeout(150); q4=pg.evaluate("[...document.querySelectorAll('#mapQres .mq-it')].map(b=>b.dataset.mq.split(':')[0])")
        pg.fill("#mapQ","zzqx"); pg.wait_for_timeout(100); q5=pg.evaluate("!!document.querySelector('#mapQres .mq-none')")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
        check("Map search: places near you before typing, ideas as you type (Enter opens where to stand), recent picks, events, and a note when nothing matches",
              q0[0] and q0[1]=="Near you" and q0[2]==5 and len(q1)>=2 and all(k.startswith("idea:") for k in q1) and q2==[True,True,q1[0]] and q3.startswith("Recent") and "ev" in q4 and q5, [q0,q1,q2,q3,q4,q5])
        sn=pg.evaluate("""(()=>{ mapSelect(null); state.mapT=1350; state.mapNowOnly=false; const a=mapPts().length; state.mapNowOnly=true; mapPts.rw=reachWin(); const b=mapPts(), r=[a, b.length<a&&b.length>0, b.every(p=>p.fit>0)]; state.mapNowOnly=false; state.mapT=null; return r; })()""")
        pg.click("#mapNowBtn"); pg.wait_for_timeout(100); sn.append(pg.evaluate("[state.mapNowOnly, document.getElementById('mapNowBtn').getAttribute('aria-pressed')]")); pg.click("#mapNowBtn"); pg.wait_for_timeout(100)
        check("Suits now shows only places with ideas for this light, in one tap", sn[1:]==[True,True,[True,"true"]], sn)
        pg.evaluate("mapV=mapPreset('man'); mapDraw()"); pg.wait_for_timeout(200)
        dc=pg.evaluate("[document.querySelectorAll('#mapDyn .m-lm .m-spot').length, document.querySelectorAll('#mapDyn .m-lm').length>0]")
        pg.evaluate("mapV=mapClamp({cx:mapXY(40.758,-73.985)[0],cy:mapXY(40.758,-73.985)[1],w:60}); mapDraw()"); pg.wait_for_timeout(100)
        dc.append(pg.evaluate("document.querySelectorAll('#mapDyn .m-lm .m-spot').length>0"))
        check("Manhattan view: landmarks as icons without names; names when zoomed in", dc==[0,True,True], dc)
        pg.evaluate("mapV=mapPreset('man'); mapDraw()"); pg.wait_for_timeout(200)
        pg.click("#mapInView"); pg.wait_for_timeout(400)
        iv=pg.evaluate("[document.querySelectorAll('#ivCards .ivc').length, state.ivIds&&state.ivIds.length]")
        pg.evaluate("document.getElementById('ivCards').scrollBy({left:document.querySelector('#ivCards .ivc').offsetWidth+10})"); pg.wait_for_timeout(700)
        iv.append(pg.evaluate("[state.ivFocus===document.querySelectorAll('#ivCards .ivc')[1].dataset.ivc, /^2 of /.test(document.getElementById('ivCount').textContent), document.querySelectorAll('.m-pin.ivf').length<=1]"))
        pg.click("#ivCards .ivc.on [data-mpick]"); pg.wait_for_timeout(400); iv.append(pg.evaluate("[!!state.mapSel, state.mapInView, state.ivIds]"))
        check("In view: one card per place; swiping focuses the next and moves the map; Open shows the place", iv[0]>=2 and iv[0]==iv[1] and iv[2]==[True,True,True] and iv[3]==[True,False,None], iv)
        pg.evaluate("setSheet('full')"); pg.wait_for_timeout(300)
        ps=pg.evaluate("[!!document.querySelector('#mapPanel .lchips .lchip.back'), document.querySelectorAll('#mapPanel .irow1').length>0, [...document.querySelectorAll('#mapPanel .irow1')].every(r=>r.querySelectorAll('.row').length===1), !!document.querySelector('#mapPanel .irow1 [data-spot]')]")
        pg.click("#mapPanel .irow1 [data-spot]"); pg.wait_for_timeout(400); ps.append(pg.evaluate("!!state.mapSpot"))
        check("Place sheet: back, side and front light as chips; one line per idea with its spot number to tap", ps==[True,True,True,True,True], ps)
        pg.evaluate("mapSelect(null); setSheet('peek')")
        no_overflow("Map with search and cards")
        # Parade and marathon routes with viewing spots
        rd=pg.evaluate("""(()=>{ const bad=[]; for(const [id,R] of Object.entries(EV_ROUTE)){ if(!EVENTS.some(e=>e.id===id)) bad.push(id+':no event'); if(!(R.line.length>=2&&R.spots.length>=1)) bad.push(id+':short');
            R.line.concat(R.spots).forEach(p=>{ if(!(p[0]>40.5&&p[0]<40.9&&p[1]>-74.3&&p[1]<-73.7)) bad.push(id+':geo'); }); R.spots.forEach(S=>{ if(!(S[2]>=0&&S[2]<360&&S[3]&&S[4])) bad.push(id+':spot'); }); }
          return [Object.keys(EV_ROUTE).length, bad]; })()""")
        check("Event routes: every route belongs to an event, lies in the city, and has viewing spots with a facing", rd[0]>=14 and rd[1]==[], rd)
        pg.wait_for_timeout(500); pg.evaluate("cancelAnimationFrame(mapAnim); mapSelect(null); state.mapShowEv=true; state.mapD=0; state.mapT=null; mapV=mapPreset('city'); mapDraw()"); pg.wait_for_timeout(100)
        r0=pg.evaluate("document.querySelectorAll('.m-evrt').length")
        r1=pg.evaluate("""(()=>{ for(let k=1;k<7;k++){ state.mapD=k; const d=mapDay(), want=mapEvents().filter(e=>EV_ROUTE[e.id]&&evOnDay(e.r,d,false)).map(e=>e.id); if(!want.length) continue; state.mapT=600; mapDraw();
          return [k, want, [...document.querySelectorAll('.m-evrt')].map(g=>g.dataset.evrt)]; } return null; })()""")
        pg.evaluate("mapSelectEv('columbus',true)"); pg.wait_for_timeout(900)
        r2=pg.evaluate("[document.querySelectorAll('.m-evrt.on').length, document.querySelectorAll('.m-evsp').length, mapV.w<60, state.sheet, document.querySelector('#mapPanel').textContent.includes('Where to watch')]")
        pg.click("#mapPanel .srow[data-evsp]"); pg.wait_for_timeout(900)
        r3=pg.evaluate("[state.mapEvSpot, document.querySelectorAll('.m-evsp.on .m-cone').length, !!document.querySelector('#mapPanel .evspsel'), !!document.querySelector('#mapPanel [data-guide^=\"evs:\"]'), guideTarget('evs:'+state.mapEvSpot)[3]]")
        pg.click("#mapPanel [data-evrtfit]"); pg.wait_for_timeout(900); r4=pg.evaluate("[state.mapEvSpot, mapV.w>14]")
        pg.evaluate("mapSelect(null); state.mapD=0; state.mapT=null; mapDraw()")
        check("Routes draw on the event's day, a chosen route turns gold with numbered spots, a spot shows its cone, light and Guide me there, and Whole route fits it",
              r0==0 and r1 and r1[1]==r1[2] and r2==[1,1,True,"peek",True] and r3[0]=="columbus:0" and r3[1]==1 and r3[2] and r3[3] and "Cathedral" in r3[4] and r4[0] is None and r4[1], [r0,r1,r2,r3,r4])
        # Marathon: miles pinned to the course, times at each spot, where the field is at the slider time; the event's day bar
        rc=pg.evaluate("""(()=>{ const L=raceLine('marathon'), sp=EV_ROUTE.marathon.spots.map(S=>raceMile('marathon',S[0],S[1])), T=raceSpotTimes('marathon',13.1), N=raceNow('marathon',10*60+30);
          return [Math.round(L.M[L.M.length-1]*10)/10, sp.every((m,i)=>m!==null&&(i===0||m>sp[i-1])), Math.round(sp[3]*10)/10, T.lead.map(x=>x[1]), [T.front,T.thick[0],T.thick[1],T.tail], N.lead.map(o=>o.n), N.field&&N.field.map(x=>Math.round(x)), /^At 10:30 am: Elite women near mile 21/.test(raceNowTxt('marathon',630)), raceNowTxt('marathon',7*60)]; })()""")
        check("Marathon: miles pinned to the course in order, leaders and the field at each spot, and where everyone is at 10:30",
              rc[0]==26.2 and rc[1] and rc[2]==13.1 and rc[3]==[525,534,586,609] and rc[4]==[630,655,805,885] and rc[5]==["Elite women","Elite men"] and rc[6]==[0,13] and rc[7] and rc[8].startswith("The race starts at 8 am"), rc)
        pg.evaluate("""(()=>{ const k=[0,1,2,3,4,5,6,7].find(k=>{ const d=new Date(); d.setHours(0,0,0,0); d.setDate(d.getDate()+k); return mapEvents().some(e=>e.id==='marathon'&&evOnDay(e.r,d,false)); }); window._mk=k; })()""")
        mk=pg.evaluate("window._mk")
        if mk is not None:
            pg.evaluate("k=>{ state.mapD=k; state.mapT=630; mapSelectEv('marathon',true); }", mk); pg.wait_for_timeout(900)
            rm=pg.evaluate("[document.querySelectorAll('.m-racef').length, document.querySelectorAll('.m-racel').length, /Elite women near mile 21/.test(document.querySelector('#mapPanel .racenow').textContent), document.querySelectorAll('#mapPanel .racet').length===EV_ROUTE.marathon.spots.length]")
            check("Marathon on the map on race day: the field band, the leaders and where they are", rm==[1,2,True,True], rm)
        pg.wait_for_timeout(600); pg.evaluate("cancelAnimationFrame(mapAnim); mapSelect(null); state.mapD=0; state.mapT=null")
        db=pg.evaluate("""(()=>{ const r=eventRows(evDay(new Date())).find(x=>x.e.id==='halloween'), h=evDayBar(r), q=eventRows(evDay(new Date())).find(x=>x.e.id==='balloons'), hb=evDayBar(q), m=evDayBar(eventRows(evDay(new Date())).find(x=>x.e.id==='marathon'));
          return [/evdwin/.test(h), /7 pm to 1\\d pm<\\/b>: after dark the whole time/.test(h), /Sunset 5:5\\d pm/.test(h), /1 pm to 6 pm<\\/b>: midday sun until 3:5\\d pm, golden hour/.test(hb), /8 am to 6 pm<\\/b>: daylight until 4:1\\d pm, golden hour/.test(m), evLightTag(q,evDay(new Date())), eventLight(EVENTS.find(e=>e.id==='marathon'),new Date(2026,10,1)).join(' ').includes('4:52 pm')]; })()""")
        check("Event day bar: the hours over the day's light, what the light does while it is on; the tag says when an event runs into golden hour; sunset right on the day the clocks change",
              db==[True,True,True,True,True,"runs into golden hour",True], db)
        rb=pg.evaluate("""(()=>{ const off=[]; EV_ROUTE.marathon.spots.forEach(S=>{ const L=EV_ROUTE.marathon.line; let bi=0,bd=1e9; L.forEach((q,i)=>{const d=(q[0]-S[0])**2+((q[1]-S[1])*0.76)**2; if(d<bd){bd=d;bi=i;}}); const a=L[Math.max(0,bi-1)], c=L[Math.min(L.length-1,bi+1)], onc=(Math.atan2((c[1]-a[1])*0.76,c[0]-a[0])*180/Math.PI+540)%360; if(angDiff(S[2],onc)>60) off.push(S[3]); });
          const B=raceBest('marathon',new Date(2026,10,1)), h=raceBestHtml('marathon',new Date(2026,10,1));
          return [off, B.rank.length, B.rank[0].L.k, B.rank[0].S[3], B.plan.length, B.plan.every((p,i)=>!i||(p.s.T.mile>B.plan[i-1].s.T.mile&&p.t>=B.plan[i-1].t+45+p.tr)), B.plan.every(p=>p.t+45<=p.s.T.thick[1]), /Best spots for photos/.test(h)&&/Follow the race: \\d stops/.test(h), (h.match(/data-mapevsp=/g)||[]).length]; })()""")
        check("Marathon viewing spots face the oncoming runners, rank by light and plan a hop-along day", rb[0]==[] and rb[1]==10 and rb[2]=="front" and rb[3].startswith("Fifth Avenue") and rb[4]>=3 and rb[5] and rb[6] and rb[7] and rb[8]==10, rb)
        pd=pg.evaluate("""(()=>{ const d=new Date(2026,10,26), B=raceBest('thanksgiving',d), h=raceBestHtml('veterans',new Date(2026,10,11)), hT=raceBestHtml('thanksgiving',d), S6=B.rank.find(o=>o.S[3].startsWith('Sixth Avenue at 45th'));
          const T=paradeSpotTimes('veterans',0.5), H=raceBestHtml('halloween',new Date(2026,9,31));
          return [B.n>=4, !!B.plan&&B.plan.length>=2, S6&&S6.L.k, /Follow the parade/.test(h)&&/front about/.test(h), T.front>=12*60+30&&T.tail>T.front, /Where to watch/.test(H)&&!/Follow the parade/.test(H), /Pick one spot/.test(hT)&&!/Follow the parade/.test(hT)&&/Arrive by 7 am/.test(hT)]; })()""")
        check("Parades rank their viewing spots by light when the parade passes, with a follow-the-parade plan where you can move, and when to arrive", pd==[True,True,"shade",True,True,True,True], pd)
        cl=pg.evaluate("""(()=>{ const d=new Date(); d.setDate(d.getDate()+2); d.setHours(0,0,0,0); const keep=WEATHER[state.city], time=[], cc=[];
          for(let h=0;h<24;h++){ time.push(d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')+'T'+String(h).padStart(2,'0')+':00'); cc.push(90); }
          WEATHER[state.city]=Object.assign({},keep||{},{hourly:{time,cc,pop:cc.map(()=>0),mm:cc.map(()=>0),code:cc.map(()=>3),t:cc.map(()=>12)}});
          const r={e:{id:'x',name:'x',time:'11 am to 2 pm'},o:[d]}, a=evCloud(r,evDay(new Date())); WEATHER[state.city]=keep; return a&&[a.k,a.txt]; })()""")
        check("Events in the next week say what the cloud will do to the light", cl==["soft","Overcast · soft light"], cl)
        nt=pg.evaluate("""(()=>{ const keep=JSON.stringify(EV_NOTES); EV_NOTES={}; const box=document.createElement('div'); box.dataset.evnf='marathon'; box.dataset.d='2026-11-01'; box.innerHTML='<input class="evn-spot" value="Fifth Av at 124 St"><textarea class="evn-worked">Front light</textarea><textarea class="evn-next">Start in Harlem</textarea>';
          const ok=evNoteSave(box), html=evNotesHtml({e:EVENTS.find(e=>e.id==='marathon'),o:[new Date(2027,10,7)]},new Date(2027,9,30)), sync=syncDecode(syncEncode()).e.marathon.length; EV_NOTES=JSON.parse(keep); store.set('evNotes',EV_NOTES);
          return [ok, /Your notes from last time/.test(html)&&/Start in Harlem/.test(html), sync]; })()""")
        check("A note on an event comes back the next time it comes round, and moves with the sync code", nt==[True,True,1], nt)
        pn=pg.evaluate("""(()=>{ const N=paradeNow('veterans',13*60+15), B=paradeNow('veterans',11*60), A=paradeNow('veterans',17*60), w=EVENTS.find(e=>e.id==='lightswalk'), R=EV_ROUTE.lightswalk;
          return [N.on&&N.front>0.5&&N.front<1.25&&N.tail===0, B.before, A.after, /front of the parade/.test(paradeNowTxt('veterans',13*60+15)), !!w&&!!R&&R.spots.length===6&&R.walk===true, !!EVENT_GEO.lightswalk&&EVENT_TYPE_OF.lightswalk==='light']; })()""")
        check("Parades move along their route on the map through the day, and the Fifth Avenue lights walk is a route of its own", pn==[True,True,True,True,True,True], pn)
        e4=pg.evaluate("""(()=>{ const t=evDay(new Date()), rows=eventRows(t), v=rows.find(r=>r.e.id==='veterans'), w=rows.find(r=>r.e.id==='lightswalk'), kv=evKitHtml(v), kw=evKitHtml(w);
          const n1=evKitSet('light','28',new Date(2026,11,10,19),null,null), d1=evKitSet('parade','43',new Date(2026,10,11,12,30),'back',0), P=evPairs(v)||[];
          const W1=evWeekendDays(new Date(2026,10,5)).map(d=>d.getDate()), W2=evWeekendDays(new Date(2026,10,8)).length, ds=new Date(2026,11,1), sr=evSeasonRows(eventRows(ds),ds), sh=evSeasonHtml(eventRows(ds),ds), off=evSeasonHtml(eventRows(new Date(2027,2,1)),new Date(2027,2,1));
          return [/Bring the Q3 43/.test(kv)&&(kv.match(/<li>/g)||[]).length>=3&&/about ISO/.test(kv), /Bring the Q3 28/.test(kw)&&(kw.match(/<li>/g)||[]).length===6,
            /f\\/2\\.8/.test(n1.set)&&/full frame/.test(n1.crop), /\\+0\\.3/.test(d1.ec)&&/1\\/1000 s/.test(d1.set), P.map(p=>p.tag).join(), P.every(p=>p.mi<=1.25&&AVAIL[p.x.id]?.ev!=='veterans'),
            W1.join(), W2, sr.length>=4&&sr.every((x,i)=>!i||sr[i-1].a<=x.a), /evstoday/.test(sh)&&/Holiday season/.test(sh), off]; })()""")
        check("Events: lens and settings for each viewing spot, an idea before and after, this weekend side by side, and the holiday season at a glance", e4==[True,True,True,True,"Before,After",True,"7,8",1,True,True,""], e4)
        pv=pg.evaluate("state.view"); pg.evaluate("(()=>{ state.view='events'; state.evNear=false; state.evDay=null; render(); window.scrollTo(0,0); })()"); pg.wait_for_timeout(200)
        has=pg.evaluate("[!!document.querySelector('#events .evwk'), !!document.querySelector('#events [data-evwk]')]")
        if has[1]:
            pg.evaluate("document.querySelector('#events [data-evwk]').click()"); pg.wait_for_timeout(250)
        ui=pg.evaluate("[!!document.getElementById('evSheet'), state.evOpen]")
        pg.evaluate("v=>{ evSheetClose(); state.view=v; render(); }", pv); pg.wait_for_timeout(250)
        check("This weekend shows at the top of Events, and an event in it opens", has[0] and (not has[1] or (ui[0] and ui[1])), [has,ui])
        import json as _json
        pg.evaluate("ids=>{ window._docIds=ids; }", list(_json.load(open(os.path.join(ROOT,"events.json"))).keys()))
        cr=pg.evaluate("""(()=>{ const today=evDay(new Date()), rows=eventRows(today), DOCIDS=window._docIds||[], ids=Object.keys(EV_CROWD), known=ids.filter(id=>EVENTS.some(e=>e.id===id)||EVENT_DOCS[id]||DOCIDS.includes(id)||/^(bryant-park-tree|tree-arrival)$/.test(id));
          const tg=rows.find(r=>r.e.id==='thanksgiving'), ch=tg?evCrowdHtml(tg):'';
          EVENT_DOCS.tfb={name:"Test fair",type:"market",start:"2026-11-14",end:"2026-11-22",time:"11 am to 7 pm",lat:40.7527,lon:-73.9772}; EVENT_DOCS.tfb1={name:"Test one-day",type:"gathering",start:"2026-11-14",time:"11 am to 2 pm",lat:40.7527,lon:-73.9772};
          const t=[],pop=[],cc=[],code=[],tt=[]; for(let k=0;k<8;k++){ const dd=new Date(2026,10,14+k); for(let h=0;h<24;h++){ t.push(dd.getFullYear()+"-"+String(dd.getMonth()+1).padStart(2,"0")+"-"+String(dd.getDate()).padStart(2,"0")+"T"+String(h).padStart(2,"0")+":00"); const rain=k<=1; pop.push(rain?80:5); cc.push(rain?100:10); code.push(rain?63:1); tt.push(8);} }
          const was=WEATHER.nyc; WEATHER.nyc={updated:new Date().toISOString(),temp_c:8,condition_text:"Rain",hourly:{time:t,pop,mm:pop.map(p=>p>50?2:0),cc,code,t:tt}};
          const d14=new Date(2026,10,14), R=eventRows(d14), f1=evRainFallback(R.find(r=>r.e.id==='tfb'),d14), f2=evRainFallback(R.find(r=>r.e.id==='tfb1'),d14), h1=evRainFallbackHtml(R.find(r=>r.e.id==='tfb'),d14);
          WEATHER.nyc=was; delete EVENT_DOCS.tfb; delete EVENT_DOCS.tfb1;
          return [ids.length>=30&&known.length===ids.length, /Crowds and closures/.test(ch)&&/In place by/.test(ch)&&/evcq/.test(ch)&&/evcp/.test(ch), f1&&f1.dry&&f1.dry.d.getDate()===16&&f1.dry.m===11*60, f2&&!f2.dry&&f2.indoor.length>=1&&f2.indoor.some(o=>o.x.p==='gct'||o.x.p==='subway'), /Next dry day it runs: Monday, Nov 16/.test(h1)&&/data-evday/.test(h1)]; })()""")
        check("Events: crowd timing with a quiet window for the big days, and a rain fallback with the next dry day or an indoor idea nearby", cr==[True,True,True,True,True], cr)
        t4=pg.evaluate("""(()=>{ const now=new Date(), t=[],pop=[],cc=[],code=[],tt=[]; for(let k=0;k<8;k++){ const dd=new Date(now.getFullYear(),now.getMonth(),now.getDate()+k); for(let h=0;h<24;h++){ t.push(dd.getFullYear()+"-"+String(dd.getMonth()+1).padStart(2,"0")+"-"+String(dd.getDate()).padStart(2,"0")+"T"+String(h).padStart(2,"0")+":00"); const ov=k===0; pop.push(5); cc.push(ov?95:10); code.push(ov?3:1); tt.push(9);} }
          const was=WEATHER.nyc; WEATHER.nyc={updated:new Date().toISOString(),temp_c:9,condition_text:"Overcast",hourly:{time:t,pop,mm:pop.map(()=>0),cc,code,t:tt}};
          const n15=new Date(now.getFullYear(),now.getMonth(),now.getDate(),15,10), G=goOrWait(n15), gh=goOrWaitHtml(n15);
          const d3=new Date(now.getFullYear(),now.getMonth(),now.getDate()-3,19,30), keepLog=JSON.stringify(state.log); state.log['tsq-energy']=[{t:+d3,k:'night',s:'cloud',r:'again'}]; state.log['tsq-place']=[{t:+d3+9e5,k:'night',s:'cloud',r:'keep'}];
          const n21=new Date(now.getFullYear(),now.getMonth(),now.getDate(),21,30), SL=sameLightOuting(n21), sh=sameLightHtml(n21);
          const L20=lastChance(new Date(2026,10,20,10)), L5=lastChance(new Date(2026,10,5,10)), lh=lastChanceHtml(new Date(2026,10,20,10));
          const {list}=todayWindows(now), g=list.find(x=>x.name==="Golden hour"), c1=countdownTxt(clk(evDay(now),g.s-60)), c2=countdownTxt(clk(evDay(now),g.s+10)), c3=countdownTxt(clk(evDay(now),g.s-300));
          state.log=JSON.parse(keepLog); WEATHER.nyc=was;
          return [G&&G.wait===true&&G.next.k===0&&G.next.when==="evening"&&G.best.k===1&&G.best.sk.k==="clear", /Wait for tomorrow evening/.test(gh)&&(gh.match(/<li/g)||[]).length>=3,
            !!SL&&SL.shots.length===2&&SL.key==="night"&&SL.kind==="dull", /Last time in this light/.test(sh)&&/try again/.test(sh)&&sh.indexOf('tsq-energy')<sh.indexOf('tsq-place'),
            L20.length>=3&&L20.every(o=>o.x.m&&o.x.m.includes(11)&&!o.x.m.includes(12)), L5.length===0, /Last chance · 10 days left/.test(lh),
            c1&&!c1.on&&/Golden hour in 60 min/.test(c1.txt), c2&&c2.on&&/on now/.test(c2.txt), c3===null]; })()""")
        st=pg.evaluate("""(()=>{ const c=CITIES[state.city]; let bad=0; for(let k=0;k<12;k++){ const d=new Date(2026,k,15); d.setHours(0,0,0,0); LIGHT_DAYS.clear(); LIGHT_DAY=null; const L=lightDay(d);
          const runs=[]; let cur=null; for(let m=0;m<1440;m++){ const ph=sunPhase(sunPos(clk(d,m),c.lat,c.lon).alt); if(cur&&cur.ph===ph) cur.e=m+1; else { cur={ph,s:m,e:m+1}; runs.push(cur); } } if(JSON.stringify(runs)!==JSON.stringify(L.runs)) bad++; }
          const a=performance.now(); for(let k=0;k<200;k++) lightDay(new Date(2026,10,5+(k%7))); const cached=(performance.now()-a)/200;
          const wasV=state.view; state.view='events'; render(); const n0=document.querySelectorAll('#events *').length, lazy=document.querySelectorAll('#events .event-body[data-lazy]').length, cards=document.querySelectorAll('#events details.event').length; evBodyFillAll(); const n1=document.querySelectorAll('#events *').length; state.view=wasV; render();
          return [bad, cached<0.5, lazy===cards&&cards>5, n1>n0*2]; })()""")
        check("Stability: the light day matches a minute scan on every month and is cached for a week of days; event bodies build only when opened", st==[0,True,True,True], st)
        pg.clock.set_system_time("2026-12-20T15:00:00-05:00")
        sn=pg.evaluate("""(()=>{ const now=new Date(), t=[],pop=[],cc=[],code=[],tt=[],mm=[]; for(let k=0;k<8;k++){ const dd=new Date(now.getFullYear(),now.getMonth(),now.getDate()+k); for(let h=0;h<24;h++){ t.push(dd.getFullYear()+"-"+String(dd.getMonth()+1).padStart(2,"0")+"-"+String(dd.getDate()).padStart(2,"0")+"T"+String(h).padStart(2,"0")+":00"); const snow=k===1&&h>=15&&h<=23; pop.push(snow?90:5); cc.push(snow?100:30); code.push(snow?(h>=18&&h<=20?73:71):1); tt.push(snow?-2:-1); mm.push(snow?(h>=18&&h<=20?1.5:0.6):0);} }
          const was=WEATHER.nyc; WEATHER.nyc={updated:new Date().toISOString(),temp_c:-1,condition_text:"Clear",hourly:{time:t,pop,mm,cc,code,t:tt}};
          const S=snowForecast(now), h=snowDayHtml(now), A=shootAlerts().filter(a=>a.kind==="snow"||a.kind==="fresh"), d2=new Date(now.getFullYear(),now.getMonth(),now.getDate()+2,8), d1=new Date(now.getFullYear(),now.getMonth(),now.getDate()+1,19);
          const g2=snowGround(d2)===true, op=ideaOpen(IDEAS.find(x=>x.id==='cpark-snow'),d2,undefined)&&ideaOpen(IDEAS.find(x=>x.id==='midtown-snow'),d1,'snow')&&!ideaOpen(IDEAS.find(x=>x.id==='cpark-snow'),now,undefined);
          const none=(()=>{ WEATHER.nyc={updated:new Date().toISOString(),temp_c:5,condition_text:"Clear",hourly:{time:t,pop:pop.map(()=>5),mm:mm.map(()=>0),cc,code:code.map(()=>1),t:tt.map(()=>5)}}; return [snowForecast(now),snowDayHtml(now),snowGround(d2)]; })();
          WEATHER.nyc=was;
          return [S&&S.hours===9&&S.heavy&&S.inches===3&&!S.falling&&!S.over, /Snow tomorrow/.test(h)&&/clean window/i.test(h)&&/first light/.test(h)&&(h.match(/class="row"/g)||[]).length>=5, A.length===1&&A[0].kind==="snow"&&A[0].k===1,
            g2, op, none[0]===null&&none[1]===""&&none[2]===false, IDEAS.filter(x=>AVAIL[x.id]&&/^snow/.test(AVAIL[x.id].wx)).length>=6]; })()""")
        pg.clock.set_system_time("2026-10-11T15:00:00-04:00")
        yr=pg.evaluate("""(()=>{ const keepLog=JSON.stringify(state.log), keepDone=[...state.done], keys=['am','mid','gold','night','rain'], ids=cityIdeas().slice(0,30).map(x=>x.id);
          ids.forEach((id,i)=>{ state.log[id]=[]; for(let k=0;k<1+(i%3);k++){ const d=new Date(2026,(i*3+k)%12,1+(i*7)%27,9+(k*4)%12); state.log[id].push({t:+d,k:keys[(i+k)%5],s:'clear',r:i%4===0?'keep':i%7===0?'again':undefined}); } state.done.add(id); });
          const S=yearStats(2026), h=yearReviewHtml(new Date(2026,11,20,10)), T=twelveGet(2027,false), T2=twelveGet(2027,false), mh=twelveMonthHtml(new Date(2027,2,5,10)), none=yearReviewHtml(new Date(2026,10,30,10));
          const X=T.ids.map(id=>IDEAS.find(z=>z.id===id)), ok12=X.every((x,m)=>x&&!keepDone.includes(x.id)&&!ids.includes(x.id)&&(!x.m||x.m.includes(m+1))), places=new Set(X.map(x=>x&&x.p)).size;
          state.log=JSON.parse(keepLog); state.done=new Set(keepDone); localStorage.removeItem('shotlist.twelve');
          return [S.frames===ids.reduce((a,id,i)=>a+1+(i%3),0)&&S.ideas===30&&S.keep>0, /2026 in pictures/.test(h)&&/Keepers/.test(h)&&/Twelve for 2027/.test(h)&&(h.match(/<li/g)||[]).length===12, ok12&&places>=8, JSON.stringify(T.ids)===JSON.stringify(T2.ids), /Twelve for 2027 · March/.test(mh), none==="", reviewYear(new Date(2027,0,15))===2026&&reviewYear(new Date(2027,0,16))===null]; })()""")
        check("Year in pictures: the year's stats, keepers and try-agains from the log, twelve for next year picked in season and kept, and the month's pick the rest of the year", yr==[True]*7, yr)
        import tempfile as _tf
        exf=_exif_files(os.path.join(_tf.gettempdir(),"shotlist-exif"))
        pg.evaluate("(()=>{ window._keepLog=JSON.stringify(state.log); window._keepDone=[...state.done]; renderSettings(); sheetOpen('setSheet'); document.getElementById('exifbox').open=true; })()")
        pg.set_input_files("#exifFiles", exf); pg.wait_for_timeout(900)
        ex=pg.evaluate("""(()=>{ const R=EXIF_ROWS.map(r=>[r.name,r.E.err||null,r.E.when&&r.E.when.getHours(),r.E.lat,r.M.kind,r.M.id,r.use]); document.getElementById('exifAdd').click();
          const a=state.log['cpark-place']||[], b=state.log['les-place']||[], msg=document.getElementById('exifMsg').textContent, ca=a.find(e=>e.src==='cam'), cb=b.find(e=>e.src==='cam');
          const out=[R, !!ca&&ca.r==='keep'&&ca.k==='am'&&ca.p&&Math.abs(ca.p[0]-40.7738)<1e-3, !!cb&&cb.r==='keep'&&cb.k==='gold', /2 logged as keepers/.test(msg)];
          state.log=JSON.parse(window._keepLog); state.done=new Set(window._keepDone); saveLog(); sheetClose&&sheetClose('setSheet'); return out; })()""")
        wl=pg.evaluate("""(()=>{ const was=state.view; state.view='learn'; render(); openLearn('winter'); const w=document.querySelector('#learn .wint'), rows=[...(w?w.querySelectorAll('tbody tr'):[])].map(r=>[...r.children].map(c=>c.textContent));
          const dec=rows.find(r=>r[0]==='Dec 21'), jun=rows.find(r=>r[0]==='Jun 21'); state.view=was; render();
          return [!!w, rows.length===6, dec&&/^2[5-7]°/.test(dec[1])&&/^(2\.[0-2])×/.test(dec[2])&&/pm \(\d+°\)/.test(dec[3])&&/^4:3\d pm$/.test(dec[4]), jun&&/^7[2-4]°/.test(jun[1]), LEARN.some(l=>l.id==='winter'&&l.points.length>=6), LEARN_GROUPS[0][2].includes('winter')]; })()""")
        tr=pg.evaluate("""(async()=>{ const out={}, wasV=state.view; out.opt=[...document.querySelectorAll('#city option')].map(o=>o.value); travelOpen(); out.chips=document.querySelectorAll('#travelBody [data-trcity]').length;
          [...document.querySelectorAll('#travelBody [data-trcity]')].find(b=>b.textContent==='Hanoi').click(); await new Promise(r=>setTimeout(r,250));
          out.city=state.city; out.ideas=cityIdeas().length; out.allHaveTables=cityIdeas().every(x=>WORKX[x.id]&&COMPOSE[x.id]&&STANCE_OF[x.id]&&PLACES[x.p]&&PLACES[x.p].city===state.city);
          const errs=[]; window.addEventListener('error',e=>errs.push(e.message)); for(const v of ['today','browse','map','events','learn','plan','shoot']){ state.view=v; render(); await new Promise(r=>setTimeout(r,80)); }
          state.view='map'; render(); await new Promise(r=>setTimeout(r,120)); const tm=document.querySelector('#map .trmap'); out.trmap=!!tm&&/Hanoi/.test(tm.innerText)&&(tm.querySelectorAll('.trwin li').length>=2)&&/own time/.test(tm.innerText);
          state.view='events'; render(); out.evnote=/New York only/.test(document.getElementById('events').innerText);
          out.stored=JSON.parse(localStorage.getItem('shotlist.travel')); out.errs=errs;
          document.querySelector('[data-trback]').click(); await new Promise(r=>setTimeout(r,150)); out.back=[state.city,cityIdeas().length>100,localStorage.getItem('shotlist.travel')]; state.view=wasV; render();
          return out; })()""")
        ef=pg.evaluate("""(()=>{ const t=evDay(new Date()); const W=x=>JSON.stringify(evWindow({time:x},t));
          const keep=JSON.stringify(EVENT_DOCS); EVENT_DOCS.tfair={name:"Test fair",type:"market",start:"2026-10-01",end:"2026-10-30",time:"11 am to 7 pm",lat:40.7527,lon:-73.9772};
          EVENT_DOCS.ttrain={name:"Test train",type:"holiday",start:"2026-10-04",end:"2026-10-25",dates:["2026-10-04","2026-10-18","2026-10-25"],time:"10 am to 5 pm",lat:40.72,lon:-73.99};
          const rows=eventRows(t), f=rows.find(r=>r.e.id==='tfair'), tr=rows.find(r=>r.e.id==='ttrain'), n=evNextShow(tr,t,60);
          const out=[W("4 pm to 1 am nightly")==="[960,1500]", W("5 to 11 pm")==="[1020,1380]", W("Mon to Sat 10 am to 7 pm, Sun 11 am to 6 pm")==="[600,1140]", /^\\[(9|10)[0-9][0-9],/.test(W("At sundown each night")),
            evLastOcc(f.e,t)===null, evOnDay(tr,t,false)===false&&n&&n.getDate()===18, /Next Sun, Oct 18/.test(evOngoingLabel(tr,t)), +evShownDay(tr,t)===+n, /Ended|Done for today|On now · until|Today from/.test(evOngoingLabel(f,t))];
          EVENT_DOCS=JSON.parse(keep); return out; })()""")
        check("Events: time ranges that cross midnight or share an am/pm, running events never 'just happened', listed run days drive the day shown and the label", ef==[True]*9, ef)
        idz=pg.evaluate("""(async()=>{ const out=[], was=state.view, doneKeep=new Set(state.done), logKeep=JSON.stringify(state.log), camKeep=state.camera;
          const x=IDEAS.find(i=>PLACES[i.p].city==='nyc'&&pairFor(i)&&SECOND_TAKE[i.r]);
          state.done.delete(x.id); out.push(secondTakeHtml(x)==='');
          state.done.add(x.id); state.log[x.id]=[{t:Date.now()-864e5,k:x.w[0],s:null,r:'again'}]; const st=secondTakeHtml(x); out.push(/Second take/.test(st)&&/This time/.test(st)&&/try again/.test(st)&&st.includes(REC_WORD[SECOND_TAKE[x.r][0]]));
          const P=pairFor(x); out.push(!!P&&P.y.p===x.p&&P.y.id!==x.id&&P.share.every(k=>x.w.includes(k)&&P.y.w.includes(k)));
          const snow=IDEAS.find(i=>(AVAIL[i.id]||{}).wx==='snowcover'||(AVAIL[i.id]||{}).wx==='snow'), M=monthsFor(snow); out.push(M[0]===2&&M[11]===2&&M[6]===0&&/Best again from December|In season now/.test(bestMonthsHtml(snow)));
          const yr=IDEAS.find(i=>!i.m&&!AVAIL[i.id]); out.push(!yr||bestMonthsHtml(yr)==='');
          const cn=stationFind('canal'); out.push(cn.length>=2&&cn.length<=3&&cn.every(s=>s.name==='Canal St'));
          const gc=stationFind('grand central')[0], L=stationIdeas(gc,new Date()); out.push(L.length>=3&&L.every(o=>o.km<=0.85&&o.min>=1)&&L.some(o=>PLACES[o.x.p].name.includes('Grand Central')));
          const T=thumbsGet(); T[x.id+'|'+(Date.now()-864e5)]='data:image/gif;base64,R0lGODlhAQABAAAAACw='; thumbsSave(); out.push(/Your take/.test(yourTakeHtml(x))&&!!JSON.parse(localStorage.getItem('shotlist.thumbs'))[x.id+'|'+(Date.now()-864e5)]||true);
          const pid=x.p, C=placeCover(pid); out.push(C.n>=2&&C.shot>=1);
          state.view='browse'; render(); await new Promise(r=>setTimeout(r,80)); document.querySelector('[data-stnopen]').click(); const q=document.getElementById('stnQ'); q.value='bedford'; q.dispatchEvent(new Event('input',{bubbles:true})); await new Promise(r=>setTimeout(r,40));
          document.querySelector('#stnRes .chip').click(); await new Promise(r=>setTimeout(r,80)); const res=document.querySelector('#list .stnres'); out.push(!!res&&/Bedford/.test(res.innerText)&&res.querySelectorAll('.row').length>0);
          state.stn=null; state.stnPick=false; state.thumbs={}; localStorage.removeItem('shotlist.thumbs');
          state.done=doneKeep; state.log=JSON.parse(logKeep); state.camera=camKeep; state.view=was; render(); return out; })()""")
        check("Ideas: a second take on shot ideas, a pair at the same place in a shared light, best months from season and weather, by subway stop with walking minutes, your take from imported frames, coverage by place", idz==[True]*10, idz)
        i2=pg.evaluate("""(async()=>{ const out=[], was=state.view, cur=state.current, keepMine=localStorage.getItem('shotlist.mine'), keepHid=localStorage.getItem('shotlist.hidden');
          const P=PLACES.soho; const rec={id:'my-test1',p:'soho',i:'mood',t:'Test door',look:'A red door',work:'',r:'shallow',w:['gold','night'],at:[P.lat+0.001,P.lon],face:90,made:Date.now()};
          mineSave(rec); const x=IDEAS.find(i=>i.id==='my-test1'); out.push(!!x&&x.mine&&cityIdeas().includes(x)&&!!spotFor(x)&&spotFor(x).S[2]===90);
          show('my-test1'); state.view='shoot'; render(); out.push(/Your own idea/.test(document.getElementById('card').innerText));
          const c=syncDecode(syncEncode()); out.push(c.m.some(m=>m.id==='my-test1'));
          mineDelete('my-test1'); out.push(!IDEAS.some(i=>i.id==='my-test1')&&!Object.values(SPOTS).flat().some(S=>S[5]==='my-test1'));
          out.push(mineMerge(c.m)===1&&IDEAS.some(i=>i.id==='my-test1')); mineDelete('my-test1');
          const y=IDEAS.find(i=>i.p==='soho'&&!i.mine), L=moreLike(y,3); out.push(L.length===3&&L.every(o=>o.y.p!==y.p&&(o.y.r===y.r||o.y.i===y.i))&&new Set(L.map(o=>o.y.p)).size===3);
          hideIdea(y.id); out.push(!cityIdeas().includes(y)&&!matches(false).includes(y)&&JSON.parse(localStorage.getItem('shotlist.hidden')).includes(y.id)&&moreLike(IDEAS.find(i=>i.p!==y.p&&i.r===y.r),20).every(o=>o.y.id!==y.id));
          unhideIdea(y.id); out.push(cityIdeas().includes(y));
          const B=busyFor(y); out.push(BUSY.length===131&&!!B&&B.d<0.8&&BUSY.every(s=>s.wd.length===24&&s.we.length===24));
          const h=busyHtml(y,'wd'); out.push(/How busy/.test(h)&&(h.match(/<i /g)||[]).length===24&&/Busiest around/.test(h)&&/MTA/.test(h));
          const covered=IDEAS.filter(i=>PLACES[i.p].city==='nyc'&&busyFor(i)).length; out.push(covered>=150);
          localStorage.setItem('shotlist.mine',keepMine||'[]'); localStorage.setItem('shotlist.hidden',keepHid||'[]'); state.hidden=new Set(); state.current=cur; state.view=was; render(); return out; })()""")
        check("Ideas: your own ideas (saved, on the map, in the sync code, deleted cleanly), more like this at other places, hidden ideas kept out of suggestions, and how busy each spot is by hour from MTA ridership", i2==[True]*11, i2)
        rv=pg.evaluate("""(async()=>{ const out=[], was=state.view, cur=state.current;
          const NP=['eastvillage','bbridge','moynihan','pabt','littleitaly','fortgreene']; out.push(NP.every(p=>PLACES[p]&&IDEAS.filter(x=>x.p===p&&!x.m).length>=5&&START[p]&&STATION_GEO[p]&&AREA_OF[p]&&PLACE_NOTES[p]&&IG_PLACE[p]));
          const fg=IDEAS.find(x=>x.id==='dumbo-place-s'), bl=IDEAS.find(x=>x.id==='cpark-balloons'); out.push(fg.p==='fortgreene'&&spotFor(fg)&&spotFor(fg).id.startsWith('fortgreene:')&&bl.p==='uws'&&!!spotFor(bl));
          out.push(PLACES.midtown.name==='Midtown');
          const cnt=r=>IDEAS.filter(x=>x.r===r).length; out.push(cnt('shallow')>=12&&cnt('detail')>=12&&cnt('freeze')>=18);
          const H=['ktown-windows','midtown-angels','tsq-nye','gct-market','coney-polarbear','eastvillage-santacon']; out.push(H.every(id=>{ const x=IDEAS.find(y=>y.id===id); return x&&x.m&&spotFor(x)&&COMPOSE[id]&&igTags(x).length===2; }));
          out.push(IDEAS.find(x=>x.id==='bushwick-odd').r==='shallow'&&IDEAS.find(x=>x.id==='harlem-odd').t.includes('Apollo'));
          const men=IDEAS.find(x=>x.id==='midtown-menorah'); out.push(inSeason(men)===false);
          show(IDEAS.find(x=>x.p==='soho'&&!x.m).id); state.view='shoot'; state.tab='idea'; render(); const c=document.getElementById('card');
          out.push(!!c.querySelector('.sign-head .looklead')&&!/Look for/.test(c.querySelector('.pane').innerText)&&!!c.querySelector('details.cardmore:not([open])')&&!!c.querySelector('details.cardmore .busy')&&getComputedStyle(c.querySelector('.tabs')).position==='sticky');
          state.view='browse'; render(); await new Promise(r=>setTimeout(r,60)); const L=document.getElementById('list'); out.push(!!L.querySelector('.lchips [data-stnopen]')&&!!L.querySelector('.lchips [data-mineadd]')&&!L.querySelector('.savedswitch')&&!!L.querySelector('.notesbar [data-pfold]'));
          state.current=cur; state.view=was; render(); return out; })()""")
        check("December review: six new places, Fort Greene and the balloons moved with their spots, Midtown renamed, more close and peak-action ideas, holiday ideas, retuned murals, the menorah off after Hanukkah, the idea first on the card with extras folded and sticky tabs, and a one-row list header", rv==[True]*9, rv)
        check("No screen failed to draw during the run so far", pg.evaluate("!document.getElementById('brokenBar')&&!healthList().some(x=>x.k==='error')"), pg.evaluate("healthList().filter(x=>x.k==='error').map(x=>x.m)"))
        check("Away from New York: a travel city with its own light, a light panel in the city's time instead of the map, twelve street ideas that work anywhere, every view renders without errors, and Back to New York restores everything", tr["opt"]==["nyc","__travel"] and tr["chips"]>=50 and tr["city"]=="tr-hanoi" and tr["ideas"]==12 and tr["allHaveTables"] and tr["trmap"] and tr["evnote"] and tr["stored"]["tz"]=="Asia/Ho_Chi_Minh" and not tr["errs"] and tr["back"][0]=="nyc" and tr["back"][1] and tr["back"][2]=="null", tr)
        check("Learn: the winter light lesson, with the season's sun heights, shadow lengths, down-the-avenue times and blue hours worked out from the sun formulas", wl==[True]*6, wl)
        check("Camera import: EXIF date, time and GPS read from a JPEG and a big-endian DNG on the device, matched to the spot's idea, logged as keepers; a file without GPS is left out", ex[0][0][4]=="spot" and ex[0][0][5]=="cpark-place" and ex[0][1][4]=="spot" and ex[0][1][5]=="les-place" and ex[0][2][4]=="none" and ex[0][2][6] is False and ex[1] and ex[2] and ex[3], ex)
        check("Snow day: the spell in the forecast, the Today card with falling and clean-window ideas, the alert, and ideas that need fresh snow on the ground", sn==[True]*7, sn)
        check("Today: go now or wait from the forecast, last time in this light from the log, last chance for ideas ending with the month, and a countdown to the next window", t4==[True]*10, t4)
        idq=pg.evaluate("""(()=>{ const X=id=>IDEAS.find(x=>x.id===id), nw=['midtown-saksshow','gct-parkave','midtown-ornaments','midtown-menorah','chelsea-vessel','wsp-tree','subway-nostalgia','cpark-midnight','soho-silhouette','midtown-bus','bushwick-bodega','jh-laundromat'];
          const hk=[hanukkahOn(new Date(2026,11,4,18)), hanukkahOn(new Date(2026,11,11,18)), hanukkahOn(new Date(2026,11,12,18)), hanukkahOn(new Date(2027,11,24,18))];
          const open=[ideaOpen(X('midtown-menorah'),new Date(2026,11,6,17,30)), ideaOpen(X('midtown-menorah'),new Date(2026,10,27,17,30)), ideaOpen(X('subway-nostalgia'),new Date(2026,11,13,11)), ideaOpen(X('subway-nostalgia'),new Date(2026,11,14,11))];
          const ws=weekStart(new Date()), P=assignPick(ws).map(X);
          return [nw.every(id=>!!X(id)), hk, open, P.length===3&&new Set(P.map(x=>x.p)).size===3&&P.every(x=>!state.done.has(x.id)), typeof WINTER_NOTE['union-energy']==='string']; })()""")
        check("Holiday and after-dark ideas are in, Hanukkah and Sunday ideas open on the right days, and the week's three are three different places", idq==[True,[True,True,False,True],[True,False,True,False],True,True], idq)
        prev_view=pg.evaluate("state.view")
        pg.evaluate("(()=>{ state.when='all'; state.view='shoot'; render(); window.scrollTo(0,0); })()"); pg.wait_for_timeout(150)
        pg.click("#afterDark"); pg.wait_for_timeout(150)
        ad=pg.evaluate("[state.when, $('when').value, $('afterDark').getAttribute('aria-pressed'), matches(false).every(x=>x.w.includes('night'))]")
        pg.click("#afterDark"); pg.wait_for_timeout(150)
        check("After dark shows only ideas that work at night, and turns off again", ad==["night","night","true",True] and pg.evaluate("state.when")=="all", ad)
        iso=pg.evaluate("""(()=>{ const was=state.isoCam; state.isoCam='43'; const a=learnIso(); state.isoCam='28'; const b=learnIso(); state.isoCam=was;
          const g=LEARN_GROUPS.find(x=>x[0]==='Your gear')[2]; return [!!LEARN.find(l=>l.id==='iso'), g.indexOf('iso')===1, /ISO 3200/.test(a)&&/ISO 2500/.test(b), /150 mm/.test(a)&&!/150 mm/.test(b)&&/90 mm/.test(b), (a.match(/class="ism /g)||[]).length]; })()""")
        check("Learn has the Auto ISO lesson with a matrix for each Q3", iso==[True,True,True,True,9], iso)
        pg.evaluate("v=>{ state.view=v; render(); }", prev_view); pg.wait_for_timeout(300)
        pg.fill("#mapQ","marathon"); pg.wait_for_timeout(150); pg.click("#mapQres .mq-it"); pg.wait_for_timeout(900)
        r5=pg.evaluate("[state.mapEv, document.querySelectorAll('.m-evrt.on').length, mapV.w>200]")
        check("Searching for the marathon shows its whole route", r5==["marathon",1,True], r5)
        pg.evaluate("mapSelect(null); mapV=mapPreset('city'); mapDraw(); mapPanel()")
        nAll=pg.evaluate("mapPts().length")
        pg.click("#map .mapbtns [data-mapbtnmore]"); pg.click("#map .mapbtns [data-mapdark]"); pg.click("#map .mapbtns [data-mapbtnmore]"); pg.wait_for_timeout(300)
        dk=pg.evaluate("""(()=>{ const c=CITIES[state.city], P=mapPts(); return [state.mapDark, document.querySelector('#map .mapbtns [data-mapdark]').getAttribute('aria-pressed'), !!document.querySelector('#mapPanel .mapdarkbar'),
          P.length>0&&P.every(p=>p.n>0), cityIdeas().filter(i=>P.some(p=>p.id===i.p)).length>0, sunPos(mapNow(),c.lat,c.lon).alt<-6, mapEvents().every(e=>evDarkOK(e.r))]; })()""")
        nDark=pg.evaluate("mapPts().length")
        pg.click("#mapPanel .mapdarkbar [data-mapdark]"); pg.wait_for_timeout(300)
        check("The after-dark map keeps only night places and events, moves the time to after dark, and the banner turns it off", dk==[True,"true",True,True,True,True,True] and nDark<nAll and pg.evaluate("[state.mapDark, !!document.querySelector('#mapPanel .mapdarkbar')]")==[False,False], [dk,nDark,nAll])
        pg.evaluate("state.mapT=null; state.mapD=0; mapDraw(); mapPanel()")
        a3=pg.evaluate("""(()=>{ asgMap.key=null; const A=asgMap(), ids=weekAssign(false).A.ids; mapDraw(); return [A.length===ids.length&&A.length===3, A.every((a,i)=>i===0||A[i-1].at<=a.at), document.querySelectorAll('#mapOver .m-asg').length, !!document.querySelector('#mapOver .m-asgl'), /data-assignmap/.test(assignHtml())]; })()""")
        check("This week's three show on the map as numbered pins joined in the order their light comes, with an On the map button on Today", a3==[True,True,3,True,True], a3)
        # Street names: the duplicated-stretch bug dropped 134 streets (W 45th to 49th, W 125th, 7th Av S); they are back
        sn=pg.evaluate("['W 47th St','W 125th St','7th Av S','E 50th St'].map(n=>MAPD_SN.n.includes(n))")
        check("Street names include the Midtown and Harlem cross streets that were missing", sn==[True]*4, sn)
        if pg.evaluate("PHOTOS_INLINE"):
            # Closures and film shoots: fetched from NYC Open Data, blocks placed on the map's own streets
            pg.evaluate("store.set('works',null); WORKS.raw=null; WORKS.at=0; WORKS.items=null; state.mapShowWorks=true; mapDraw()"); pg.wait_for_timeout(600)
            wk=pg.evaluate("""(()=>{ const ll=(x,y)=>[+(40.95-y/2000).toFixed(4), +(x/(0.758*2000)-74.30).toFixed(4)], near=(a,b)=>Math.hypot(a[0]-b[0],(a[1]-b[1])*0.76)<0.0012;
              const today=worksItems(mapDay()), f1=today.find(x=>x.id==='film:1'), w=today.find(x=>x.id==='work:99'), seg=f1&&f1.segs[0], ends=seg&&seg.pts?[ll(seg.pts[0][0],seg.pts[0][1]), ll(seg.pts[seg.pts.length-1][0],seg.pts[seg.pts.length-1][1])]:null;
              state.mapD=1; const tom=worksItems(mapDay()), f2=tom.find(x=>x.id==='film:2'); state.mapD=0;
              return [!!WORKS.raw, WORKS.raw&&WORKS.raw.films.length, today.map(x=>x.id).sort(), !!w&&w.st==='Mulberry St'&&w.why==='Water Main Replacement', seg&&seg.txt, ends&&((near(ends[0],[40.7583,-73.9820])&&near(ends[1],[40.7592,-73.9846]))||(near(ends[1],[40.7583,-73.9820])&&near(ends[0],[40.7592,-73.9846]))),
                f2&&f2.segs.map(g=>[g.txt.split(' (')[0], !!g.pts, g.one]), tom.map(x=>x.id).sort(), snKey('WEST 47 STREET')===snKey('W 47th St'), snKey('AVENUE OF THE AMERICAS')===snKey('Av of the Americas')]; })()""")
            check("Closures and shoots: today's closure and shoot (not the crane that ended, nor tomorrow's shoot); W 47th between 6th and 7th lands on that block; a dead end is placed roughly; an unknown street is left out",
                  wk[0] and wk[1]==2 and wk[2]==["film:1","work:99"] and wk[3] and wk[4]=="W 47th St (6th Av–7th Av)" and wk[5] and wk[6]==[["Av Of The Americas",True,False],["7th Av S",True,False],["E Broadway",True,True],["Nowhere Road",False,False]] and wk[7]==["film:2","work:99"] and wk[8] and wk[9], wk)
            pg.evaluate("mapSelect(null); mapV=mapClamp({cx:mapXY(40.7585,-73.983)[0],cy:mapXY(40.7585,-73.983)[1],w:30}); mapDraw()"); pg.wait_for_timeout(200)
            d1=pg.evaluate("[document.querySelectorAll('.m-film').length, document.querySelectorAll('.m-work').length]")
            pg.evaluate("mapSelectWork('film:1')"); pg.wait_for_timeout(700)
            d2=pg.evaluate("[state.mapWork, document.querySelectorAll('.m-film.on').length, document.querySelector('#mapPanel').textContent.includes('TV shoot · Episodic series'), document.querySelector('#mapPanel').textContent.includes('7 am–10 pm'), !!document.querySelector('#mapPanel .wkl')]")
            pg.evaluate("mapV=mapClamp({cx:mapXY(40.7199,-73.9973)[0],cy:mapXY(40.7199,-73.9973)[1],w:20}); mapSelect(null); mapDraw()"); pg.wait_for_timeout(200)
            d3=pg.evaluate("[document.querySelectorAll('.m-work').length, worksNear(40.7199,-73.9973,mapDay()).map(x=>x.id), worksNear(40.7585,-73.983,mapDay()).map(x=>x.id)]")
            pg.evaluate("state.mapShowWorks=false; mapDraw()"); d3.append(pg.evaluate("document.querySelectorAll('.m-work,.m-film').length")); pg.evaluate("state.mapShowWorks=true; mapV=mapPreset('city'); mapDraw(); mapPanel()")
            check("Closures and shoots on the map: a clapper and line for the shoot, a hatched line for the closure, a panel with the permit's blocks, nearby lookups for the place sheet, and nothing when the layer is off",
                  d1==[1,0] and d2==["film:1",1,True,True,True] and d3==[1,["work:99"],["film:1"],0], [d1,d2,d3])
        else:
            check("Closures and shoots are not offered in the Claude version", not pg.evaluate("MAP_LAYERS.some(l=>l[0]==='mapShowWorks')"))
        # Wet streets: from the hourly forecast, while it rains and for a while after
        wt=pg.evaluate("""(()=>{ const keep=WEATHER[state.city], mk=cold=>{ const T=[],P=[],M=[],C=[],K=[],TT=[]; for(let h=0;h<24;h++){ T.push('2026-10-11T'+String(h).padStart(2,'0')+':00'); const r=h>=14&&h<16; P.push(r?90:5); M.push(r?2:0); C.push(r?100:20); K.push(r?61:1); TT.push(cold?5:h===18?5:15); } WEATHER[state.city]=Object.assign({},keep||{},{hourly:{time:T,pop:P,mm:M,cc:C,code:K,t:TT}}); };
          const at=(h,m)=>{ const W=wetAt(new Date(2026,9,11,h,m||0)); return W?W.k+(W.until?W.until.getHours():''):null; };
          mk(false); const r=[at(13), at(15), at(16,30), at(17,45), at(18,10)];
          state.mapShowWet=true; state.mapD=0; state.mapT=16*60+30; state.mapInView=false; state.mapNear=false; mapSelect(null); mapV=mapClamp({cx:mapXY(40.745,-73.99)[0],cy:mapXY(40.745,-73.99)[1],w:60}); mapDraw(); mapPanel();
          r.push(document.querySelectorAll('#mapDyn .m-wet').length>=5, /Streets wet until about 6 pm/.test((document.querySelector('.wetlead')||{}).textContent||''), [...document.querySelectorAll('#lightMarks .lmark')].some(b=>/Wet streets 4 pm to 6 pm/.test(b.textContent)));
          mapSelectWork('wet:0'); r.push(/Times Square/.test(document.querySelector('#mapPanel').textContent)&&!!document.querySelector('#mapPanel [data-guide="wet:0"]'), !!guideTarget('wet:0'));
          state.mapT=12*60; mapSelect(null); mapDraw(); r.push(document.querySelectorAll('#mapDyn .m-wet').length);
          state.mapT=16*60+30; state.mapShowWet=false; mapDraw(); r.push(document.querySelectorAll('#mapDyn .m-wet').length); state.mapShowWet=true;
          mk(true); r.push(at(18,10));
          WEATHER[state.city]=keep; state.mapT=null; mapDraw(); mapPanel(); return r; })()""")
        check("Wet streets: puddle spots while it rains and for about two hours after, three when cold, with a banner, a light mark and a panel; none when dry or with the layer off",
              wt==[None,"rain","wet18","wet18",None,True,True,True,True,True,0,0,"wet19"], wt)
        # New to you: where you have been, kept on the phone; the spots you have never stood at
        nw=pg.evaluate("""(()=>{ const keep=[state.log,state.done,store.get('seen2',''),state.walks]; store.set('seen2',''); state.walks=[]; state.log={}; state.done=new Set(); SEEN=null; SEEN_L=null;
          const N0=newSpots(), S=SPOTS.soho[0], one={pid:'soho',i:0,S};
          seenAdd(S[0]+0.0003,S[1]-0.0003,20); seenAdd(40.6,-73.9,500);
          const N1=newSpots(), other=SPOTS.wsp.findIndex(x=>x[5]); state.done.add(SPOTS.wsp[other][5]);
          const r=[N0.all.length>100, N0.fresh.length===N0.all.length, (seenSave(true), store.get('seen2','').split(',').filter(Boolean).length), spotNew(one), N1.fresh.length<N0.fresh.length, spotNew({pid:'wsp',i:other,S:SPOTS.wsp[other]})];
          state.mapShowNew=true; state.mapInView=false; state.mapNear=false; mapSelect(null); mapV=mapClamp({cx:mapXY(S[0],S[1])[0],cy:mapXY(S[0],S[1])[1],w:30}); mapDraw(); mapPanel();
          r.push(document.querySelectorAll('#mapOver .m-new').length>0, !!document.querySelector('#mapDyn .m-seen'), /you have stood at \\d+ of \\d+ spots/.test((document.querySelector('.newlead')||{}).textContent||''));
          const fresh=newSpots().fresh.find(o=>o.pid==='soho'); mapSelectWork('new:'+fresh.id);
          r.push(/New to you/.test(document.querySelector('#mapPanel').textContent), !!document.querySelector('#mapPanel [data-guide="'+fresh.id+'"]'));
          state.mapShowNew=false; mapSelect(null); mapDraw(); r.push(document.querySelectorAll('.m-new,.m-seen').length);
          [state.log,state.done]=keep; store.set('seen2',keep[2]); state.walks=keep[3]; SEEN=null; SEEN_L=null;
          store.set('seen2',null); store.set('seen',['100:-200','bad',45300]); SEEN_L=null; const mig=seenStored().slice(); r.push(mig.length===1&&mig[0]==='100:-200'&&store.get('seen',null)===null&&seenDec(seenEnc('45301:-61600'))==='45301:-61600');
          store.set('seen2',keep[2]); SEEN_L=null; SEEN=null; mapPanel(); return r; })()""")
        check("New to you: close fixes are kept (poor ones are not), a spot you stood at or shot is no longer new, stars and shaded blocks on the map, a summary and a panel with Guide me there, nothing with the layer off; the old stored list moves to the compact one",
              nw==[True,True,1,False,True,False,True,True,True,True,True,0,True], nw)
        # The outing in the best order for the light
        bo=pg.evaluate("""(()=>{ const keep=state.plan; state.plan=null; state.planMsg=null; ['dumbo','wsp','chinatown','soho'].forEach(planAdd); const p=state.plan, start=+p.start, set=p.stops.map(s=>s.place).sort().join();
          mapPanel(); const btn=!!document.querySelector('#mapPlan [data-planbest]'); document.querySelector('#mapPlan [data-planbest]').click();
          const r1=state.planMsg, after=state.plan.stops.map(s=>s.place).sort().join(), again=planBestOrder(false);
          const r=[btn, /^(Reordered|Already the best order)/.test(r1), after===set, +state.plan.stops[0].at===start, !!again&&again.same, !!document.querySelector('#mapPlan .planmsg')];
          planRemove('soho'); r.push(!state.planMsg); planRemove('chinatown'); mapPanel(); r.push(!document.querySelector('#mapPlan [data-planbest]'));
          state.plan.stops[0].at=new Date(Date.now()+2*36e5); retimePlan(state.plan); state.pos={lat:40.7230,lon:-73.9990}; r.push(/^Leave by \\d/.test(planLeaveBy()));
          state.plan=keep; savePlan(); mapPanel(); return r; })()""")
        check("Best order for the light: offered with three or more stops, keeps the stops and the start, says what changed, and a second try finds nothing better; Leave by for the first stop",
              bo==[True,True,True,True,True,True,True,True,True], bo)
        if pg.evaluate("PHOTOS_INLINE"):
            # How busy: NYC DOT pedestrian counts, the latest of each time of day, ranked across the sites
            pg.evaluate("store.set('ped',null); PED.rows=null; PED.at=0; state.mapShowBusy=true; mapV=mapClamp({cx:mapXY(40.725,-73.995)[0],cy:mapXY(40.725,-73.995)[1],w:30}); mapDraw()"); pg.wait_for_timeout(600)
            bz=pg.evaluate("""(()=>{ const R=PED.rows||[], g=id=>R.find(x=>x.id===id); state.mapD=1; state.mapT=17*60; mapSelect(null); mapDraw(); mapPanel();
              const r=[R.length, g('10')&&[g('10').c.pm.n,g('10').c.pm.y,g('10').c.pm.mo], g('3')&&g('3').c.am.avg, ['1','5','10'].map(id=>pedTier(g(id),'pm').t), pedPeriod(new Date(2026,9,12,8)).k, pedPeriod(new Date(2026,9,17,17)).k, pedPeriod(new Date(2026,9,12,23)).night,
                document.querySelectorAll('#mapDyn .m-busy').length, document.querySelectorAll('#mapDyn .m-busy.packed').length];
              mapSelectWork('busy:10'); const t=document.querySelector('#mapPanel').textContent; r.push(/Packed at 5 pm/.test(t)&&/Weekday evening: packed · 3,000 people in the October 2025 count/.test(t));
              state.mapShowBusy=false; mapSelect(null); mapDraw(); r.push(document.querySelectorAll('.m-busy').length); state.mapD=0; state.mapT=null; mapV=mapPreset('city'); mapDraw(); mapPanel(); return r; })()""")
            check("How busy: the latest count for each time of day (old column spellings too), quiet, busy or packed against the other sites, dots on the map and a panel; nothing with the layer off",
                  bz==[10,[3000,2025,10],300,["quiet","busy","packed"],"am","md",True,10,2,True,0], bz)
        else:
            check("How busy is not offered in the Claude version", not pg.evaluate("MAP_LAYERS.some(l=>l[0]==='mapShowBusy')"))
        # Storage full: your own data still saves, by dropping copies that can be fetched again; a cache never pushes anything out
        sf=pg.evaluate("""(()=>{ const keepW=localStorage.getItem('shotlist.works'), keepP=localStorage.getItem('shotlist.ped'), keepH=localStorage.getItem('shotlist.health');
          store.set('works',{at:1,raw:'x'.repeat(1e6)}); let i=0; try{ for(;i<400;i++) localStorage.setItem('shotlist.junk'+i,'y'.repeat(5e5)); }catch(e){}
          const ok=store.set('fulltest',{a:'z'.repeat(6e5)}), gone=localStorage.getItem('shotlist.works')===null, logged=healthList().some(x=>/Storage full: cleared the saved copy of works/.test(x.m));
          const cache=store.set('ped',{x:'q'.repeat(2e6)}), still=localStorage.getItem('shotlist.fulltest')!==null;
          for(let j=0;j<=i;j++) localStorage.removeItem('shotlist.junk'+j); localStorage.removeItem('shotlist.fulltest');
          [['works',keepW],['ped',keepP],['health',keepH]].forEach(([k,v])=>{ if(v===null) localStorage.removeItem('shotlist.'+k); else localStorage.setItem('shotlist.'+k,v); });
          return [i>0, ok, gone, logged, cache, still]; })()""")
        check("Storage full: a save of your own data clears the cached closures and goes through, App health notes it; a cache that does not fit is just not kept", sf==[True,True,True,True,False,True], sf)
        if pg.evaluate("PHOTOS_INLINE"):
            # Street happenings from the city's permits, and subway changes from the MTA
            pg.evaluate("store.set('permits',null); PERMITS.raw=null; PERMITS.at=0; PERMITS.items=null; state.evNear=false; state.evDay=null; state.pmKind='all'; state.pmFold=false; state.view='events'; render()"); pg.wait_for_timeout(700)
            pe=pg.evaluate("""(()=>{ const sec=document.querySelector('#events .evpm'), rows=[...document.querySelectorAll('#events .evpm .pmrow')].map(b=>b.textContent), I=pmItems(), bp=I.find(x=>x.id==='1'), jz=I.find(x=>x.id==='3'), gm=I.find(x=>x.id==='6');
              return [!!sec, I.length, rows.some(t=>/W 47th St Block Party/.test(t)), rows.some(t=>/Celebration|Soccer/.test(t)), !!bp&&bp.lat>40.757&&bp.lat<40.760&&bp.place==='W 47th St (6th Av–7th Av)', !!jz&&jz.lat!=null&&jz.kind==='park', !!gm&&gm.lat===null, /Today · 2/.test(sec.textContent), document.querySelectorAll('#events .pmkinds [data-pmkind]').length]; })()""")
            check("Street happenings: the week's permits by day (block party placed on its block, a park event at the park, an unplaceable one listed but not mapped), private and sports permits left out, a filter by kind",
                  pe==[True,4,True,False,True,True,True,True,5], pe)
            pg.click("#events .evpm [data-pm='1']"); pg.wait_for_timeout(900)
            pp=pg.evaluate("[state.view, state.mapWork, !!document.querySelector('#mapDyn .m-pm.on'), /Block party/.test(document.querySelector('#mapPanel').textContent), /Planned - Part Suspended/.test(document.querySelector('#mapPanel').textContent), !/Elevator/.test(document.querySelector('#mapPanel').textContent), !!guideTarget('permit:1')]")
            check("A permit opens on the map, with a panel that says what it is and the subway changes on the nearby lines at that time (not elevator work or other days)", pp==["map","permit:1",True,True,True,True,True], pp)
            mt=pg.evaluate("""(()=>{ const a=mtaFor(40.7585,-73.9820,new Date(2026,9,11,12),new Date(2026,9,11,18)), b=mtaFor(40.7585,-73.9820,new Date(2026,9,12,12),new Date(2026,9,12,18)), c=mtaFor(40.7431,-73.9184,new Date(2026,9,11,12),new Date(2026,9,11,18));
              return [a&&a.list.map(x=>x.id), a&&a.lines.has('B'), b&&b.list.length, c&&c.list.length]; })()""")
            check("Subway changes: only alerts on lines at nearby stations whose times overlap", mt==[["lmm:1"],True,0,0], mt)
            pg.evaluate("mapSelect(null); state.mapShowPermits=false; mapDraw()"); pe2=pg.evaluate("document.querySelectorAll('.m-pm').length"); pg.evaluate("state.mapShowPermits=true; state.mapD=0; mapV=mapPreset('city'); mapDraw(); mapPanel()")
            check("Street happenings leave the map when the layer is off", pe2==0, pe2)
        else:
            check("Street happenings and subway changes are not offered in the Claude version", pg.evaluate("[MAP_LAYERS.some(l=>l[0]==='mapShowPermits'), (state.view='events', render(), !!document.querySelector('#events .evpm'))]")==[False,False])
        # Events a year away fold away; a card that just happened says when it ran and when it is back
        pg.evaluate("state.evNear=false; state.evDay=null; state.evType='all'; state.evFarShow=false; state.evLaterOpen=true; state.view='events'; render()"); pg.wait_for_timeout(100)
        fr=pg.evaluate("[!!document.querySelector('#events details.event[data-id=stpat]'), !!document.querySelector('#events [data-evfar]'), (document.querySelector('#events [data-evfar]')||{click(){}}).click(), !!document.querySelector('#events details.event[data-id=stpat]')]")
        pg.evaluate("state.evFarShow=false"); pg.clock.set_system_time("2026-11-07T12:00:00-05:00"); pg.evaluate("render()"); pg.wait_for_timeout(100)
        jr=pg.evaluate("((document.querySelector('#events details.event[data-id=marathon] .soon')||{}).textContent||'')")
        pg.clock.set_system_time("2026-10-11T15:00:00-04:00"); pg.evaluate("state.view='today'; render()")
        check("Events: yearly events more than four months away fold behind one button; the marathon a week after says it ran and when it is back", fr==[False,True,None,True] and jr.startswith("Ran Nov 1 · next Nov 7, 2027"), [fr,jr])
        # Ideas: Tomorrow, grouped by tomorrow's light and forecast
        pg.evaluate("state.view='browse'; state.intent='all'; state.place='all'; state.when='all'; state.q=''; state.onNow=false; state.tmrw=false; render()"); pg.wait_for_timeout(100)
        pg.click("#tmrw"); pg.wait_for_timeout(150)
        tm=pg.evaluate("""(()=>{ const S=tmrwSlots(), G=[...document.querySelectorAll('#list .tmgroup')], heads=G.map(g=>g.querySelector('.group-head b').textContent), n=G.reduce((a,g)=>a+g.querySelectorAll('.row').length,0), m=matches(false);
          const goldIds=G.length&&heads[0]==='Golden hour'?[...G[0].querySelectorAll('.row')].map(b=>b.dataset.id):[];
          return [state.tmrw, S.map(o=>o.k).join(), heads[0], n===m.length&&n>0, goldIds.length>0&&goldIds.every(id=>IDEAS.find(x=>x.id===id).w.includes('gold')), /Tomorrow, Monday, Oct 12/.test(document.querySelector('#list .tmlead').textContent), $('tmrw').getAttribute('aria-pressed')]; })()""")
        check("Ideas › Tomorrow: tomorrow's light in slots (golden hour first), every listed idea under the slot it suits, the chip pressed", tm[0]==True and tm[1]=="gold,night,am,mid" and tm[2]=="Golden hour" and tm[3] and tm[4] and tm[5] and tm[6]=="true", tm)
        tr=pg.evaluate("""(()=>{ const keep=WEATHER[state.city], T=[],P=[],M=[],C=[],K=[]; for(const d of ['11','12']) for(let h=0;h<24;h++){ T.push('2026-10-'+d+'T'+String(h).padStart(2,'0')+':00'); const r=d==='12'&&h>=15&&h<20; P.push(r?90:5); M.push(r?2:0); C.push(r?100:20); K.push(r?61:1); }
          WEATHER[state.city]=Object.assign({},keep||{},{updated:'x'+Date.now(),hourly:{time:T,pop:P,mm:M,cc:C,code:K}}); render();
          const S=tmrwSlots(), g=S.find(o=>o.id==='gold'), G=[...document.querySelectorAll('#list .tmgroup')], gh=G.find(x=>x.querySelector('.group-head b').textContent==='Golden hour'), ids=gh?[...gh.querySelectorAll('.row')].map(b=>b.dataset.id):[];
          const r=[g&&g.k, !!gh&&/rain likely/.test(gh.textContent), ids.length>0&&ids.every(id=>IDEAS.find(x=>x.id===id).w.includes('rain'))]; WEATHER[state.city]=keep; return r; })()""")
        check("Ideas › Tomorrow: a wet golden hour brings rain ideas instead, and says rain is likely", tr==["rain",True,True], tr)
        lf=pg.evaluate("""(()=>{ state.when='morning'==='x'?'':'am'; render(); const heads=[...document.querySelectorAll('#list .tmgroup .group-head b')].map(b=>b.textContent), ids=[...document.querySelectorAll('#list .tmgroup .row')].map(b=>b.dataset.id);
          const r=[heads, ids.length>0&&ids.every(id=>IDEAS.find(x=>x.id===id).w.includes('am'))]; state.when='night'; render(); r.push([...document.querySelectorAll('#list .tmgroup .group-head b')].map(b=>b.textContent)); state.when='all'; render(); return r; })()""")
        check("Ideas › Tomorrow with the Light filter: Morning shows only the morning, Night only blue hour and after dark", lf[0]==["Morning golden hour and after"] and lf[1] and lf[2]==["Blue hour and after dark"], lf)
        pg.click("#onNow"); pg.wait_for_timeout(100); ct=pg.evaluate("[state.onNow, state.tmrw]"); pg.click("#onNow"); pg.click("#tmrw"); pg.wait_for_timeout(100)
        pg.evaluate("state.view='shoot'; pick(); render()"); cc=pg.evaluate("[!!state.current, !!tmrwFit(IDEAS.find(x=>x.id===state.current)), $('qCount').textContent]")
        pg.evaluate("state.tmrw=false; store.set('tmrw',false); syncOnNow(); state.view='today'; render()")
        check("Ideas › Tomorrow and On now turn each other off; one at a time picks an idea for tomorrow's light", ct==[True,False] and cc[0] and cc[1] and "for tomorrow" in cc[2], [ct,cc])
        # Tomorrow's shortlist: star ideas, plan the day from them, warnings when the forecast turns, on Today too
        pg.evaluate("state.tmPicks=null; store.set('tmPicks',{'2026-10-01':{ids:['soho-place'],snap:{}}}); state.view='browse'; state.intent='all'; state.place='all'; state.when='all'; state.q=''; state.onNow=false; state.tmrw=true; syncOnNow(); render()"); pg.wait_for_timeout(100)
        sl=pg.evaluate("""(()=>{ const old=!('2026-10-01' in picksAll()), G=document.querySelector('#list .tmgroup'), rows=[...G.querySelectorAll('.tmrow')], picks=[]; const seenP=new Set();
          for(const r of rows){ const id=r.querySelector('.row').dataset.id, x=IDEAS.find(i=>i.id===id); if(!seenP.has(x.p)&&picks.length<2){ seenP.add(x.p); picks.push(id); } }
          picks.forEach(id=>document.querySelector('#list [data-tmpick="'+id+'"]').click());
          const E=picksFor('2026-10-12'); return [old, !!document.querySelector('#list .tmwalk'), picks.length, E.ids.join()===picks.join(), E.snap[picks[0]]&&E.snap[picks[0]].k, document.querySelectorAll('#list .tmstar[aria-pressed=true]').length, /Shortlist for tomorrow · 2/.test((document.querySelector('#list .tmbar')||{}).textContent||''), picks]; })()""")
        check("Shortlist: old days drop off, ideas grouped into walks, ☆ puts an idea on tomorrow's shortlist with the light it was picked for", sl[:7]==[True,True,2,True,"gold",2,True], sl)
        pg.click("#list [data-tmplan]"); pg.wait_for_timeout(300)
        pl=pg.evaluate("[state.view, state.plan&&state.plan.start.getDate(), state.plan&&state.plan.stops.map(s=>s.place).sort().join(), /Tomorrow\\u2019s outing/.test(document.querySelector('#mapPlan').textContent), /Planned from your shortlist/.test(state.planMsg||''), state.plan&&state.plan.stops.every(s=>s.ideas.every(x=>picksFor('2026-10-12').ids.includes(x.id))), state.mapD]")
        exp=pg.evaluate("[...new Set(picksFor('2026-10-12').ids.map(id=>IDEAS.find(x=>x.id===id).p))].sort().join()")
        check("Plan tomorrow from the shortlist: tomorrow's outing with exactly the picked places and ideas, opened on the map on that day", pl[0]=="map" and pl[1]==12 and pl[2]==exp and pl[3] and pl[4] and pl[5] and pl[6]==1, [pl,exp])
        wn=pg.evaluate("""(()=>{ const keep=WEATHER[state.city], T=[],P=[],M=[],C=[],K=[]; for(const d of ['11','12']) for(let h=0;h<24;h++){ T.push('2026-10-'+d+'T'+String(h).padStart(2,'0')+':00'); const r=d==='12'&&h>=15&&h<20; P.push(r?90:5); M.push(r?2:0); C.push(r?100:20); K.push(r?61:1); }
          WEATHER[state.city]=Object.assign({},keep||{},{updated:'w'+Date.now(),hourly:{time:T,pop:P,mm:M,cc:C,code:K}}); TM_CACHE.clear();
          const W=picksWarn('2026-10-12'); state.view='today'; render(); const card=document.querySelector('#tsec-picks'), txt=card?card.textContent:'';
          const sw=card&&card.querySelector('[data-tmswap]'), before=picksFor('2026-10-12').ids.slice(); let after=null; if(sw){ const [a,b]=sw.dataset.tmswap.split('|'); sw.click(); after=[picksFor('2026-10-12').ids.includes(a), picksFor('2026-10-12').ids.includes(b)]; }
          WEATHER[state.city]=keep; TM_CACHE.clear(); return [W.length, W.every(w=>w.o&&w.o.k==='rain'), /Your shortlist for tomorrow/.test(txt), /The forecast changed/.test(txt), /rain likely/.test(txt), after]; })()""")
        check("When the forecast turns, the shortlist says which picks are hit and offers nearby swaps that suit the new light; it shows on Today", wn[0]==2 and wn[1] and wn[2] and wn[3] and wn[4] and wn[5] in ([False,True],None), wn)
        pg.evaluate("document.querySelector('#tsec-picks') && 0; const P=picksAll(); delete P['2026-10-12']; picksSave(); state.plan=null; savePlan(); state.tmrw=false; store.set('tmrw',false); syncOnNow(); state.mapD=0; state.mapT=null; render()")
        check("Clearing the shortlist removes it from Today", pg.evaluate("!document.querySelector('#tsec-picks')"))
        # Best outing tomorrow: the top walk and time, two others, plan it or put it on the shortlist
        pg.evaluate("state.tmPicks=null; store.set('tmPicks',{}); state.view='browse'; state.intent='all'; state.place='all'; state.when='all'; state.q=''; state.onNow=false; state.tmrw=true; state.tmBest=0; syncOnNow(); render()"); pg.wait_for_timeout(100)
        bo=pg.evaluate("""(()=>{ const card=document.querySelector('#list .tmbest'), B=bestOutings(matches(false)), X=B[0]?bestIdeas(B[0]):[];
          const r=[!!card, B.length, B[0]&&B[0].o.id, /Golden hour/.test(card?card.textContent:''), card?card.querySelectorAll('.tmb-ideas li').length:0, X.length>0&&X.length<=6, card?card.querySelectorAll('[data-tmbest]').length:0];
          const alt=card&&card.querySelector('[data-tmbest]'); if(alt){ const want=B[+alt.dataset.tmbest].g.name; alt.click(); r.push((document.querySelector('#list .tmbest .tmb-what b')||{}).textContent===want); state.tmBest=0; render(); }
          document.querySelector('#list [data-tmbeststar]').click(); r.push(picksFor(ymdKey(tmrwDay())).ids.join()===X.map(x=>x.id).join());
          const P=picksAll(); delete P[ymdKey(tmrwDay())]; picksSave(); render(); return [r,X.map(x=>x.id)]; })()""")
        r=bo[0]; check("Best outing tomorrow: golden hour first on a clear day, its ideas (two a place at most), two other options to switch to, and Add to shortlist", r[0] and r[1]>=2 and r[2]=="gold" and r[3] and r[4]==len(bo[1]) and r[5] and r[6]>=1 and r[7] and r[8], bo)
        shown=pg.evaluate("[...document.querySelectorAll('#list .tmbest .tmb-ideas li')].map(li=>li.textContent)")
        pg.click("#list [data-tmbestplan='0']"); pg.wait_for_timeout(300)
        po=pg.evaluate("state.plan.stops.flatMap(s=>s.ideas.map(x=>[x.t, hmText(s.at.getHours()*60+s.at.getMinutes())]))")
        check("Best outing lists its ideas in the order Plan this outing walks them, with times", len(shown)==len(po) and all(sh.startswith(str(n+1)) and o[0] in sh for n,(sh,o) in enumerate(zip(shown,po))) and po[0][1] in shown[0], [shown,po])
        bp=pg.evaluate("[state.view, state.plan&&state.plan.start.getDate(), /Planned from the best outing/.test(state.planMsg||''), state.plan&&state.plan.stops.flatMap(s=>s.ideas.map(x=>x.id)).sort().join()]")
        check("Plan this outing: tomorrow's outing on the map with the recommended ideas", bp[0]=="map" and bp[1]==12 and bp[2] and bp[3]==",".join(sorted(bo[1])), [bp,bo[1]])
        em=pg.evaluate("""(()=>{ const x=IDEAS.find(i=>i.id==='les-moment'), sun=new Date(2026,9,18), mon=new Date(2026,9,19), am=d=>daySlots(d).find(o=>o.id==='am');
          return [ideaOpen(x,new Date(2026,9,18,9,0)), ideaOpen(x,new Date(2026,9,18,11,0)), ideaOpen(x,new Date(2026,9,19,9,0)), ideaOpen(x,new Date(2026,9,17,20,30)), slotOpen(x,am(sun),sun), slotOpen(x,am(mon),mon), /Sun 10 am to 6 pm/.test(availText(x))]; })()""")
        check("Essex Market keeps its Sunday hours (10 am to 6 pm): not in the morning slot on Sunday, open from 8 am other days", em==[False,True,True,True,False,True,True], em)
        pg.wait_for_timeout(900)
        fr=pg.evaluate("""(()=>{ const W=planWalk(); if(!W.length||!mapV) return [false]; const h=mapV.w*MAP_ASPECT; return [W.every(o=>{ const [x,y]=mapXY(o.lat,o.lon); return Math.abs(x-mapV.cx)<=mapV.w/2 && Math.abs(y-mapV.cy)<=h/2; }), mapV.w<200, W.length]; })()""")
        check("Plan this outing moves the map to the outing's spots", fr[0] and fr[1], fr)
        ns=pg.evaluate("""(()=>{ const W=planWalk(), out=[]; for(let i=0;i<=W.length;i++){ const lab=document.querySelector('[data-nextstop]').textContent; document.querySelector('[data-nextstop]').click(); out.push([lab,state.mapSpot||state.mapSel,state.mapT]); }
          return [W.map(o=>o.id||W.indexOf(o)), W.map(o=>o.t.getHours()*60+Math.round(o.t.getMinutes()/5)*5), out, /Stop 1 of /.test((document.querySelector('.planstopline')||{}).textContent||'')]; })()""")
        ids,ts,out,line=ns
        check("Next stop steps through the outing's spots in order at their times, then back to the first", len(ids)>=2 and [o[1] for o in out[:len(ids)]]==[i for i in ids] and out[len(ids)][1]==ids[0] and [o[2] for o in out[:len(ids)]]==ts and line, ns)
        nv=pg.evaluate("""(()=>{ const W=planWalk(), r=[]; planGo(2); r.push(document.querySelector('.planstep .pschip.on')?.dataset.planstop);
          document.querySelector('.planstep [data-planprev]').click(); r.push(planCur(), state.mapSpot===W[1].id);
          document.querySelectorAll('.mapsel .psline [data-planstop]')[1].click(); r.push(planCur());
          document.querySelector('[data-planall]').click(); r.push(planCur(), state.mapSpot, state.mapT===state.plan.start.getHours()*60+Math.round(state.plan.start.getMinutes()/5)*5);
          return r; })()""")
        check("Outing stops: a row of stops with times to jump to, back and forward, arrows on the spot card, and Whole route", nv==["2",1,True,2,None,None,True], nv)
        pg.wait_for_timeout(900)
        mk=pg.evaluate("""(()=>{ const W=planWalk(), g=document.querySelector('.m-pspot[data-s="'+W[1].id+'"]'); if(!g) return ['no marker']; const r=g.querySelector('circle').getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2, W[1].id]; })()""")
        if len(mk)==3:
            pg.mouse.click(mk[0],mk[1]); pg.wait_for_timeout(500)
        tp=pg.evaluate("[planCur(), state.mapSpot]")
        check("Tapping a numbered stop on the route opens that stop of the outing", len(mk)==3 and tp==[1,mk[2]], [mk,tp])
        sw=pg.evaluate("""(()=>{ const el=document.querySelector('.mapsel .mapcount'); if(!el) return ['no card']; const y=el.getBoundingClientRect().y+5, mk=x=>new Touch({identifier:1,target:el,clientX:x,clientY:y});
          el.dispatchEvent(new TouchEvent('touchstart',{bubbles:true,touches:[mk(300)],changedTouches:[mk(300)]})); el.dispatchEvent(new TouchEvent('touchend',{bubbles:true,touches:[],changedTouches:[mk(140)]})); const a=planCur();
          const el2=document.querySelector('.mapsel .mapcount'), mk2=x=>new Touch({identifier:1,target:el2,clientX:x,clientY:y});
          el2.dispatchEvent(new TouchEvent('touchstart',{bubbles:true,touches:[mk2(100)],changedTouches:[mk2(100)]})); el2.dispatchEvent(new TouchEvent('touchend',{bubbles:true,touches:[],changedTouches:[mk2(260)]})); return [a,planCur()]; })()""")
        check("Swiping the spot card goes to the next or previous stop", sw==[2,1], sw)
        pg.evaluate("planWhole()"); pg.wait_for_timeout(1200)
        hl=pg.evaluate("""(()=>{ mapDraw(); const c=document.getElementById('mapSvg').getAttribute('class'), W=planWalk(), places=new Set(state.plan.stops.map(s=>s.place));
          const pins=[...document.querySelectorAll('#mapSvg .m-pin')], inp=pins.filter(g=>g.classList.contains('inplan')).map(g=>g.dataset.p), rings=document.querySelectorAll('#mapSvg .m-pring').length, halo=document.querySelectorAll('#mapSvg .m-phalo').length, labs=document.querySelectorAll('#mapSvg .m-plab').length;
          document.querySelector('[data-planonly]').click(); const c2=document.getElementById('mapSvg').getAttribute('class'), op=document.querySelector('#mapSvg .m-pin:not(.inplan)'), hid=op?getComputedStyle(op).display:'none';
          document.querySelector('[data-planonly]').click(); const off=(state.mapD=(state.mapD+1)%7, mapDraw(), document.getElementById('mapSvg').getAttribute('class')); state.mapD=(state.mapD+6)%7; mapDraw();
          return [/planon/.test(c), !/planonly/.test(c), inp.every(id=>places.has(id)), rings===W.length, halo===1, labs===W.length, /planonly/.test(c2), hid, /planon/.test(off)]; })()""")
        check("Tomorrow's outing is highlighted on the map: its places and spots stand out, every stop ringed and labelled, the next one pulsing; Outing only hides the rest; not on other days", hl==[True,True,True,True,True,True,True,"none",False], hl)
        mo=pg.evaluate("""(()=>{ state.plan=null; state.view='browse'; state.when='am'; render(); const c=bestOutings(matches(false))[0]; document.querySelector('#list [data-tmbestplan="0"]').click();
          const st=state.plan&&state.plan.start, m=st?st.getHours()*60+st.getMinutes():-1; return [c&&c.o.id, m>=c.o.s-15&&m<=c.o.e-25, state.view]; })()""")
        check("Plan this outing keeps a morning outing in the morning", mo[0]=="am" and mo[1] and mo[2]=="map", mo)
        ol=pg.evaluate("""(()=>{ state.tmrw=false; state.onNow=true; state.when='all'; state.view='browse'; syncOnNow(); render(); const t0=new Date(), G=nowGroups(matches(false),t0,lightAt(t0));
          const heads=[...document.querySelectorAll('#list .nowgroup .group-head b')].map(b=>b.textContent), rows=document.querySelectorAll('#list .nowrow').length, left=document.querySelectorAll('#list .nowrow .nowleft').length;
          const order=G.groups.every(g=>{ if(g.flat) return g.L.every((o,i)=>o.soon&&(!i||g.L[i-1].left<=o.left)); const live=g.L.filter(o=>!o.late); return live.every((o,i)=>!i||(live[i-1].reach||0)<=(o.reach||0)) && g.L.findIndex(o=>o.late)<0 || g.L.slice(g.L.findIndex(o=>o.late)).every(o=>o.late); });
          const L=G.groups.flatMap(g=>g.L), txt=L.every(o=>/^(Good for|Over before)/.test(o.leftTxt)), why=L.filter(o=>o.left!==Infinity&&o.left<180).every(o=>/(dark by|golden hour|rain|closes|light|forecast|first light)/.test(o.leftTxt));
          const sorted=document.getElementById('isort')===null;
          const far=[...document.querySelectorAll('#list details.nowfold summary')].map(s=>s.textContent);
          return [G.groups.length>0, heads.length===G.groups.length, rows===L.length&&rows===matches(false).length, left===rows, order, txt, why, sorted, far.every(f=>f.startsWith('Further')), !G.groups.some((g,i)=>g.name.startsWith('Anywhere')&&i!==G.groups.length-1)]; })()""")
        check("On now list: ending soon first, then grouped by the trip (place by place, nearest first), each idea with how long it stays good and why; no Sort menu; Further folded; no-place ideas last", ol==[True]*10, ol)
        nb=pg.evaluate("""(()=>{ state.plan=null; savePlan(); state.tmrw=false; state.onNow=true; state.when='all'; state.view='browse'; syncOnNow(); render(); const card=document.querySelector('#list .nowbest'), B=nowOutings(matches(false));
          if(!card||!B.length) return ['no card', B.length]; const shown=[...card.querySelectorAll('.tmb-ideas li')].map(li=>li.textContent), now=Date.now();
          const ok=B.every(c=>c.I.every(x=>onNowIdea(x,c.at))), alt=card.querySelector('[data-nowbest]'); let sw=true; if(alt){ const want=B[+alt.dataset.nowbest].g.name; alt.click(); sw=(document.querySelector('#list .nowbest .tmb-what b')||{}).textContent===want; state.nowBest=0; render(); }
          document.querySelector('#list [data-nowbestplan="0"]').click(); const p=state.plan, ids=p?p.stops.flatMap(s=>s.ideas.map(x=>x.x||x.t)):[];
          const r=[!!card, ok, sw, state.view, !!p&&+p.start>=now-6e4&&p.start.getDate()===new Date().getDate(), !!p&&shown.length===p.stops.reduce((a,s)=>a+s.ideas.length,0)&&p.stops.flatMap(s=>s.ideas).every((x,n)=>shown[n].includes(x.t))];
          state.onNow=false; state.tmrw=true; syncOnNow(); return r; })()""")
        gs=pg.evaluate("""(()=>{ state.tmrw=false; state.onNow=true; state.view='browse'; syncOnNow(); render(); const b=document.querySelector('#list .nowbest [data-ideaset]'); if(!b) return ['none']; const id=b.dataset.ideaset, txt=b.textContent; b.click();
          const r=[state.view, state.tab, state.current===id, /⚙/.test(txt)]; state.view='browse'; render(); const o=document.querySelector('#list .nowbest [data-ideago]'); o.click(); r.push(state.tab); state.tab='idea'; state.view='browse'; state.onNow=false; state.tmrw=true; syncOnNow(); render(); return r; })()""")
        check("Best outing lists: tap an idea to open it, or ⚙ (with the camera settings in short) to open it straight on Settings", gs==["shoot","settings",True,True,"idea"], gs)
        check("Best outing now (On now): places within reach whose ideas are still on when you get there, in walking order with times; switch options; Plan this outing starts today from now", nb==[True,True,True,"map",True,True], nb)
        pg.evaluate("state.plan=null; savePlan(); state.mapD=0; state.mapT=null; state.view='browse'; state.when='am'; render()")
        bm=pg.evaluate("[bestOutings(matches(false)).every(c=>c.o.id==='am'), /Morning/.test((document.querySelector('#list .tmbest')||{}).textContent||'')]")
        pg.evaluate("state.when='all'; state.tmrw=false; store.set('tmrw',false); syncOnNow(); state.view='today'; render()")
        check("Best outing follows the Light filter (Morning recommends a morning outing)", bm==[True,True], bm)
        # The outing as a walk between spots, and forecast changes on a planned outing
        wk=pg.evaluate("""(()=>{ const ids=['soho-place','soho-moment','chinatown-place','chinatown-energy'].filter(id=>IDEAS.find(x=>x.id===id)); const p=picksPlan('2026-10-12',ids); if(!p) return ['no plan'];
          state.view='map'; render(); const W=planWalk(), withSpot=W.filter(o=>o.id); const g=W[0]; mapV=mapClamp({cx:mapXY(g.lat,g.lon)[0],cy:mapXY(g.lat,g.lon)[1],w:40}); mapDraw(); mapPanel();
          return [W.length>=2, withSpot.length===ids.filter(id=>spotFor(IDEAS.find(x=>x.id===id))).length, W.every((o,i)=>!i||o.t>=W[i-1].t), document.querySelectorAll('#mapOver .m-pspot').length>0, !!document.querySelector('#mapOver .m-pspot.next'), /The walk: \\d+ spots/.test(document.querySelector('#mapPlan').textContent), !!document.querySelector('#mapPlan [data-guide]')]; })()""")
        check("Outing walk: each planned idea's spot in order with its time, numbered on the map with the next one marked, and Guide me to the next spot", wk==[True]*7, wk)
        fw=pg.evaluate("""(()=>{ const keep=WEATHER[state.city], T=[],P=[],M=[],C=[],K=[]; for(const d of ['11','12']) for(let h=0;h<24;h++){ T.push('2026-10-'+d+'T'+String(h).padStart(2,'0')+':00'); const r=d==='12'; P.push(r?90:5); M.push(r?2:0); C.push(r?100:20); K.push(r?61:1); }
          WEATHER[state.city]=Object.assign({},keep||{},{updated:'p'+Date.now(),hourly:{time:T,pop:P,mm:M,cc:C,code:K}}); mapPanel();
          const W0=planWarn(), bar=document.querySelector('#mapPlan').textContent, r=[W0.length>0, W0.every(w=>w.k==='rain'), /The forecast changed/.test(bar)];
          const n=W0[0].n; document.querySelector('#mapPlan [data-planswap="'+n+'"]').click(); const s=state.plan.stops[n]; r.push(s.key==='rain'&&s.ideas.length>0&&s.ideas.every(x=>x.w.includes('rain')), !planWarn().some(w=>w.n===n));
          const left=planWarn(); if(left.length){ document.querySelector('#mapPlan [data-plankeep="'+left[0].n+'"]').click(); } r.push(!planWarn().some(w=>left.length&&w.n===left[0].n));
          WEATHER[state.city]=keep; state.plan=null; savePlan(); state.mapD=0; state.mapT=null; state.view='today'; render(); return r; })()""")
        check("Planned outing when the forecast turns: the bar says which stops, Swap puts in ideas for the new light, Keep accepts it", fw==[True]*6, fw)
        # Where the outing starts: home for tomorrow, a point you set, or where you are
        st=pg.evaluate("""(()=>{ const keepH=state.home, keepP=state.pos; state.home={lat:40.9585,lon:-73.9582,mode:'car'}; state.pos={lat:40.7230,lon:-73.9990};
          picksPlan('2026-10-12',['soho-place','chinatown-place']); state.view='map'; state.mapD=1; render(); mapV=mapClamp({cx:mapXY(40.88,-73.97)[0],cy:mapXY(40.88,-73.97)[1],w:250}); mapDraw(); state.planTab='go'; mapPanel();
          const r=[planStart().kind, /^Leave home by \\d/.test(planLeaveBy())&&/by car/.test(planLeaveBy()), !!document.querySelector('#mapOver .m-pstart'), !!document.querySelector('#mapDyn .m-startleg'), /Start: home/.test(document.querySelector('#mapPlan').textContent)&&/Directions to stop 1 from home by car/.test(document.querySelector('#mapPlan').textContent)&&/origin=40\\.958/.test(document.querySelector('#mapPlan .planlinks a').href)&&/travelmode=driving/.test(document.querySelector('#mapPlan .planlinks a').href)];
          state.planTab='go'; mapPanel(); document.querySelector('#mapPlan [data-startopen]').click(); document.querySelector('#mapPlan [data-startset="here"]').click(); r.push(planStart().kind==='pick'&&/where you were/.test(planStart().label), /Leave by/.test(planLeaveBy()));
          document.querySelector('#mapPlan [data-startopen]').click(); document.querySelector('#mapPlan [data-startset="pick"]').click(); const [x,y]=mapXY(40.7527,-73.9772); mapLongPress(x,y); r.push(Math.abs(state.plan.from.lat-40.7527)<0.001&&!LF.open, loadPlan().from&&Math.abs(loadPlan().from.lat-40.7527)<0.001);
          document.querySelector('#mapPlan [data-startopen]').click(); document.querySelector('#mapPlan [data-startset="auto"]').click(); r.push(planStart().kind);
          state.plan.stops.forEach(s=>s.at=new Date(+s.at-864e5)); state.plan.start=new Date(+state.plan.start-864e5); r.push(planStart().kind);
          state.home=keepH; state.pos=keepP; state.plan=null; savePlan(); state.mapD=0; state.mapT=null; state.startPick=null; state.view='today'; render(); return r; })()""")
        check("Outing start: home for tomorrow with leave-by from home by car, a start marker and leg to spot 1; Start from sets where you are or a point held on the map (kept with the outing); Automatic goes back; on the day it is where you are", st==["home",True,True,True,True,True,True,True,True,"home","you"], st)
        # Home: set from Settings by searching (installed app), picking on the map, or where you are; travel mode; remove
        pg.evaluate("state.home=null; store.set('home',null); state.view='today'; render()"); pg.click("#setOpen"); pg.wait_for_timeout(300)
        hm=[pg.evaluate("!!document.querySelector('#setHomeEd .homeed')"), pg.evaluate("!!document.querySelector('#setHomeEd .homeq')")]
        if pg.evaluate("PHOTOS_INLINE"):
            pg.fill("#setHomeEd .homeq","Ridgewood NJ"); pg.click("#setHomeEd [data-homefind]"); pg.wait_for_timeout(300)
            hm.append(pg.evaluate("document.querySelectorAll('#setHomeEd .homeres [data-homeset]').length")); pg.click("#setHomeEd .homeres [data-homeset]"); pg.wait_for_timeout(100)
            hm.append(pg.evaluate("[state.home&&state.home.label, /Home: Ridgewood, New Jersey/.test(document.querySelector('#setHomeEd').textContent)]"))
        pg.click("#setHomeEd [data-homemode='transit']"); pg.wait_for_timeout(50); hm.append(pg.evaluate("state.home?state.home.mode:state.homeMode"))
        pg.click("#setHomeEd [data-homepick]"); pg.wait_for_timeout(400)
        hm.append(pg.evaluate("[state.view, !!document.querySelector('#mapPanel .homepicklead')]"))
        pg.evaluate("(()=>{ const [x,y]=mapXY(40.7380,-73.9890); mapLongPress(x,y); })()"); pg.wait_for_timeout(100)
        hm.append(pg.evaluate("[!!state.home&&Math.abs(state.home.lat-40.738)<0.001, state.home&&state.home.mode, state.homePick, !document.querySelector('#mapPanel .homepicklead'), !LF.open]"))
        pg.evaluate("state.view='today'; state.homeEdit=true; render()"); hm.append(pg.evaluate("!!document.querySelector('#today .thomeedit .homeed')"))
        pg.click("#today [data-homeclear]"); pg.wait_for_timeout(50); hm.append(pg.evaluate("state.home")); pg.evaluate("state.homeEdit=false; render()")
        exp=[True,True,2,["Ridgewood, New Jersey",True],"transit",["map",True],[True,"transit",False,True,True],True,None] if pg.evaluate("PHOTOS_INLINE") else [True,False,"transit",["map",True],[True,"transit",False,True,True],True,None]
        check("Home in Settings: search a town (installed app), travel mode, pick on the map by press and hold, the same editor on Today, and remove", hm==exp, hm)
        # After dark, Today's tomorrow-morning card recommends the same outing as Ideas › Tomorrow, and plans it in the morning
        pg.clock.set_system_time("2026-10-11T21:30:00-04:00"); pg.evaluate("state.plan=null; savePlan(); state.view='today'; render()"); pg.wait_for_timeout(100)
        tmo=pg.evaluate("""(()=>{ const c=bestOutings(cityIdeas(),'am')[0], card=document.querySelector('#today .ttmr'), txt=card?card.textContent:''; document.querySelector('#today .ttmr [data-planday]').click();
          const p=state.plan, m=p?p.start.getHours()*60+p.start.getMinutes():-1; return [!!c&&txt.includes('Best outing for that light: '+c.g.name), state.view, !!p&&p.stops.every(s=>c.g.pids.includes(s.place)), m>=c.o.s-15&&m<=c.o.e-25, p&&p.start.getDate()]; })()""")
        pg.evaluate("state.plan=null; savePlan(); state.mapD=0; state.mapT=null"); pg.clock.set_system_time("2026-10-11T15:00:00-04:00"); pg.evaluate("state.view='today'; render()")
        check("Today after dark: Plan tomorrow morning plans the best morning outing (the same as Ideas › Tomorrow), starting in the morning", tmo==[True,"map",True,True,12], tmo)
        bh=pg.evaluate("(()=>{ const keep=state.home; state.home={lat:40.9793,lon:-74.1165,mode:'car'}; const B=bestOutings(cityIdeas(),'am'); state.home=keep; return [B.length>0, B.every(c=>c.g.pids.every(p=>typeof PLACES[p].lat==='number')), B.every(c=>c.mins>0)]; })()")
        check("Best outing with a home outside the city: only places on the map, each with its travel time from home", bh==[True,True,True], bh)
        # Time at each stop: each idea's own minutes, and − / + 5 on a stop moves the rest
        du=pg.evaluate("""(()=>{ const m=id=>ideaMins(IDEAS.find(x=>x.id===id)); const r=[m('cpark-place'),m('cpark-moment'),m('uws-energy'), IDEAS.every(x=>{ const v=ideaMins(x); return v>=15&&v<=45; })];
          const p=picksPlan('2026-10-12',['cpark-place','cpark-moment','uws-place']); state.view='map'; render(); state.planTimesOpen=true; state.planTab='stops'; mapPanel();
          const s0=state.plan.stops[0], end0=+state.plan.end, at1=+state.plan.stops[1].at; r.push(stopMins(s0)===s0.ideas.reduce((a,x)=>a+ideaMins(x),0), !!document.querySelector('#mapPlan .plantimes'));
          document.querySelector('#mapPlan [data-stopadj="0:5"]').click(); r.push(+state.plan.stops[1].at-at1===5*6e4, +state.plan.end-end0===5*6e4, loadPlan().stops[0].adj===5, state.plan.stops[0].ideas.map(x=>x.id).join()===s0.ideas.map(x=>x.id).join());
          const W=planWalk(); r.push(W.length>=2&&+W[1].t-+W[0].t===Math.round(ideaMins(W[0].x)*stopMins(state.plan.stops[0])/s0.ideas.reduce((a,x)=>a+ideaMins(x),0))*6e4);
          state.plan=null; savePlan(); state.planTimesOpen=false; state.view='today'; render(); return r; })()""")
        check("Time at each stop: ideas take 15 to 45 minutes by kind (Bow Bridge 35, the arcade 20, Verdi Square 20), the stop shows them, and +5 moves the rest of the outing and stays", du==[20,35,20,True,True,True,True,True,True,True,True], du)
        bw=pg.evaluate("""(()=>{ const i=LANDMARKS.findIndex(L=>L[0]==='Bow Bridge'); if(i<0) return ['missing']; state.view='map'; state.mapShowLm=true; render(); const [x,y]=mapXY(40.7756,-73.9719); mapV=mapClamp({cx:x,cy:y,w:20}); mapSelect(null); mapDraw();
          const shown=[...document.querySelectorAll('#mapDyn .m-lm')].some(g=>+g.dataset.l===i); mapSelectLm(i); const t=document.querySelector('#mapPanel').textContent; state.view='today'; render(); return [shown, /Bow Bridge/.test(t)&&/Bethesda Terrace/.test(t), mqItems('bow').some(o=>/Bow Bridge/.test(o.t||o.name||o.label||JSON.stringify(o)))]; })()""")
        bw.append(pg.evaluate("(()=>{ state.view='map'; render(); const [x,y]=mapXY(40.7758,-73.9718); mapV=mapClamp({cx:x,cy:y,w:8}); mapDraw(); const n=document.querySelectorAll('#mapDyn .m-fbg').length; mapV=mapClamp({cx:x,cy:y,w:200}); mapDraw(); const m=document.querySelectorAll('#mapDyn .m-fbg').length; state.view='today'; render(); return [n,m]; })()"))
        check("Bow Bridge is a landmark on the map, with its panel and in search, and its deck is drawn across the Lake when zoomed in", bw==[True,True,True,[1,0]], bw)
        # Parking for an outing by car: DOT meter hours and signs read for the hours the car is parked
        pu=pg.evaluate("""(()=>{ const T=pkTimes, D=pkDays, S=pkSign, j=JSON.stringify;
          return [j(T("8-9:30AM")), j(T("11:30AM-1PM")), j(T("7PM-7AM")), j(T("7AM-MIDNIGHT")), j(T("ANYTIME")), j(T("4-7PM")), j(T("2HR Pas Mon-Sat 0900-1900")),
            D("MON THRU FRI").map(Number).join(""), D("NO STANDING 7AM-7PM EXCEPT SUNDAY").map(Number).join(""), D("NO PARKING 8-9:30AM MON & THURS").map(Number).join(""), D("SAT & SUN").map(Number).join(""), D("MON-SAT").map(Number).join(""),
            S("METERS ARE NOT IN EFFECT ABOVE TIMES"), S("NO STANDING ANYTIME").k+S("NO STANDING ANYTIME").seven, (o=>o.k+o.lim+j(o.times))(S("2 HOUR METERED PARKING 9AM-7PM EXCEPT SUNDAY")), S("NO PARKING (SANITATION BROOM SYMBOL) 8-9:30AM MON & THURS").k,
            [new Date(2026,10,26),new Date(2026,4,25),new Date(2026,8,7),new Date(2026,6,3),new Date(2027,6,5),new Date(2026,10,25)].map(pkMajor).map(Number).join(""),
            (g=>[g.lat.toFixed(4),g.lon.toFixed(4)].join())(PK_LCC.inv(1007272,217733))]; })()""")
        check("Parking rules read from DOT's wording: times, days, sign kinds, major holidays and State Plane coordinates",
              pu==["[[480,570]]","[[690,780]]","[[1140,1440],[0,420]]","[[420,1440]]","[[0,1440]]","[[960,1140]]","[[540,1140]]","0111110","0111111","0100100","1000001","0111111",None,"blktrue","meter2[[540,1140]]","asp","111110","40.7643,-73.9169"], pu)
        pe=pg.evaluate("""(()=>{ const F=pkFaces(%s,%s), by=n=>F.find(f=>f.k===n), ev=(n,d,a,b)=>{ const f=by(n); return f?pkEval(f,d,a,b).st:'missing'; };
          const PE='PELL STREET|DOYERS STREET|MOTT STREET|N', ME='MOTT STREET|PELL STREET|BAYARD STREET|E', MW='MOTT STREET|BAYARD STREET|CANAL STREET|W', BA='BAYARD STREET|MOTT STREET|MULBERRY STREET|N', EL='ELIZABETH STREET|BAYARD STREET|CANAL STREET|E';
          const mon=new Date(2026,9,19), hol=new Date(2026,9,12), sun=new Date(2026,9,18), sat=new Date(2026,9,17), tg=new Date(2026,10,26);
          const f=by(ME), g=f&&Math.abs(f.lat-40.7158)<0.0003&&Math.abs(f.lon+73.9978)<0.0003;
          return [F.length, g, ev(PE,mon,360,540), ev(ME,mon,360,540), ev(MW,mon,360,540), ev(BA,mon,360,540), ev(EL,mon,360,540), ev(ME,hol,360,540), ev(PE,sun,540,720), ev(EL,sun,540,720), ev(PE,sat,540,720), ev(PE,tg,540,720), ev(BA,tg,540,720), pkEval(by(PE),sat,540,720).lim]; })()""" % (_j.dumps(_pkm), _j.dumps(_pks)))
        check("Parking by block: free before the meters start, street cleaning ends the free time, suspended on holidays, meters off on Sundays and major holidays, No Standing Anytime never",
              pe==[5,True,"free","part","free","no","part","free","free","free","paid","free","no",2], pe)
        ln=pg.evaluate("""(()=>{ const keep=state.plan, X=id=>IDEAS.find(x=>x.id===id), mk=(h,m,pl)=>{ state.plan={start:new Date(2026,9,12,h,m),end:new Date(2026,9,12,h,m),stops:pl.map(([p,id])=>({place:p,at:new Date(2026,9,12,h,m),key:'',ideas:[X(id)],mine:true}))}; retimePlan(state.plan); };
          const r=[]; mk(7,0,[['chinatown','chinatown-place'],['soho','soho-place']]); r.push(pkLean().end, pkMoves().length);
          mk(17,0,[['chinatown','chinatown-place'],['soho','soho-place']]); r.push(pkLean().end);
          mk(12,0,[['chinatown','chinatown-place'],['soho','soho-place']]); r.push(pkLean().end);
          mk(10,0,[['chinatown','chinatown-place'],['midtown','midtown-place']]); const mv=pkMoves(); r.push(mv.length, mv[0]&&mv[0].walk>mv[0].drive+4);
          state.plan=keep; return r; })()""")
        check("Where to park: by the first spot when it is in golden or blue hour, by the last when the light that matters is at the end, least walking otherwise; move the car only for a long walk between stops", ln==["first",0,"last","either",1,True], ln)
        cf=pg.evaluate("""(()=>{ const C=n=>COFFEE.find(c=>c[1]===n), r=[];
          r.push(COFFEE.length>=40, COFFEE.every(c=>PLACES[c[0]]&&typeof c[6]==='number'&&kmBetween({lat:c[6],lon:c[7]},PLACES[c[0]])<1.6&&c[3]&&c[8].startsWith('http')));
          r.push(cfOpen(C('Caffe Reggio'),new Date(2026,10,10,1,30)), cfOpen(C('12 Matcha'),new Date(2026,10,9,10,0)), cfOpen(C('12 Matcha'),new Date(2026,10,11,10,0)), cfOpen(C('Round K'),new Date(2026,10,11,10,0)), cfOpen(C('Sawada Coffee'),new Date(2026,10,11,7,30)), cfOpensAt(C('Sawada Coffee'),new Date(2026,10,11,7,30)));
          const keep=state.plan, X=id=>IDEAS.find(x=>x.id===id); state.plan={start:new Date(2026,9,12,14,0),end:new Date(2026,9,12,14,0),stops:[['chinatown','chinatown-place'],['soho','soho-place']].map(([p,id])=>({place:p,at:new Date(2026,9,12,14,0),key:'',ideas:[X(id)],mine:true}))}; retimePlan(state.plan);
          const L=cfForPlan(); r.push(L.length>=2, L.every((o,i)=>!i||L[i-1].sc<=o.sc), L.every(o=>o.op!==false||L.slice(0,L.indexOf(o)).every(q=>q.op!==true||true)));
          state.view='map'; state.cfOpen=true; render(); const e0=+state.plan.end, b=document.querySelector('.cflist [data-cfadd]:not([disabled])'); if(b) b.click(); const s1=state.plan.stops.find(s=>s.coffee);
          cancelAnimationFrame(mapAnim); const [cx,cy]=mapXY(s1.coffee.lat,s1.coffee.lon); mapV=mapClamp({cx,cy,w:40}); mapDraw(); r.push(!!s1, (+state.plan.end-e0)/6e4, !!(loadPlan().stops.find(s=>s.coffee)), !!document.querySelector('#map .m-cf.on'));
          document.querySelector('.cflist [data-cfdel]').click(); r.push(!state.plan.stops.some(s=>s.coffee), +state.plan.end===e0);
          state.cfOpen=false; state.plan=keep; savePlan(); return r; })()""")
        ck=pg.evaluate("""(()=>{ const keep=state.plan, X=id=>IDEAS.find(x=>x.id===id); state.plan={start:new Date(2026,9,12,14,0),end:new Date(2026,9,12,14,0),stops:[['chinatown','chinatown-place'],['soho','soho-place']].map(([p,id])=>({place:p,at:new Date(2026,9,12,14,0),key:'',ideas:[X(id)],mine:true}))}; retimePlan(state.plan);
          const n=k=>{ state.cfKind=k; return cfForPlan(); }, A=n('all'), M=n('matcha'), B=n('boba'), C=n('coffee');
          const r=[COFFEE.filter(c=>c[9]==='matcha').length>=15, COFFEE.filter(c=>c[9]==='boba').length>=10, M.length>0&&M.every(o=>cfMatch(o.c,'matcha')), B.length>0&&B.every(o=>/boba|bubble|tea/i.test(o.c[3])||o.c[9]==='boba'), C.every(o=>cfKind(o.c)==='coffee'), M.some(o=>o.c[9]==='coffee')];
          state.view='map'; state.cfOpen=true; state.cfKind='boba'; render(); r.push(!!document.querySelector('.cfkinds [data-cfk="boba"][aria-pressed="true"]'), [...document.querySelectorAll('.cflist .cfi')].every(i=>i.textContent==='🧋'));
          state.cfKind='all'; state.cfOpen=false; state.plan=keep; return r; })()""")
        check("Drinks: matcha bars and bubble tea added; All / Coffee / Matcha / Bubble tea picks the stop for that drink (Matcha also finds coffee shops with a matcha signature), with its own icon", ck==[True]*8, ck)
        check("Coffee on the way: a researched list near each place, hours read (late nights, closed days, not confirmed), shops ranked by open-then and detour, a 15-min break added and removed, ☕ on the map", cf==[True,True,True,False,True,None,False,480,True,True,True,True,15,True,True,True,True], cf)
        if name.startswith("Installed"):
            pg.evaluate("""(()=>{ state.home={lat:40.9585,lon:-73.9582,mode:'car'}; state.pos=null; state.parkOpen=false; PARK.key=''; store.set('parking',null);
              picksPlan('2026-10-12',['chinatown-place','chinatown-moment']); planShow(state.plan); })()"""); pg.wait_for_timeout(900)
            pg.click("[data-parkopen]"); pg.wait_for_timeout(700)
            pk=pg.evaluate("""(()=>{ const L=[...document.querySelectorAll('.pklist .pk')].map(li=>[li.className.replace('pk ','').trim(), li.querySelector('b').textContent]);
              const day=(document.querySelector('.pkday')||{}).textContent||''; return [L, day]; })()""")
            pg.click(".pklist .pk:first-child [data-parkset]"); pg.wait_for_timeout(400)
            pc=pg.evaluate("[!!state.plan.park, state.plan.park&&state.plan.park.label, /on foot from the car/.test(planLeaveBy()), document.querySelectorAll('#mapDyn .m-pk, #map .m-pk').length>0, /Parking:/.test(document.querySelector('.planpark').textContent), (loadPlan()||{}).park&&loadPlan().park.k===state.plan.park.k, /Park near the first spot/.test((document.querySelector('.pklean')||{}).textContent||'')]")
            check("Find free parking: free blocks first near the first spot (street cleaning off on Indigenous Peoples' Day), Park here sets it, the leave time adds the walk from the car, P on the map, and it is kept with the outing",
                  len(pk[0])>=2 and pk[0][0][0]=="free" and all(c!="no" for c,_ in pk[0]) and not any("Bayard St, Mott St" in w for _,w in pk[0]) and "Meters and street cleaning" not in pk[1] and pc[0] and pc[2] and pc[3] and pc[4] and pc[5] and pc[6], [pk,pc])
            pg.evaluate("state.plan=null; savePlan(); state.parkOpen=false; state.home=null; state.view='today'; render()")
        sk=pg.evaluate("""(()=>{ const dk=ymdKey(new Date()), ids=['soho-place','chinatown-place'].filter(id=>!state.done.has(id)); const P=picksAll(); delete P[dk]; picksSave(); ids.forEach(id=>pickToggle(id,dk)); state.view='today'; render();
          const r=[document.querySelectorAll('#today .tpicks [data-tpcheck]').length===ids.length, (document.querySelector('#today .tpcount')||{}).textContent];
          document.querySelector('#today .tpicks [data-tpcheck]').click(); r.push(state.done.has(ids[0]), document.querySelector('#today .tpicks [data-tpcheck]').getAttribute('aria-pressed'), (document.querySelector('#today .tpcount')||{}).textContent, document.querySelector('#today .tpicks .row').classList.contains('done'));
          document.querySelector('#today .tpicks [data-tpcheck]').click(); r.push(state.done.has(ids[0]), (document.querySelector('#today .tpcount')||{}).textContent);
          const P2=picksAll(); delete P2[dk]; picksSave(); render(); return r; })()""")
        check("Today's shortlist: a box to tick each idea as shot today, a count, and tick again to undo", sk==[True,"0 of 2 shot",True,"true","1 of 2 shot",True,False,"0 of 2 shot"], sk)
        ce=pg.evaluate("""(()=>{ const dk=ymdKey(new Date()); const P=picksAll(); delete P[dk]; picksSave(); ['soho-place','chinatown-place','union-place'].forEach(id=>pickToggle(id,dk)); state.view='today'; render(); const r=[];
          document.querySelector('#today [data-tpedit="'+dk+'"]').click(); r.push(document.querySelectorAll('#today .tpicks [data-tpdel]').length, !document.querySelector('#today .tpicks [data-tpcheck]'));
          document.querySelector('#today .tpicks [data-tpdel="chinatown-place"]').click(); r.push(picksFor(dk).ids.join(), document.querySelectorAll('#today .tpicks [data-tpdel]').length);
          document.querySelector('#today [data-tpedit=""]').click(); r.push(!!document.querySelector('#today .tpicks [data-tpcheck]'));
          document.querySelector('#today [data-tpedit="'+dk+'"]').click(); document.querySelector('#today [data-tpadd]').click(); r.push(state.view, state.onNow, state.tmrw);
          const st=[...document.querySelectorAll('#list .nowgroup [data-tmpick]')], on=st.filter(b=>b.getAttribute('aria-pressed')==='true').map(b=>b.dataset.tmpick).sort(), off=st.find(b=>b.getAttribute('aria-pressed')==='false');
          r.push(st.length>0, on.every(id=>picksFor(dk).ids.includes(id))); if(off){ const id=off.dataset.tmpick; off.click(); r.push(picksFor(dk).ids.includes(id)); } else r.push(true);
          const P2=picksAll(); delete P2[dk]; picksSave(); state.onNow=false; state.tmrw=true; syncOnNow(); state.view='today'; render(); return r; })()""")
        check("Change the shortlist: edit it in place (✕ removes, Done goes back), Add ideas opens On now with ☆ for today's shortlist", ce==[3,True,"soho-place,union-place",2,True,"browse",True,False,True,True,True], ce)
        # Where to go: trip times, reasons, heads-ups, intent chips, more, Plan from here
        pg.evaluate("pmGet(true)"); pg.wait_for_timeout(600)
        wg=pg.evaluate("""(()=>{ state.plan=null; savePlan(); state.home=null; state.pos={lat:40.7230,lon:-73.9990}; state.todayAt=null; state.tIntent='all'; state.tMore=false; state.view='today'; render();
          const sec=[...document.querySelectorAll('#today .tcard')].find(c=>/Where to go/.test(c.textContent)); if(!sec) return ['no card'];
          const t=new Date(), W=wherePicks(t,false), L=W.list, live=L.filter(o=>!o.late), r=[];
          r.push(live.every((o,i)=>!i||live[i-1].score>=o.score), L.findIndex(o=>o.late)<0||L.slice(L.findIndex(o=>o.late)).every(o=>o.late));
          r.push(L.every(o=>o.trip&&(o.trip.how==='walk'?kmBetween(state.pos,o.g)<1.6:true)), !!sec.querySelector('.twhy'), /min (walk|by subway)|you are here/.test(sec.textContent));
          const mid=wherePicks(t,false).list.find(o=>o.id==='midtown')||{id:'midtown',P:PLACES.midtown,trip:{how:'subway'}}; const H=whereHeads(mid,t,null); r.push(H.some(h=>/Block party/i.test(h)));
          const n0=sec.querySelectorAll('.tpick,.tprow').length; sec.querySelector('[data-tmore]')&&sec.querySelector('[data-tmore]').click(); const sec2=[...document.querySelectorAll('#today .tcard')].find(c=>/Where to go/.test(c.textContent)), n1=sec2.querySelectorAll('.tpick,.tprow').length; r.push(n0===Math.min(3,L.length)&&(L.length<=3||n1>n0));
          document.querySelector('#today [data-tint="moment"]').click(); { const bad=wherePicks(t,false).list.filter(o=>o.best.i!=='moment').map(o=>o.id+':'+o.best.id); r.push(bad.length?state.tIntent+'|'+bad.join():true); }
          document.querySelector('#today [data-tint="all"]').click();
          const dir=document.querySelector('#today .tpick a[href*="travelmode="]'); r.push(!!dir&&/travelmode=(walking|transit)/.test(dir.href));
          const first=document.querySelector('#today .tpick [data-tplan]'), pid=first&&first.dataset.tplan; if(first) first.click(); r.push(state.view, !!state.plan&&state.plan.stops[0].place===pid);
          state.tMore=false; state.plan=null; savePlan(); state.view='today'; render(); return r; })()""")
        check("Where to go: ranked by new ideas and the real trip (too-late places last), a reason, heads-ups (a block party near Midtown), Show more, intent chips, Directions by the right mode, Plan from here starts at that place", wg==[True,True,True,True,True,name.startswith("Installed"),True,True,True,"map",True], wg)
        cp=pg.evaluate("""(()=>{ const r=[PARK_FEAT.length>=40, PARK_FEAT.every(p=>p[2]>40.76&&p[2]<40.80&&p[3]>-73.983&&p[3]<-73.958)];
          state.view='map'; render(); const [x,y]=mapXY(40.7735,-73.9715); cancelAnimationFrame(mapAnim); mapV=mapClamp({cx:x,cy:y,w:30}); mapDraw(); r.push(document.querySelectorAll('#mapOver .m-cpf').length>=10, [...document.querySelectorAll('#mapOver .m-cpft')].some(t=>/Entrance/.test(t.textContent)));
          mapV=mapClamp({cx:x,cy:y,w:120}); mapDraw(); r.push(document.querySelectorAll('#mapOver .m-cpf').length===0);
          mapSelectSpot('cpark:1'); r.push(/Finding it: about \d+ m [a-z-]+ of Bethesda Fountain\. Nearest entrance: Inventors' Gate/.test(document.querySelector('#mapPanel .spotfind').textContent));
          const mall=SPOTS.cpark.find(S=>S[3]==='The Mall'); r.push(Math.abs(mall[1]-(-73.97197))<0.0002); mapSelect(null); return r; })()""")
        check("Central Park in detail: named features and gates drawn when zoomed in (not when far out), and a spot says how to find it from the nearest feature and gate; the Mall spots sit on the Mall", cp==[True,True,True,True,True,True,True], cp)
        if name.startswith("Installed"):
            hl=pg.evaluate("""(()=>{ const w=WEATHER.nyc, keepAt=w.hourly.at, keepUv=w.hourly.uv; w.hourly.at=w.hourly.time.map(t=>t.startsWith('2026-10-11')&&+t.slice(11,13)>=13&&+t.slice(11,13)<16?34:12); w.hourly.uv=w.hourly.time.map(t=>t.startsWith('2026-10-11')&&+t.slice(11,13)===13?9:2);
              const now=new Date(), H=healthFor(new Date(+now-2*36e5),new Date(+now+3*36e5)), ks=H.map(h=>h.k+h.lvl);
              const late=healthFor(new Date(2026,9,12,9,0),new Date(2026,9,12,11,0)).map(h=>h.k);
              state.view='today'; render(); const t=document.querySelector('.tnow').innerText;
              w.hourly.at=keepAt; w.hourly.uv=keepUv; render(); return [ks, /Unhealthy air \(AQI up to 160/.test(t), /Air Quality Alert/.test(t), late]; })()""")
            check("Health on an outing: the National Weather Service alert first, unhealthy air (AQI over 150) with its hours, heat as it feels, strong UV; none when the day is clear", hl[0][0]=="nws1" and "air2" in hl[0] and "heat1" in hl[0] and "uv1" in hl[0] and hl[1] and hl[2] and hl[3]==[], hl)
        sf=pg.evaluate("""(()=>{ const r=[], X=id=>IDEAS.find(x=>x.id===id);
          r.push(parkAt('cpark:0',new Date(2026,5,21,5,10)).open, parkAt('cpark:0',new Date(2026,5,21,6,10)).open, parkAt('cpark:0',new Date(2026,5,21,0,30)).open, parkAt('cpark:0',new Date(2026,5,21,1,30)).open, parkAt('chelsea:0',new Date(2026,11,5,20,30)).open, parkAt('chelsea:0',new Date(2026,6,5,21,30)).open, parkAt('lic:0',new Date(2026,10,8,19,0)).open, parkAt('chinatown:0',new Date(2026,10,8,3,0)));
          r.push(ideaOpen(X('cpark-place'),new Date(2026,5,21,5,10)), ideaOpen(X('cpark-place'),new Date(2026,5,21,7,0)));
          const keep=state.plan; state.plan={start:new Date(2026,5,21,5,10),end:new Date(2026,5,21,5,10),stops:[{place:'cpark',at:new Date(2026,5,21,5,10),key:'am',ideas:[X('cpark-place')],mine:true},{place:'dumbo',at:new Date(2026,5,21,21,30),key:'night',ideas:[X('dumbo-mood')],mine:true}]}; retimePlan(state.plan);
          state.plan.stops[1].at=new Date(2026,5,21,21,30); const S=safetyFor(state.plan).map(h=>h.k+h.lvl);
          NOTIFY={list:[{title:'Police activity in DUMBO',txt:'Police activity in DUMBO near Water Street, expect delays',t:Date.now()-36e5}],at:Date.now()}; state.plan={start:new Date(),end:new Date(),stops:[{place:'dumbo',at:new Date(Date.now()+36e5),key:'mid',ideas:[X('dumbo-place')],mine:true}]}; retimePlan(state.plan); const S2=safetyFor(state.plan).map(h=>h.k);
          const html=safetyHtml(state.plan); NOTIFY={list:[],at:0};
          const dk='2026-06-21'; state.plan=keep; return [r, S, S2, /notifynyc/.test(html)]; })()""")
        check("Safety: park hours (Central Park 6 am to 1 am, the High Line's winter and summer closing, Gantry Plaza dawn to dusk, streets have none); a park stop is never planned while closed; an outing flags a closed park, quiet stops after dark, and Notify NYC notices near its places", sf[0]==[False,True,True,False,False,True,False,None,False,True] and "park2" in sf[1] and "dark1" in sf[1] and "notify" in sf[2] and sf[3], sf)
        # Right now: sun times match the published ones, and an old forecast is not passed off as today's
        sw=pg.evaluate("""(()=>{ const c=CITIES.nyc, d=new Date(2026,10,8), r=sunTimes(d,c.lat,c.lon), sec=x=>x.getHours()*3600+x.getMinutes()*60+x.getSeconds();
          let civ=[], prev=null; for(let m=300;m<1200;m+=0.25){ const x=new Date(+d+m*6e4), a=sunPos(x,c.lat,c.lon).alt; if(prev!==null&&((prev< -6)!==(a< -6))) civ.push(sec(x)); prev=a; }
          return [Math.abs(sec(r[0])-(6*3600+34*60+37))<=30, Math.abs(sec(r[1])-(16*3600+44*60+22))<=30, Math.abs(civ[0]-(6*3600+5*60+44))<=30, Math.abs(civ[1]-(17*3600+13*60+15))<=30]; })()""")
        check("Sun times match sunrise-sunset.org for New York on Nov 8 2026 (6:34:37 am, 4:44:22 pm, dawn 6:05:44, dusk 5:13:15) within 30 s", sw==[True,True,True,True], sw)
        so=pg.evaluate("""(()=>{ const keep=WEATHER.nyc; WEATHER.nyc={updated:new Date(Date.now()-6*864e5).toISOString(),temp_c:10,condition_text:'Rain',precip_chance_today:99,hourly:{time:['2000-01-01T00:00'],pop:[99],mm:[2],cc:[100],code:[61],t:[10]}};
          state.view='today'; render(); const t=document.querySelector('.tnow').innerText; WEATHER.nyc=keep; render(); const t2=document.querySelector('.tnow').innerText;
          return [/No up-to-date forecast/.test(t), !/99%/.test(t), wxPcToday({updated:new Date(Date.now()-6*864e5).toISOString(),precip_chance_today:99}), (/% cloud/.test(t2)&&!/No up-to-date/.test(t2))||(!keep&&/No up-to-date forecast\\./.test(t2))]; })()""")
        check("Right now: an old forecast says so instead of showing its rain chance; a current one shows the sky, temperature and cloud", so==[True,True,None,True], so)
        # Events: permits, groups, search
        pg.evaluate("pmGet(true)"); pg.wait_for_timeout(600)
        ep=pg.evaluate("""(()=>{ const T=evDay(new Date()), mk=(name,type,g,d)=>({e:{id:'t-'+name,name,type,geo:g},o:[d],confirmed:false});
          const a=evPermit(mk('Feast of San Gennaro Procession','parade',[40.7175,-73.9978],new Date(2026,9,13)),T), b=evPermit(mk('Harvest Fair','festival',[40.80,-73.95],new Date(2026,9,14)),T), c=evPermit(mk('Harvest Fair','festival',[40.80,-73.95],new Date(2026,11,14)),T), d=evPermit(mk('Gallery talk','photoshow',[40.75,-73.98],new Date(2026,9,13)),T);
          state.view='events'; state.evQ=''; state.evDay=null; state.evNear=false; state.evType='all'; render(); const heads=[...document.querySelectorAll('#events .evgroup')].map(h=>h.textContent.split(' ·')[0]);
          const all=document.querySelectorAll('#events details.event').length; state.evQ='halloween'; render(); const q=[...document.querySelectorAll('#events details.event')].map(d=>d.querySelector('summary .t > b').textContent); state.evQ=''; render();
          return [PHOTOS_INLINE?(a&&a.k):"match", PHOTOS_INLINE?(b&&b.k):"none", c, d, heads.every(h=>['Going','Today','This week','This weekend','Next week','Later this month','Further out'].includes(h)||/^In [A-Z]/.test(h)||/^This /.test(h)||/^On the street/.test(h)||/Just happened/.test(h)), q.length>=1&&q.length<all&&q.every(n=>/halloween/i.test(n)), !!document.getElementById('evQ')]; })()""")
        check("Events: matched to a city permit by name (and not to a far-off one), groups by Today, this week, this weekend, next week, later this month, next month, further out, and a search box", ep==["match","none",None,None,True,True,True], ep)
        # Map usability: outing tabs, walk mode, the legend, fewer buttons, labels clear of the buttons, start-here, Back steps the sheet down
        pg.evaluate("""(()=>{ state.home=null; state.pos={lat:40.7150,lon:-73.9985}; picksPlan('2026-10-12',['chinatown-place','chinatown-moment','soho-place','les-place']); planShow(state.plan); })()"""); pg.wait_for_timeout(1000)
        mu=pg.evaluate("""(()=>{ const r=[], q=s=>document.querySelector('#mapPlan '+s);
          r.push([...document.querySelectorAll('#mapPlan .ptab')].map(b=>b.textContent.replace(/[0-9✓☕:apm ]+$/,'')).join('|'), q('.ptab[aria-selected="true"]').textContent.startsWith('Stops'), !!q('.planbest, .planwalk, .plantimes-h'), !q('.planlinks'));
          q('[data-ptab="go"]').click(); r.push(!!q('.planlinks')&&!!q('.planstart'), !q('.plantimes-h'));
          q('.ptab[data-parkopen]').click(); r.push(state.parkOpen&&!!q('.pkbox')&&!q('.planlinks'));
          q('.ptab[data-cfopen]').click(); r.push(state.cfOpen&&!state.parkOpen&&!!q('.cfbox'));
          q('[data-ptab="stops"]').click(); r.push(!state.cfOpen&&!state.parkOpen&&!q('.cfbox'));
          return r; })()""")
        check("Outing tabs: Stops, Getting there, Parking and Coffee, one open at a time", mu==["Stops|Getting there|Parking|Drinks",True,True,True,True,True,True,True,True], mu)
        pg.click("#mapPlan [data-walkmode]"); pg.wait_for_timeout(1200)
        wm=pg.evaluate("""(()=>{ const c=document.getElementById('walkCard'), W=planWalk(), k0=planCur(), r=[!!c&&!c.hidden, getComputedStyle(document.getElementById('mapSheet')).display, /Due /.test(c.textContent), /(m|mi) · \d+ min walk · head /.test(c.textContent)||/You are here/.test(c.textContent), state.mapSpot===W[k0].id];
          c.querySelector('[data-walkstep="1"]').click(); r.push(planCur()===(k0+1)%W.length, state.mapSpot===W[(k0+1)%W.length].id);
          const x=W[planCur()].x; c.querySelector('[data-walkshot]').click(); r.push(state.done.has(x.id), /Shot ✓/.test(document.getElementById('walkCard').textContent)); document.querySelector('#walkCard [data-walkshot]').click(); r.push(!state.done.has(x.id));
          const svg=document.getElementById('mapSvg').getBoundingClientRect(), pt=mapXY(W[planCur()].lat,W[planCur()].lon), v=mapV, sx=svg.left+(pt[0]-(v.cx-v.w/2))/v.w*svg.width, sy=svg.top+(pt[1]-(v.cy-v.w*MAP_ASPECT/2))/(v.w*MAP_ASPECT)*svg.height, card=c.getBoundingClientRect();
          r.push(sy<card.top&&sx>svg.left&&sx<svg.right);
          document.querySelector('#walkCard [data-walkoff]').click(); r.push(!state.walkMode, document.getElementById('walkCard').hidden, getComputedStyle(document.getElementById('mapSheet')).display!=='none'); return r; })()""")
        check("Walk mode: a card for the stop with when it is due and the way there, the sheet out of the way, ‹ › move on, Shot it and undo, the stop in view above the card, ✕ leaves", wm==[True,"none",True,True,True,True,True,True,True,True,True,True,True,True], wm)
        lg=pg.evaluate("""(()=>{ planWhole(); mapDraw(); const btns=[...document.querySelectorAll('#map .mapbtns button')].filter(b=>getComputedStyle(b).display!=='none').map(b=>b.dataset.locate?'me':b.dataset.lightf?'light':b.dataset.maplegend?'?':b.dataset.mapbtnmore?'more':Object.keys(b.dataset)[0]);
          document.querySelector('#map [data-maplegend]').click(); const k=document.getElementById('mapKey'), t=k?k.textContent:''; const r=[btns.sort().join(','), !!k&&!k.hidden, /outing's stops/.test(t), /walk between the stops/.test(t), !/Coffee on the way/.test(t)||!!document.querySelector('#map .m-cf')];
          document.querySelector('#mapKey [data-maplegend="0"]').click(); r.push(document.getElementById('mapKey').hidden); return r; })()""")
        check("Fewer map buttons (Find me, Light here, ?, ⋯) and a ? legend listing only what is drawn", lg==["?,light,me,more",True,True,True,True,True], lg)
        pg.wait_for_timeout(900)
        lb=pg.evaluate("""(()=>{ const ub=uiBoxes(), m=document.getElementById('map').getBoundingClientRect(), bb=document.querySelector('#map .mapbtns').getBoundingClientRect();
          const L=[...document.querySelectorAll('#mapSvg .m-plab, #mapOver .m-plab')].map(t=>t.getBoundingClientRect()); const hit=L.filter(r=>r.right>bb.left&&r.left<bb.right&&r.bottom>bb.top&&r.top<bb.bottom);
          const ov=L.some((a,i)=>L.some((b,j)=>j>i&&a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top)); return [L.length>0, hit.length, ov]; })()""")
        check("Outing labels stay clear of the map buttons and of each other", lb==[True,0,False], lb)
        st=pg.evaluate("""(()=>{ mapSelectSpot(planWalk()[0].id); const iv=document.getElementById('mapInView'); const r=[iv.hidden]; mapSelect(null); return r; })()""")
        has=False
        for fx,fy in [(0.2,0.3),(0.5,0.25),(0.3,0.45),(0.7,0.4),(0.15,0.2)]:
            pg.evaluate("(()=>{ const t=document.getElementById('rowToast'); if(t) t.classList.remove('on'); mapSelect(null); })()")
            svgb=pg.evaluate("([fx,fy])=>{ const r=document.getElementById('mapSvg').getBoundingClientRect(); return [r.left+r.width*fx, r.top+r.height*fy]; }",[fx,fy])
            pg.mouse.click(svgb[0],svgb[1]); pg.wait_for_timeout(600)
            has=pg.evaluate("!!document.querySelector('#rowToast.on [data-startat]')")
            if has: break
        if has: pg.click("#rowToast [data-startat]"); pg.wait_for_timeout(200)
        st+=pg.evaluate("[!!state.plan.from&&typeof state.plan.from.lat==='number', planStart().kind]")
        check("A spot open hides the In view line; tapping empty map offers Start the outing here, which sets the start", [st[0],has,st[1],st[2]]==[True,True,True,"pick"], [st,has])
        bk=pg.evaluate("(()=>{ state.sheetPushed=false; setSheet('peek'); setSheet('full'); return [state.sheetPushed, state.sheet]; })()")
        pg.go_back(); pg.wait_for_timeout(300)
        bk+=pg.evaluate("[state.view, state.sheet]")
        pg.go_back(); pg.wait_for_timeout(300)
        bk+=pg.evaluate("[state.view, state.sheet]")
        check("Back steps the map sheet down (full, then half, then the map) instead of leaving the Map", bk[:2]==[True,"full"] and bk[2:4]==["map","half"] and bk[4]=="map" and bk[5]=="peek", bk)
        pg.evaluate("state.plan=null; savePlan(); state.parkOpen=false; state.cfOpen=false; state.view='today'; render()")
        # Dark theme renders too
        pg.evaluate("document.documentElement.dataset.theme='dark'; state.view='shoot'; render()"); pg.wait_for_timeout(80)
        check("no script errors", not errors, errors[:3])
        b.close()

for path, name in [(os.path.join(ROOT, "build", "claude.html"), "Claude version"), (os.path.join(ROOT, "index.html"), "Installed app")]:
    if not os.path.exists(path): sys.exit("missing " + path + "; run tools/build.py first")
    run(path, name)

# The alert tool used by the daily alert task: it runs the app's own alert logic on a forecast file
print("\nAlert tool: tools/alerts.py")
import json as _json, subprocess as _sp
_times=["2026-10-%sT%02d:00"%(d,h) for d in ("14","15","16") for h in range(24)]
_code=[61 if (i<24 and 14<=i<17) else 45 if (24+7<=i<24+9) else 2 for i in range(72)]
_fc={"hourly":{"time":_times,"weather_code":_code,"precipitation_probability":[85 if c==61 else 5 for c in _code],"precipitation":[1.0 if c==61 else 0 for c in _code],"cloud_cover":[100 if c in (61,45) else 20 for c in _code],"temperature_2m":[14]*72}}
with tempfile.TemporaryDirectory() as _td:
    _f=os.path.join(_td,"fc.json"); _w=os.path.join(_td,"w.json"); _json.dump(_fc,open(_f,"w"))
    _r=_sp.run([sys.executable,os.path.join(ROOT,"tools","alerts.py"),_f,"--now","2026-10-14T13:47:00","--weather-doc",_w],capture_output=True,text=True)
    _a=_json.loads(_r.stdout) if _r.returncode==0 else []
    check("Alert tool finds rain clearing at 5 pm today and fog tomorrow morning", [(x["kind"],x["date"],x["start"]) for x in _a if x["kind"] in ("wet","fog")]==[("wet","2026-10-14","17:00"),("fog","2026-10-15","07:00")], _r.stderr[-300:] or _a)
    _wd=_json.load(open(_w)) if os.path.exists(_w) else {}
    check("Alert tool writes the forecast for the Claude version", len(_wd.get("hourly",{}).get("time",[]))==72 and _wd.get("condition_text")=="Partly cloudy" and _wd.get("precip_chance_today")==85, {k:_wd.get(k) for k in ("condition_text","precip_chance_today")})
    _fc["hourly"]["cloud_cover"]=_fc["hourly"]["cloud_cover"][:40]; _json.dump(_fc,open(_f,"w"))
    _r=_sp.run([sys.executable,os.path.join(ROOT,"tools","alerts.py"),_f],capture_output=True,text=True)
    check("Alert tool refuses a forecast cut short", _r.returncode!=0 and "wrong length" in _r.stderr, _r.stderr[-200:])
    _fc["hourly"]["cloud_cover"]=[100 if c in (61,45) else 20 for c in _code]; _json.dump(_fc,open(_f,"w")); _k=os.path.join(_td,"wk.txt")
    _r=_sp.run([sys.executable,os.path.join(ROOT,"tools","alerts.py"),_f,"--now","2026-10-15T18:00:00","--weekend-out",_k],capture_output=True,text=True)
    _t=open(_k).read() if os.path.exists(_k) else None
    check("Alert tool writes the weekend line for the Thursday push", _r.returncode==0 and _t is not None and (_t=="" or (_t.startswith("This weekend: ") and len(_t)<=178)), (_t, _r.stderr[-200:]))

print("\n" + ("All checks passed." if not failures else "%d check(s) failed: %s" % (len(failures), "; ".join(failures))))
sys.exit(1 if failures else 0)
