# End-to-end test of the neural-nets page (#/ai): the ONNX models run in a real browser and give
# the same answers as Python; the live N.1 and N.2 demos work with a simulated hand.
# Run: npm i onnxruntime-web; python3 -m http.server 8765 &  then  python3 tests/e2e_ai.py
import asyncio, json, os
from playwright.async_api import async_playwright
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORT=os.path.join(ROOT,'node_modules','onnxruntime-web','dist','')
URL=os.environ.get('SQ_URL','http://localhost:8765/')
FX=json.load(open(ROOT+'/tests/dl_fixture.json'))
FAKE="""export const FilesetResolver={forVisionTasks:async()=>({})};
export const HandLandmarker={createFromOptions:async()=>({detectForVideo:()=>({landmarks: window.__pose?[window.__pose]:[], handednesses: window.__pose?[[{categoryName: window.__handed||'Left'}]]:[]})})};
export const FaceLandmarker={createFromOptions:async()=>({detectForVideo:()=>{const f=window.__face;return f?{faceBlendshapes:[{categories:[]}],faceLandmarks:[f]}:{faceBlendshapes:[],faceLandmarks:[]};}})};"""
async def ort_route(route):
    name=route.request.url.split('/dist/')[-1].split('?')[0]
    p=ORT+name
    if not os.path.exists(p): return await route.fulfill(status=404, body='')
    ct='application/wasm' if p.endswith('.wasm') else 'text/javascript'
    await route.fulfill(status=200, content_type=ct, body=open(p,'rb').read(), headers={'Access-Control-Allow-Origin':'*'})
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(executable_path=os.environ.get('CHROME_PATH') or None, args=['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream'])
    pg=await b.new_page(viewport={'width':1280,'height':900})
    errs=[]; pg.on('pageerror',lambda e: errs.append(str(e))); pg.on('console', lambda m: m.type=='error' and errs.append(m.text[:300]))
    await pg.route('**/vision_bundle.mjs', lambda r: r.fulfill(status=200, content_type='text/javascript', body=FAKE))
    await pg.route('**/onnxruntime-web@*/dist/**', ort_route)
    await pg.route('**/fonts.googleapis.com/**', lambda r: r.abort())
    # test recordings: built from the Python fixture (same format as dl/results/A/test_samples.json)
    SAMPLES={'records':[{'sign':'hello' if not c['mirror'] else 'dad','participant':9000+i,'hand':'left_hand' if c['mirror'] else 'right_hand',
               'frames':[{'h':f['hand'],'f':f['face']} for f in c['frames']]} for i,c in enumerate(FX['cases'])]}
    await pg.route('**/dl/results/A/test_samples.json', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(SAMPLES)))
    await pg.goto(URL+'#/ai'); await pg.wait_for_timeout(2500)
    print('models:', await pg.inner_text('.ai-models'))
    # 1) exact parity in the real browser runtime
    res=await pg.evaluate('''async (cases)=>{const dl=await import('/js/dl.js'); const out=[];
      for(const c of cases){const f=dl.signFeatures(c.frames,{mirror:c.mirror}); const r=await dl.recognize(f);
        const spec=await dl.loadSpec(); const py=c.logits.indexOf(Math.max(...c.logits)); out.push([r[0].sign, spec.classes[py]]);}
      return out;}''', FX['cases'])
    print('browser top-1 vs python top-1:', res, 'all same:', all(a==b for a,b in res))
    # 2) live N.1 with a looping synthetic recording
    c=FX['cases'][3]
    K=(640/480)/(1944/2592)  # the page rescales the fake 640×480 webcam to the training proportions; undo it here
    P=lambda q: {'x':q[0]/K,'y':q[1],'z':q[2]/K}
    frames=[{'hand':[P(q) for q in f['hand']] if f['hand'] else None,
             'face': None if not f['face'] else {k:[q[0]/K,q[1],q[2]/K] for k,q in zip(['1','33','263'],f['face'])}} for f in c['frames']]
    await pg.evaluate('''fr=>{window.__fr=fr; let i=0; window.__wi=setInterval(()=>{const f=fr[i%fr.length]; window.__pose=f.hand;
       if(f.face){const a=[]; for(const k of [1,33,263]){const v=f.face[k]; a[k]={x:v[0],y:v[1],z:v[2]};} window.__face=a;} else window.__face=null; i++;},33);}''', frames)
    await pg.click('#ai-cam'); await pg.wait_for_timeout(1200)
    # pick the sign the simulated recording shows (its Python answer), so the verdict can be checked
    await pg.click('[data-pick="hello"]'); await pg.wait_for_timeout(300)
    await pg.click('[data-rec]'); await pg.wait_for_timeout(1500)
    print('test recording:', (await pg.inner_text('#a-result'))[:120].replace('\n',' | '))
    await pg.click('#a-all-go'); await pg.wait_for_timeout(4000)
    print('all recordings:', (await pg.inner_text('#a-all-res')).replace('\n',' | '))
    print('how-to card:', (await pg.inner_text('#a-how'))[:90].replace('\n',' | '), '| animation:', await pg.locator('#a-how sign-hand canvas').count())
    await pg.click('#a-go'); await pg.wait_for_timeout(5600)
    print('N.1 live:', (await pg.inner_text('#a-result'))[:160].replace('\n',' | '))
        # 3) N.2: needs 16 consecutive hand frames -> use a smooth moving hand
    w=c.get('window') or FX['cases'][3]['window']
    hand=[[P(q) for q in h] for h in w['hand']]
    await pg.evaluate('''h=>{clearInterval(window.__wi); let i=0; window.__wi=setInterval(()=>{window.__pose=h[i%h.length]; i++;},33);}''', hand)
    await pg.click('[data-tab=b]'); await pg.click('#b-go'); await pg.wait_for_timeout(2500)
    print('N.2 live:', (await pg.inner_text('#b-result'))[:200].replace('\n',' | '))
    await pg.click('[data-gap="2"]'); await pg.wait_for_timeout(800)
    print('N.2 gap 2:', (await pg.inner_text('.ai-errs')).replace('\n',' '))
    print('results:', (await pg.inner_text('#ai-res'))[:300].replace('\n',' | '))
    # language switch and back
    await pg.click('[data-lang=en]'); await pg.wait_for_timeout(800)
    print('EN title:', await pg.inner_text('h1'), '| cam msg hidden:', await pg.is_hidden('.ai-cam .cam-msg'))
    await pg.click('[data-lang=ru]'); await pg.wait_for_timeout(500)
    # other pages still work
    await pg.goto(URL+'#/learn'); await pg.wait_for_timeout(800)
    print('nav:', (await pg.inner_text('.nav')).replace('\n',' · '))
    print('errors:', errs[:6])
    await b.close()
asyncio.run(main())
