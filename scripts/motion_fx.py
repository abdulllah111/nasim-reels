
"""Bright motion graphics for talking-head edits."""

from functools import partial
import math

import cv2
import numpy as np
from PIL import Image, ImageDraw

from split_fx import items, smooth, stage, unit

PAPER = '#f9f8fc'
INK = '#1d2441'
MUTED = '#4b5370'
LILAC = '#d9cfff'
BLUE = '#b8e9ff'
CORAL = '#ffb4ab'
YELLOW = '#ffe585'
MINT = '#c7efa4'
PURPLE = '#5559e8'
PALETTES = (LILAC, BLUE, CORAL, YELLOW, MINT)

DESCRIPTIONS = {
    'widget-bento': 'Разноцветные виджеты собираются вокруг окна со спикером',
    'sticker-burst': 'Стикеры выскакивают по краям полноэкранного видео',
    'folder-flip': 'Цветная папка раскрывается, из неё выезжают карточки',
    'icon-orbit': 'Иконки вращаются вокруг спикера в круглом окне',
    'reaction-meter': 'Столбики растут, счётчик меняется и стрелка показывает прогресс',
    'ticket-trail': 'Цепочка карточек прокладывает маршрут от идеи до результата',
    'carousel-swipe': 'Карточки сменяют друг друга свайпом рядом со спикером',
}


def overshoot(value):
    p = unit(value) - 1
    return 1 + 2.2*p**3 + 1.2*p**2


