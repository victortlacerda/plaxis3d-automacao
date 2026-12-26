import ezdxf, math
doc = ezdxf.new("R2010", units=5)  # cm
msp = doc.modelspace()
for n,c in [("ESTACAS",3),("SAPATAS",5),("TEXTOS",7),("EIXOS",8),("PILARES",1)]:
    doc.layers.add(n, color=c)
X0, Y0 = 61234000.0, 780120000.0  # cm (UTM 612340 m, 7801200 m)
blk = doc.blocks.new("EST50", base_point=(0,0))
blk.add_circle((0,0), 25, dxfattribs={"layer":"0"})
blk.add_circle((0,0), 20, dxfattribs={"layer":"0"})   # concêntrico
blk.add_line((-30,0),(30,0)); blk.add_line((0,-30),(0,30))
# bloco 2x2 de estacas sob B1 (sx 150 cm)
k=1
for i in range(2):
    for j in range(2):
        x, y = X0+1000+i*150, Y0+800+j*150
        msp.add_blockref("EST50",(x,y), dxfattribs={"layer":"ESTACAS"})
        msp.add_text(f"E{k}", height=15, dxfattribs={"layer":"TEXTOS"}).set_placement((x+30,y+30)); k+=1
# estaca solta em círculo simples D=40, bloco escalado
msp.add_circle((X0+1500, Y0+800), 20, dxfattribs={"layer":"ESTACAS"})
msp.add_blockref("EST50",(X0+1700,Y0+800), dxfattribs={"layer":"ESTACAS","xscale":1.2,"yscale":1.2,"rotation":30})
# sapatas: axis 200x160, rotated 30deg 220x180, com pilar dentro
def rect(cx,cy,L,W,rot,layer):
    c,s=math.cos(math.radians(rot)),math.sin(math.radians(rot))
    pts=[(cx+u*c-v*s, cy+u*s+v*c) for u,v in [(-L/2,-W/2),(L/2,-W/2),(L/2,W/2),(-L/2,W/2)]]
    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer":layer})
rect(X0+0, Y0+0, 200,160,0,"SAPATAS"); rect(X0+0,Y0+0,30,20,0,"SAPATAS")
msp.add_text("S1", height=15, dxfattribs={"layer":"TEXTOS"}).set_placement((X0+0,Y0+100))
rect(X0+600, Y0+0, 220,180,30,"SAPATAS"); rect(X0+600,Y0+0,40,20,30,"PILARES")
msp.add_text("S2", height=15, dxfattribs={"layer":"TEXTOS"}).set_placement((X0+600,Y0+130))
rect(X0+1200, Y0+0, 160,250,0,"SAPATAS")  # sem rótulo, mais alta que larga
for x in (0,600,1200): msp.add_line((X0+x,Y0-500),(X0+x,Y0+1200), dxfattribs={"layer":"EIXOS"})
import os; doc.saveas(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "exemplos", "planta_teste.dxf")); print("ok")
