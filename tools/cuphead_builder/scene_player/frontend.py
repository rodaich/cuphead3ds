"""Build the local UI sheet, scene mask and iris alpha frames."""
import sys,struct,io,collections
from pathlib import Path
import UnityPy
from PIL import Image, ImageDraw, ImageFont
data,dst=map(Path,sys.argv[1:])
res=UnityPy.load(str(data/'resources.assets'))
world=UnityPy.load(str(data/'sharedassets3.assets'))
sprites={o.peek_name():o for e in (res,world) for o in e.objects if o.type.name=='Sprite'}
fonts={o.peek_name():bytes(o.read().m_FontData) for e in (res,world) for o in e.objects if o.type.name=='Font'}
def font(n,face='CupheadVogue-ExtraBold'):
    return ImageFont.truetype(io.BytesIO(fonts[face]),n)
def pic(name,w,h):
    return sprites[name].read().image.convert('RGBA').resize((w,h),Image.Resampling.LANCZOS)
def label(im,x,y,text,size,color,face='CupheadVogue-ExtraBold'):
    ImageDraw.Draw(im).text((x,y),text,font=font(size,face),fill=color,anchor='mm')
cream='#ffe5b2'
ink='#291e1c'
with (dst/'front.bin').open('wb') as out:
    def frame(im):
        out.write(struct.pack('<II',*im.size))
        out.write(im.tobytes())
    for i in range(3):
        bg=pic('slot_selection_bg',214,211)
        for k in range(3):
            y=16+56*k
            bg.alpha_composite(pic('slot_selection_box_'+('b' if i==k else 'a'),198,52),(8,y))
            label(bg,107,y+26,'ARQUIVO '+str(k+1),19,cream if i==k else ink)
        frame(bg)
    for name,title in [('The Root Pack','BOTANIC PANIC!'),('Goopy Le Grande','RUSE OF AN OOZE')]:
        bg=pic('title_card_background',310,176)
        label(bg,155,32,name,21,cream,'CupheadMemphis-Medium')
        label(bg,155,56,'em',12,cream)
        label(bg,155,85,title,28,cream)
        label(bg,155,129,'REGULAR',16,'#ffc853')
        frame(bg)
    for i in range(17):
        out.write(pic(f'irisA_{i:04}',400,240).getchannel('A').tobytes())
    # The island transforms are identity in level3. Use the scene's collider paths.
    edges={}
    for obj in UnityPy.load(str(data/'level3')).objects:
        if obj.type.name!='EdgeCollider2D':continue
        c=obj.read()
        g=c.m_GameObject.read()
        tr=g.m_Component[0].component.read().m_LocalPosition
        def project(x,y):
            return round(200+10.35*x),round(120-10.35*y)
        edges[g.m_Name]=(project(tr.x,tr.y),[project(p.x+tr.x+c.m_Offset.x,p.y+tr.y+c.m_Offset.y) for p in c.m_Points])
    mask=Image.new('L',(400,240))
    draw=ImageDraw.Draw(mask)
    draw.polygon(edges['Island_02_Outer'][1],1)
    for i in range(1,5):draw.polygon(edges['Island_02_Inner_'+str(i)][1],0)
    points=[]
    for name in ('Veggies','Slime'):
        (x,y),poly=edges[name]
        points.append((x,y))
        draw.polygon(poly,0)
    valid=[(x,y) for y in range(1,239) for x in range(1,399) if mask.getpixel((x,y))]
    nodes=[min(valid,key=lambda p:(p[0]-x)**2+(p[1]-y-9)**2) for x,y in points]
    print(points,nodes)
    for p in points+nodes:out.write(struct.pack('<ii',*p))
    for start in nodes:
        todo=collections.deque([start])
        path=bytearray(96000)
        path[start[1]*400+start[0]]=5
        while todo:
            x,y=todo.popleft()
            for i,(a,b) in enumerate(((x-1,y),(x+1,y),(x,y-1),(x,y+1))):
                j=b*400+a
                if 0<a<399 and 0<b<239 and mask.getpixel((a,b)) and not path[j]:
                    path[j]=i+1
                    todo.append((a,b))
        assert all(path[y*400+x] for x,y in nodes)
        out.write(path)
