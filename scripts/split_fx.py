
"""Talking-head layouts with a shared, tracked presenter window."""

import math
from functools import partial

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

CARD_EFFECTS = ('split-fan', 'split-proof', 'split-journal', 'split-compare', 'screen-presenter')

THEMES = {
    'split-fan': ('#161619', '#ff6668', 'КАК УДЕРЖАТЬ ВНИМАНИЕ?'),
    'split-roadmap': ('#253eea', '#cbd5ff', 'ОТ ИДЕИ К РЕЗУЛЬТАТУ'),
    'split-versus': ('#121d22', '#c8ff78', 'КАКОЙ ПОДХОД ВЫБРАТЬ?'),
    'split-proof': ('#172737', '#9ce6ff', 'ПОСМОТРИ НА ЭКРАН'),
    'split-journal': ('#e5d2b5', '#922f26', 'ЗАМЕТКИ К МОНТАЖУ'),
    'split-metric': ('#182a21', '#b9ff88', '100 ПОТЕНЦИАЛЬНЫХ ПОКУПАТЕЛЕЙ'),
    'split-compare': ('#221b30', '#e6c6ff', 'ДО И ПОСЛЕ'),
    'split-diagram': ('#172945', '#9fe5fa', 'КАК ЭТО РАБОТАЕТ'),
    'split-stack': ('#36202b', '#ffbcab', 'ТРИ ГЛАВНЫХ ТЕЗИСА'),
    'split-glass': ('#24334b', '#cdf5ff', 'ЧТО ВАЖНО ЗАПОМНИТЬ'),
    'screen-presenter': ('#181b24', '#c9ff8e', 'ДЕМОНСТРАЦИЯ'),
    'square-monologue': ('#111113', '#f3ddbc', 'Одна мысль'),
}

DESCRIPTIONS = {
    'split-fan': ('Веер обложек над скруглённым окном спикера', '`items`, `images`'),
    'split-roadmap': ('Шкала этапов на цветном фоне над спикером', '`items`, `ticks`'),
    'split-versus': ('Два списка выезжают над спикером и подсвечивают выбранную сторону', '`left`, `right`, `left_title`, `right_title`, `winner`, `ticks`'),
    'split-proof': ('Скриншот с указателем над спикером', '`image`, `target_x`, `target_y`'),
    'split-journal': ('Бумажная страница со скриншотом, рукописной пометкой и рваным краем', '`image`, `note`'),
    'split-metric': ('Число и шкалы заполняются в панели сбоку от спикера', '`value`, `label`'),
    'split-compare': ('Видео сверху, а снизу движется шторка между кадрами до и после', '`before`, `after`'),
    'split-diagram': ('Полноэкранная рисованная схема собирается по ходу речи', '`items`, `ticks`'),
    'split-stack': ('Карточки разъезжаются по вертикали рядом со спикером', '`items`, `ticks`'),
    'split-glass': ('Матовые плашки выезжают над спикером в полном кадре', '`items`, `ticks`'),
    'screen-presenter': ('Вырезанный спикер поверх скриншота или записи экрана', '`screen` (изображение или видео)'),
    'square-monologue': ('Спикер в квадратном окне с лаконичным заголовком', '`title`'),
}


def unit(value):
    return max(0.0, min(1.0, value))


def smooth(value):
    value = unit(value)
    return value * value * (3 - 2 * value)


def items(value, default, count=4):
    parts = value if isinstance(value, (list, tuple)) else str(value).split('|') if value else default
    return [str(part).strip() for part in parts if str(part).strip()][:count] or list(default[:count])


def stage(c, e, count):
    ticks = items(e.o.get('ticks'), [], count)
    if ticks:
        times = [float(value) for value in ticks]
        return min(count, 1 + sum(c.lt >= value for value in times))
    return min(count, 1 + int(unit((c.lt - .3) / max(.2, e.d * .76)) * count))


def image_for(e, key, fallback):
    path = e.o.get(key)
    if not path:
        return fallback
    with Image.open(path) as im:
        return ImageOps.exif_transpose(im).convert('RGB')


