"""Deterministic synthetic overhead parking scenes for offline demonstrations."""
from PIL import Image, ImageDraw, ImageFont
import numpy as np

W,H = 1000,600
def slots():
    result = []
    for row in range(2):
        for i in range(7):
            n=row*7+i
            result.append(dict(id=f"{'A' if row==0 else 'B'}{i+1:02}",
                x=(65+i*125)/W,y=(65 if row==0 else 372)/H,w=110/W,h=163/H,
                distance=round(18+ i*9 + row*8),kind="accessible" if n==0 else "ev" if n in (6,13) else "standard"))
    return result

INITIAL={"A02","A04","A06","B01","B03","B04","B07"}

def scene(occupied=()):
    rng=np.random.default_rng(23)
    noise=rng.normal(0,3,(H,W,1))
    base=np.clip(np.array([66,72,77])[None,None,:]+noise,0,255).astype('uint8')
    im=Image.fromarray(base,"RGB")
    d=ImageDraw.Draw(im)
    d.rectangle((0,0,999,35),fill=(39,62,49))
    d.rectangle((0,565,999,599),fill=(39,62,49))
    for x in range(10,990,36):
        d.ellipse((x,2,x+28,32),fill=(45,80,57))
        d.ellipse((x,568,x+28,595),fill=(45,80,57))
    d.rectangle((0,36,999,47),fill=(125,132,127))
    d.rectangle((0,548,999,560),fill=(125,132,127))
    for x in range(65,939,125):
        for y in (65,372):
            d.rectangle((x,y,x+110,y+163),outline=(209,213,207),width=3)
    d.line((0,300,999,300),fill=(149,147,118),width=2)
    for x in range(35,1000,95):
        d.rectangle((x,297,x+45,303),fill=(211,189,105))
    d.polygon([(440,248),(480,248),(480,234),(507,261),(480,288),(480,274),(440,274)],fill=(175,179,174))
    d.polygon([(560,317),(520,317),(520,305),(492,330),(520,355),(520,343),(560,343)],fill=(175,179,174))
    font=ImageFont.load_default(size=14)
    colors=[(190,196,200),(33,59,89),(173,54,45),(222,220,202),(57,96,82),(133,139,144)]
    for i,s in enumerate(slots()):
        x,y=int(s["x"]*W),int(s["y"]*H)
        d.text((x+6,y+7),s["id"],font=font,fill=(210,213,211))
        if s["kind"]=="accessible":
            d.rectangle((x+4,y+26,x+106,y+159),outline=(91,146,188),width=4)
        if s["kind"]=="ev":
            d.line((x+8,y+24,x+102,y+24),fill=(75,167,123),width=4)
        if s["id"] not in occupied: continue
        cx=x+21+(i%3-1)*3; cy=y+17
        color=colors[i%len(colors)]
        d.rounded_rectangle((cx+6,cy+5,cx+75,cy+142),radius=16,fill=(43,47,51))
        for tx in (cx-3,cx+66):
            for ty in (cy+21,cy+99):
                d.rounded_rectangle((tx,ty,tx+10,ty+19),radius=3,fill=(24,27,29))
        d.rounded_rectangle((cx,cy,cx+69,cy+136),radius=14,fill=color,outline=(26,30,34),width=2)
        d.rounded_rectangle((cx+9,cy+24,cx+60,cy+53),radius=6,fill=(36,54,63),outline=(88,105,111))
        d.rounded_rectangle((cx+9,cy+90,cx+60,cy+112),radius=5,fill=(36,54,63),outline=(88,105,111))
        d.rectangle((cx+12,cy+57,cx+57,cy+86),fill=color)
        d.rectangle((cx+4,cy+8,cx+17,cy+15),fill=(238,238,208))
        d.rectangle((cx+52,cy+8,cx+65,cy+15),fill=(238,238,208))
        d.rectangle((cx+5,cy+122,cx+16,cy+129),fill=(161,40,37))
        d.rectangle((cx+54,cy+122,cx+65,cy+129),fill=(161,40,37))
    return im
