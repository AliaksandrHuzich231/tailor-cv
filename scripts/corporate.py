from io import BytesIO
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import simpleSplit
from pypdf import PdfReader

RED='#C32B3B'
INK='#353535'
def render(data,assets):
    for key,font in zip('MBNH',['Mulish400','Mulish700','Nunito400','Nunito700']):
        fm.registerFont(TTFont(key,str(assets/(font+'.ttf'))))
    out=BytesIO()
    c=Canvas(out,pagesize=(596,842))
    c.setTitle(data['name']+' - '+data['title'])
    def put(x,y,t,f='M',s=12,color=INK):
        c.setFillColor(color)
        c.setFont(f,s)
        c.drawString(x,842-y,str(t))
    def rule(x,y,r,b):
        c.setStrokeColor(RED)
        c.setLineWidth(.7)
        c.line(x,842-y,r,842-b)
    def page(title='',profile=False):
        if c.getPageNumber()>1 or started[0]: c.showPage()
        started[0]=True
        c.drawImage(str(assets/'logo.png'),502,820,68,10,mask='auto')
        rule(22,37,574,37)
        for x,y,t in [(42,806,'Confidential information Innowise. Distribution without'),(42,817,'the written consent of Innowise is strictly forbidden.'),(330,817,'www.innowise.com'),(562,817,c.getPageNumber())]:
            put(x,y,t,'N',9,'#B7B7B7')
        y=58
        if title:
            for line in simpleSplit(title,'B',24,516):
                put(42,y+23,line,'B',24)
                y+=30
            y+=20
        if profile:
            for line in simpleSplit(data['title'].upper(),'B',12,516):
                put(42,y+5,line,'B')
                y+=17
            y+=10
        return y
    started=[False]
    def para(t,w,f='M',color=INK,bullet=False,gap=8,keep=False):
        lines=simpleSplit(str(t),f,12,w-(22 if bullet else 0))
        return [(l,f,color,bullet,i==0,gap if i==len(lines)-1 else 0,keep or i==0 and len(lines)>1) for i,l in enumerate(lines)]
    def columns(y,left,right,split):
        while left or right:
            end=y
            for queue,x in [(left,45),(right,split+28)]:
                pos=y+8
                while queue:
                    l,f,col,b,first,gap,keep=queue[0]
                    if pos+(34 if keep else 17)>770:break
                    queue.pop(0)
                    if b and first: put(x+5,pos+14,'•','B',12,RED)
                    put(x+22*b,pos+14,l,f,12,col)
                    pos+=17+gap
                end=max(end,pos)
            rule(split,y,split,end)
            if left or right:y=page()
        return end+22
    labels=data.get('labels',{})
    left=[]
    for k,v in data.get('meta',[]):
        left+=para(k,153,'B',gap=4,keep=True)+para(v,153,gap=14)
    right=para(data['intro'],328)
    for h in data.get('highlights',[]):right+=para(h,328,bullet=True)
    for k,v in data.get('skills',[]):
        right+=para(k,328,'B',gap=1,keep=True)+para(v,328,gap=14)
    columns(page(data['name'],True),left,right,209)
    for i,p in enumerate(data.get('projects',[])):
        if not i:y=page(labels.get('experience','Projects'))
        elif y>620:y=page()
        left=para(p['name'].upper(),181,'B',RED,gap=13)+para(p.get('description',''),181)
        right=[]
        for key,label in [('role','Project roles'),('dates','Period'),('bullets','Responsibilities & achievements'),('environment','Environment')]:
            if not p.get(key):continue
            right+=para(labels.get(key,label),300,'B',gap=4,keep=True)
            if key=='bullets':
                for a,b in p[key]:right+=para((a.rstrip(':')+': ' if a else '')+b,300,bullet=True,gap=1)
                right[-1]=(*right[-1][:5],13,False)
            else:right+=para(p[key],300,gap=14)
        y=columns(y,left,right,237)
    def header(first):
        y=page(labels.get('matrix','Professional skills') if first else '')
        for x,t in [(45,'SKILLS'),(374,'EXPERIENCE'),(485,'LAST USED')]:put(x,y+16,t,'H',11)
        put(385,y+30,'IN YEARS','H',11)
        rule(30,y+42,566,y+42)
        return y+53
    last=None
    for i,(group,skill,years,used) in enumerate(data.get('skill_matrix',[])):
        if not i:y=header(True)
        a=simpleSplit(group.upper(),'B',11,150)
        b=simpleSplit(skill,'M',11,157)
        height=15*max(len(a) if last!=group else 0,len(b),1)+9
        if y+height>770:
            y=header(False)
            last=None
            height=15*max(len(a),len(b),1)+9
        if group!=last:
            if last is not None:rule(30,y-5,566,y-5)
            for j,l in enumerate(a):put(42,y+12+j*15,l,'B',11,RED)
        for j,l in enumerate(b):put(205,y+12+j*15,l,'M',11)
        put(400,y+12,years,'M',11)
        put(500,y+12,used,'M',11)
        y+=height
        last=group
    if last is not None:rule(30,y,566,y)
    c.save()
    pdf=PdfReader(BytesIO(out.getvalue()))
    for p in pdf.pages:
        if 'www.innowise.com' not in p.extract_text():raise ValueError('Missing footer')
    return out.getvalue(),len(pdf.pages)