class Layout:
    def __init__(self, font, c, e):
        self.c, self.e = c, e
        self.font = font
        fill, accent, title = THEMES[e.name]
        self.background = e.o.get('background', fill)
        self.accent = e.o.get('color', accent)
        self.ink = '#272019' if e.name == 'split-journal' else '#f7f8fc'
        self.black = '#15191e'
        self.title = e.o.get('title', e.o.get('text', title))
        if 'backdrop' not in e.state:
            top = Image.new('RGB', (1, 1280), self.background)
            bottom = Image.new('RGB', (1, 1280), self.accent)
            for y in range(1280):
                color = tuple(round(a*.88 + b*.12) for a,b in zip(top.getpixel((0,y)), bottom.getpixel((0,y))))
                mix = (y / 1279) * .9
                top.putpixel((0,y), tuple(round(a*(1-mix) + b*mix) for a,b in zip(top.getpixel((0,y)), color)))
            e.state['backdrop'] = top.resize((720,1280))
        self.board = e.state['backdrop'].copy()
        self.d = ImageDraw.Draw(self.board)
        self.mix = min(smooth(c.lt / .34), smooth((e.d-c.lt) / .23))

    def text(self, xy, value, size, limit, *, ink=None, kind='uib', anchor=None):
        text = ' '.join(str(value).split())
        font = self.font(kind, size, text)
        while size > 14 and font.getlength(text) > limit:
            size -= 2
            font = self.font(kind, size, text)
        if font.getlength(text) > limit:
            while text and font.getlength(text + '…') > limit:
                text = text[:-1]
            text += '…'
        self.d.text(xy, text, font=font, fill=ink or self.ink, anchor=anchor)

    def heading(self):
        self.text((46, 45), self.title, 54, 628, kind='montb')
        self.d.line((46,126,674,126), fill=self.accent, width=3)

    def panel(self, rect, color='#273445', radius=24, border=None):
        self.d.rounded_rectangle(rect, radius=radius, fill=color, outline=border, width=2)

    def photo(self, im, x, y, w, h, radius=20, contain=False):
        key = (id(im), w, h, contain, radius)
        cache = self.e.state.setdefault('photos', {})
        if key not in cache:
            if contain:
                thumb = ImageOps.contain(im, (w,h))
                pic = Image.new('RGB', (w,h), '#f5e7d3' if self.e.name == 'split-journal' else self.black)
                pic.paste(thumb, ((w-thumb.width)//2,(h-thumb.height)//2))
            else:
                pic = ImageOps.fit(im, (w,h))
            matte = Image.new('L', (w,h))
            ImageDraw.Draw(matte).rounded_rectangle((0,0,w-1,h-1),radius=radius,fill=255)
            cache[key] = (pic, matte)
        pic, matte = cache[key]
        self.board.paste(pic, (x,y), matte)

    def assets(self):
        if 'assets' not in self.e.state:
            fallback = Image.fromarray((self.c.img*255).clip(0,255).astype(np.uint8))
            cards = self.e.cards or [fallback]
            self.e.state['assets'] = (cards, image_for(self.e,'image',cards[0]),
                                      image_for(self.e,'before',cards[0]),
                                      image_for(self.e,'after',cards[-1]))
        return self.e.state['assets']

    def presenter(self, target=(46, 636, 674, 1216), *, cutout=False, captions=True, radius=55, torn=False):
        c = self.c
        area_width = min(c.W, max(2, round(c.H * 720 / 1280)))
        offset = (c.W-area_width)//2
        bg = np.empty_like(c.img)
        panel = np.asarray(self.board.resize((area_width,c.H), Image.Resampling.BILINEAR),np.float32)/255
        bg[:,:offset] = panel[:,:1]
        bg[:,offset:offset+area_width] = panel
        bg[:,offset+area_width:] = panel[:,-1:]
        sx, sy = area_width/720, c.H/1280
        left, top, right, bottom = target
        p = self.mix
        x = round((offset+left*sx)*p)
        y = round(top*sy*p)
        x2 = round(c.W+(offset+right*sx-c.W)*p)
        y2 = round(c.H+(bottom*sy-c.H)*p)
        w, h = max(1,x2-x), max(1,y2-y)
        scale = max(w/c.W,h/c.H)
        cropw, croph = w/scale, h/scale
        mid_x = max(cropw/2,min(c.W-cropw/2, c.fx))
        mid_y = max(croph*.39,min(c.H-croph*.61, c.fy))
        trans = np.float32([[scale,0,w/2-scale*mid_x],[0,scale,h*.39-scale*mid_y]])
        video = cv2.warpAffine(c.img,trans,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        if cutout:
            matte = cv2.warpAffine(c.m,trans,(w,h),flags=cv2.INTER_LINEAR) * p
        else:
            key = (w,h,round(radius*sx*p),torn)
            masks = self.e.state.setdefault('round_masks', {})
            if key not in masks:
                mask = Image.new('L',(w,h))
                draw = ImageDraw.Draw(mask)
                if torn:
                    ridge = [(x, min(h-1, round((6+5*math.sin(x*.25)+3*math.sin(x*.93))*p))) for x in range(w)]
                    draw.polygon(ridge + [(w-1,h-1),(0,h-1)], fill=255)
                else:
                    draw.rounded_rectangle((0,0,w-1,h-1),radius=key[2],fill=255)
                if len(masks) > 48:
                    masks.clear()
                masks[key] = np.asarray(mask,np.float32)/255
            matte = masks[key]
        dest = bg[y:y+h,x:x+w]
        dest[:] = dest*(1-matte[...,None])+video*matte[...,None]
        c.img = bg if p >= .999 else c.img*(1-p)+bg*p
        if captions and p > .8:
            c.caption_y = max(c.H*.12, y-c.H*.035)


def fan(l):
    cards = l.assets()[0]
    labels = items(l.e.o.get('items'), ['ИДЕЯ','ПРОБЛЕМА','ПРИМЕР','РЕШЕНИЕ','ФИНАЛ'], 5)
    for i in sorted(range(len(labels)), key=lambda i: -abs(i-(len(labels)-1)/2)):
        p = smooth((l.c.lt-.12-abs(i-(len(labels)-1)/2)*.12)/.52)
        if p <= 0:
            continue
        label = labels[i]
        key = ('fan', i)
        if key not in l.e.state:
            tile = ImageOps.fit(cards[i % len(cards)],(148,244)).convert('RGBA')
            d = ImageDraw.Draw(tile)
            d.rectangle((0,194,148,244),fill='#171a20')
            f = l.font('ui7',15,label)
            while f.getlength(label) > 126 and f.size > 8:
                f = l.font('ui7',f.size-1,label)
            d.text((11,211),label[:28],font=f,fill='#ffffff')
            mask = Image.new('L',tile.size)
            ImageDraw.Draw(mask).rounded_rectangle((0,0,147,243),radius=20,fill=255)
            d.rounded_rectangle((1,1,146,242),radius=20,outline='#dfe4f1',width=3)
            tile.putalpha(mask)
            l.e.state[key] = tile
        delta = i-(len(labels)-1)/2
        drift=math.sin(l.c.lt*2.35+i*.81)
        tile=l.e.state[key].rotate((-delta*9+drift*2.4)*p,Image.Resampling.BICUBIC,expand=True)
        x=round(360+delta*102*p-tile.width/2)
        y=round(322+abs(delta)*19-tile.height/2+36*(1-p)+drift*8*p)
        l.board.paste(tile,(x,y),tile)


def roadmap(l):
    steps = items(l.e.o.get('items'), ['Идея','Проверка спроса','Первый запуск'])
    active = stage(l.c,l.e,len(steps))
    l.d.line((62,235,654,235), fill='#929fea', width=4)
    travel=592*unit(l.c.lt/max(.25,l.e.d*.88))
    l.d.line((62,235,62+travel,235),fill='#e9edff',width=5)
    for i, step in enumerate(steps):
        x = 64 if len(steps)==1 else round(64 + i*588/(len(steps)-1))
        l.d.ellipse((x-14,221,x+14,249),fill=l.accent if i<active else '#515db5')
        l.text((x,235),i+1,17,28,ink=l.black,anchor='mm')
    for i in range(active):
        p=step_reveal(l,i,len(steps))
        if p<=0:
            continue
        x=round(54-120*(1-p))
        y=308+i*73
        if i==active-1:
            l.panel((x-9,y-10,x+606,y+54),'#4056ee',16)
        l.text((x,y),f'{i+1:02d}   {steps[i]}',30 if i==active-1 else 25,590,
               ink=l.ink if i==active-1 else l.accent)


def screen(l):
    path = l.e.o.get('screen') or l.e.o.get('image')
    if path and str(path).lower().endswith(('.mp4','.mov','.webm','.mkv','.m4v')):
        if 'screen_video' not in l.e.state:
            cap = cv2.VideoCapture(str(path))
            if not cap.isOpened():
                raise ValueError(f'Cannot open screen recording: {path}')
            l.e.state['screen_video'] = cap
        cap = l.e.state['screen_video']
        fps = cap.get(cv2.CAP_PROP_FPS) or 24
        frame = min(int(l.c.lt*fps), max(0,int(cap.get(cv2.CAP_PROP_FRAME_COUNT))-1))
        previous = l.e.state.get('screen_index',-2)
        if frame != previous:
            if frame != previous+1:
                cap.set(cv2.CAP_PROP_POS_FRAMES,frame)
            ok,data=cap.read()
            if ok:
                l.e.state['screen_frame'] = Image.fromarray(cv2.cvtColor(data,cv2.COLOR_BGR2RGB))
                l.e.state['screen_index'] = frame
        image=l.e.state.get('screen_frame')
    else:
        if 'screen_image' not in l.e.state:
            l.e.state['screen_image'] = image_for(l.e,'screen',l.assets()[1])
        image=l.e.state['screen_image']
    if image is not None:
        if 'screen_backing' not in l.e.state:
            blurred=ImageOps.fit(image,(720,1280)).filter(ImageFilter.GaussianBlur(34))
            l.e.state['screen_backing']=Image.blend(blurred,Image.new('RGB',(720,1280),'#1b2340'),.37)
        l.board.paste(l.e.state['screen_backing'])
        scroll=round(57*smooth((l.c.lt-.3)/max(.4,l.e.d*.7)))
        l.panel((29,143,691,755),'#e4e9f5',31)
        l.panel((42,193,678,740),'#121c31',24)
        l.text((53,161),'Демонстрация экрана',17,440,ink='#2a334a')
        pic=ImageOps.contain(image,(616,463))
        l.board.paste(pic,(360-pic.width//2,228+(463-pic.height)//2+scroll//2))
    l.text((360,55),l.title,47,650,anchor='ma')
    l.presenter((212,616,688,1184), cutout=True, captions=False)
    if l.mix > .8:
        l.c.caption_y = l.c.H * .954



def step_reveal(l, index, count):
    """Progress for the entrance of an item, using explicit or uniform cues."""
    ticks = items(l.e.o.get('ticks'), [], count)
    if index == 0:
        cue = .18
    elif index <= len(ticks):
        cue = float(ticks[index-1])
    else:
        cue = .28 + index * l.e.d * .72 / count
    return smooth((l.c.lt-cue)/.38)


def overlay(l, *, behind=False, frosted=False):
    c = l.c
    width = min(c.W, max(2, round(c.H*720/1280)))
    left = (c.W-width)//2
    layer = np.asarray(l.board.resize((width,c.H), Image.Resampling.BILINEAR),np.float32)/255
    region = c.img[:,left:left+width]
    alpha = layer[...,3:4] * l.mix
    if behind:
        alpha *= 1-c.m[:,left:left+width,None]
    paint = layer[...,:3]
    if frosted:
        paint = paint*.72 + cv2.GaussianBlur(region,(0,0),max(1,width*.019))*.28
    region[:] = region*(1-alpha)+paint*alpha


def transparent(l):
    l.board = Image.new('RGBA',(720,1280))
    l.d = ImageDraw.Draw(l.board)


def glass_full(l):
    transparent(l)
    rows = items(l.e.o.get('items'), ['Начни с вопроса','Покажи пример','Подведи итог'])
    l.text((360,54),l.title,40,625,anchor='ma')
    head = round(l.c.fy/l.c.H*1280)
    base = max(105,min(316,head-90-len(rows)*64))
    for i, label in enumerate(rows):
        p = step_reveal(l,i,len(rows))
        if p <= 0:
            continue
        width = 515
        x = round((720-width)/2 + (1-p)*(145 if i%2==0 else -145))
        y = round(base+i*70+17*(1-p))
        l.d.rounded_rectangle((x,y,x+width,y+60),radius=20,fill=(23,38,61,round(210*p)),
                              outline=(216,241,255,round(250*p)),width=2)
        l.d.line((x+23,y+3,x+width-25,y+3),fill=(216,241,255,round(185*p)),width=2)
        l.d.ellipse((x+16,y+17,x+42,y+43),fill=(145,226,255,round(250*p)))
        l.text((x+29,y+30),i+1,14,25,ink='#152030',anchor='mm')
        l.text((x+57,y+29),label,25,width-71,anchor='lm')
    overlay(l,behind=True,frosted=True)


def versus_full(l):
    transparent(l)
    left = items(l.e.o.get('left'),['Гипотеза','Разговоры','Обратная связь'])
    right = items(l.e.o.get('right'),['Разработка','Запуск','Реклама'])
    shade = ImageDraw.Draw(l.board)
    for y in range(458):
        shade.line((0,y,720,y), fill=(19,27,43,round(225*(1-y/458))))
    l.text((360,41),l.title,44,655,anchor='ma')
    count = max(len(left),len(right))
    winner = str(l.e.o.get('winner','')).lower()
    reveal = smooth((l.c.lt-l.e.d*.68)/.40)
    for side, x0, title, rows, fill in [
        ('left',34,l.e.o.get('left_title','Сначала проверить'),left,'#c9f49b'),
        ('right',376,l.e.o.get('right_title','Сразу запускать'),right,'#f9b2aa'),
    ]:
        p = smooth((l.c.lt-.16)/.56)
        x = round(x0 + (-205 if side=='left' else 205)*(1-p))
        l.panel((x,127,x+310,178),fill,16)
        l.text((x+14,152),title,25,283,ink=l.black,anchor='lm')
        for i,label in enumerate(rows):
            q=step_reveal(l,i,count)
            if q<=0:
                continue
            y=round(194+i*51+30*(1-q))
            l.d.rounded_rectangle((x,y,x+310,y+44),radius=12,fill=(24,31,50,round(229*q)),
                                  outline=(248,249,253,round(145*q)),width=1)
            l.text((x+12,y+22),label,22,285,anchor='lm')
        if winner==side and reveal>0:
            l.d.rounded_rectangle((x-4,122,x+314,183+len(rows)*51),radius=20,
                                  outline=(203,248,149,round(reveal*255)),width=4)
    overlay(l,behind=True)


def diagram_full(l):
    colors=('#fdf1da','#ffe398','#ffc7aa','#ccddfb')
    l.board.paste(colors[0],(0,0,720,1280))
    l.d = ImageDraw.Draw(l.board)
    l.ink='#2a2b3c'
    l.text((62,79),l.title,55,590,kind='montb')
    l.d.line((64,174,656,174),fill='#292d3f',width=3)
    rows=items(l.e.o.get('items'),['ГИПОТЕЗА','ТЕСТ','РЕШЕНИЕ'],3)
    for i,label in enumerate(rows):
        p=step_reveal(l,i,len(rows))
        if p<=0:
            continue
        x=177 if i%2==0 else 536
        y=338+i*269
        if i:
            prev_x=536 if i%2==0 else 177
            prev_y=y-169
            end_x=round(prev_x+(x-prev_x)*p)
            end_y=round(prev_y+(y-100-prev_y)*p)
            l.d.line((prev_x,prev_y,end_x,end_y),fill='#6f688a',width=6)
            if p > .94:
                side=1 if x>prev_x else -1
                l.d.line((end_x-18*side,end_y-11,end_x,end_y,end_x-18*side,end_y+9),
                         fill='#6f688a',width=5,joint='curve')
        r=round(99*(.42+.58*p))
        l.d.ellipse((x-r,y-r,x+r,y+r),fill=colors[i+1],outline='#333548',width=4)
        l.text((x,y-25),f'{i+1:02d}',36,155,anchor='mm',kind='didoneib')
        l.text((x,y+34),label,26,max(80,r*1.7),anchor='mm')
    if 'captions' in l.c.act:
        l.panel((45,1139,675,1233),'#292b41',35)
        if l.mix>.8:
            l.c.caption_y=l.c.H*.927
    panel=np.asarray(l.board.resize((l.c.W,l.c.H),Image.Resampling.BILINEAR),np.float32)/255
    l.c.img=l.c.img*(1-l.mix)+panel*l.mix


def stack_side(l):
    l.ink='#272432'
    l.board.paste('#f1e6ed',(0,0,720,1280))
    l.d=ImageDraw.Draw(l.board)
    l.text((43,59),l.title,50,638,kind='montb')
    rows=items(l.e.o.get('items'),['Найди проблему','Проверь интерес','Собери первый вариант'])
    palette=('#ffcfbb','#ffd873','#c8e7fa','#d9cdf9')
    for i,label in enumerate(rows):
        p=step_reveal(l,i,len(rows))
        if p<=0:
            continue
        x=round(-230+273*p)
        y=221+i*215
        l.panel((x,y,x+260,y+180),palette[i],25,border='#ffffff')
        l.text((x+19,y+22),f'{i+1:02d}',33,205,kind='didoneib')
        l.text((x+19,y+104),label,25,224)
    if 'captions' in l.c.act:
        l.panel((43,1128,677,1221),'#262238',40)
    l.presenter((330,198,699,1087),captions=False)
    if l.mix>.8:
        l.c.caption_y=l.c.H*.917


def metric_side(l):
    l.board.paste('#ecebfa',(0,0,720,1280))
    l.d=ImageDraw.Draw(l.board)
    l.ink='#212447'
    l.accent='#5454cf'
    l.text((46,52),l.title,51,628,kind='montb')
    l.panel((42,179,341,954),'#d8d5fb',35)
    p=smooth((l.c.lt-.16)/max(.35,l.e.d*.59))
    value=float(l.e.o.get('value',100))
    l.text((64,222),f'{value*p:.0f}',97,250,ink=l.accent)
    l.text((67,343),l.e.o.get('label','потенциальных покупателей'),22,250)
    for i,v in enumerate((.33,.55,.70,.93)):
        q=smooth((p-i*.12)/.58)
        y=471+i*84
        l.panel((67,y,313,y+38),'#eeedfc',17)
        if q>0:
            l.panel((67,y,67+max(11,round(246*v*q)),y+38),l.accent,17)
    if 'captions' in l.c.act:
        l.panel((43,1080,677,1171),'#262648',40)
    l.presenter((361,180,679,957),captions=False)
    if l.mix>.8:
        l.c.caption_y=l.c.H*.879


def compare_top_video(l):
    l.heading()
    _,_,before,after=l.assets()
    l.photo(before,46,713,628,392)
    alt=ImageOps.fit(after,(628,392))
    p=smooth((l.c.lt-.55)/max(.25,l.e.d*.65))
    split=max(0,min(628,round(628*(1-p*.92))))
    if split<628:
        l.board.paste(alt.crop((split,0,628,392)),(46+split,713))
        l.d.line((46+split,713,46+split,1105),fill=l.accent,width=5)
        l.d.ellipse((26+split,886,66+split,926),fill=l.accent)
        l.text((46+split,906),'↔',25,39,ink=l.black,anchor='mm')
    l.text((56,1144),'ДО',24,194)
    l.text((658,1144),'ПОСЛЕ',24,194,ink=l.accent,anchor='ra')
    l.presenter((46,153,674,601),captions=False)
    if l.mix>.8:
        l.c.caption_y=l.c.H*.508


def journal_full(l):
    l.board.paste('#fbefdb',(0,0,720,1280))
    l.d=ImageDraw.Draw(l.board)
    rng=np.random.default_rng(447)
    if 'paper_fibers' not in l.e.state:
        l.e.state['paper_fibers']=[(int(rng.integers(0,720)),int(rng.integers(0,1280)),
                                    int(rng.integers(3,12))) for _ in range(780)]
    for x,y,width in l.e.state['paper_fibers']:
        l.d.line((x,y,x+width,y+1),fill='#f3e5d0')
    l.text((51,43),'ЗАМЕТКИ  /  01',22,620,ink='#655245')
    l.d.line((46,86,674,86),fill='#a38872',width=2)
    l.text((49,105),l.title,58,624,kind='didoneib')
    l.photo(l.assets()[1],65,230,410,357,4,contain=True)
    l.d.polygon([(61,230),(187,202),(193,231),(67,258)],fill='#e3bb76')
    l.text((497,283),l.e.o.get('note','Важная деталь'),24,169,kind='didoneib',ink='#922f26')
    p=smooth((l.c.lt-.26)/1.12)
    if p>0:
        end=524-285*p
        l.d.line((548,332,488,377,end,405),fill='#9d3d2c',width=5)
        if p>.86:
            l.d.line((end+19,392,end,405,end+23,417),fill='#9d3d2c',width=4)
        q=smooth((l.c.lt-.52)/.65)
        l.d.line((55,186,55+min(570,round(540*q)),191),fill='#9d3d2c',width=5)
    l.presenter((0,714,720,1280),captions=False,radius=0,torn=True)
    if l.mix>.8:
        l.c.caption_y=l.c.H*.633


def proof_card(l):
    l.board.paste('#f4eafb',(0,0,720,1280))
    l.d=ImageDraw.Draw(l.board)
    l.ink='#28213c'
    l.text((47,73),l.title,52,626,kind='montb')
    p=smooth(l.c.lt/max(.35,l.e.d*.88))
    for i in range(3):
        x=48+i*211
        l.panel((x,42,x+190,50),'#d5c7e8',4)
        q=unit(p*3-i)
        if q>0:
            l.panel((x,42,x+max(8,round(190*q)),50),'#7659cd',4)
    reveal=smooth((l.c.lt-.14)/.48)
    y=round(223+80*(1-reveal))
    l.panel((86,y+26,661,y+371),'#d7c5f3',25)
    l.panel((63,y+13,644,y+359),'#e1d1fa',25)
    l.panel((42,y,625,y+342),'#ffffff',24)
    l.photo(l.assets()[1],57,y+15,553,312,17,contain=True)
    x=57+unit(float(l.e.o.get('target_x',.61)))*553
    target_y=y+15+unit(float(l.e.o.get('target_y',.55)))*312
    q=smooth((l.c.lt-.48)/.66)
    mx=x+92*(1-q)
    my=target_y+80*(1-q)
    if q>0:
        l.d.polygon([(mx,my),(mx+31,my+15),(mx+19,my+20),(mx+11,my+36)],fill='#2a2041',outline='#ffffff')
    pulse=unit((l.c.lt-1.16)/.64)
    if 0<pulse<1:
        r=round(6+45*pulse)
        l.d.ellipse((x-r,target_y-r,x+r,target_y+r),outline='#7659cd',width=max(1,round(5*(1-pulse))))
    if 'captions' in l.c.act:
        l.panel((43,588,677,654),'#392d4e',29)
    l.presenter((44,681,676,1232),captions=False,radius=37)
    if l.mix>.8:
        l.c.caption_y=l.c.H*.485

DIRECT = {
    'split-versus': versus_full, 'split-proof': proof_card, 'split-journal': journal_full,
    'split-metric': metric_side, 'split-compare': compare_top_video, 'split-diagram': diagram_full,
    'split-stack': stack_side, 'split-glass': glass_full,
}


def draw(font, c, e):
    if c.lt <= 0:
        return
    l = Layout(font,c,e)
    if e.name in DIRECT:
        DIRECT[e.name](l)
        return
    if e.name == 'square-monologue':
        l.board.paste('#0c0c0e',(0,0,720,1280))
        l.d=ImageDraw.Draw(l.board)
        l.text((360,213),l.title,58,611,kind='didonei',anchor='mm')
        l.presenter((44,302,676,934),captions=False,radius=0)
        if l.mix>.8:
            c.caption_y=c.H*.791
        return
    l.heading()
    if e.name == 'screen-presenter':
        screen(l)
        return
    if e.name == 'split-fan':
        fan(l)
        l.presenter((46,638,674,1228))
    else:
        roadmap(l)
        l.presenter((45,682,675,1237),radius=66)

def register(effect, font):
    for name,(description,_) in DESCRIPTIONS.items():
        effect(name,description)(partial(draw,font))

