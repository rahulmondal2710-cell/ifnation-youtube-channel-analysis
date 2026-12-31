import sys;sys.argv=['x','none']
from render import *
from PIL import ImageEnhance,ImageChops
def crop(n,z,cx,cy,c=1.3,b=1.05):
    im=Image.fromarray(np.ascontiguousarray(panel(n)));w,h=W/z,H/z;x=min(max(cx*W-w/2,0),W-w);y=min(max(cy*H-h/2,0),H-h)
    im=im.resize((W,H),Image.LANCZOS,box=(x,y,x+w,y+h))
    return ImageEnhance.Brightness(ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(c)).enhance(1.12)).enhance(b)
def shift(im,dx): return ImageChops.offset(im,dx,0)
def make(L,Ldx,R,Rdx,top,bot,text,out):
    l=shift(crop(*L),Ldx);r=shift(crop(*R),Rdx)
    r=Image.blend(r,ImageChops.multiply(r,Image.new('RGB',(W,H),(150,195,255))),.55)
    m=Image.new('L',(W,H),0);ImageDraw.Draw(m).polygon([(0,0),(top,0),(bot,H),(0,H)],fill=255);m=m.filter(ImageFilter.GaussianBlur(1))
    im=Image.composite(l,r,m)
    g=Image.new('RGB',(W,H));d=ImageDraw.Draw(g);d.line([(top,-20),(bot,H+20)],fill=(255,190,60),width=46)
    im=ImageChops.screen(im,g.filter(ImageFilter.GaussianBlur(28)));ImageDraw.Draw(im).line([(top,-20),(bot,H+20)],fill=(255,250,225),width=14)
    t=Image.new('RGBA',(W,H),(0,0,0,0));d=ImageDraw.Draw(t);p=(W/2,920)
    for txt,y,sz,col in text:
        f=fnt(sz)
        d.text((p[0]+8,y+12),txt,font=f,anchor='mm',fill=(0,0,0,190),stroke_width=26,stroke_fill=(0,0,0,190))
    for txt,y,sz,col in text:
        d.text((p[0],y),txt,font=fnt(sz),anchor='mm',fill=col,stroke_width=22,stroke_fill=(26,10,8))
    t=t.rotate(1.5,Image.BICUBIC,center=p);im.paste(t,(0,0),t);im=im.resize((1280,720),Image.LANCZOS);im.save(out,quality=94);return im
a=make(('hand_snow',1.0,.5,.5),-215,('crane_steps',1.75,.55,.28),540,1185,1075,[('YOU WERE THE',768,130,(255,255,255)),('LAST PERSON ON EARTH',915,162,(255,218,40))],'out/thumb_F.jpg')
b=a
s=Image.new('RGB',(1920,540));s.paste(a.resize((960,540)),(0,0));s.paste(b.resize((960,540)),(960,0));s.save('out/t2.jpg')
