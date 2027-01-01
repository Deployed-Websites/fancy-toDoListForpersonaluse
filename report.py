"""PDF / Word report builders (charts via matplotlib, PDF via reportlab, Word via python-docx)."""
import io,textwrap
from xml.sax.saxutils import escape
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch,Rectangle
from PIL import Image as PILImage
GREEN,AMBER,GREY,INK="#2fb67c","#f0b429","#d5daea","#1c2033"
LBL={"todo":"To do","part":"In progress","done":"Done"}
STFILL={"done":"D8F3E6","part":"FDF1CF","todo":"EEF0F6"}

def _png(fig):
    b=io.BytesIO();fig.savefig(b,format="png",dpi=170,bbox_inches="tight",facecolor="white");plt.close(fig);b.seek(0);return b
def tbar(p,w=20):
    n=int(round(p/100*w));return "#"*n+"."*(w-n)
def pipe_text(chunks):
    out=[]
    for i,c in enumerate(chunks):
        out.append(f"{c['name'][:22]:<22} [{tbar(c['pct'],12)}] {round(c['pct']):>3}%")
        if i<len(chunks)-1:out+=["   |","   v"]
    return "\n".join(out)
def overall_text(o):return f"OVERALL  [{tbar(o['P'])}] {round(o['P'])}%   ({o['d']} done, {o['p']} in progress, {o['t']} to do)"
def chart_donut(o):
    fig,ax=plt.subplots(figsize=(3,3));v=[o["d"],o["p"],o["t"]]
    if not sum(v):v=[0,0,1]
    ax.pie(v,colors=[GREEN,AMBER,GREY],startangle=90,counterclock=False,wedgeprops=dict(width=.3,edgecolor="white"))
    ax.text(0,.05,f"{round(o['P'])}%",ha="center",va="center",fontsize=22,fontweight="bold",color=INK);ax.text(0,-.27,"complete",ha="center",fontsize=8,color="#666")
    ax.legend(["Done","In progress","To do"],loc="lower center",bbox_to_anchor=(.5,-.14),ncol=3,frameon=False,fontsize=7)
    return _png(fig)
def chart_bars(items):
    fig,ax=plt.subplots(figsize=(6.6,.5*len(items)+.6));ys=list(range(len(items)))[::-1]
    for y,(n,p,dp) in zip(ys,items):
        ax.barh(y,100,color=GREY,height=.55);ax.barh(y,p,color=AMBER,height=.55);ax.barh(y,dp,color=GREEN,height=.55)
        ax.text(102,y,f"{round(p)}%",va="center",fontsize=8.5,fontweight="bold",color=INK)
    ax.set_yticks(ys);ax.set_yticklabels([textwrap.shorten(n,30,placeholder="...") for n,_,_ in items],fontsize=8.5)
    ax.set_xlim(0,112);ax.set_xticks([]);[s.set_visible(False) for s in ax.spines.values()];ax.tick_params(length=0)
    return _png(fig)
def chart_pipeline(chunks):
    per=4;rows=(len(chunks)+per-1)//per
    fig,ax=plt.subplots(figsize=(7,1.3*rows));ax.set_xlim(0,per*2.2);ax.set_ylim(0,rows*1.6);ax.axis("off")
    for i,c in enumerate(chunks):
        r,k=divmod(i,per);x=k*2.2+.1;y=(rows-1-r)*1.6+.25;p=c["pct"]
        fc="#d8f3e6" if p>=100 else "#fdf1cf" if p>0 else "#eceff6"
        ax.add_patch(FancyBboxPatch((x,y),1.8,1.05,boxstyle="round,pad=0.02,rounding_size=0.12",fc=fc,ec="#9aa3bd"))
        ax.text(x+.9,y+.7,textwrap.fill(c["name"],17),ha="center",va="center",fontsize=7.2,fontweight="bold",color=INK)
        ax.text(x+.9,y+.27,f"{round(p)}%",ha="center",va="center",fontsize=9,color=INK)
        ax.add_patch(Rectangle((x+.1,y+.05),1.6*p/100,.07,fc=GREEN,ec="none"))
        if i<len(chunks)-1 and k<per-1:ax.annotate("",xy=(x+2.17,y+.52),xytext=(x+1.83,y+.52),arrowprops=dict(arrowstyle="-|>",color="#7b84a3"))
    return _png(fig)
def proj_items(d):return [(p["name"],p["pct"],(p["d"]/p["n"]*100 if p["n"] else 0)) for p in d["projects"]]
def stage_items(p):return [(c["name"],c["pct"],(c["done"]/c["total"]*100 if c["total"] else 0)) for c in p["chunks"]]
def tprog(t):return f"{t['progress']}%" if t["status"]=="part" else ("100%" if t["status"]=="done" else "-")

