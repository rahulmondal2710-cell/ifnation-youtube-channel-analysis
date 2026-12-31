import sys;sys.argv=['x','none']
from render import *
from PIL import ImageEnhance
def T(name,src,box,lines,out,size=230):
    z,cx,cy=box;im=Image.fromarray(np.ascontiguousarray(src));w,h=W/z,H/z;x=min(max(cx*W-w/2,0),W-w);y=min(max(cy*H-h/2,0),H-h)
    im=im.resize((W,H),Image.LANCZOS,box=(x,y,x+w,y+h));im=ImageEnhance.Color(im).enhance(1.28);im=ImageEnhance.Contrast(im).enhance(1.12);im=ImageEnhance.Brightness(im).enhance(1.05)
    for (t,px,py,anc,col,sz,rot) in lines:
        l=Image.new('RGBA',(W,H),(0,0,0,0));d=ImageDraw.Draw(l);f=fnt(sz)
        d.text((px+8,py+12),t,font=f,anchor=anc,fill=(0,0,0,170),stroke_width=26,stroke_fill=(0,0,0,170))
        d.text((px,py),t,font=f,anchor=anc,fill=col,stroke_width=22,stroke_fill=(30,14,10))
        l=l.rotate(rot,Image.BICUBIC,center=(px,py));im.paste(l,(0,0),l)
    im.resize((1280,720),Image.LANCZOS).save(out,quality=93);return im.resize((640,360))
Y=(255,214,50);WT=(255,255,255)
def pil(g,c,r): return cv2.resize(grid(g)[r*1080+6:r*1080+1074,c*1920+10:c*1920+1910],(W,H),interpolation=cv2.INTER_CUBIC)
a=T('a',panel('crane_lean'),(1.0,.5,.5),[('HE KNOWS',960,935,'mm',Y,250,2)],'out/thumb_A.jpg')
b=T('b',pil('sb1',0,0),(1.0,.5,.5),[('HIDE IT!',960,935,'mm',Y,250,2)],'out/thumb_B.jpg')
c=T('c',panel('hand_snow'),(1.0,.5,.5),[('LAST ONE',960,935,'mm',Y,250,2)],'out/thumb_C.jpg')
s=Image.new('RGB',(1920,360))
for i,q in enumerate((a,b,c)): s.paste(q,(i*640,0))
s.save('out/th.jpg')
