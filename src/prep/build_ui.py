"""Assemble the single-file auction UI.
Reads web/app_head.html, web/app_body.html, web/core.js, web/data.json, web/app.js
Writes dist/ipl_auction_room.artifact.html (fragment for the Artifact tool, which adds the document skeleton)
   and dist/ipl_auction_room.html (full document you can open straight from disk).
"""
import json, pathlib
root = pathlib.Path(__file__).resolve().parents[2]
w = root / "web"
head = (w / "app_head.html").read_text()
body = (w / "app_body.html").read_text()
core = (w / "core.js").read_text()
app = (w / "app.js").read_text()
data = json.dumps(json.loads((w / "data.json").read_text()), separators=(",", ":")).replace("</", "<\\/")
scripts = f"<script>\n{core}\n</script>\n<script>\nconst DATA = {data};\n</script>\n<script>\n{app}\n</script>\n"
frag = head + "\n" + body + "\n" + scripts
(root / "dist").mkdir(exist_ok=True)
(root / "dist" / "ipl_auction_room.artifact.html").write_text(frag)
full = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
        + head + "</head><body>\n" + body + "\n" + scripts + "</body></html>\n")
(root / "dist" / "ipl_auction_room.html").write_text(full)
print("fragment", len(frag) // 1024, "KB; full", len(full) // 1024, "KB")