# ---------------- Word ----------------
def docx_bytes(d):
    from docx import Document
    from docx.shared import Pt,Inches
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    doc=Document();doc.styles["Normal"].font.name="Calibri";doc.styles["Normal"].font.size=Pt(10.5)
    for s in doc.sections:s.left_margin=s.right_margin=Inches(.9)
    def shade(cell,hexc):
        pr=cell._tc.get_or_add_tcPr();sh=OxmlElement("w:shd");sh.set(qn("w:val"),"clear");sh.set(qn("w:color"),"auto");sh.set(qn("w:fill"),hexc);pr.append(sh)
    def mono(text):
        p=doc.add_paragraph();r=p.add_run(text);r.font.name="Consolas";r.font.size=Pt(8.5);p.paragraph_format.space_after=Pt(6)
    def ital(text):
        p=doc.add_paragraph();r=p.add_run(text);r.italic=True
    o=d["overall"];doc.add_heading("Progress report",0);doc.add_paragraph(f"{d['generated']}  -  {d['scope']}")
    doc.add_heading(f"Overall: {round(o['P'])}%",1);doc.add_paragraph(f"{o['d']} done, {o['p']} in progress, {o['t']} to do (of {o['n']} tasks)")
    mono(overall_text(o));doc.add_picture(chart_donut(o),width=Inches(2.3))
    if len(d["projects"])>1:doc.add_heading("Progress by project",2);doc.add_picture(chart_bars(proj_items(d)),width=Inches(6.2))
    for p in d["projects"]:
        doc.add_heading(f"{p['name']} - {round(p['pct'])}%",1)
        if p["desc"]:ital(p["desc"])
        if p["plan"]:doc.add_paragraph("Plan: "+p["plan"])
        if len(p["chunks"])>1:
            doc.add_heading("Pipeline",3);doc.add_picture(chart_pipeline(p["chunks"]),width=Inches(6.3));mono(pipe_text(p["chunks"]))
            doc.add_picture(chart_bars(stage_items(p)),width=Inches(6.2))
        if p["notes"]:doc.add_paragraph("Notes: "+p["notes"])
        for c in p["chunks"]:
            doc.add_heading(f"{c['name']} - {round(c['pct'])}% ({c['done']}/{c['total']} done)",2)
            if c["notes"]:ital("Notes: "+c["notes"])
            t=doc.add_table(rows=1,cols=4);t.style="Table Grid";W=[Inches(1.0),Inches(3.7),Inches(1.2),Inches(.7)]
            for i,h in enumerate(["Status","Task","Urgency","Progress"]):
                cell=t.rows[0].cells[i];cell.text="";cell.paragraphs[0].add_run(h).bold=True;shade(cell,"DDE1EE");cell.width=W[i]
            for tk in c["tasks"]:
                r=t.add_row().cells;r[0].text=LBL[tk["status"]];shade(r[0],STFILL[tk["status"]]);r[1].text=tk["text"];r[2].text=tk.get("urgency","");r[3].text=tprog(tk)
                if tk["note"]:rr=r[1].add_paragraph().add_run("Note: "+tk["note"]);rr.italic=True;rr.font.size=Pt(9)
                for i in range(4):r[i].width=W[i]
            doc.add_paragraph()
    if d["events"]:
        doc.add_heading("Recent activity",1);t=doc.add_table(rows=1,cols=3);t.style="Table Grid"
        for i,h in enumerate(["When","Task","Now"]):t.rows[0].cells[i].text=h
        for e in d["events"]:r=t.add_row().cells;r[0].text=e["t"].replace("T"," ");r[1].text=e["text"];r[2].text=e["to"]
    b=io.BytesIO();doc.save(b);return b.getvalue()

