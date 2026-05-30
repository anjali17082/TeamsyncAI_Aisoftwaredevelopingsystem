import os, glob, re

tpl_dir = r"c:\Users\haris\Downloads\aisoftwaredevsystem-main (5)\aisoftwaredevsystem-main (3)\aisoftwaredevsystem-main\aisoftwaredevsystem-main\ai_dev_system\pm\templates\pm"
files = glob.glob(os.path.join(tpl_dir, "*.html"))

pattern = re.compile(r'<div class="sidebar">.*?<div class="logout-section">.*?</div>\s*</div>', re.DOTALL)

for f in files:
    if "sidebar_nav.html" in f: continue
    with open(f, "r", encoding="utf-8") as fh:
        content = fh.read()
    
    if pattern.search(content):
        new_content = pattern.sub("{% include 'pm/sidebar_nav.html' %}", content)
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(new_content)
        print("Updated", os.path.basename(f))
