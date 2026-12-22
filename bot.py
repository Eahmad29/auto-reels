import json, os, subprocess, sys, time
import numpy as np, requests, soundfile as sf
from kokoro_onnx import Kokoro
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
W,H,F=1080,1920,30
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
def font(s): return ImageFont.truetype(FONT,s)
def text(d,x,y,s,z,c=255):
    while z>20 and font(z).getlength(s)>960: z-=2
    d.text((x,y),s,font=font(z),fill=c,anchor='mm')
def man(d,x,y=1250,s=1,c=255,arm=0):
    d.ellipse([x-34*s,y-230*s,x+34*s,y-162*s],fill=c)
    d.rounded_rectangle([x-48*s,y-152*s,x+48*s,y],radius=int(40*s),fill=c)
    if arm: d.line([x+30*s,y-120*s,x+110*s,y-(120+60*arm)*s],fill=c,width=int(22*s))
def scene(label,kind,num,p):
    im=Image.new('L',(W,H),0); d=ImageDraw.Draw(im); e=1-(1-min(p*1.4,1))**3
    for x in range(60,1020,40): d.line([x,1262,x+20,1262],fill=110,width=4)
    n=int(num*e)
    if kind=='two':
        man(d,300); man(d,780,c=130)
        r=int(80*e)+2; d.ellipse([540-r,650-r,540+r,650+r],outline=255,width=8); text(d,540,650,'?',r)
    elif kind=='phone':
        man(d,330,arm=.8); d.rounded_rectangle([590,660,810,1040],radius=30,outline=255,width=6)
        d.polygon([(670,800),(670,900),(750,850)],fill=255); text(d,540,540,f'{n:,}',90)
    elif kind=='stack':
        man(d,200,arm=.8)
        for j in range(int(50*e)):
            x,y=400+(j%10)*60,760+(j//10)*75; d.rounded_rectangle([x,y,x+45,y+60],radius=8,fill=90+j*3)
        text(d,660,600,f'{n:,}',90)
    elif kind=='stairs':
        s=int(8*e)
        for j in range(s): d.rectangle([380+j*60,1250-(j+1)*55,434+j*60,1250],fill=255)
        man(d,380+s*60,1250-s*55,.7,arm=1); text(d,330,600,f'{n:,}',90)
    else:
        man(d,540,arm=1.2)
        pts=[(160+j*7.6,940-400*(j/100)**3) for j in range(int(100*e)+1)]
        if len(pts)>1: d.line(pts,fill=255,width=8)
    out=ImageChops.add(im,im.filter(ImageFilter.GaussianBlur(18)),scale=1.3)
    d=ImageDraw.Draw(out)
    if font(36).getlength(label)<900:
        half=font(36).getlength(label)/2+50
        d.rounded_rectangle([540-half,330,540+half,420],radius=45,fill=235); text(d,540,375,label,36,0)
    else: text(d,540,375,label,44)
    return out.convert('RGB')
def make(story,out='reel.mp4'):
    k=Kokoro('kokoro-v1.0.onnx','voices-v1.0.bin'); parts=[]; durs=[]
    for line,*_ in story['scenes']:
        a,sr=k.create(line,voice='am_michael',speed=1.0,lang='en-us')
        n=int((len(a)/sr+.35)*F); durs.append(n); b=np.zeros(n*sr//F); m=min(len(a),len(b)); b[:m]=a[:m]; parts.append(b)
    a=np.concatenate(parts); t=np.arange(len(a))/sr
    sf.write('voice.wav',a+.02*(np.sin(2*np.pi*55*t)+np.sin(2*np.pi*82.4*t)),sr)
    ff=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(F),'-i','-','-i','voice.wav','-c:v','libx264','-crf','21','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-movflags','+faststart','-shortest',out],stdin=subprocess.PIPE)
    for i,((_,label,kind,num),n) in enumerate(zip(story['scenes'],durs)):
        for f in range(n):
            fade=min(1,(n-f)/5) if i==0 else min(1,(f+1)/5,(n-f)/5)
            im=scene(label,kind,num,f/n)
            if fade<1: im=im.point(lambda v:int(v*fade))
            ff.stdin.write(im.tobytes())
    ff.stdin.close()
    if ff.wait(): sys.exit('ffmpeg failed')
def check(r):
    if not r.ok: sys.exit(f'Instagram error {r.status_code}: {r.text}')
    return r.json()
def post(path,caption):
    tok,uid=os.environ['IG_TOKEN'],os.environ['IG_USER_ID']
    api='https://graph.instagram.com/v27.0'; auth={'Authorization':f'Bearer {tok}'}
    cid=check(requests.post(f'{api}/{uid}/media',headers=auth,data={'media_type':'REELS','upload_type':'resumable','caption':caption}))['id']
    with open(path,'rb') as fh:
        check(requests.post(f'https://rupload.facebook.com/ig-api-upload/v27.0/{cid}',headers={'Authorization':f'OAuth {tok}','offset':'0','file_size':str(os.path.getsize(path))},data=fh))
    for _ in range(60):
        time.sleep(10)
        s=check(requests.get(f'{api}/{cid}',headers=auth,params={'fields':'status_code,status'}))
        if s['status_code']=='FINISHED': break
        if s['status_code']=='ERROR': sys.exit(f'Processing failed: {s}')
    else: sys.exit('Timed out')
    check(requests.post(f'{api}/{uid}/media_publish',headers=auth,data={'creation_id':cid}))
if __name__=='__main__':
    stories=json.load(open('stories.json'))
    i=int(open('posted.txt').read()) if os.path.exists('posted.txt') else 0
    if i>=len(stories): sys.exit('Out of stories. Add a new batch.')
    make(stories[i])
    if os.environ.get('POST')=='true':
        post('reel.mp4',stories[i]['caption']); open('posted.txt','w').write(str(i+1)); print('Posted story',i+1)
    else: print('Test only. Video made, nothing posted.')