# ---------------- PDF ----------------
def _s(t):return str(t).replace("→","->").replace("≈","~").replace("·","-").replace("—","-").encode("cp1252","replace").decode("cp1252")
def pdf_bytes(d):
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Image,Table,TableStyle,Preformatted,KeepTogether
    from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    ss=getSampleStyleSheet();P=lambda t,st:Paragraph(escape(_s(t)),st)
    TT=ParagraphStyle("tt",parent=ss["Title"],fontSize=24,alignment=0,spaceAfter=4);H1=ParagraphStyle("h1",parent=ss["Heading1"],fontSize=16,spaceBefore=14,spaceAfter=6,textColor=colors.HexColor(INK))
    H2=ParagraphStyle("h2",parent=ss["Heading2"],fontSize=12.5,spaceBefore=10,spaceAfter=4);H3=ParagraphStyle("h3",parent=ss["Heading3"],fontSize=10.5,spaceBefore=6,spaceAfter=3)
    B=ParagraphStyle("b",parent=ss["BodyText"],fontSize=9.5,leading=12.5);I=ParagraphStyle("i",parent=B,fontName="Helvetica-Oblique",textColor=colors.HexColor("#555a70"));SM=ParagraphStyle("sm",parent=B,fontSize=8.5,leading=10.5)
    MONO=ParagraphStyle("m",fontName="Courier",fontSize=7.8,leading=9.4,backColor=colors.HexColor("#f3f4f9"),borderPadding=6,spaceBefore=4,spaceAfter=8)
    def img(b,w):
        b.seek(0);w0,h0=PILImage.open(b).size;b.seek(0);return Image(b,width=w,height=w*h0/w0)
    o=d["overall"];W=A4[0]-3.6*cm;story=[P("Progress report",TT),P(f"{d['generated']}  -  {d['scope']}",I),Spacer(1,8),P(f"Overall: {round(o['P'])}%",H1),
        P(f"{o['d']} done, {o['p']} in progress, {o['t']} to do (of {o['n']} tasks)",B),Preformatted(_s(overall_text(o)),MONO),img(chart_donut(o),5.2*cm)]
    if len(d["projects"])>1:story+= [P("Progress by project",H2),img(chart_bars(proj_items(d)),W*.95)]
    for p in d["projects"]:
        story.append(P(f"{p['name']} - {round(p['pct'])}%",H1))
        if p["desc"]:story.append(P(p["desc"],I))
        if p["plan"]:story.append(P("Plan: "+p["plan"],B))
        if len(p["chunks"])>1:
            story+=[KeepTogether([P("Pipeline",H3),img(chart_pipeline(p["chunks"]),W)]),Preformatted(_s(pipe_text(p["chunks"])),MONO),img(chart_bars(stage_items(p)),W*.95)]
        if p["notes"]:story.append(P("Notes: "+p["notes"],B))
        for c in p["chunks"]:
            head=[P(f"{c['name']} - {round(c['pct'])}% ({c['done']}/{c['total']} done)",H2)]
            if c["notes"]:head.append(P("Notes: "+c["notes"],I))
            rows=[[P("Status",SM),P("Task",SM),P("Urgency",SM),P("Progress",SM)]];cmds=[("BACKGROUND",(0,0),(-1,0),colors.HexColor("#dde1ee")),("GRID",(0,0),(-1,-1),.4,colors.HexColor("#c4c9dc")),("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),3)]
            for i,tk in enumerate(c["tasks"],1):
                txt=escape(_s(tk["text"]))+(f"<br/><i><font size=7.5 color='#555a70'>Note: {escape(_s(tk['note']))}</font></i>" if tk["note"] else "")
                rows.append([P(LBL[tk["status"]],SM),Paragraph(txt,SM),P(tk.get("urgency",""),SM),P(tprog(tk),SM)]);cmds.append(("BACKGROUND",(0,i),(0,i),colors.HexColor("#"+STFILL[tk["status"]])))
            t=Table(rows,colWidths=[2.2*cm,W-6.6*cm,2.4*cm,2*cm],repeatRows=1);t.setStyle(TableStyle(cmds));story+=[KeepTogether(head+[Spacer(1,2)]),t]
    if d["events"]:
        story.append(P("Recent activity",H1));rows=[[P("When",SM),P("Task",SM),P("Now",SM)]]+[[P(e["t"].replace("T"," "),SM),P(e["text"],SM),P(e["to"],SM)] for e in d["events"]]
        t=Table(rows,colWidths=[3.4*cm,W-6.2*cm,2.8*cm],repeatRows=1);t.setStyle(TableStyle([("GRID",(0,0),(-1,-1),.4,colors.HexColor("#c4c9dc")),("BACKGROUND",(0,0),(-1,0),colors.HexColor("#dde1ee")),("VALIGN",(0,0),(-1,-1),"TOP")]));story.append(t)
    buf=io.BytesIO();doc=SimpleDocTemplate(buf,pagesize=A4,leftMargin=1.8*cm,rightMargin=1.8*cm,topMargin=1.6*cm,bottomMargin=1.6*cm,title="Progress report")
    def foot(c,dd):c.saveState();c.setFont("Helvetica",8);c.setFillColor(colors.grey);c.drawRightString(A4[0]-1.8*cm,1*cm,f"Page {dd.page}");c.restoreState()
    doc.build(story,onFirstPage=foot,onLaterPages=foot);return buf.getvalue()
