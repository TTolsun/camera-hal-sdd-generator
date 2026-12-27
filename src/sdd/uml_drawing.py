"""SVG notation for an execution slice. Every original edge remains addressable."""
from .process_svg import BRAND, HIGHLIGHT
from .uml_views import check_messages


def draw(d, view, wrap, colors, incoming):
    ink, green, muted, soft, line, dark = colors
    uml, rows = view["uml"], view["rows"]
    names = {"activity":"활동 다이어그램", "state-machine":"상태 머신", "sequence":"시퀀스 다이어그램"}
    if d.language == "en":
        names = {"activity":"Activity", "state-machine":"State machine", "sequence":"Sequence"}
    d.box(24,d.y+5,7,7,BRAND,r=0)
    d.y = d.text(42, d.y+14, "UML / "+names[uml["type"]], 700, 14, muted, 700)
    d.add(f'<g data-uml="{uml["type"]}">')

    def circle(x,y,r=7):
        d.add(f'<circle data-symbol="initial" cx="{x}" cy="{y}" r="{r}" fill="{ink}"/>')

    def arrow(x,y,end):
        d.line(f"M{x} {y}V{end}m-5 -7l5 7 5 -7")

    def guard(edge,x,y,w):
        d.bind(edge)
        end = d.text(x,y,"["+edge["condition"]+"]",w,14,green,600,True)
        d.add("</g>")
        return end

    def changes(r,x,y,w):
        for value in r.get("changes",[]):
            y = d.text(x,y,value,w,14,green,600,True)
        return y

    def rows_height(values,w):
        return sum(len(wrap(v,w,size))*(size+11) for v,size in values)

    def action(r,x,y,w):
        label = r["label"] if d.kind == "swimlane" else r["actor"]+" · "+r["label"]
        h = 12 + rows_height([(label,17),(r["detail"],15),
                              *((v,14) for v in r.get("changes",[]))],w-32)
        d.bind(r)
        d.box(x-w//2,y,w,h,soft,muted,18)
        pos = d.text(x,y+25,label,w-32,17,dark,700,True)
        pos = d.text(x,pos,r["detail"],w-32,15,ink,500,True)
        changes(r,x,pos,w-32)
        d.add("</g>")
        return y+h

    if uml["type"] == "activity":
        split = d.kind == "swimlane"
        if uml["partitions"] != split:
            raise ValueError("Incorrect UML partition selection")
        if split:
            top = d.y
            for x,name in zip((210,582),view["lanes"],strict=True):
                d.box(x-186,top,372,40,dark,r=0)
                d.text(x,top+26,name,342,16,"white",700,True)
            d.y += 40
        def center(r):
            return (210,582)[view["lanes"].index(r["actor"])] if split else 396
        roots = [r for r in rows if not incoming[r["refs"]]]
        forks = [r for r in rows if len(r["routes"]) > 1]
        if len(roots)!=1 or len(forks)!=int(split):
            raise ValueError("Unsupported UML fork topology")
        ends = {}
        for r in rows:
            x = center(r)
            links = incoming[r["refs"]]
            if not links:
                circle(x,d.y+14)
                arrow(x,d.y+21,d.y+42)
                y = d.y+44
            elif len(links)==2 and split:
                if {center(p) for p,_ in links} != {210,582}:
                    raise ValueError("Each UML join needs two independent incoming flows")
                bar = max(ends[p["refs"]]+rows_height([("["+e["condition"]+"]",14)],305)+32
                          for p,e in links)
                for parent,edge in links:
                    mid = center(parent)
                    start = ends[parent["refs"]]
                    height = rows_height([("["+edge["condition"]+"]",14)],305)
                    arrow(mid,start,bar-2)
                    d.box(mid-164,start+8,328,height+1,"white",r=0)
                    guard(edge,mid,start+25,305)
                d.add(f'<rect data-symbol="join" x="170" y="{bar}" width="452" height="7" fill="{ink}"/>')
                arrow(x,bar+7,bar+30)
                y = bar+32
            else:
                if len(links)!=1:
                    raise ValueError("Missing UML join")
                parent, edge = links[0]
                if center(parent)!=x and len(parent["routes"])!=2:
                    raise ValueError("Implicit transfer across partitions")
                start = ends[parent["refs"]]
                height = rows_height([("["+edge["condition"]+"]",14)],305)
                if not split and height == 25:
                    # A short guard fits beside the connector in a single lane.
                    y = start+32
                    arrow(x,start,y-2)
                    guard(edge,x+170,start+21,305)
                else:
                    y = start+height+32
                    arrow(x,start,y-2)
                    d.box(x-164,start+8,328,height+1,"white",r=0)
                    guard(edge,x,start+25,305)
            bottom = action(r,x,y,336 if split else 520)
            if len(r["routes"])>1:
                targets = {e["target"] for e in r["routes"]}
                if len(targets)!=2 or {center(t) for t in rows if t["refs"] in targets}!={210,582}:
                    raise ValueError("Fork must reach each partition")
                arrow(x,bottom,bottom+21)
                d.add(f'<rect data-symbol="fork" x="170" y="{bottom+23}" width="452" height="7" fill="{ink}"/>')
                bottom += 30
            if not r["routes"]:
                arrow(x,bottom,bottom+23)
                cy = bottom+35
                d.add(f'<circle data-symbol="flow-final" cx="{x}" cy="{cy}" r="10" fill="white" stroke="{ink}" stroke-width="2"/>')
                d.line(f"M{x-7} {cy-7}l14 14m0 -14l-14 14",ink)
                bottom += 56
            ends[r["refs"]] = bottom
        d.y = max(ends.values())
        if split:
            d.line(f"M396 {top+40}V{d.y}",line,True)
            d.line(f"M24 {top}V{d.y}H768V{top}",line)
            d.y += 12
    else:
        for i,r in enumerate(rows):
            if [e["target"] for e in r["routes"]] != [n["refs"] for n in rows[i+1:i+2]]:
                raise ValueError("Linear UML view would invent precedence")
        if d.kind == "state":
            phases = uml["phases"]
            if set(phases) != {r["refs"] for r in rows} or len(set(phases.values()))!=len(rows):
                raise ValueError("Ambiguous UML state")
            from .uml_views import transitions
            initial = uml.get("initial", "Initial" if d.language == "en" else "실행 전")
            if len(wrap(initial, 312, 16)) != 1:
                raise ValueError("Shorten initial state")
            steps = list(transitions(rows, phases, initial=initial))
            if steps != uml.get("transitions"):
                raise ValueError("Incorrect UML event or post-state")
            circle(204,d.y+10)
            arrow(204,d.y+17,d.y+36)
            d.box(32,d.y+38,344,38,soft,green,14)
            d.text(204,d.y+63,steps[0]["before"],312,16,dark,700,True)
            d.y += 76
            for i,r in enumerate(rows):
                pos = d.y+22
                step = steps[i]
                trigger = step["trigger"]
                if i:
                    edge = rows[i-1]["routes"][0]
                    d.bind(edge)
                    trigger += " [" + step["guard"] + "]"
                pos = d.text(226,pos,trigger+" / "+step["effect"],530,15,ink,500)
                if i:
                    d.add("</g>")
                y = pos-6
                arrow(204,d.y,y-2)
                d.bind(r)
                phase = step["after"]
                values = [(phase,17),*((v,14) for v in r.get("changes",[]))]
                h = 16+rows_height(values,312)
                d.box(32,y,344,h,HIGHLIGHT if r.get("changes") else soft,muted,15)
                changes(r,204,d.text(204,y+27,phase,312,17,dark,700,True),312)
                d.add("</g>")
                d.y = y+h
            d.y += 15
        else:
            messages = uml["messages"]
            lanes = uml["participants"]
            if lanes != view["lanes"] or list(messages)!=[r["refs"] for r in rows]:
                raise ValueError("Changed UML lifelines")
            check_messages(messages.values(),lanes)
            top = d.y
            for x,name in zip((96,696),lanes,strict=True):
                d.box(x-72,top,144,42,soft,green,0)
                d.text(x,top+27,name,132,16,dark,700,True)
            d.y += 60
            for i,r in enumerate(rows):
                m = messages[r["refs"]]
                if r["actor"] != m["sender"]:
                    raise ValueError("Changed UML sender")
                if i:
                    d.y = guard(rows[i-1]["routes"][0],396,d.y+14,500)
                d.bind(r)
                y = d.text(396,d.y+14,r["label"]+" · "+r["detail"],500,16,ink,600,True)
                y = changes(r,396,y,500)-8
                a,b = (96,696) if lanes[0]==m["sender"] else (696,96)
                offset = 10 if a>b else -10
                d.line(f"M{a} {y}H{b}",green,m["sort"]=="reply")
                path = f"M{b+offset} {y-5}L{b} {y}l{offset} 5"
                if m["sort"]=="call":
                    d.add(f'<path d="{path}Z" fill="{green}"/>')
                else:
                    d.line(path)
                d.add("</g>")
                d.y = y+28
            for x in (96,696):
                d.line(f"M{x} {top+42}V{d.y-6}",muted,True)
    d.add("</g>")
