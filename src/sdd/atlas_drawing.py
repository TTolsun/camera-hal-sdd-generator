"""Render a validated relation or measurement. No authored SVG or external fonts."""
from html import escape
from .process_svg import BRAND, _svg
from .process_views import INK, MUTED, LINE, SOFT, ACCENT, _wrap


def render(view, *, language="ko"):
    kind, rows = view["kind"],view["rows"]
    from .uml_views import ATLAS
    if (not any(kind in kinds for kinds in ATLAS.values())
            or view.get("uml", {}).get("type", kind) != kind):
        raise ValueError("Unsupported UML diagram")
    parts = [f'<g data-uml="{kind}">']
    add = parts.append

    def rect(x,y,w,h,fill="white",stroke=LINE):
        add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}"/>')

    def path(d,color=INK,fill="none",dash=False):
        style = ' stroke-dasharray="6 5"' if dash else ""
        add(f'<path d="{d}" fill="{fill}" stroke="{color}" stroke-width="1.7"{style}/>')

    def text(x,y,s,size=16,color=INK,weight=600,width=700,italic=False):
        if len(_wrap(str(s),width,size))!=1:
            raise ValueError("Shorten UML label: "+str(s))
        style = ' font-style="italic"' if italic else ""
        add(f'<g class="node"><text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}"{style}>{escape(str(s))}</text></g>')

    rect(24,25,7,7,BRAND,BRAND)
    add(f'<text x="42" y="33" text-anchor="start" fill="{MUTED}" font-family="Consolas,monospace" font-size="13">UML / {kind.title()}</text>')
    if kind=="component":
        for i,row in enumerate(rows):
            y = 56+158*i
            rect(204,y,384,102,SOFT,INK)
            text(396,y+24,"«component»",13,MUTED)
            text(396,y+55,row["name"],18,width=350)
            text(396,y+85,row["role"],14,MUTED,width=350)
            if i+1<len(rows):
                path(f"M396 {y+102}v54",dash=True)
                path(f"M390 {y+147}l6 9 6 -9")
                text(502,y+134,row["operation"]+"()",15,ACCENT,width=180)
        height = 56+158*len(rows)-28
    elif kind=="class":
        n = len(rows)
        spacing = 744//n
        centers = [24+spacing*i+spacing//2 for i in range(n)]
        for x in centers:
            path(f"M{x} 231V184H396V162")
        path("M396 146L386 162H406Z",fill="white")
        for x,y,w,name in [(396,58,330,view["base"]),*((x,231,spacing-16,name) for x,name in zip(centers,rows))]:
            rect(x-w//2,y,w,88,SOFT if y==58 else "white",INK)
            text(x,y+27,name,17,width=w-14,italic=y==58)
            path(f"M{x-w//2} {y+43}h{w}",LINE)
            text(x,y+70,view["operation"]+"() : void",15,MUTED,width=w-16,italic=y==58)
        height = 348
    elif kind=="deployment":
        path("M108 79L138 54H684V262L654 287H108Z",INK,SOFT)
        path("M108 79H654V287M654 79L684 54")
        text(381,107,"«executionEnvironment»",14,MUTED)
        text(381,140,rows[0],19,width=510)
        rect(181,163,400,89,"white",INK)
        text(381,193,"«artifact»",14,MUTED)
        text(381,227,rows[1],18,width=374)
        height = 318
    else:
        levels = sorted({p[1] for p in rows},reverse=True)
        bottom = 113+38*(len(levels)-1)
        text(396,69,view["signal"],18,width=650)
        for i,value in enumerate(levels):
            y = 113+38*i
            text(74,y+5,value,14,MUTED,width=98)
            path(f"M136 {y}H740",LINE)
        end = rows[-1][0]
        xy = [(136+round(604*t/end,3),113+38*levels.index(v)) for t,v in rows]
        if any(b[0]-a[0]<6 for a,b in zip(xy,xy[1:])):
            raise ValueError("Timing samples too close to distinguish")
        path(f"M136 {xy[0][1]}"+"".join(f"H{x}V{y}" for x,y in xy),INK)
        for x,y in xy:
            add(f'<circle cx="{x}" cy="{y}" r="4" fill="{BRAND}"/>')
        path(f"M136 91V{bottom+22}H755m-7 -5l7 5 -7 5")
        last = -100
        for x,t in zip([p[0] for p in xy],[p[0] for p in rows]):
            if x==740 or (x-last>=92 and 740-x>=92):
                text(x,bottom+47,t,13,MUTED,width=87)
                last=x
        legend = "Dots mark samples. Lines hold the last value." if language == "en" else "점은 관측값, 선은 직전 값 유지"
        text(430,bottom+76,view["axis"]+"  ·  "+legend,14,MUTED)
        height = bottom+103
    add("</g>")
    return _svg(792,height,parts).replace("<svg ",f'<svg data-view="{kind}" aria-label="{escape(view["title"])}" ',1)
