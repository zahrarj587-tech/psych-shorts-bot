"""Downloads the OFL-licensed Poppins fonts (Google Fonts repo) if assets/fonts is empty. Run once in CI before render."""
import os, urllib.request
B = "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/"
os.makedirs("assets/fonts", exist_ok=True)
for f in ["Poppins-ExtraBold.ttf", "Poppins-Bold.ttf", "Poppins-SemiBold.ttf", "Poppins-Medium.ttf", "OFL.txt"]:
    p = "assets/fonts/" + (f if f != "OFL.txt" else "OFL-Poppins.txt")
    if not os.path.exists(p): urllib.request.urlretrieve(B + f, p); print("fetched", p)