def icon(draw, name, cx, cy, size, ink):
    x, y, r = cx, cy, size / 2
    w = max(2, int(size * .095))
    if name == 'spark':
        draw.polygon([(x,y-r),(x+r*.23,y-r*.23),(x+r,y),(x+r*.23,y+r*.23),
                      (x,y+r),(x-r*.23,y+r*.23),(x-r,y),(x-r*.23,y-r*.23)],fill=ink)
    elif name == 'check':
        draw.line([(x-r*.82,y),(x-r*.20,y+r*.49),(x+r*.83,y-r*.59)],fill=ink,width=w,joint='curve')
    elif name == 'chart':
        for i,height in enumerate((.44,.7,1)):
            left = x-r*.86+i*r*.61
            draw.rounded_rectangle((left,y+r*.65-height*r*1.42,left+r*.36,y+r*.65),radius=max(1,w//2),fill=ink)
    elif name == 'bolt':
        draw.polygon([(x+r*.18,y-r),(x-r*.75,y+r*.16),(x-r*.06,y+r*.16),
                      (x-r*.27,y+r),(x+r*.74,y-r*.31),(x+r*.12,y-r*.31)],fill=ink)
    elif name == 'bubble':
        draw.rounded_rectangle((x-r*.85,y-r*.70,x+r*.85,y+r*.49),radius=r*.31,outline=ink,width=w)
        draw.line([(x-r*.42,y+r*.43),(x-r*.62,y+r*.83),(x-r*.02,y+r*.47)],fill=ink,width=w)
        for dx in (-.37,0,.37):
            draw.ellipse((x+r*dx-w*.55,y-w*.55,x+r*dx+w*.55,y+w*.55),fill=ink)
    else:
        draw.line([(x-r*.8,y),(x+r*.78,y),(x+r*.20,y-r*.55)],fill=ink,width=w,joint='curve')
        draw.line([(x+r*.78,y),(x+r*.20,y+r*.55)],fill=ink,width=w)


class Motion:
    def __init__(self, c, e, font):
        self.c, self.e, self.font = c, e, font
        self.palette = tuple(e.o.get(key, color) for key,color in
                             zip(('color','secondary','accent','highlight','positive'), PALETTES))
        self.board = Image.new('RGB',(720,1280),e.o.get('background',PAPER))
        self.draw = ImageDraw.Draw(self.board)
        self.t = c.lt
        self.d = e.d

    def text(self, xy, value, size, width, color=INK, anchor='la', kind='uib'):
        value = ' '.join(str(value).split())
        f = self.font(kind,size,value)
        while size > 14 and f.getlength(value) > width:
            size -= 2
            f = self.font(kind,size,value)
        if f.getlength(value) > width:
            while value and f.getlength(value+'…') > width:
                value = value[:-1]
            value += '…'
        self.draw.text(xy,value,font=f,fill=color,anchor=anchor)

    def heading(self, title, caption, *, center=False):
        x, anchor = (360, 'ma') if center else (44, 'la')
        self.text((x,42),caption,20,630,MUTED,anchor,'ui7')
        self.text((x,80),self.e.o.get('title',title),55,632,INK,anchor,'montb')

    def box(self, rect, fill, radius=25, outline=None):
        self.draw.rounded_rectangle(rect,radius=radius,fill=fill,outline=outline,width=2)

    def masked_video(self, rect, radius):
        x,y,w,h = rect
        scale = max(w/self.c.W,h/self.c.H)
        cropw,croph = w/scale,h/scale
        fx = max(cropw/2,min(self.c.W-cropw/2,self.c.fx))
        fy = max(croph*.4,min(self.c.H-croph*.6,self.c.fy))
        matrix = np.float32([[scale,0,w/2-scale*fx],[0,scale,h*.4-scale*fy]])
        image = cv2.warpAffine(self.c.img,matrix,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        key = ('matte',w,h,radius)
        if key not in self.e.state:
            matte = Image.new('L',(w,h))
            ImageDraw.Draw(matte).rounded_rectangle((0,0,w-1,h-1),radius=radius,fill=255)
            self.e.state[key] = matte
        self.board.paste(Image.fromarray((image*255).clip(0,255).astype(np.uint8)),(x,y),self.e.state[key])

    def tile(self, center, size, color, glyph, label, p, angle=0):
        if p <= 0:
            return
        key = ('tile',size,color,glyph,label)
        if key not in self.e.state:
            w,h=size
            im=Image.new('RGBA',(w+24,h+24))
            d=ImageDraw.Draw(im)
            d.rounded_rectangle((10,14,w+12,h+15),radius=26,fill=(34,40,78,39))
            d.rounded_rectangle((5,4,w+5,h+4),radius=26,fill=color,outline='#ffffff',width=3)
            d.ellipse((22,22,80,80),fill='#ffffff')
            icon(d,glyph,51,51,32,INK)
            f=self.font('uib',26,label)
            while f.getlength(label) > w-32 and f.size > 11:
                f=self.font('uib',f.size-1,label)
            clipped=label
            if f.getlength(clipped) > w-32:
                while clipped and f.getlength(clipped+'…') > w-32:
                    clipped=clipped[:-1]
                clipped+='…'
            d.text((22,h-23),clipped,font=f,fill=INK,anchor='ls')
            self.e.state[key]=im
        im=self.e.state[key]
        scale=.73+.27*p
        im=im.resize((max(1,int(im.width*scale)),max(1,int(im.height*scale))),Image.Resampling.BICUBIC)
        if angle:
            im=im.rotate(angle,Image.Resampling.BICUBIC,expand=True)
        self.board.paste(im,(round(center[0]-im.width/2),round(center[1]-im.height/2+42*(1-p))),im)

    def finish(self, *, over_video=False):
        c=self.c
        aw=min(c.W,max(2,round(c.H*720/1280)))
        x=(c.W-aw)//2
        if 'captions' in c.act:
            self.box((38,1150,682,1236),'#252940',42)
            c.caption_y=c.H*.931
        resolved=np.asarray(self.board.resize((aw,c.H),Image.Resampling.BILINEAR),np.float32)/255
        opacity=min(smooth(self.t/.28),smooth((self.d-self.t)/.23))
        if over_video:
            alpha=resolved[...,3:4]*opacity
            c.img[:,x:x+aw] = c.img[:,x:x+aw]*(1-alpha)+resolved[...,:3]*alpha
            return
        bg=np.empty_like(c.img)
        bg[:,:x]=resolved[:,:1]
        bg[:,x:x+aw]=resolved
        bg[:,x+aw:]=resolved[:,-1:]
        c.img = c.img*(1-opacity)+bg*opacity


def bento(m):
    m.heading('ИДЕЯ В ДЕЙСТВИИ','ПРОЕКТ')
    labels=items(m.e.o.get('items'),['Гипотеза','Проверка','Результат'],3)
    m.masked_video((42,203,368,775),42)
    for i,label in enumerate(labels):
        y=326+i*235
        m.tile((550,y),(216,191),m.palette[i],('spark','bubble','chart')[i],label,
               overshoot((m.t-.20-i*.23)/.58))
    p=smooth(m.t/max(.1,m.d))
    m.box((45,1011,675,1065),'#ebe8fb',27)
    m.box((45,1011,45+max(54,int(630*p)),1065),m.palette[0],27)
    m.text((360,1037),m.e.o.get('label','Проверяем по шагам'),23,600,INK,'mm')


def stickers(m):
    m.board=Image.new('RGBA',(720,1280),(0,0,0,0))
    m.draw=ImageDraw.Draw(m.board)
    labels=items(m.e.o.get('items'),['Идея','100 людей','Ответы','Темп'],4)
    positions=((149,222),(553,330),(159,879),(570,960))
    for i,label in enumerate(labels):
        p=overshoot((m.t-.12-i*.24)/.48)
        x,y=positions[i]
        y+=11*math.sin(m.t*3+i)
        m.tile((x,y),(182,142),m.palette[i],('spark','bolt','bubble','check')[i],label,p,
               (9 if i%2 else -9)*(1+.25*math.sin(m.t*2+i)))
    m.finish(over_video=True)


def folders(m):
    m.heading('БИЗНЕС-ИДЕЯ','РАБОЧАЯ ПАПКА')
    m.masked_video((45,193,630,551),40)
    names=items(m.e.o.get('items'),['Гипотеза','Интервью','Итог'],3)
    p=smooth((m.t-.1)/.60)
    m.box((62,885,656,1102),'#7dbbef',30)
    m.box((62,846,292,933),'#7dbbef',22)
    for i,label in enumerate(names):
        u=overshoot((m.t-.48-i*.23)/.56)
        m.tile((162+i*190,984-135*u),(165,155),m.palette[(i+2)%len(m.palette)],
               ('spark','bubble','check')[i],label,u,(-9+i*9)*u)
    m.draw.polygon([(62,1046),(81,925+45*p),(658,925+45*p),(637,1074)],fill=m.palette[1])
    m.box((66,1020,649,1106),m.palette[1],28)
    m.text((360,1064),m.e.o.get('label','Материалы для запуска'),26,520,INK,'mm')


def orbit(m):
    m.heading('ИДЕЯ ВОКРУГ ТЕБЯ','КАРТА ПРОЕКТА',center=True)
    m.draw.ellipse((55,370,665,980),outline='#ddd9f1',width=3)
    m.draw.ellipse((89,404,631,946),outline=m.palette[0],width=3)
    m.box((157,472,563,878),m.palette[0],203,outline='#ffffff')
    m.masked_video((173,488,374,374),187)
    labels=items(m.e.o.get('items'),['Идея','Тест','Люди','План','Итог'],5)
    for i,label in enumerate(labels):
        angle=m.t*.43+i*math.tau/len(labels)-math.pi/2
        p=overshoot((m.t-.12-i*.12)/.50)
        m.tile((360+259*math.cos(angle),675+270*math.sin(angle)),(126,111),
               m.palette[i],('spark','bolt','bubble','chart','check')[i],label,p,7*math.sin(angle))
    m.text((360,1025),m.e.o.get('label','Крутим идею со всех сторон'),25,620,MUTED,'ma')


def meter(m):
    m.heading('ПРОВЕРЬ СПРОС','ИЗМЕРИМЫЙ РЕЗУЛЬТАТ')
    m.box((43,176,677,685),m.palette[0],38)
    p=smooth((m.t-.14)/max(.35,m.d*.55))
    number=float(m.e.o.get('value',100))
    m.text((76,220),f'{number*p:.0f}',104,460)
    m.text((82,358),m.e.o.get('label','потенциальных покупателей'),27,545)
    for i,fraction in enumerate((.24,.39,.54,.49,.75,.90,1.0)):
        height=max(7,round(174*fraction*smooth((p-i*.047)/.65)))
        x=84+i*78
        m.box((x,624-height,x+49,625),m.palette[(i+1)%len(m.palette)] if i%2==0 else PURPLE,14)
    m.draw.line((81,637,623,637),fill='#9384ce',width=2)
    m.draw.line((540,401,626,401),fill='#9384ce',width=3)
    icon(m.draw,'arrow',540+86*p,401,27,INK)
    icon(m.draw,'chart',600,246,58,INK)
    m.masked_video((45,707,630,395),35)


def trail(m):
    m.heading('ПУТЬ ОТ ИДЕИ К ТЕСТУ','МАРШРУТ')
    m.masked_video((230,357,447,731),38)
    m.draw.line((79,202,79,1004),fill='#aea8d2',width=5)
    labels=items(m.e.o.get('items'),['Идея','Вопрос','Ответ','Решение'])
    current=stage(m.c,m.e,len(labels))
    for i,label in enumerate(labels):
        y=238+i*203
        m.draw.ellipse((67,y-10,91,y+14),fill=PURPLE if i<current else '#d2cee1')
        if i<current:
            p=overshoot((m.t-.10-i*.15)/.55)
            m.tile((i%2*24+136,y+47),(181,125),m.palette[i],
                   ('spark','bubble','chart','check')[i],label,p,5 if i%2 else -5)


def carousel(m):
    m.heading('ВАРИАНТЫ НА СТАРТ','КАРУСЕЛЬ',center=True)
    m.masked_video((47,182,626,398),34)
    labels=items(m.e.o.get('items'),['Проверь спрос','Спроси людей','Собери отзывы','Прими решение'])
    phase=unit((m.t-.22)/max(.22,m.d*.85))*(len(labels)-1)
    whole=math.floor(phase)
    position=whole+smooth((phase-whole)*1.55)
    base=math.floor(position)
    for i in range(max(0,base-1),min(len(labels),base+3)):
        x=360+(i-position)*362
        if -170 < x < 890:
            m.tile((x,818),(331,317),m.palette[i],('spark','bubble','chart','check')[i],
                   labels[i],overshoot(m.t/.4),5*(i-position))
    for i in range(len(labels)):
        x=360+(i-(len(labels)-1)/2)*34
        r=8 if i==round(position) else 5
        m.draw.ellipse((x-r,1059-r,x+r,1059+r),fill=PURPLE if i==round(position) else '#a4a9c2')


RENDERERS={'widget-bento':bento,'sticker-burst':stickers,'folder-flip':folders,'icon-orbit':orbit,
           'reaction-meter':meter,'ticket-trail':trail,'carousel-swipe':carousel}


def draw(font,c,e):
    if c.lt <= 0:
        return
    motion=Motion(c,e,font)
    RENDERERS[e.name](motion)
    if e.name!='sticker-burst':
        motion.finish()


def register(effect,font):
    for name,description in DESCRIPTIONS.items():
        effect(name,description)(partial(draw,font))

