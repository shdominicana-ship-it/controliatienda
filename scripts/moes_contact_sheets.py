"""Create numbered contact sheets of audited MOES photos, including missing SKUs."""
import json
import sys
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

report=Path(sys.argv[1])
stage=Path(sys.argv[2])
out=Path(sys.argv[3])
out.mkdir(parents=True,exist_ok=True)
rows=json.loads(report.read_text(encoding="utf-8"))["products"]
font=ImageFont.load_default(size=18)
small=ImageFont.load_default(size=15)
for offset in range(0,len(rows),20):
    page=Image.new("RGB",(1280,1500),"#f4f5f7")
    draw=ImageDraw.Draw(page)
    draw.text((16,12),f"CONTROLIA | MOES | {offset+1}-{min(offset+20,len(rows))} / {len(rows)}",fill="#172536",font=font)
    for i,row in enumerate(rows[offset:offset+20]):
        x=10+(i%4)*318
        y=48+(i//4)*288
        draw.rounded_rectangle((x,y,x+306,y+278),radius=8,fill="white",outline="#cad0d7")
        if row.get("staged") and (stage/row["staged"]).is_file():
            with Image.open(stage/row["staged"]) as im:
                im=ImageOps.contain(im.convert("RGB"),(284,200))
                page.paste(im,(x+(306-im.width)//2,y+6+(200-im.height)//2))
        else:
            draw.text((x+16,y+95),row["status"].upper(),fill="#a23922",font=font)
        draw.text((x+12,y+209),row["sku"],fill="#172536",font=font)
        model=textwrap.shorten(row.get("model") or "-",width=33,placeholder="...")
        draw.text((x+12,y+230),model,fill="#172536",font=small)
        info=f'{row.get("width","-")} x {row.get("height","-")}'
        if row.get("low_resolution"):
            info+=" | LOW RES"
        draw.text((x+12,y+251),info,fill="#a23922" if row.get("low_resolution") else "#465569",font=small)
    page.save(out/f"moes-review-{offset//20+1:02}.png")
print(f"Created {(len(rows)+19)//20} review sheets")
